"""CC3 로드맵 계약, 설계서, 검증 스크립트를 테스트합니다.

사용법(저장소 루트에서):
    python3 -m unittest discover -s tests -v

실패 주입은 계약과 설계서의 임시 사본을 고쳐 검증 스크립트에 넣습니다. 저장소의 파일은 바꾸지 않습니다.
"""

import ast
import contextlib
import importlib.util
import io
import json
import math
import re
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "verify_roadmap_flywheel.py"
CONTRACT = ROOT / "docs" / "contracts" / "cc3-roadmap-contract.json"
CC1_CONTRACT = ROOT / "docs" / "contracts" / "cc1-model-contract.json"
CC2_CONTRACT = ROOT / "docs" / "contracts" / "cc2-pipeline-contract.json"
DOC = ROOT / "docs" / "1-2-evolution-deployment-roadmap.md"
CC2_DOC = ROOT / "docs" / "1-1-production-pipeline-cost.md"

CHECK_IDS = [f"F{number:02d}" for number in range(1, 17)]
SCENARIOS = {"optimistic": "낙관", "base": "기본", "conservative": "보수"}
MONTHLY_PRODUCTS = 1_000_000
REMOVED = object()


def load_script():
    spec = importlib.util.spec_from_file_location("verify_roadmap_flywheel", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


verify = load_script()


# ----------------------------------------------------------------------------------------------
# 임시 사본을 만들고 돌리는 도구
# ----------------------------------------------------------------------------------------------


def read_contract(path=CONTRACT):
    return json.loads(path.read_text(encoding="utf-8"))


def read_doc():
    return DOC.read_text(encoding="utf-8")


def changed_contract(changes, path=CONTRACT):
    """JSON Pointer가 가리키는 값을 바꾼 계약입니다. REMOVED는 지우고, 함수는 지금 값에 적용합니다."""
    contract = read_contract(path)
    for pointer, value in changes.items():
        *parents, last = [key.replace("~1", "/") for key in pointer[1:].split("/")]
        node = contract
        for key in parents:
            node = node[int(key)] if isinstance(node, list) else node[key]
        if value is REMOVED:
            del node[last]
        else:
            node[last] = value(node[last]) if callable(value) else value
    return contract


def changed_cc1(changes):
    return changed_contract(changes, CC1_CONTRACT)


def changed_cc2(changes):
    return changed_contract(changes, CC2_CONTRACT)


def plus(amount):
    return lambda value: value + amount


def without(name):
    return lambda names: [other for other in names if other != name]


def section_of(title):
    """설계서에서 H2 title 절의 줄 범위입니다."""
    lines = read_doc().split("\n")
    first = lines.index(f"## {title}")
    ends = [index for index, line in enumerate(lines) if index > first and line.startswith("## ")]
    return lines, first, min(ends, default=len(lines))


def changed_row(section, start, edit):
    """그 절에서 start로 시작하는 단 한 줄을 고친 설계서입니다. edit가 None이면 그 줄을 지웁니다."""
    lines, first, last = section_of(section)
    [index] = [index for index in range(first, last) if lines[index].startswith(start)]
    if edit is None:
        del lines[index]
    else:
        cells = lines[index].split(" | ")
        column, old, new = edit
        if cells[column] != old:
            raise AssertionError(f"{start} 줄의 {column}번째 칸은 {old!r}이 아니라 {cells[column]!r}입니다")
        cells[column] = new
        lines[index] = " | ".join(cells)
    return "\n".join(lines)


def doc_with(paragraph):
    return f"{read_doc()}\n{paragraph}\n"


@contextlib.contextmanager
def copies(contract=None, doc=None, cc1=None, cc2=None):
    """고친 쪽만 임시 사본으로 적고 명령줄 인자를 돌려줍니다. 나머지는 저장소의 파일을 그대로 읽습니다."""
    given = (("--contract", contract), ("--cc1-contract", cc1), ("--cc2-contract", cc2), ("--doc", doc))
    with tempfile.TemporaryDirectory() as folder:
        arguments = []
        for option, content in given:
            if content is not None:
                path = Path(folder, option)
                text = content if isinstance(content, str) else json.dumps(content, ensure_ascii=False)
                path.write_text(text, encoding="utf-8")
                arguments += [option, str(path)]
        yield arguments


def run_main(*arguments):
    """이 프로세스에서 명령줄 진입점을 부르고 종료 코드, 표준 출력, 표준 오류를 돌려줍니다."""
    output, errors = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
        code = verify.main(list(arguments))
    return code, output.getvalue(), errors.getvalue()


def run_script(*arguments, cwd=ROOT):
    """검증 스크립트를 새 프로세스로 돌립니다."""
    command = [sys.executable, str(SCRIPT), *arguments]
    return subprocess.run(command, cwd=cwd, capture_output=True, encoding="utf-8")


def report_of(contract=None, doc=None, cc1=None, cc2=None):
    """사본을 검사한 --json 결과입니다."""
    with copies(contract, doc, cc1, cc2) as arguments:
        _, output, _ = run_main(*arguments, "--json")
    return json.loads(output)


def check_copies(contract=None, doc=None, cc1=None, cc2=None):
    """사본을 검사하고, 검사 ID마다 결과를 돌려줍니다."""
    return {check["id"]: check for check in report_of(contract, doc, cc1, cc2)["checks"]}


def statuses(output):
    """검사 결과 16줄에서 읽은 검사 ID별 PASS, FAIL, SKIP입니다."""
    return {line.split()[1]: line.split()[0] for line in output.splitlines()[:16]}


class ContractTest(unittest.TestCase):
    """세 계약을 읽어 두고 함수를 부르는 테스트의 바탕입니다."""

    @classmethod
    def setUpClass(cls):
        cls.cc1, cls.cc2, cls.cc3 = map(read_contract, (CC1_CONTRACT, CC2_CONTRACT, CONTRACT))
        cls.contracts = (cls.cc1, cls.cc2, cls.cc3)

    def assert_close(self, found, expected, places=6):
        self.assertAlmostEqual(found, expected, delta=10**-places)


# ----------------------------------------------------------------------------------------------
# 불변식
# ----------------------------------------------------------------------------------------------


class CommandLineTest(unittest.TestCase):
    """정상 입력, 출력 형식, 예외와 F01 실패의 처리입니다."""

    def test_current_files_pass(self):
        result = run_script()
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        self.assertEqual(statuses(result.stdout), dict.fromkeys(CHECK_IDS, "PASS"))
        lines = result.stdout.splitlines()
        self.assertEqual(lines[0], "PASS F01 계약 스키마")
        self.assertEqual(lines[-1], "결과: 16개 중 16개 통과")
        derived = read_contract()["derived"]
        for scenario, label in SCENARIOS.items():
            [line] = [line for line in lines if line.startswith(f"  {label}: ")]
            self.assertIn(f"월 운영비 {derived[scenario]['ops.total_krw_month']:,.0f}원", line)
            self.assertEqual("별도 예산" in line, scenario == "conservative")

    def test_same_result_from_another_folder(self):
        with tempfile.TemporaryDirectory() as folder:
            elsewhere = run_script(cwd=folder)
        self.assertEqual((elsewhere.returncode, elsewhere.stdout), (0, run_script().stdout))

    def test_json_output(self):
        for changes, returncode, failed in (
            (None, 0, []),
            ({"/drift/detectors/DR01/action": "TR9"}, 1, ["F11"]),
        ):
            with self.subTest(failed), copies(changes and changed_contract(changes)) as arguments:
                result = run_script(*arguments, "--json")
                report = json.loads(result.stdout)
                self.assertEqual((result.returncode, result.stderr), (returncode, ""))
                self.assertEqual(list(report), ["passed", "checks", "summary"])
                self.assertIs(report["passed"], returncode == 0)
                self.assertEqual([check["id"] for check in report["checks"]], CHECK_IDS)
                self.assertEqual([c["id"] for c in report["checks"] if c["status"] != "PASS"], failed)
                for check in report["checks"]:
                    self.assertEqual(list(check), ["id", "name", "status", "problems"])
                    self.assertIs(bool(check["problems"]), check["status"] != "PASS")
                    self.assertTrue(all(isinstance(problem, str) for problem in check["problems"]))
                self.assertEqual(list(report["summary"]), list(SCENARIOS))

    def test_schema_failure_skips_the_other_checks(self):
        with copies(changed_contract({"/hitl": REMOVED})) as arguments:
            code, output, errors = run_main(*arguments)
        self.assertEqual((code, errors), (1, ""))
        self.assertEqual(statuses(output), {**dict.fromkeys(CHECK_IDS, "SKIP"), "F01": "FAIL"})
        self.assertEqual(output.splitlines()[-1], "결과: 16개 중 0개 통과")
        self.assertEqual(report_of(changed_contract({"/hitl": REMOVED}))["summary"], {})

    def test_exception_does_not_stop_the_other_checks(self):
        with copies(changed_contract({"/phases/PH3": None})) as arguments:
            result = run_script(*arguments)
        self.assertEqual((result.returncode, result.stderr), (1, ""))
        self.assertEqual(statuses(result.stdout), {**dict.fromkeys(CHECK_IDS, "PASS"), "F04": "FAIL"})
        self.assertEqual(result.stdout.splitlines()[-1], "결과: 16개 중 15개 통과")

    def test_summary_failure_still_prints_the_checks(self):
        with copies(changed_contract({"/experiment/planning_volume": "2m"})) as arguments:
            code, output, errors = run_main(*arguments)
        self.assertEqual((code, errors), (1, ""))
        self.assertIn("시나리오별 결과를 계산하지 못했습니다", output)
        self.assertRegex(output.splitlines()[-1], r"^결과: 16개 중 \d+개 통과$")


class StandardLibraryTest(unittest.TestCase):
    """검증 스크립트와 이 테스트는 표준 라이브러리만 쓰고, 네트워크 모듈은 import하지 않습니다."""

    NETWORK_MODULES = {"socket", "ssl", "http", "urllib", "ftplib", "smtplib", "asyncio"}

    def test_imports(self):
        for path in (SCRIPT, Path(__file__)):
            with self.subTest(path.name):
                modules = set()
                for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                    if isinstance(node, ast.Import):
                        modules.update(alias.name for alias in node.names)
                    elif isinstance(node, ast.ImportFrom):
                        modules.add("." * node.level + (node.module or ""))
                self.assertFalse(self.NETWORK_MODULES & {name.split(".")[0] for name in modules})
                # -I와 -S로 띄운 Python에는 표준 라이브러리만 있고, 현재 폴더와 site-packages는 없습니다.
                command = [sys.executable, "-I", "-S", "-c", "import " + ", ".join(sorted(modules))]
                result = subprocess.run(command, capture_output=True, encoding="utf-8")
                self.assertEqual(result.returncode, 0, result.stderr)


# ----------------------------------------------------------------------------------------------
# 계산 예
# ----------------------------------------------------------------------------------------------


class ExampleTest(ContractTest):
    """계산 예 N14부터 N30까지입니다."""

    def test_n14_two_arm_size(self):
        self.assertEqual(verify.two_arm_size(0.15, 0.015, 0.05, 0.95, 1), 12_266)
        self.assertEqual(verify.two_arm_size(0.15, 0.015, 0.05, 0.95, 19), 6_456)

    def test_n15_one_arm_size(self):
        for rate, floor, expected in (
            (0.96, 0.9, 185), (0.94, 0.9, 489), (0.93, 0.9, 927), (0.55, 0.5, 1_077),
        ):
            with self.subTest(rate=rate):
                self.assertEqual(verify.one_arm_size(rate, floor, 0.05, 0.95), expected)

    def test_n16_paired_size(self):
        for margin, expected in ((0.01, 15_194), (0.02, 3_799), (0.03, 1_689)):
            with self.subTest(margin=margin):
                self.assertEqual(verify.paired_size(0.08, margin, 0.05, 1 - 0.1 / 30), expected)
        self.assertEqual(verify.paired_size(0.08, 0.01, 0.05, 0.8), 4_947)

    def test_n17_srm_p(self):
        self.assert_close(verify.srm_p(5_100, 94_900, 500), 0.146793)
        self.assert_close(verify.srm_p(5_300, 94_700, 500), 1.3437e-05, places=9)

    def test_n18_psi(self):
        self.assert_close(verify.psi([100, 200, 700], [150, 250, 600]), 0.046846)
        self.assert_close(verify.psi([10, 0], [10, 0]), 0)

    def test_n19_psi_noise(self):
        self.assert_close(verify.psi_noise(26, 33_333, 233_333), 0.001808)
        self.assert_close(verify.psi_noise(10_000, 33_333, 233_333), 0.358005)

    def test_n20_cohens_kappa(self):
        pairs = [("a", "a")] * 40 + [("b", "b")] * 45 + [("a", "b")] * 10 + [("b", "a")] * 5
        self.assert_close(verify.cohens_kappa(pairs), 0.7)
        self.assert_close(verify.cohens_kappa([("a", "a")] * 10), 1)

    def test_n21_priority(self):
        self.assert_close(verify.priority(self.cc3, 0.4, 3, 1, "Tail", "NL3"), 2.7)
        self.assert_close(verify.priority(self.cc3, None, 100, 1, "Few", "NL1"), 16)
        self.assert_close(verify.priority(self.cc3, 0.9, 0, 1, "Head", None), 0.1)
        with self.assertRaises(ValueError):
            verify.priority(self.cc3, 0.4, 3, 1, "Tail", "NL0")

    def test_n22_vote_precision(self):
        self.assert_close(verify.vote_precision(0.7, 3, 3, 0.6), 0.972443)
        self.assert_close(verify.vote_precision(0.6, 3, 3, 0.6), 0.903614)
        self.assert_close(verify.vote_precision(0.7, 5, 4, 0.6), 0.987958)
        self.assert_close(verify.vote_precision(0.6, 5, 4, 0.6), 0.949515)

    def test_n23_alarms(self):
        self.assertEqual([verify.flip_alarm(items, 0.01, 0.001) for items in (500, 100, 50)], [14, 6, 5])
        self.assertEqual([verify.poisson_limit(mean) for mean in (33.3, 5)], [53, 14])

    def test_n24_residual(self):
        left = verify.residual(self.cc3, "base", [1, 7], 12)
        for month, expected in ((1, 0.85), (6, 0.857351), (7, 0.779389), (12, 0.790201)):
            with self.subTest(month=month):
                self.assert_close(left[month - 1], expected)

    def test_n25_simulate_distill(self):
        for scenario, expected in zip(SCENARIOS, (5, 9, None)):
            with self.subTest(scenario):
                case = verify.simulate_distill(*self.contracts, scenario, MONTHLY_PRODUCTS, [1])
                self.assertEqual(case["payback_months"], expected)

    def test_n26_marginal_payback(self):
        for closed, expected in ((0, 9), (0.5, 19), (0.9, None)):
            with self.subTest(closed=closed):
                found = verify.marginal_payback(*self.contracts, "base", MONTHLY_PRODUCTS, closed)
                self.assertEqual(found, expected)

    def test_n27_taxonomy_release(self):
        for scenario, expected in zip(SCENARIOS, (0.006, 0.018, 0.048)):
            with self.subTest(scenario):
                affected = [
                    verify.taxonomy_release(*self.contracts, scenario, leaves)["affected_ratio"]
                    for leaves in (10, 0)
                ]
                self.assert_close(affected[0], expected)
                self.assertEqual(affected[1], 0)

    def test_n28_revisions(self):
        self.assertEqual([verify.reclassify_revision(value) for value in (3000, 3998)], [3001, 3999])
        self.assertEqual([verify.next_input_revision(value) for value in (None, 3002)], [1000, 4000])
        with self.assertRaises(ValueError):
            verify.reclassify_revision(3999)
        with self.assertRaises(ValueError):
            verify.next_input_revision(2_147_482_000)

    def test_n29_refresh_plan(self):
        self.assertEqual(verify.refresh_plan(0, 0), (500, 500, 1000))
        self.assertEqual(verify.refresh_plan(54, 0), (554, 500, 1000))
        self.assertEqual(verify.refresh_plan(200, 1500), (700, 1000, 0))
        self.assertEqual(verify.refresh_plan(54, 30, step=0), (54, 30, 0))

    def test_n30_registration_rule(self):
        for arguments, expected in (
            (("provisional",), "RG01"),
            (("accepted",), "RG02"),
            (("final", "auto_accepted", "T2"), "RG03"),
            (("final", "auto_accepted", "T4"), "RG04"),
            (("provisional", "best_guess", "T5"), "RG05"),
            (("accepted", "unclassifiable", "T5"), "RG06"),
        ):
            with self.subTest(arguments):
                self.assertEqual(verify.registration_rule(self.cc3, *arguments), expected)
        self.assertEqual(verify.registration_rule(self.cc3, "provisional", overdue=True), "RG07")


# ----------------------------------------------------------------------------------------------
# 경계
# ----------------------------------------------------------------------------------------------


class BoundaryTest(ContractTest):
    """통과와 실패가 갈리는 값의 양쪽입니다."""

    def test_load_at_and_over_the_limit(self):
        # 부하를 정확히 0.85로 만드는 인시는 통과하고, 그보다 조금 적으면 넘습니다.
        hours = verify.derive(*self.contracts, "base")["hitl.required_hours_per_day"]
        for factor, expected in ((1, "PASS"), (0.999, "FAIL")):
            with self.subTest(factor=factor):
                contract = changed_contract({"/parameters/hitl.hours_per_day/base": hours * factor})
                load = verify.derive(self.cc1, self.cc2, contract, "base")["hitl.load"]
                self.assert_close(load, 0.85 / factor)
                self.assertEqual(check_copies(contract)["F06"]["status"], expected)

    def test_precision_sample(self):
        self.assertGreaterEqual(verify.clopper_pearson_lower(916, 1000), 0.90)
        self.assertLess(verify.clopper_pearson_lower(915, 1000), 0.90)

    def test_flipped_answers(self):
        def chance(flips):  # 500건 가운데 flips건 이상이 우연히 바뀔 확률
            return 1 - math.fsum(
                math.comb(500, count) * 0.01**count * 0.99 ** (500 - count) for count in range(flips)
            )

        self.assertLessEqual(chance(14), 0.001)
        self.assertGreater(chance(13), 0.001)

    def test_trusted_seller(self):
        trusted = self.cc3["seller"]["trust_lower_min"]
        self.assertGreaterEqual(verify.clopper_pearson_lower(14, 14), trusted)
        self.assertLess(verify.clopper_pearson_lower(13, 13), trusted)

    def test_affected_ratio_at_and_over_the_limit(self):
        # 낙관에서는 leaf 500개가 정확히 30%입니다. 넘을 때만 별도 예산입니다(W39).
        pointer = "/parameters/taxonomy.changed_leaves_per_quarter/optimistic"
        for leaves, ratio, separate in ((500, 0.3, False), (501, 0.3006, True)):
            with self.subTest(leaves=leaves):
                values = report_of(changed_contract({pointer: leaves}))["summary"]["optimistic"]
                self.assert_close(values["taxonomy_affected_ratio"], ratio)
                self.assertIs(values["taxonomy_separate_budget"], separate)

    def test_payback_of_twelve_and_thirteen_months(self):
        # 예비비가 63.8%면 첫 증류를 12개월에, 63.9%면 13개월에 되찾습니다.
        for contingency, months in ((0.638, 12), (0.639, 13)):
            with self.subTest(months=months):
                contract = changed_contract({"/parameters/distill.contingency/base": contingency})
                values = report_of(contract)["summary"]["base"]
                self.assertEqual(values["one_cycle_payback_months"], months)
                self.assertIs(values["first_distill_within_limit"], months == 12)
                self.assertEqual(
                    verify.marginal_payback(self.cc1, self.cc2, contract, "base", MONTHLY_PRODUCTS, 0), months
                )

    def test_breakeven_volume_pays_back_in_twelve_months(self):
        for scenario in SCENARIOS:
            with self.subTest(scenario):
                volume = verify.derive(*self.contracts, scenario)["distill.breakeven_products_month"]
                months = [
                    verify.simulate_distill(*self.contracts, scenario, volume * factor, [1])["payback_months"]
                    for factor in (1.0001, 0.9999)
                ]
                self.assertEqual(months[0], 12)
                self.assertTrue(months[1] is None or months[1] == 13)

    def test_empty_samples_are_rejected(self):
        for name, call in (
            ("srm_p", lambda: verify.srm_p(0, 0, 500)),
            ("psi", lambda: verify.psi([0, 0], [1, 2])),
            ("psi_noise", lambda: verify.psi_noise(26, 0, 100)),
            ("cohens_kappa", lambda: verify.cohens_kappa([])),
            ("flip_alarm", lambda: verify.flip_alarm(0, 0.01, 0.001)),
            ("vote_precision", lambda: verify.vote_precision(0.7, 0, 0, 0.6)),
            ("simulate_queue", lambda: verify.simulate_queue(*self.contracts, "base", volume=0)),
            ("simulate_distill", lambda: verify.simulate_distill(*self.contracts, "base", 0, [1])),
        ):
            with self.subTest(name), self.assertRaises(ValueError):
                call()

    def test_values_outside_the_domain_are_rejected(self):
        for name, call in (
            ("상대 한계 0", lambda: verify.two_arm_size(0.15, 0, 0.05, 0.95, 1)),
            ("하한보다 낮은 비율", lambda: verify.one_arm_size(0.89, 0.9, 0.05, 0.95)),
            ("유의수준 0", lambda: verify.paired_size(0.08, 0.01, 0, 0.95)),
            ("칸 수가 다름", lambda: verify.psi([1, 2], [1, 2, 3])),
            ("1보다 큰 q", lambda: verify.priority(self.cc3, 1.1, 1, 1, "Head", None)),
            ("모르는 버킷", lambda: verify.priority(self.cc3, 0.5, 1, 1, "Body", None)),
            ("음수 leaf", lambda: verify.taxonomy_release(*self.contracts, "base", -1)),
            ("음수 기대 건수", lambda: verify.poisson_limit(-1)),
        ):
            with self.subTest(name), self.assertRaises(ValueError):
                call()

    def test_last_reclassification_slot(self):
        self.assertEqual(verify.reclassify_revision(1998), 1999)
        with self.assertRaises(ValueError):
            verify.reclassify_revision(1999)

    def test_missing_gold_items_are_refilled(self):
        # 54건만 빠져도 PG15의 1차 판정에 필요한 4,947건보다 적어집니다.
        evaluation = self.cc3["label_policy"]["evaluation"]
        size, needed = evaluation["sizes"]["D_test"], evaluation["min_test_items"]
        self.assertGreaterEqual(size - 53, needed)
        self.assertLess(size - 54, needed)
        self.assertEqual(size - 54 - 500 + verify.refresh_plan(54, 0).new_test, size)

    def test_refresh_plan_domain(self):
        self.assertEqual(verify.refresh_plan(4500, 5000), (5000, 4500, 0))
        for arguments in ((4501, 0), (0, 5001), (-1, 0), (0, -1)):
            with self.subTest(arguments), self.assertRaises(ValueError):
                verify.refresh_plan(*arguments)

    def test_registration_rule_domain(self):
        # 늦게라도 확정 결과가 왔으면 RG07이 아니라 그 결과의 규칙을 따릅니다.
        late = verify.registration_rule(self.cc3, "provisional", "auto_accepted", "T3", overdue=True)
        self.assertEqual(late, "RG04")
        for arguments in (
            ("final",), ("unknown",), ("provisional", None, "T2"), ("final", "auto_accepted", "T5"),
            ("final", "best_guess", "T2"), ("final", "auto_accepted"),
        ):
            with self.subTest(arguments), self.assertRaises(ValueError):
                verify.registration_rule(self.cc3, *arguments)


# ----------------------------------------------------------------------------------------------
# 실패 주입
# ----------------------------------------------------------------------------------------------


ROWS = "/label_policy/rows"  # LB01이 0번입니다.


class FailureInjectionTest(unittest.TestCase):
    """실패 주입 I01부터 I55까지입니다. 변경을 하나 넣은 사본으로 명령줄 진입점을 부릅니다."""

    def assert_fails(self, check_id, changes=None, doc=None, cc1=None, cc2=None):
        contract = changed_contract(changes) if changes else None
        with copies(contract, doc, cc1, cc2) as arguments:
            code, output, errors = run_main(*arguments)
        self.assertEqual((code, errors), (1, ""))
        for name in check_id.split():
            self.assertRegex(output, f"(?m)^FAIL {name} ")

    def assert_not_started(self, *arguments):
        code, output, errors = run_main(*arguments)
        self.assertEqual((code, output), (2, ""))
        self.assertRegex(errors, "^오류: ")

    def test_i01_missing_scenario_value(self):
        self.assert_fails("F01", {"/parameters/distill.epochs/base": REMOVED})

    def test_i02_extra_top_level_key(self):
        self.assert_fails("F01", {"/extra": {}})

    def test_i03_wrong_field_type(self):
        self.assert_fails("F01", {"/records/feedback_event/signal/type": "str"})

    def test_i04_wrong_cc1_hash(self):
        self.assert_fails("F02", {"/depends_on/0/sha256": "0" * 64})

    def test_i05_wrong_frozen_file(self):
        self.assert_fails("F02", {"/frozen_files/scripts~1verify_pipeline_budget.py": "0" * 64})

    def test_i06_missing_evidence(self):
        self.assert_fails("F03", {"/evidence/V201": REMOVED})

    def test_i07_evidence_without_sources(self):
        self.assert_fails("F03", {"/evidence/V203/sources": []})

    def test_i08_ramp_goes_down(self):
        self.assert_fails("F04", {"/ramp/S3/traffic_bps": 400})

    def test_i09_ramp_not_in_whole_weeks(self):
        self.assert_fails("F04", {"/ramp/S2/days": 10})

    def test_i10_missing_cc1_gate(self):
        self.assert_fails("F04", {"/phases/PH0/exit": without("G3")})

    def test_i11_missing_rollback(self):
        self.assert_fails("F04", {"/phases/PH3/rollback": without("RB2")})

    def test_i12_skipped_phase(self):
        self.assert_fails("F04", {"/phases/PH3/entry": ["PH1"]})

    def test_i13_low_power(self):
        self.assert_fails("F05", {"/experiment/power": 0.9})

    def test_i14_margin_too_small(self):
        self.assert_fails("F05", {"/experiment/margins_relative/cvr": 0.01})

    def test_i15_precision_sample_too_small(self):
        self.assert_fails("F05", {"/experiment/precision/items_per_step": 500})

    def test_i16_too_few_reviewers(self):
        self.assert_fails("F06", {"/parameters/hitl.hours_per_day/base": 16})

    def test_i17_unknown_review_source(self):
        self.assert_fails("F06", {"/hitl/source_map/cs_ticket": "cs"})

    def test_i18_elastic_shares_over_one(self):
        self.assert_fails("F06", {"/hitl/elastic/t5": 0.6})

    def test_i19_wrong_queue_result(self):
        self.assert_fails("F07", {"/queue_cases/QC04/max_backlog": plus(1)})

    def test_i20_wait_limit_too_short(self):
        self.assert_fails("F07", {"/hitl/mandatory_wait_days_max": 0.5})

    def test_i21_arbiter_from_the_t4_family(self):
        self.assert_fails("F08", {f"{ROWS}/0/arbiter": "gpt-6-luna"})

    def test_i22_second_reader_from_the_t4_family(self):
        self.assert_fails("F08", {f"{ROWS}/1/second_reader": "claude-haiku-5-5"})

    def test_i23_gold_used_for_training(self):
        self.assert_fails("F08", {f"{ROWS}/6/split": "train"})

    def test_i24_t2_answers_used_as_labels(self):
        self.assert_fails("F08", {f"{ROWS}/3/label_kind": ["weak"]})

    def test_i25_weak_majority(self):
        self.assert_fails("F08", {"/seller/majority_min": 3})

    def test_i26_wrong_distill_profit(self):
        self.assert_fails("F09", {"/distill_cases/1m/base/net_krw": plus(1000)})

    def test_i27_too_many_training_examples(self):
        self.assert_fails("F09", {"/parameters/distill.examples/base": 3_000_000})

    def test_i28_floor_below_the_cc1_optimistic_entry(self):
        self.assert_fails("F09", {"/parameters/distill.residual_floor/base": 0.5})

    def test_i29_candidates_differ_from_cc1(self):
        self.assert_fails("F10", {"/taxonomy/candidates": 48})

    def test_i30_labels_for_few_shot_differ_from_cc1(self):
        self.assert_fails("F10", {"/taxonomy/lifecycle/NL2/verified_labels_min": 5})

    def test_i31_wrong_release_cost(self):
        self.assert_fails("F10", {"/taxonomy_cases/150/base/release_usd": plus(1)})

    def test_i32_psi_over_leaves(self):
        self.assert_fails("F11", {"/drift/psi/bins": 10_000})

    def test_i33_more_probes_without_a_new_alarm(self):
        self.assert_fails("F11", {"/drift/probes/t2_items": 1000})

    def test_i34_unknown_action(self):
        self.assert_fails("F11", {"/drift/detectors/DR01/action": "TR9"})

    def test_i35_wrong_derived_value(self):
        self.assert_fails("F12", {"/derived/base/distill.cycle_krw": plus(1000)})

    def test_i36_wrong_stress_result(self):
        self.assert_fails("F13", {"/stress/Z21/default_payback_months": 14})

    def test_i37_changed_cc1_contract(self):
        self.assert_fails("F02 F12", cc1=changed_cc1({"/parameters/route.t4_accept/base": 0.08}))

    def test_i38_changed_cc2_contract(self):
        changes = {"/parameters/online.review_ratio_of_t5/base": 0.2}
        self.assert_fails("F02 F12", cc2=changed_cc2(changes))

    def test_i39_wrong_parameter_in_the_ledger(self):
        self.assert_fails("F14", doc=changed_row(
            "17. 계약 수치 대조표", "| `distill.gap_close_per_cycle` |", (4, "0.5", "0.6")
        ))

    def test_i40_wrong_payback_in_the_stress_table(self):
        self.assert_fails("F14", doc=changed_row("16. 위험과 스트레스", "| Z21 |", (6, "24개월", "23개월")))

    def test_i41_missing_trigger_row(self):
        self.assert_fails("F15", doc=changed_row("8. KPI와 되돌림", "| RT04 |", None))

    def test_i42_renamed_section(self):
        title = "\n## 12. 증류와 재학습\n"
        self.assertEqual(read_doc().count(title), 1)
        self.assert_fails("F15", doc=read_doc().replace(title, "\n## 12. 기타\n"))

    def test_i43_em_dash(self):
        self.assert_fails("F16", doc=doc_with("배포를 되돌립니다 \u2014 신호가 걸렸기 때문입니다."))

    def test_i44_amount_without_evidence(self):
        self.assert_fails("F16", doc=doc_with("비용은 300만 원입니다."))

    def test_i45_broken_json(self):
        with copies(contract="{") as arguments:
            self.assert_not_started(*arguments)

    def test_i46_missing_files(self):
        for option in ("--contract", "--cc1-contract", "--cc2-contract", "--doc"):
            with self.subTest(option):
                self.assert_not_started(option, str(ROOT / "docs" / "no-such-file"))

    def test_i47_short_ramp_without_a_canary(self):
        self.assert_fails("F04", {"/short_ramps/light/LS1": REMOVED, "/short_ramps/light/LS2": REMOVED})

    def test_i48_scope_without_a_ramp(self):
        self.assert_fails("F04", {"/ramp_by_scope/taxonomy": REMOVED})

    def test_i49_familywise_error_too_large(self):
        self.assert_fails("F05", {"/experiment/regression/familywise_false_reject": 0.5})

    def test_i50_head_sample_too_small(self):
        self.assert_fails("F05", {"/regression_cases/head/have": 510})

    def test_i51_test_sample_too_small(self):
        self.assert_fails("F08", {"/label_policy/evaluation/sizes/D_test": 4900})

    def test_i52_missing_registration_rule(self):
        self.assert_fails("F08", {"/seller/registration/RG02": REMOVED})

    def test_i53_registration_rule_misses_t4(self):
        self.assert_fails("F08", {"/seller/registration/RG04/tier": without("T4")})

    def test_i54_no_room_to_reclassify(self):
        self.assert_fails("F10", {"/taxonomy/reclassify/slots": 1})

    def test_i55_wait_over_the_usual_capacity(self):
        self.assert_fails("F07", {"/queue_cases/QC07/mandatory_wait_days": 1.2037})


class DocumentCheckTest(unittest.TestCase):
    """설계서 검사가 표의 종류마다 틀린 값을 찾고, 맞는 다른 표기는 받아들이는지 봅니다."""

    def assert_problem(self, check_id, reason, doc):
        check = check_copies(doc=doc)[check_id]
        self.assertEqual(check["status"], "FAIL")
        self.assertIn(reason, "\n".join(check["problems"]))

    def test_every_numeric_table_is_compared(self):
        for section, start, edit, reason in (
            ("9. 사람 검수", "| QC04 |", (4, "1.08", "1.07"), "QC04의 필수 과제 최대 대기(근무일)"),
            ("12. 증류와 재학습", "| 100만 건 | 기본 |", (3, "14개월", "15개월"), "100만 건의 2회"),
            ("7. 관문과 판정 규칙", "| Head |", (3, "12,850", "510"), "Head의 가진 비교 수"),
            ("17. 계약 수치 대조표", "| `distill.cycle_krw` |", (4, "3,342,987", "3,342,988"),
             "distill.cycle_krw의 기본"),
        ):
            with self.subTest(start):
                self.assert_problem("F14", reason, changed_row(section, start, edit))

    def test_missing_numeric_row(self):
        self.assert_problem(
            "F14", "행이 0번 있습니다", changed_row("12. 증류와 재학습", "| 300만 건 | 보수 |", None)
        )

    def test_numbers_without_commas_are_the_same(self):
        doc = changed_row("17. 계약 수치 대조표", "| `distill.cycle_krw` |", (4, "3,342,987", "3342987"))
        self.assertEqual(check_copies(doc=doc)["F14"]["status"], "PASS")

    def test_table_without_a_basis(self):
        row = changed_row("16. 위험과 스트레스", "| R26 |", (4, "규칙 |", "없음 |"))
        self.assert_problem("F16", "근거 칸에 근거 ID, 계산, 규칙이 모두 없습니다", row)

    def test_forbidden_text(self):
        for name, paragraph in (
            ("가운뎃점", "배포\u00b7운영을 함께 봅니다."),
            ("존댓말", "이 구조는 충분하다."),
            ("AI 표기", "Generated " + "with 도구를 썼습니다."),
            ("문서 밖", "자세한 내용은 " + "댓글에 있습니다."),
            ("홈 경로", "파일은 /" + "Users/someone/file에 있습니다."),
            ("물결표", "1~2건이나 3~4건을 봅니다."),
        ):
            with self.subTest(name):
                self.assertEqual(check_copies(doc=doc_with(paragraph))["F16"]["status"], "FAIL")

    def test_well_formed_amounts_pass(self):
        for paragraph in (
            "비용은 300만 원입니다(계산).", "비용은 300만 원입니다(A211).",
            "비용은 300만 원입니다(`distill.cycle_krw`).", "비용을 다시 계산하지 않습니다.",
        ):
            with self.subTest(paragraph):
                self.assertEqual(check_copies(doc=doc_with(paragraph))["F16"]["status"], "PASS")


# ----------------------------------------------------------------------------------------------
# 상속
# ----------------------------------------------------------------------------------------------


class InheritanceTest(ContractTest):
    """CC1과 CC2의 값을 베껴 적지 않고 두 계약에서 읽는지 봅니다."""

    def test_cc1_value_is_read_from_its_contract(self):
        cc1 = changed_cc1({"/parameters/route.t4_accept/base": 0.08})
        report = report_of(cc1=cc1)
        failed = {check["id"] for check in report["checks"] if check["status"] == "FAIL"}
        self.assertLessEqual({"F02", "F12"}, failed)
        # T4 승인 비율은 최종 정확도의 식에 들어갑니다.
        before, after = self.cc3["derived"]["base"], report["summary"]["base"]["derived"]
        self.assertGreater(after["distill.accuracy_month12"], before["distill.accuracy_month12"])
        self.assertEqual(report["summary"]["optimistic"]["derived"], self.cc3["derived"]["optimistic"])

    def test_cc2_value_is_read_from_its_contract(self):
        cc2 = changed_cc2({"/parameters/online.review_ratio_of_t5/base": 0.2})
        report = report_of(cc2=cc2)
        failed = {check["id"] for check in report["checks"] if check["status"] == "FAIL"}
        self.assertLessEqual({"F02", "F12"}, failed)
        before, after = self.cc3["derived"]["base"], report["summary"]["base"]["derived"]
        self.assertAlmostEqual(after["hitl.t5_month"], 2 * before["hitl.t5_month"], places=3)


# ----------------------------------------------------------------------------------------------
# 성질
# ----------------------------------------------------------------------------------------------


class PropertyTest(ContractTest):
    """값을 바꿔 가며 언제나 지켜야 하는 관계를 봅니다."""

    def test_more_reviewers_never_wait_longer(self):
        for scenario in SCENARIOS:
            with self.subTest(scenario):
                hours = self.cc3["parameters"]["hitl.hours_per_day"][scenario]
                waits = []
                for factor in (0.4, 0.6, 0.8, 1, 1.5, 2, 4):
                    pointer = f"/parameters/hitl.hours_per_day/{scenario}"
                    contract = changed_contract({pointer: hours * factor})
                    result = verify.simulate_queue(
                        self.cc1, self.cc2, contract, scenario, arrival=(60, 14, 3)
                    )
                    waits.append(result["mandatory_wait_days"])
                self.assertEqual(waits, sorted(waits, reverse=True))

    def test_guard_keeps_the_queue_stable(self):
        for volume in (300_000, 1_000_000, 3_000_000, 10_000_000):
            with self.subTest(volume=volume):
                result = verify.simulate_queue(*self.contracts, "base", volume=volume)
                self.assertLess(abs(result["growth_per_day"]), 1)

    def test_raising_the_share_keeps_assigned_products(self):
        short = self.cc3["short_ramps"]
        for name, ramp in {"full": self.cc3["ramp"], **short}.items():
            with self.subTest(name):
                previous = set()
                for step in ramp.values():
                    chosen = {
                        number for number in range(4000)
                        if verify.in_experiment(name, f"p-{number}", step["traffic_bps"])
                    }
                    self.assertLessEqual(previous, chosen)
                    self.assertAlmostEqual(len(chosen) / 4000, step["traffic_bps"] / 10_000, delta=0.03)
                    previous = chosen

    def test_more_products_never_pay_back_later(self):
        for scenario in SCENARIOS:
            for cycles in ([1], [1, 7]):
                with self.subTest(scenario=scenario, cycles=cycles):
                    months = []
                    for volume in range(200_000, 12_000_000, 400_000):
                        case = verify.simulate_distill(*self.contracts, scenario, volume, cycles)
                        months.append(math.inf if case["payback_months"] is None else case["payback_months"])
                    self.assertEqual(months, sorted(months, reverse=True))

    def test_priority_is_monotonic_and_bounded(self):
        buckets = ("Head", "Torso", "Tail", "Few")
        doubts = (1, 0.9, 0.5, 0.1, 0, None)
        exposures = (0, 0.5, 1, 3, 7, 1000)
        stages = (None, "NL3", "NL2", "NL1")

        def score(q, exposure, bucket, stage):
            return verify.priority(self.cc3, q, exposure, 1, bucket, stage)

        for stage in stages:
            for bucket in buckets:
                for exposure in exposures:
                    scores = [score(q, exposure, bucket, stage) for q in doubts]
                    self.assertEqual(scores, sorted(scores))
                    self.assertTrue(all(0 <= value <= 16 for value in scores))
                for q in doubts:
                    scores = [score(q, exposure, bucket, stage) for exposure in exposures]
                    self.assertEqual(scores, sorted(scores))
            for q in doubts:
                scores = [score(q, 1, bucket, stage) for bucket in buckets]
                self.assertEqual(scores, sorted(scores))
        self.assertEqual(score(0.5, 1, "Tail", None), score(0.5, 1, "Tail", "NL3"))

    def test_revisions_always_grow(self):
        # 재판정 두 번에 원천 갱신 한 번을 섞고, 순번이 다 차면 원천 판을 올립니다.
        revision, used = verify.next_input_revision(None), set()
        for turn in range(5000):
            used.add(revision)
            if turn % 3 == 2 and turn < 1500 or revision % 1000 == 999:
                following = verify.next_input_revision(revision)
                self.assertEqual(following % 1000, 0)
            else:
                following = verify.reclassify_revision(revision)
                self.assertEqual(following // 1000, revision // 1000)
            self.assertGreater(following, revision)
            revision = following
        self.assertEqual(len(used), 5000)

    def test_refresh_keeps_both_samples_full(self):
        size, step = 5000, 500
        for removed_test in range(0, 1501, 50):
            for removed_cal in range(0, 1501, 50):
                for moved in (step, 0):
                    plan = verify.refresh_plan(removed_test, removed_cal, step=moved)
                    self.assertGreaterEqual(min(plan), 0)
                    self.assertEqual(size - removed_test - moved + plan.new_test, size)
                    self.assertEqual(size - removed_cal + moved + plan.new_cal - plan.retired_cal, size)

    def test_every_result_has_one_registration_rule(self):
        rules = self.cc3["seller"]["registration"]
        output = self.cc1["output_record"]
        used = set()
        for state in self.cc2["online"]["response"]["result_state"]["enum"]:
            if state != "final":
                used.add(verify.registration_rule(self.cc3, state))
            for status in output["status"]["enum"]:
                for tier in ("T2", "T3", "T4") if status == "auto_accepted" else ("T5",):
                    name = verify.registration_rule(self.cc3, state, status, tier)
                    self.assertEqual(rules[name]["stage"], "confirmed")
                    used.add(name)
        used.add(verify.registration_rule(self.cc3, "accepted", overdue=True))
        self.assertEqual(used, set(rules))
        # 확정되기 전의 규칙은 output_record의 값을 조건으로 쓰지 않습니다.
        for name in ("RG01", "RG02"):
            self.assertEqual((rules[name]["status"], rules[name]["tier"]), ([], []))


class RevisionStorageTest(ContractTest):
    """CC2 Q5의 조건을 그대로 쓴 저장에서 판 번호가 하는 일을 봅니다."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        text = CC2_DOC.read_text(encoding="utf-8")
        [cls.on_conflict] = re.findall(
            r"ON CONFLICT \(product_id\) DO UPDATE SET .* WHERE output_record\.revision < EXCLUDED\.revision",
            text,
        )

    def setUp(self):
        self.database = sqlite3.connect(":memory:")
        self.addCleanup(self.database.close)
        self.database.executescript(
            "CREATE TABLE output_record (product_id TEXT PRIMARY KEY, revision INTEGER, record TEXT);"
            "CREATE TABLE outbox (product_id TEXT, revision INTEGER, record TEXT);"
        )

    def save(self, revision, record):
        """결과를 쓰고, 실제로 쓴 결과만 같은 트랜잭션에서 outbox에 넣습니다."""
        with self.database:
            self.database.execute(
                "INSERT INTO output_record (product_id, revision, record) VALUES ('p', ?, ?) "
                + self.on_conflict,
                (revision, record),
            )
            # changes()는 바로 앞 문장이 실제로 바꾼 행의 수입니다.
            self.database.execute(
                "INSERT INTO outbox SELECT product_id, revision, record FROM output_record"
                " WHERE changes() > 0"
            )

    def rows(self, table):
        return self.database.execute(f"SELECT revision, record FROM {table} ORDER BY rowid").fetchall()

    def test_unchanged_input_can_be_rewritten(self):
        first = verify.next_input_revision(None)
        mapped = verify.reclassify_revision(first)
        judged = verify.reclassify_revision(mapped)
        restored = verify.reclassify_revision(judged)
        steps = [(first, "처음 판정"), (mapped, "대응표 반영"), (judged, "재판정"), (restored, "되돌리기")]
        for count, step in enumerate(steps, start=1):
            self.save(*step)
            self.assertEqual(self.rows("output_record"), [step])
            self.assertEqual(self.rows("outbox"), steps[:count])

    def test_same_revision_is_ignored(self):
        self.save(1000, "처음 판정")
        self.save(1000, "같은 번호의 재판정")
        self.assertEqual(self.rows("output_record"), [(1000, "처음 판정")])
        self.assertEqual(self.rows("outbox"), [(1000, "처음 판정")])

    def test_new_input_wins_over_a_late_reclassification(self):
        self.save(1000, "처음 판정")
        late = verify.reclassify_revision(1000)
        newer = verify.next_input_revision(late)
        self.save(newer, "새 내용의 판정")
        self.save(late, "늦게 끝난 재판정")
        self.assertEqual(self.rows("output_record"), [(newer, "새 내용의 판정")])
        self.assertEqual(self.rows("outbox"), [(1000, "처음 판정"), (newer, "새 내용의 판정")])


if __name__ == "__main__":
    unittest.main()
