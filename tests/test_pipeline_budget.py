"""CC2 파이프라인 계약, 설계서, 검증 스크립트를 테스트합니다.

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
import subprocess
import sys
import tempfile
import unicodedata
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "verify_pipeline_budget.py"
CONTRACT = ROOT / "docs" / "contracts" / "cc2-pipeline-contract.json"
CC1_CONTRACT = ROOT / "docs" / "contracts" / "cc1-model-contract.json"
DOC = ROOT / "docs" / "1-1-production-pipeline-cost.md"

CHECK_IDS = [f"K{number:02d}" for number in range(1, 17)]
SCENARIOS = {"optimistic": "낙관", "base": "기본", "conservative": "보수"}
HARD_LIMIT = 100_000_000
REMOVED = object()


def load_script():
    spec = importlib.util.spec_from_file_location("verify_pipeline_budget", SCRIPT)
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
        *parents, last = pointer[1:].split("/")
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


def plus(amount):
    return lambda value: value + amount


def without(name):
    return lambda names: [other for other in names if other != name]


def changed_doc(start, *edited):
    """start로 시작하는 단 한 줄을 고친 설계서입니다.

    edited가 (옛 글, 새 글) 튜플이면 그 줄 안에서 바꾸고, 글이면 그 글로 줄을 바꿉니다. "{line}"은 원래
    줄입니다. 아무것도 주지 않으면 줄을 지웁니다.
    """
    lines = read_doc().split("\n")
    [index] = [index for index, line in enumerate(lines) if line.startswith(start)]
    line = lines[index]
    replacement = []
    for edit in edited:
        if isinstance(edit, tuple):
            old, new = edit
            if line.count(old) != 1:
                raise AssertionError(f"{start} 줄에 {old!r}이 한 번 있어야 합니다")
            replacement.append(line.replace(old, new))
        else:
            replacement.append(edit.replace("{line}", line))
    return "\n".join([*lines[:index], *replacement, *lines[index + 1:]])


def doc_with(paragraph):
    return f"{read_doc()}\n{paragraph}\n"


@contextlib.contextmanager
def copies(contract=None, doc=None, cc1=None):
    """고친 쪽만 임시 사본으로 적고 명령줄 인자를 돌려줍니다. 나머지는 저장소의 파일을 그대로 읽습니다."""
    with tempfile.TemporaryDirectory() as folder:
        arguments = []
        for option, content in (("--contract", contract), ("--cc1-contract", cc1), ("--doc", doc)):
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


def check_copies(contract=None, doc=None, cc1=None):
    """사본을 검사하고, 검사 ID마다 결과를 돌려줍니다."""
    with copies(contract, doc, cc1) as arguments:
        _, output, _ = run_main(*arguments, "--json")
    return {check["id"]: check for check in json.loads(output)["checks"]}


def statuses(output):
    """검사 결과 16줄에서 읽은 검사 ID별 PASS, FAIL, SKIP입니다."""
    return {line.split()[1]: line.split()[0] for line in output.splitlines()[:16]}


# ----------------------------------------------------------------------------------------------
# 실패 주입
# ----------------------------------------------------------------------------------------------


class FailureInjectionTest(unittest.TestCase):
    """실패 주입 J01부터 J43까지입니다. 변경을 하나 넣은 사본으로 명령줄 진입점을 부릅니다."""

    def assert_fails(self, check_id, changes=None, doc=None, cc1=None):
        contract = changed_contract(changes) if changes else None
        with copies(contract, doc, cc1) as arguments:
            code, output, errors = run_main(*arguments)
        self.assertEqual((code, errors), (1, ""))
        self.assertRegex(output, f"(?m)^FAIL {check_id} ")

    def assert_not_started(self, *arguments):
        code, output, errors = run_main(*arguments)
        self.assertEqual((code, output), (2, ""))
        self.assertTrue(errors.strip())

    def test_j01_missing_scenario_value(self):
        self.assert_fails("K01", {"/parameters/img.detail_raw_kb/base": REMOVED})

    def test_j02_extra_top_level_key(self):
        self.assert_fails("K01", {"/extra": {}})

    def test_j03_wrong_cc1_hash(self):
        self.assert_fails("K02", {"/depends_on/sha256": "0" * 64})

    def test_j04_judge_and_arbiter_from_one_family(self):
        self.assert_fails("K02", {"/providers/profiles/P2/T4": "gpt-6.2-sol"})

    def test_j05_extra_reason_code(self):
        self.assert_fails("K02", {
            "/queues/review_task/reason_codes/enum": lambda codes: [*codes, "budget_stopped"],
        })

    def test_j06_missing_evidence(self):
        self.assert_fails("K03", {"/evidence/V101": REMOVED})

    def test_j07_evidence_without_sources(self):
        self.assert_fails("K03", {"/evidence/V104/sources": []})

    def test_j08_wrong_derived_value(self):
        self.assert_fails("K04", {"/derived/base/ledger.cc2_krw": plus(1000)})

    def test_j09_cc2_over_its_share(self):
        self.assert_fails("K05", {"/parameters/db.hourly_usd/conservative": 5})

    def test_j10_target_and_closeout_over_the_limit(self):
        self.assert_fails("K05", {"/budget/target_krw": 99_000_000})

    def test_j11_campaign_shorter_than_the_schedule(self):
        self.assert_fails("K05", {"/parameters/campaign.days/base": 30})

    def test_j12_wrong_stress_action(self):
        self.assert_fails("K06", {"/stress/Z15/t4_cap": 0.10})

    def test_j13_wrong_breakeven(self):
        self.assert_fails("K07", {"/derived/breakeven/base/fx_krw_per_usd": plus(10)})

    def test_j14_microbatch_too_long(self):
        self.assert_fails("K08", {"/pipeline/stages/T3/microbatch_items": 1000})

    def test_j15_lease_too_short(self):
        self.assert_fails("K08", {"/pipeline/lease_seconds": 60})

    def test_j16_only_one_open_wave(self):
        self.assert_fails("K08", {"/pipeline/open_waves": 1})

    def test_j17_ocr_ignores_the_budget_stop(self):
        self.assert_fails("K09", {"/state_machine/transitions/E22/from": without("OCR")})

    def test_j18_leaving_a_terminal_state(self):
        self.assert_fails("K09", {
            "/state_machine/transitions/E05/from": lambda states: [*states, "COMMITTED"],
        })

    def test_j19_waiting_batch_cannot_be_superseded(self):
        self.assert_fails("K09", {"/state_machine/transitions/E24/from": without("T4_WAIT")})

    def test_j20_budget_never_stops(self):
        self.assert_fails("K10", {"/state_machine/failure_test/budget_limited_micros": 10**12})

    def test_j21_wrong_breaker_result(self):
        self.assert_fails("K11", {"/budget/breaker_cases/BK06/final_krw": plus(1000)})

    def test_j22_limit_differs_from_cc1(self):
        self.assert_fails("K02", {"/budget/hard_limit_krw": 110_000_000})

    def test_j23_batch_file_too_large(self):
        self.assert_fails("K12", {"/pipeline/t4_requests_per_file": 12_000})

    def test_j24_signed_url_expires_early(self):
        self.assert_fails("K12", {"/pipeline/image_delivery/signed_url_hours": 24})

    def test_j25_wrong_batch_plan(self):
        self.assert_fails("K12", {"/providers/t4_plans/0/windows": plus(1)})

    def test_j26_deadlines_over_the_p99_objective(self):
        self.assert_fails("K13", {"/online/latency_budget_ms/t2/deadline": 2000})

    def test_j27_p99_over_the_p95_objective(self):
        self.assert_fails("K13", {"/online/slo_ms/p95": 1500})

    def test_j28_wrong_index_size(self):
        self.assert_fails("K14", {"/bundle/leaf_index/bytes": plus(1)})

    def test_j29_wrong_field_type(self):
        self.assert_fails("K14", {"/queues/review_task/q/type": "float"})

    def test_j30_wrong_rerun_cost(self):
        self.assert_fails("K14", {"/hooks/change_scopes/t3/cost_key": "rerun.t4_usd_per_million"})

    def test_j31_wrong_parameter_in_the_ledger(self):
        self.assert_fails("K15", doc=changed_doc("| `campaign.days` |", ("| 45 |", "| 46 |")))

    def test_j32_wrong_cap_in_the_stress_table(self):
        self.assert_fails("K15", doc=changed_doc("| Z15 |", ("| 0.09 |", "| 0.12 |")))

    def test_j33_missing_rule(self):
        self.assert_fails("K16", doc=changed_doc("| U17 |"))

    def test_j34_renamed_section(self):
        self.assert_fails("K16", doc=changed_doc("## 10. 장애 모드와 복구", "## 10. 기타"))

    def test_j35_em_dash(self):
        self.assert_fails("K16", doc=doc_with("예산을 지킵니다 \u2014 먼저 예약하기 때문입니다."))

    def test_j36_plain_ending(self):
        self.assert_fails("K16", doc=doc_with("이 구조는 충분하다."))

    def test_j37_amount_without_evidence(self):
        self.assert_fails("K16", doc=doc_with("비용은 300만 원입니다."))

    def test_j38_changed_cc1_contract(self):
        self.assert_fails("K02", cc1=changed_cc1({"/parameters/route.t4_accept/base": 0.08}))

    def test_j39_broken_json(self):
        with copies(contract="{") as arguments:
            self.assert_not_started(*arguments)

    def test_j40_missing_files(self):
        for option in ("--contract", "--cc1-contract", "--doc"):
            with self.subTest(option):
                self.assert_not_started(option, str(ROOT / "docs" / "no-such-file"))

    def test_j41_wrong_breaker_level(self):
        self.assert_fails("K11", {"/budget/breaker_cases/BK02/level": "L0"})

    def test_j42_missing_provider_limit(self):
        self.assert_fails("K12", {"/providers/limits/claude-sonnet-5-6/requests_per_minute": REMOVED})

    def test_j43_no_product_left_when_the_budget_stops(self):
        self.assert_fails("K10", {"/state_machine/failure_test/late_products": 0})

    def test_other_unreadable_inputs(self):
        for name, option, data in (
            ("객체가 아닌 계약", "--contract", b"[]"),
            ("객체가 아닌 CC1 계약", "--cc1-contract", b"[]"),
            ("UTF-8이 아닌 계약", "--contract", b"\xff"),
            ("UTF-8이 아닌 설계서", "--doc", b"\xff"),
        ):
            with self.subTest(name), tempfile.TemporaryDirectory() as folder:
                path = Path(folder, "input")
                path.write_bytes(data)
                self.assert_not_started(option, str(path))
        with self.subTest("폴더"):
            self.assert_not_started("--contract", str(ROOT))


class ConditionTest(unittest.TestCase):
    """검사마다 통과 조건을 하나씩 어깁니다. 사전의 키는 그 검사가 내야 하는 이유입니다."""

    def assert_reason(self, check_id, reason, contract=None, doc=None, cc1=None):
        with self.subTest(reason):
            check = check_copies(contract, doc, cc1)[check_id]
            self.assertEqual(check["status"], "FAIL")
            self.assertIn(reason, "\n".join(check["messages"]))

    def assert_contract_reasons(self, check_id, cases):
        for reason, changes in cases.items():
            self.assert_reason(check_id, reason, contract=changed_contract(changes))

    def assert_cc1_reasons(self, check_id, cases):
        for reason, changes in cases.items():
            self.assert_reason(check_id, reason, cc1=changed_cc1(changes))

    def assert_doc_reasons(self, check_id, cases):
        for reason, edit in cases.items():
            self.assert_reason(check_id, reason, doc=changed_doc(*edit))

    def test_k01_schema(self):
        self.assert_contract_reasons("K01", {
            "최상위: 빠진 키 slo": {"/slo": REMOVED},
            "pipeline.stages: 빠진 키 OCR": {"/pipeline/stages/OCR": REMOVED},
            "pipeline.stages.T2: 빠진 키 workers": {"/pipeline/stages/T2/workers": REMOVED},
            "providers.profiles: 정하지 않은 키 P3": {"/providers/profiles/P3": {}},
            "state_machine.states: 빠진 키 DLQ": {"/state_machine/states/DLQ": REMOVED},
            "state_machine.transitions: 빠진 키 E24": {"/state_machine/transitions/E24": REMOVED},
            "budget.levels: 빠진 키 L3": {"/budget/levels/L3": REMOVED},
            "budget.mitigations: 빠진 키 MT2": {"/budget/mitigations/MT2": REMOVED},
            "budget.breaker_cases: 빠진 키 BK07": {"/budget/breaker_cases/BK07": REMOVED},
            "slo.objectives: 빠진 키 O11": {"/slo/objectives/O11": REMOVED},
            "slo.rollback: 빠진 키 RB4": {"/slo/rollback/RB4": REMOVED},
            "preflight: 빠진 키 PF12": {"/preflight/PF12": REMOVED},
            "stress: 정하지 않은 키 Z21": {"/stress/Z21": {}},
            "providers.t4_plans: scenario": {"/providers/t4_plans/3/windows": REMOVED},
            "조합 12개가 정한 순서와 다릅니다": {"/providers/t4_plans": lambda plans: plans[::-1]},
            "parameters: 빠진 키 campaign.days": {"/parameters/campaign.days": REMOVED},
            "parameters: 정하지 않은 키 campaign.weeks": {"/parameters/campaign.weeks": {}},
            "campaign.days: 객체가 아닙니다": {"/parameters/campaign.days": 45},
            "campaign.days: 빠진 키 evidence": {"/parameters/campaign.days/evidence": REMOVED},
            "campaign.days: 정하지 않은 키 note": {"/parameters/campaign.days/note": ""},
            "campaign.days: 단위가 다릅니다(계약 'weeks'": {"/parameters/campaign.days/unit": "weeks"},
            "campaign.days: base 값이 유한한 수가 아닙니다('45')": {"/parameters/campaign.days/base": "45"},
            "campaign.days: base 값이 유한한 수가 아닙니다(nan)": {"/parameters/campaign.days/base": math.nan},
            "campaign.days: base 값이 유한한 수가 아닙니다(True)": {"/parameters/campaign.days/base": True},
        })

    def test_k02_cc1_link(self):
        self.assert_contract_reasons("K02", {
            "depends_on.contract_id: CC1": {"/depends_on/contract_id": "cc1"},
            "depends_on.schema_version: CC1": {"/depends_on/schema_version": "1.0.1"},
            "depends_on: 빠진 키 path": {"/depends_on/path": REMOVED},
            "budget.cc2_limit_krw가 CC1이 남긴 CC2 몫 30,000,000원과": {"/budget/cc2_limit_krw": 40_000_000},
            "종결 상태가 내는 status가 CC1": {
                "/state_machine/states/ABSTAINED/output_status": without("best_guess"),
            },
            "종결 상태가 아닌데 status를 냅니다: T5": {
                "/state_machine/states/T5/output_status": ["best_guess"],
            },
            "P0: T4에 CC1이 정한 기본 모델이 아닌": {"/providers/profiles/P0/T4": "claude-sonnet-5-6"},
            "P1: T3에 CC1이 정한 기본이나 예비 모델이 아닌": {
                "/providers/profiles/P1/T3": "gemini-decision-1",
            },
            "P1: T2와 T3의 모델 계열이 다릅니다": {"/providers/profiles/P1/T3": "gpt-6-luna"},
        })
        self.assert_cc1_reasons("K02", {
            "파라미터와 파생값 ID가 CC1과 겹칩니다: campaign.days": {
                "/parameters": lambda items: {**items, "campaign.days": items["fx.usd_krw"]},
            },
            "근거 ID가 CC1과 겹칩니다: V101": {"/evidence/V101": {}},
            "budget.hard_limit_krw가 CC1의 총예산 90,000,000원과": {
                "/problem/budget_total_krw": 90_000_000,
            },
            "검수 과제의 이유 코드가 CC1": {"/output_record/reason_codes/enum": lambda codes: codes[1:]},
        })

    def test_k03_evidence(self):
        self.assert_contract_reasons("K03", {
            "evidence: 정하지 않은 키 V136": {"/evidence/V136": {}},
            "evidence.V101: 빠진 키 checked_on": {"/evidence/V101/checked_on": REMOVED},
            "evidence.V101: kind가 정한 값(verified)과": {"/evidence/V101/kind": "assumption"},
            "evidence.V101: claim 값이": {"/evidence/V101/claim": " "},
            "evidence.V101: sources가": {"/evidence/V101/sources": [""]},
            "evidence.V101: checked_on이": {"/evidence/V101/checked_on": "2026-12-30"},
            "evidence.A101: kind가 정한 값(assumption)과": {"/evidence/A101/kind": "verified"},
            "evidence.A101: basis 값이": {"/evidence/A101/basis": ""},
            "campaign.days: 근거가 없습니다": {"/parameters/campaign.days/evidence": []},
            "campaign.days: 두 계약의 evidence에 없는 근거입니다: V999": {
                "/parameters/campaign.days/evidence": ["A105", "V999"],
            },
            "gpt-6.2-sol: 두 계약의 evidence에 없는 근거입니다: V999": {
                "/providers/limits/gpt-6.2-sol/evidence": ["V999"],
            },
        })

    def test_k04_derived(self):
        self.assert_contract_reasons("K04", {
            "derived: 빠진 키 units": {"/derived/units": REMOVED},
            "derived.units가": {"/derived/units/ledger.cc2_krw": "USD"},
            "derived.base: 빠진 키 ledger.cc2_krw": {"/derived/base/ledger.cc2_krw": REMOVED},
            "derived.base: 정하지 않은 키 ledger.cc3_krw": {"/derived/base/ledger.cc3_krw": 0},
            "derived.conservative time.stream_hours": {"/derived/conservative/time.stream_hours": plus(0.0002)},
            "derived.bottleneck이": {"/derived/bottleneck/base": "t1"},
        })

    def test_k05_budget(self):
        self.assert_contract_reasons("K05", {
            "보수: ledger.total_krw 94,014,442원이 target_krw 94,000,000원을": {
                "/budget/target_krw": 94_000_000,
            },
            "보수: ledger.closeout_krw": {"/budget/closeout_reserve_krw": 100_000},
            "warn_krw가 target_krw보다": {"/budget/warn_krw": 97_000_000},
            "ledger.cc2_krw 값이 낙관, 기본, 보수": {"/parameters/obs.fixed_usd_month/optimistic": 6000},
            "time.makespan_hours 값이 낙관, 기본, 보수": {"/parameters/time.warmup_hours/optimistic": 30},
        })
        self.assert_cc1_reasons("K05", {
            "기본: ledger.cc1_krw가 CC1 계약의": {"/derived/base/cost.cc1_total_krw": plus(1)},
        })

    def test_k06_stress(self):
        self.assert_contract_reasons("K06", {
            "Z01 total_krw": {"/stress/Z01/total_krw": plus(1)},
            "Z01 after_accuracy": {"/stress/Z01/after_accuracy": plus(0.001)},
            "Z15 mitigations": {"/stress/Z15/mitigations": ["MT2"]},
            "Z20: 조치 뒤 97,000,001원이 target_krw를": {"/stress/Z20/after_krw": 97_000_001},
            "Z20: 조치를 모두 넣어도 target_krw를": {"/stress/Z20/cc2/campaign.days": 2000},
        })

    def test_k07_breakeven(self):
        self.assert_contract_reasons("K07", {
            "derived.breakeven: 정하지 않은 키 worst": {"/derived/breakeven/worst": {}},
            "derived.breakeven.base: 빠진 키 campaign_days": {
                "/derived/breakeven/base/campaign_days": REMOVED,
            },
        })
        breakeven = verify.breakeven

        def slightly_wrong(*arguments):
            return {name: value * 1.0001 for name, value in breakeven(*arguments).items()}

        with mock.patch.object(verify, "breakeven", slightly_wrong):
            self.assert_reason("K07", "derived.breakeven.base.fx_krw_per_usd: 그 값을 넣은 총합 100,008,500원이")

    def test_k08_critical_path(self):
        self.assert_contract_reasons("K08", {
            "기본: 열린 wave 2개로 푼 점화식": {"/pipeline/open_waves": 2},
            "기본: 본 실행이 차례로 돌릴 때의": {"/parameters/time.warmup_hours/base": 20},
            "보수: 최악 본 실행이 CC1 G7의": {
                "/providers/limits/claude-sonnet-5-6/batch_queue_requests": 200_000,
            },
            "보수: rate.api_vcpus": {"/pipeline/api_pool_vcpus": 10},
            "microbatch.ocr_seconds": {"/pipeline/stages/OCR/microbatch_items": 200},
        })

    def test_k09_state_machine(self):
        path = "/state_machine/transitions"
        self.assert_contract_reasons("K09", {
            "T1에서 duplicate 사건의 전이가 2개입니다": {f"{path}/E04/event": "duplicate"},
            "E05: 종결 상태 COMMITTED에서 나갑니다": {f"{path}/E05/from": ["T1", "COMMITTED"]},
            "PENDING에서 닿지 못하는 상태가 있습니다: OCR": {f"{path}/E12/to": "T4"},
            "DUP_WAIT에서 출력이 있는 종결 상태로 가는 길이 없습니다": {
                f"{path}/E06/from": [], f"{path}/E07/from": [], f"{path}/E08/from": [],
            },
            "T5에서 출력이 있는 종결 상태로 가는 길이 없습니다": {f"{path}/E23/to": "SUPERSEDED"},
            "E08: 정하지 않은 상태를 가리킵니다: LOST": {f"{path}/E08/from": ["DUP_WAIT", "LOST"]},
            "E08: 정하지 않은 상태를 가리킵니다: AWAY": {f"{path}/E08/to": "AWAY"},
        })

    def test_k10_failures(self):
        path = "/state_machine/failure_test"
        self.assert_contract_reasons("K10", {
            "시드 1: (1) 종결되지 않은 상품이 있습니다": {f"{path}/lease_ticks": 1000},
            "한 번도 쓰이지 않은 전이가 있습니다: E24": {f"{path}/updated_products": 0},
        })

    def test_k11_breaker(self):
        path = "/budget/breaker_cases/BK03"
        for name, change in {
            "unguarded_krw": plus(1),
            "final_krw": plus(1),
            "level": "L3",
            "first_action_wave": None,
            "t3_entry": plus(0.001),
            "t4_entry": plus(0.001),
            "waves_done": plus(-1),
        }.items():
            contract = changed_contract({f"{path}/{name}": change})
            self.assert_reason("K11", f"BK03 {name}", contract=contract)
        self.assert_contract_reasons("K11", {
            "BK03: 최종 금액 100,000,001원이 hard_limit_krw를": {f"{path}/final_krw": HARD_LIMIT + 1},
            # 마감 예비가 음수면 차단기가 한도를 넘겨 예약합니다.
            "무작위 충격 200개 가운데": {"/budget/closeout_reserve_krw": -5_000_000},
        })

    def test_k12_provider_limits(self):
        limits = "/providers/limits"
        self.assert_contract_reasons("K12", {
            "pacing.planned_share가 CC1": {"/providers/pacing/planned_share": 0.8},
            "P0 판정 모델의 분당 토큰이 CC1": {f"{limits}/gemini-decision-2/tokens_per_minute": 61_000_000},
            "P2 판정 모델의 분당 토큰이 P0보다": {f"{limits}/gpt-6-luna/tokens_per_minute": 59_000_000},
            "낙관: T2 요청 수가 분당 한도 9,000건을": {
                f"{limits}/gemini-decision-2/requests_per_minute": 9_000,
            },
            "보수: 판정 API의 10분 지출": {f"{limits}/gemini-decision-2/spend_usd_per_10_minutes": 40},
            "MB)이 gpt-6.2-sol의 한도를": {f"{limits}/gpt-6.2-sol/batch_file_requests": 7_999},
            "MB)이 claude-sonnet-5-6의 한도를": {f"{limits}/claude-sonnet-5-6/batch_file_mb": 100},
            "늦은 T4를 claude-sonnet-5-6로 다시": {"/parameters/time.batch_tail_hours/conservative": 1},
            "gpt-6-luna: tokens_per_minute 한도가": {f"{limits}/gpt-6-luna/tokens_per_minute": None},
            "t4_plans(base, 0토큰) claude_calls": {"/providers/t4_plans/4/claude_calls": plus(1)},
        })

    def test_k13_online(self):
        self.assert_contract_reasons("K13", {
            "단계의 p90 합 1,001ms가 목표 p50 1,000ms를": {"/online/latency_budget_ms/t0/p90": plus(1)},
            "t1: p90, p99, 시한이": {"/online/latency_budget_ms/t1/p99": 100},
            "online.latency_budget_ms: 빠진 키 commit": {"/online/latency_budget_ms/commit": REMOVED},
            "기본: 월 비용이 물량 순서로": {"/derived/base/online.monthly_usd_3m": 100_000},
            "기본: 변동비가 모델 비용과": {"/derived/base/online.variable_usd_per_million": plus(0.001)},
        })

    def test_k14_interfaces(self):
        self.assert_contract_reasons("K14", {
            "online.response: 빠진 키 bundle_id": {"/online/response/bundle_id": REMOVED},
            "bundle.manifest: 정하지 않은 키 note": {"/bundle/manifest/note": {}},
            "hooks.experiment.mode: 형태가": {"/hooks/experiment/mode/enum": ["shadow"]},
            "queues.review_task.q: 형태가": {"/queues/review_task/q/nullable": False},
            "queues.active_learning_event.q: 형태가": {"/queues/active_learning_event/q/rule": " "},
            "hooks.comparison_record.active_status: 목록이 CC1": {
                "/hooks/comparison_record/active_status/enum": lambda codes: codes[::-1],
            },
            "hooks.change_scopes: 빠진 키 taxonomy": {"/hooks/change_scopes/taxonomy": REMOVED},
            "hooks.change_scopes.t2: 정한 티어와 단가": {"/hooks/change_scopes/t2/from_tier": "T3"},
            "bundle.state_moves.CANARY: 정하지 않은 상태로 갑니다: LIVE": {
                "/bundle/state_moves/CANARY": ["LIVE"],
            },
            "bundle.state_moves: 빠진 키 RETIRED": {"/bundle/state_moves/RETIRED": REMOVED},
        })

    def test_k15_document_numbers(self):
        self.assert_doc_reasons("K15", {
            "campaign.days의 보수": ("| `campaign.days` |", ("| 60 |", "| 61 |")),
            "campaign.days 행이 0번": ("| `campaign.days` |",),
            "campaign.days 행이 2번": ("| `campaign.days` |", "{line}", "{line}"),
            "rate.api_vcpus의 기본": ("| `rate.api_vcpus` |", ("| 25.45 |", "| 25.46 |")),
            "fx_krw_per_usd의 보수": ("| `fx_krw_per_usd` |", ("1,680", "1,681")),
            "Z15의 완화": ("| Z15 |", ("| MT1 |", "| 없음 |")),
            "Z15의 정확도": ("| Z15 |", ("0.8225", "0.8226")),
            "BK06의 최종(원)": ("| BK06 |", ("99,271,105", "99,271,106")),
            "BK06의 끝낸 wave": ("| BK06 |", ("57/120", "57/115")),
            "OCR의 마이크로배치(건)": ("| OCR | T4용 글자 인식 |", ("| 40 | 40 |", "| 41 | 40 |")),
        })
        renamed = read_doc().replace("| ID | 단위 | 낙관 |", "| ID | 단위 | 최선 |")
        self.assert_reason("K15", "campaign.days: 표에 낙관, 기본, 보수 열이 없습니다", doc=renamed)

    def test_k16_document_structure(self):
        self.assert_doc_reasons("K16", {
            "H1 제목이": ("# 1-1 ", "# 1-1 비용 설계서"),
            "빠진 제목 ['10. 장애 모드와 복구']": ("## 10. ", "## 10. 기타"),
            "정하지 않은 제목 ['21. 덧붙임']": ("## 20. ", "## 21. 덧붙임", "", "{line}"),
            "절에 H14 행이 0번": ("| H14 |",),
            "절에 Y11 행이 2번": ("| Y11 |", "{line}", "{line}"),
            "절에 L2 행이 0번": ("| L2 |",),
        })
        first, second = "## 12. 1억 원 예산 실증", "## 13. 스트레스와 손익분기"
        swapped = read_doc().replace(first, "## 자리").replace(second, first).replace("## 자리", second)
        self.assert_reason("K16", "H2 제목이 정한 목록이나 순서와", doc=swapped)

    def test_k16_requires_every_numbered_row(self):
        """번호가 붙은 행을 모두 지우면, 번호마다 그 행이 빠졌다고 알립니다."""
        rows = r"(?m)^\| (?:BK|MT|PF|RB|[AEHLOPRUVYZ])[0-9]+ \|.*\n"
        messages = "\n".join(check_copies(doc=re.sub(rows, "", read_doc()))["K16"]["messages"])
        for first, last in (
            ("V101", "V135"), ("A101", "A119"), ("U01", "U38"), ("P0", "P2"), ("E01", "E24"),
            ("H01", "H14"), ("L0", "L4"), ("MT1", "MT3"), ("BK01", "BK08"), ("Z01", "Z20"),
            ("O01", "O11"), ("RB1", "RB4"), ("Y01", "Y11"), ("PF01", "PF12"), ("R08", "R16"),
        ):
            prefix = first.rstrip("0123456789")
            digits = len(first) - len(prefix)
            for number in range(int(first[-digits:]), int(last[-digits:]) + 1):
                self.assertIn(f"절에 {prefix}{number:0{digits}d} 행이 0번", messages)

    def test_k16_document_format(self):
        table = "| 항목 | 근거 |\n| -- | -- |\n"
        added = read_doc().count("\n") + 2  # doc_with가 덧붙인 문단의 줄 번호
        # K16은 이 파일도 읽으므로, 금지 글자와 비밀은 이스케이프로 적거나 이어 붙입니다.
        for reason, paragraph in (
            ("U+00B7", "상품명\u00b7이미지를 읽습니다."),
            ("AI 표기가", "Co-Authored-By: someone"),
            ("AI 표기가", "Generated with a tool"),
            ("AI 표기가", "\U0001f916 표시입니다."),
            ("AI 표기가", "AI 생성 문서입니다."),
            ("AI 표기가", "AI-generated 문서입니다."),
            (f"{added}행에 문서 밖을 가리키는 말 'Linear'이 있습니다", "Linear에서 확인합니다."),
            ("'댓글'이 있습니다", "댓글에 있습니다."),
            ("'부록'이 있습니다", "부록에 있습니다."),
            ("개인 홈 경로로", "파일은 /" + "Users/someone/data에 있습니다."),
            ("개인 홈 경로로", "파일은 /" + "home/someone/data에 있습니다."),
            ("비밀 키로", "키는 AKIA" + "A1B2" * 4 + "입니다."),
            ("계정 ID로", "계정은 " + "1234" * 3 + "입니다."),
            ("근거가 없습니다", "정확도는 90%입니다."),
            ("근거가 없습니다", "단가는 3달러입니다(V999)."),
            ("근거가 없습니다", "* 약 1억 원입니다.\n* 근거는 다른 항목에 있습니다(계산)."),
            ("문단에 물결표가", "10~20자와 30~40자를 봅니다."),
            ("한 칸에 물결표가", f"{table}| 1~2장과 3~4장 | 규칙 |"),
            ("한 칸에 물결표가", "| 1~2장과 3~4장 | 근거 |\n| -- | -- |\n| 상품 | 규칙 |"),
            ("표에 근거 열이", "| 항목 | 값 |\n| -- | -- |\n| 상품 | 1 |"),
            ("근거 칸에 근거 ID, 계산, 규칙이", f"{table}| 상품 | |"),
            ("존댓말이 아닌", f"{table}| 이 구조는 충분하다. | 규칙 |"),
        ):
            self.assert_reason("K16", reason, doc=doc_with(paragraph))
        self.assert_doc_reasons("K16", {
            "V101: 근거 칸이 계약의": ("| V101 |", ("2026-12-31]", "2026-12-30]")),
            "A101: 근거 칸이 계약의": ("| A101 |", ("[Conservative Bound / ", "[")),
        })

    def test_k16_covers_all_four_files(self):
        self.assert_contract_reasons("K16", {"계약 ": {"/evidence/A101/claim": "환율 \u2014 가정"}})
        for name, label in (("TEST_FILE", "테스트"), ("__file__", "검증 스크립트")):
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder, "file.py")
                path.write_text("# 첫 줄\n# \u00b7\n", encoding="utf-8")
                with mock.patch.object(verify, name, path):
                    self.assert_reason("K16", f"{label} 2행에 U+00B7")

    def test_boundary_values_pass(self):
        """조건에 딱 맞는 값은 통과합니다."""
        for check_id, changes in (
            ("K04", {"/derived/base/time.stream_hours": plus(0.00005)}),
            ("K05", {"/budget/closeout_reserve_krw": 3_000_000}),
            ("K08", {"/pipeline/lease_seconds": 90}),
            ("K12", {"/providers/limits/gpt-6.2-sol/batch_file_requests": 8_000}),
            ("K12", {"/providers/limits/gpt-6-luna/tokens_per_minute": 60_000_000}),
            ("K12", {"/providers/limits/gemini-decision-2/spend_usd_per_10_minutes": 42}),
            ("K13", {"/online/latency_budget_ms/t2/deadline": 1600}),
            ("K13", {f"/online/latency_budget_ms/gateway/{name}": 20 for name in ("p99", "deadline")}),
        ):
            with self.subTest(changes):
                check = check_copies(changed_contract(changes))[check_id]
                self.assertEqual((check["status"], check["messages"]), ("PASS", []))

    def test_well_formed_paragraphs_pass(self):
        """K16은 근거가 있는 금액, 물결표 하나, 코드 블록 안의 글을 막지 않습니다."""
        for paragraph in (
            "비용은 300만 원입니다(계산).",
            "비용은 300만 원입니다(A101).",
            "비용은 300만 원입니다(A05).",
            "`ledger.cc2_krw`는 9,250,291원입니다.",
            "글자 수는 10~20자입니다.",
            "```text\n이 구조는 충분하다. 300만 원, 1~2장, 3~4장\n```",
            "| 비용 | 근거 |\n| -- | -- |\n| 300만 원 | V101 |",
            "| 1~2장 | 근거 |\n| -- | -- |\n| 3~4장 | 규칙 |",
        ):
            with self.subTest(paragraph):
                check = check_copies(doc=doc_with(paragraph))["K16"]
                self.assertEqual((check["status"], check["messages"]), ("PASS", []))


# ----------------------------------------------------------------------------------------------
# 명령줄 동작
# ----------------------------------------------------------------------------------------------


class CommandLineTest(unittest.TestCase):
    """정상 입력, 출력 형식, 예외와 K01 실패의 처리입니다."""

    def test_current_files_pass(self):
        result = run_script()
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        self.assertEqual(statuses(result.stdout), dict.fromkeys(CHECK_IDS, "PASS"))
        lines = result.stdout.splitlines()
        self.assertEqual(lines[0], "PASS K01 계약 스키마")
        self.assertEqual(lines[-1], "결과: 16개 중 16개 통과")

        contract = read_contract()
        names = {"t1": "T1 GPU", "decision": "판정 API", "ocr": "OCR GPU"}
        for scenario, label in SCENARIOS.items():
            derived = contract["derived"][scenario]
            [line] = [line for line in lines if line.startswith(f"  {label}: ")]
            self.assertEqual(
                line,
                f"  {label}: CC1 비용 {derived['ledger.cc1_krw']:,.0f}원,"
                f" CC2 비용 {derived['ledger.cc2_krw']:,.0f}원, 총합 {derived['ledger.total_krw']:,.0f}원,"
                f" 본 실행 {derived['time.makespan_hours']:.2f}시간,"
                f" 병목 {names[contract['derived']['bottleneck'][scenario]]}",
            )
        for name, item in contract["stress"].items():
            [line] = [line for line in lines if line.startswith(f"  {name} ")]
            self.assertIn(f"총합 {item['total_krw']:,.0f}원", line)
            for action in item["mitigations"]:
                self.assertIn(action, line)
            if item["t4_cap"] is not None:
                self.assertIn(f"T4 상한 {item['t4_cap']:.2f} 뒤 {item['after_krw']:,.0f}원", line)

    def test_same_result_from_another_folder(self):
        with tempfile.TemporaryDirectory() as folder:
            elsewhere = run_script(cwd=folder)
        self.assertEqual((elsewhere.returncode, elsewhere.stdout), (0, run_script().stdout))

    def test_exit_codes(self):
        with copies(changed_contract({"/pipeline/lease_seconds": 60})) as arguments:
            failed = run_script(*arguments)
        self.assertEqual((failed.returncode, failed.stderr), (1, ""))
        with copies("{") as arguments:
            broken = run_script(*arguments)
        self.assertEqual((broken.returncode, broken.stdout), (2, ""))
        self.assertRegex(broken.stderr, "^오류: ")

    def test_json_output(self):
        for changes, returncode, failed in (
            (None, 0, []),
            ({"/pipeline/lease_seconds": 60}, 1, ["K08"]),
        ):
            with self.subTest(failed), copies(changes and changed_contract(changes)) as arguments:
                result = run_script(*arguments, "--json")
                report = json.loads(result.stdout)
                self.assertEqual((result.returncode, result.stderr), (returncode, ""))
                self.assertEqual(list(report), ["ok", "checks"])
                self.assertIs(report["ok"], returncode == 0)
                self.assertEqual([check["id"] for check in report["checks"]], CHECK_IDS)
                self.assertEqual([c["id"] for c in report["checks"] if c["status"] != "PASS"], failed)
                for check in report["checks"]:
                    self.assertEqual(list(check), ["id", "name", "status", "messages"])
                    self.assertIs(bool(check["messages"]), check["status"] != "PASS")
                    self.assertTrue(all(isinstance(message, str) for message in check["messages"]))

    def test_failed_line_shows_up_to_three_reasons(self):
        names = ["img.main_raw_kb", "img.detail_raw_kb", "img.detail_objects", "img.tile_kb"]
        reasons = [f"{name}: 근거가 없습니다" for name in names]
        for count, ending in ((3, ""), (4, " / 그 밖에 1건")):
            with self.subTest(count):
                changes = {f"/parameters/{name}/evidence": [] for name in names[:count]}
                with copies(changed_contract(changes)) as arguments:
                    _, output, _ = run_main(*arguments)
                self.assertEqual(
                    output.splitlines()[2], f"FAIL K03 근거 참조: {' / '.join(reasons[:3])}{ending}"
                )

    def test_refused_plan_is_shown(self):
        with copies(changed_contract({"/stress/Z20/cc2/campaign.days": 2000})) as arguments:
            _, output, _ = run_main(*arguments)
        [line] = [line for line in output.splitlines() if line.startswith("  Z20 ")]
        self.assertRegex(line, r"T3 상한 0\.00, T4 상한 0\.00 뒤 [0-9,]+원\(실행을 시작하지 않음\)$")

    def test_schema_failure_skips_the_other_checks(self):
        for changes in ({"/budget": REMOVED}, {"/pipeline/stages/T2": None}):
            with self.subTest(changes), copies(changed_contract(changes)) as arguments:
                code, output, errors = run_main(*arguments)
                self.assertEqual((code, errors), (1, ""))
                self.assertEqual(statuses(output), {**dict.fromkeys(CHECK_IDS, "SKIP"), "K01": "FAIL"})
                self.assertEqual(output.splitlines()[16:], [
                    "계약 스키마가 맞지 않아 시나리오별 결과를 계산하지 않았습니다.",
                    "결과: 16개 중 0개 통과",
                ])

    def test_exception_does_not_stop_the_other_checks(self):
        with copies(changed_contract({"/providers/retry": REMOVED})) as arguments:
            code, output, errors = run_main(*arguments)
        self.assertEqual((code, errors), (1, ""))
        self.assertEqual(re.findall(r"(?m)^FAIL (K\d\d) .*KeyError: 'retry'", output), ["K10"])
        self.assertEqual(statuses(output), {**dict.fromkeys(CHECK_IDS, "PASS"), "K10": "FAIL"})
        self.assertEqual(output.splitlines()[-1], "결과: 16개 중 15개 통과")


# ----------------------------------------------------------------------------------------------
# 비용 모델과 차단기
# ----------------------------------------------------------------------------------------------


class BudgetTest(unittest.TestCase):
    """1억 원 상한, CC1 연결, 손익분기, 차단기입니다."""

    @classmethod
    def setUpClass(cls):
        cls.cc1, cls.cc2 = read_contract(CC1_CONTRACT), read_contract()

    def test_every_scenario_stays_under_the_limits(self):
        expected = {
            "optimistic": (2_998_933, 22_811_376),
            "base": (9_250_291, 54_401_826),
            "conservative": (26_952_835, 94_014_442),
        }
        for scenario, (cc2_krw, total_krw) in expected.items():
            with self.subTest(scenario):
                derived = verify.derive(self.cc1, self.cc2, scenario)
                self.assertAlmostEqual(derived["ledger.cc2_krw"], cc2_krw, delta=1)
                self.assertAlmostEqual(derived["ledger.total_krw"], total_krw, delta=1)
                self.assertLessEqual(derived["ledger.cc2_krw"], 30_000_000)
                self.assertLessEqual(derived["ledger.total_krw"], HARD_LIMIT)
                recorded = self.cc1["derived"][scenario]["cost.cc1_total_krw"]
                self.assertAlmostEqual(derived["ledger.cc1_krw"], recorded, delta=1)

    def test_cc1_values_are_read_from_its_contract(self):
        """CC1의 값을 베껴 적지 않았으므로, CC1 계약만 바꿔도 연결과 파생값 검사가 실패합니다."""
        checks = check_copies(cc1=changed_cc1({"/parameters/fx.usd_krw/base": 1500}))
        self.assertEqual((checks["K02"]["status"], checks["K04"]["status"]), ("FAIL", "FAIL"))

    def test_breakeven_meets_the_limit(self):
        """손익분기 값을 바꾼 계약에 그대로 넣으면 총합이 1억 원입니다."""
        for scenario in SCENARIOS:
            point = verify.breakeven(self.cc1, self.cc2, scenario)
            for name, parameter in (
                ("campaign_days", "campaign.days"),
                ("gpu_idle_ratio", "gpu.idle_ratio"),
                ("source_egress_usd_per_gb", "price.source_egress_gb"),
            ):
                with self.subTest(scenario=scenario, name=name):
                    changed = changed_contract({f"/parameters/{parameter}/{scenario}": point[name]})
                    total = verify.derive(self.cc1, changed, scenario)["ledger.total_krw"]
                    self.assertAlmostEqual(total, HARD_LIMIT, delta=1)

    def test_t3_is_capped_only_after_t4(self):
        """T4를 모두 막아도 목표를 넘으면 T3를 낮추고, T3까지 모두 막아도 넘으면 시작하지 않습니다."""
        for price, refused, t3_cap, accuracy, level, waves_done in (
            (0.5, False, 0.2, 0.763547, "L3", 120),
            (0.85, True, 0, 0.7096, "L3", 120),
            (1.0, True, 0, 0.7096, "L4", 102),
        ):
            with self.subTest(price):
                shock = {"price.decision_input_per_mtok": price}
                planned = verify.plan_actions(self.cc1, self.cc2, "conservative", shock, {})
                self.assertEqual((planned["t3_cap"], planned["t4_cap"]), (t3_cap, 0))
                self.assertAlmostEqual(planned["after_accuracy"], accuracy, delta=1e-6)
                self.assertIs(planned["refused"], refused)
                self.assertIs(planned["after_krw"] > self.cc2["budget"]["target_krw"], refused)

                case = {"scenario": "conservative", "shock_wave": 1, "cc1": shock, "cc2": {}}
                guarded = verify.simulate_budget(self.cc1, self.cc2, case)
                self.assertEqual((guarded["t3_entry"], guarded["t4_entry"]), (t3_cap, 0))
                self.assertEqual((guarded["level"], guarded["waves_done"]), (level, waves_done))
                self.assertLessEqual(guarded["final_krw"], HARD_LIMIT)

    def test_breaker_acts_in_the_first_wave_over_the_target(self):
        """예상 총액이 목표를 wave 하나의 비용보다 적게 넘어도, 다음 wave로 미루지 않고 조치합니다."""
        shock = {"price.decision_input_per_mtok": 0.1325}
        case = {"scenario": "conservative", "shock_wave": 1, "cc1": shock, "cc2": {}}
        guarded = verify.simulate_budget(self.cc1, self.cc2, case)
        self.assertEqual((guarded["level"], guarded["first_action_wave"]), ("L2", 1))
        self.assertEqual((guarded["t3_entry"], guarded["t4_entry"]), (0.38, 0.12))

    def test_breaker_keeps_the_limit(self):
        for name, case in self.cc2["budget"]["breaker_cases"].items():
            with self.subTest(name):
                guarded = verify.simulate_budget(self.cc1, self.cc2, case)
                unguarded = verify.simulate_budget(self.cc1, self.cc2, case, guarded=False)
                self.assertLessEqual(guarded["final_krw"], HARD_LIMIT)
                self.assertEqual(unguarded["final_krw"] > HARD_LIMIT, name not in ("BK01", "BK02"))

    def test_breaker_keeps_the_limit_when_it_learns_prices_late(self):
        """설계서 11.7절의 표와, 같은 조건으로 돌린 무작위 충격 200개입니다."""
        rows = re.findall(r"(?m)^\| (BK\d\d)\(늦음\) \| (.*) \|$", read_doc())
        self.assertEqual([name for name, _ in rows], list(self.cc2["budget"]["breaker_cases"]))
        for name, cells in rows:
            with self.subTest(name):
                case = self.cc2["budget"]["breaker_cases"][name]
                late = verify._run_breaker(self.cc1, self.cc2, case, observed_waves=3)
                self.assertEqual(cells.split(" | "), [
                    f"{case['final_krw']:,.0f}", case["level"], f"{late['final_krw']:,.0f}", late["level"],
                    "없음" if late["first_action_wave"] is None else str(late["first_action_wave"]),
                    f"{late['t3_entry']:.2f}".replace("0.00", "0"),
                    f"{late['t4_entry']:.2f}".replace("0.00", "0"),
                    str(late["waves_done"]), "계산",
                ])
        for case in verify._random_shocks(self.cc1):
            late = verify._run_breaker(self.cc1, self.cc2, case, observed_waves=3)
            self.assertLessEqual(late["final_krw"], HARD_LIMIT)


class DocumentFormulaTest(unittest.TestCase):
    """설계서에 적은 식을 위에서부터 그대로 계산하면 계약과 표의 값이 나옵니다."""

    NAMES = re.compile(r'"[^"]*"|(?<![\w.])[A-Za-z_]\w*(?:\.\w+)*')

    def evaluate(self, scenario, *titles):
        cc1, cc2 = read_contract(CC1_CONTRACT), read_contract()
        functions = {
            "ceil": math.ceil, "floor": math.floor, "max": max, "min": min,
            "plan_t4_windows": verify.plan_t4_windows, "sync_minutes": verify.sync_minutes,
        }
        values = {name: entry[scenario] for name, entry in cc2["parameters"].items()}
        for name, entry in cc1["parameters"].items():
            values[f"cc1.{name}"] = entry[scenario]
        for name, value in verify.CC1.derive(cc1, scenario).items():
            values[f"cc1.{name}"] = value
        claude = cc2["providers"]["limits"]["claude-sonnet-5-6"]
        values.update(r2=1, r3=1, r4=1, cc2=cc2, claude_queue=claude["batch_queue_requests"])
        contracts = {**cc2, "cc1": cc1, "stage": cc2["pipeline"]["stages"]}

        def value_of(name):
            if name in values:
                return values[name]
            node = contracts
            for key in name.split("."):
                node = node[key]
            return node

        def calculate(expression):
            def replace(match):
                text = match.group()
                return text if text[0] == '"' or text in functions else f"value_of({text!r})"

            code = self.NAMES.sub(replace, expression)
            return eval(code, {"__builtins__": {}, "value_of": value_of, **functions})

        gpus = None
        for title in titles:
            section = re.split(r"\n#{2,3} ", read_doc().split(f"\n### {title}\n")[1])[0]
            block = re.search(r"```text\n(.*?)\n```", section, re.DOTALL).group(1)
            for line in block.split("\n"):
                if not line or line.startswith("#"):
                    continue
                name, expression = line.split(" = ", 1)
                if name == "gpus(V)":
                    gpus = expression
                elif name.endswith("<이름>"):
                    for label, volume in cc2["online"]["monthly_volumes"].items():
                        values["V"] = volume
                        monthly = expression.replace("gpus(V)", f"({gpus})")
                        values[name.replace("<이름>", label)] = calculate(monthly)
                else:
                    values[name] = calculate(expression)
        return values

    def test_cost_formulas_give_the_contract_values(self):
        for scenario in SCENARIOS:
            values = self.evaluate(scenario, "12.4 계산식")
            expected = verify.derive(read_contract(CC1_CONTRACT), read_contract(), scenario)
            self.assertEqual(len(expected), 73)
            for name, value in expected.items():
                with self.subTest(scenario=scenario, name=name):
                    self.assertTrue(math.isclose(values[name], value, rel_tol=1e-9), (values[name], value))

    def test_alternative_formulas_give_the_result_table(self):
        values = self.evaluate("base", "12.4 계산식", "17.2 계산식")
        # 제공자의 지출 상한까지 청구한 총합만 보수 시나리오로 셉니다.
        values["X.spend_cap_total_krw"] = self.evaluate("conservative", "12.4 계산식", "17.2 계산식")[
            "X.spend_cap_total_krw"
        ]
        numbers = {name.replace(".", "_"): value for name, value in values.items()}
        rows = dict(re.findall(r"(?m)^\| ([^|]+) \| ([^|]+) \|", read_doc().split("\n### 17.3 ")[1]))
        for name, template in {
            "S3 / R2 / Google Cloud Storage": (
                "{Y01_s3:,.0f} / {Y01_r2:,.0f} / {Y01_gcs:,.0f}달러. R2를 쓰면 {Y01_r2_saving_krw:,.0f}원 절약,"
                " Google Cloud Storage에서 AWS로 한 번 읽는 데 {Y01_gcs_read_from_aws:,.0f}달러"
            ),
            "PostgreSQL / SQS + DynamoDB": "{Y02_postgres:,.0f} / {Y02_sqs_dynamodb:.0f}달러.",
            "Step Functions / MWAA": "{Y03_step_functions:,.0f} / {Y03_mwaa:,.0f}달러.",
            "wave 겹치기 / 차례로": "{Y04_waves_hours:.1f} / {Y04_sequential_hours:.1f}시간",
            "p4d / L40S": (
                "{Y05_p4d_gpu_hours:.0f} GPU시간 {Y05_p4d_usd:,.0f}달러 /"
                " {Y05_l40s_gpu_hours:.0f} GPU시간 {Y05_l40s_usd:,.0f}달러."
                " L40S 32장이면 {Y05_l40s_32_hours:.1f}시간, A100 24장이면 본 실행 {Y05_makespan_24_hours:.1f}시간"
            ),
            "동기 / Background 8시간": (
                "Batch보다 {Y06_sync_extra_krw:,.0f}원 / {Y06_background_extra_krw:,.0f}원 더 듦."
                " 동기로 부르면 {Y06_sync_hours:.1f}시간"
            ),
            "타일 저장 / 다시 자르기": "{Y07_store_all_tiles:.0f} / {Y07_recut:.1f}달러.",
            "정확 검색 / OpenSearch 2대": "{Y08_exact:.1f} / {Y08_opensearch:.0f}달러",
            "스팟 / Capacity Blocks": (
                "스팟이 끊기지 않으면 {Y09_spot_saving_krw:,.0f}원 절약. 학습은 p5en 48시간"
                " {Y09_capacity_block:,.0f}달러 대 CC1 온디맨드 {Y09_train_on_demand:,.0f}달러"
            ),
            "NAT 경유 / T4 직접 전달": (
                "NAT 요금 {Y10_nat:.0f}달러. T4를 직접 넣으면 상품당 {Y10_inline_kb:.0f}KB,"
                " 200MB 파일 {Y10_inline_files:,}개, 올리는 데이터 {Y10_inline_gb:.0f}GB"
            ),
            "상시 GPU / 묶어서 돌림": (
                "GPU 월 {Y11_gpu_month:,.0f}달러. 월 100만 건이면 {Y11_online_month:,.0f} /"
                " {Y11_bulk_month:,.0f}달러"
            ),
            "이 문서의 다른 계산": (
                "날짜에 비례하는 비율 {X_daily_share:.0%}, OCR 추가 {X_ocr_extra_gpu_hours:.0f} GPU시간,"
                " 저널 하나의 예약 T2 {X_t2_journal_usd:.3f}달러, T3 {X_t3_journal_usd:.3f}달러,"
                " T4 동기 {X_t4_sync_journal_usd:.3f}달러, 제공자 지출 상한까지 청구한 보수 총합"
                " {spend_cap_man_won:,.0f}만 원, 500만 건 재검색 {X_retrieval_again_minutes:.1f}분,"
                " 온라인 상품당 {X_online_krw_per_product_300k:.1f}원과 {X_online_krw_per_product_10m:.1f}원"
            ),
        }.items():
            with self.subTest(name):
                shown = template.format(spend_cap_man_won=values["X.spend_cap_total_krw"] / 1e4, **numbers)
                self.assertTrue(rows[name].startswith(shown), (rows[name], shown))


# ----------------------------------------------------------------------------------------------
# 장애 시뮬레이션
# ----------------------------------------------------------------------------------------------


class SimulationTest(unittest.TestCase):
    """워커와 제출기를 죽이고 멈추며 돌린 상품 600건이 불변식 9개를 지키는지 봅니다."""

    @classmethod
    def setUpClass(cls):
        cls.contract = read_contract()
        cls.limit = cls.contract["state_machine"]["failure_test"]["budget_limited_micros"]

    def simulate(self, seed, limit=None, disable=()):
        return verify.simulate_pipeline(self.contract, seed, limit, disable)

    def test_contract_seeds_keep_every_invariant(self):
        runs = {(seed, None): self.simulate(seed) for seed in range(1, 9)}
        runs.update({(seed, self.limit): self.simulate(seed, self.limit) for seed in (1, 2)})
        used = set()
        for (seed, limit), result in runs.items():
            with self.subTest(seed=seed, limit=limit):
                self.assertEqual(result["violations"], [])
                self.assertIs(result["stopped"], limit is not None)
                if limit is not None:
                    self.assertGreaterEqual(result["pending_at_stop"], 1)
                self.assertGreater(result["crashes"], 0)
                used.update(result["used_transitions"])
        self.assertEqual(used, set(self.contract["state_machine"]["transitions"]))

    def test_other_seeds_keep_every_invariant(self):
        for seed in range(101, 121):
            with self.subTest(seed):
                self.assertEqual(self.simulate(seed)["violations"], [])

    def test_same_seed_gives_the_same_run(self):
        self.assertEqual(self.simulate(3), self.simulate(3))

    def test_disabled_rules_break_an_invariant(self):
        """규칙을 하나 끄면 그 규칙이 지키던 불변식이 깨져야 시뮬레이션이 규칙을 시험한 것입니다."""
        for rule in ("unique_key", "fence", "suspect", "intent", "release", "stale_ledger", "admit"):
            with self.subTest(rule):
                limit = self.limit if rule == "admit" else None
                runs = (self.simulate(seed, limit, (rule,)) for seed in range(1, 9))
                self.assertTrue(any(result["violations"] for result in runs))

    def test_every_invariant_can_fail(self):
        """끝난 실행의 기록을 한 곳만 고쳐도, 그 기록을 보는 불변식 하나가 깨집니다."""
        for problem, damage in {
            "(1) 종결되지 않은 상품이": lambda run: run.by_state["T5"].update({run.copies[0][0]: None}),
            "(2) 가장 큰 revision의 출력이 없는 상품 1건, 두 번 쓴 출력 0건": lambda run: run.outputs.popitem(),
            "(2) 가장 큰 revision의 출력이 없는 상품 0건, 두 번 쓴 출력 1건": (
                lambda run: run.writes.update(list(run.writes)[:1])
            ),
            "(3) 결과 키가 1번": lambda run: run.results.append(run.results[0]),
            "(4) 중복 과금": lambda run: run.calls.update({next(iter(run.calls)): 10_000}),
            "(5) 원장이 제공자 청구보다 작은 묶음이 1개": lambda run: setattr(run.batches[0], "billed", 1e9),
            "(5) 원장이 제공자 청구보다 작은 묶음이 0개": lambda run: setattr(run, "billed", 1e9),
            "(6) 끝난 뒤에 예약 1이": lambda run: setattr(run, "reserved", 1),
            "(7) T4 묶음을 1번": lambda run: run.sent.append(run.sent[0]),
            "(8) 확정, SUSPECT, 예약의 합이 한도를": lambda run: (setattr(run, "limit", 0), run._audit()),
            "(8) 예약하지 않았는데": lambda run: (setattr(run, "suspect", run.suspect + 1), run._audit()),
            "(9) 대표와 다르게 복사한 결과가 1건": lambda run: run.records.update(
                {(run.copies[0][0].product, run.copies[0][0].revision): {}}
            ),
            "(9) 대표와 다르게": lambda run: setattr(run.copies[0][0], "state", "T5"),
        }.items():
            with self.subTest(problem):
                run = verify._Simulation(self.contract, 1, None, ())
                self.assertEqual(run.run()["violations"], [])
                damage(run)
                [found] = run._violations()
                self.assertTrue(found.startswith(problem), found)

    def test_rules_outside_the_invariants(self):
        """복사할 상품(E05), 진입 할당(U04), 검수 건수(U22)와, 묶음별 청구의 합이 전체 청구와 같은지 봅니다."""
        for seed in range(1, 9):
            with self.subTest(seed):
                run = verify._Simulation(self.contract, seed, None, ())
                run.run()
                self.assertTrue(run.copies)
                for item, source in run.copies:
                    self.assertEqual(run._result(item, "T1")["leaf"], run._result(source, "T1")["leaf"])
                for tier, cap in run.test["entry_caps"].items():
                    self.assertGreater(run.entered[tier], 0)
                    self.assertLessEqual(run.entered[tier], cap * run.passed_t2)
                reviewed = {key for key, out in run.records.items() if out["status"] == "review_queued"}
                copied = {(item.product, item.revision) for item, _ in run.copies}
                self.assertEqual(len(reviewed - copied), run.test["review_items"])
                self.assertEqual(sum(batch.billed for batch in run.batches), run.billed)

    def test_unknown_rule_is_rejected(self):
        with self.assertRaises(ValueError):
            self.simulate(1, disable=("fences",))


# ----------------------------------------------------------------------------------------------
# 공개 함수
# ----------------------------------------------------------------------------------------------


class FunctionTest(unittest.TestCase):
    """공개 함수의 계산 예 N01부터 N13까지와, 거절해야 하는 입력입니다."""

    PRODUCT = {
        "title": "  나이키  에어맥스 90 ",
        "detail_text": "러닝화\n쿠션",
        "main_image_sha256": "a" * 64,
        "detail_image_sha256": ["b" * 64],
    }
    CONTENT = "02884228d7956b6e85057adaa7ddb16a0910fa2ea235329184e3f458d0a660db"
    FINGERPRINT = "52f2d39670446c31ecd285d68f7407b3121e2504dbe617151e0d5311dbc4b7ab"

    @classmethod
    def setUpClass(cls):
        cls.cc1, cls.cc2 = read_contract(CC1_CONTRACT), read_contract()

    def assert_close(self, found, expected):
        self.assertAlmostEqual(found, expected, delta=1e-6)

    def test_n01_content_hash(self):
        self.assertEqual(verify.content_hash(self.PRODUCT), self.CONTENT)
        decomposed = {**self.PRODUCT, "title": unicodedata.normalize("NFD", self.PRODUCT["title"])}
        self.assertNotEqual(decomposed["title"], self.PRODUCT["title"])
        self.assertEqual(verify.content_hash(decomposed), self.CONTENT)
        self.assertEqual(verify.content_hash({**self.PRODUCT, "price": 129_000}), self.CONTENT)
        for name, value in (
            ("title", "나이키 에어맥스 95"), ("detail_text", ""), ("main_image_sha256", None),
            ("detail_image_sha256", []),
        ):
            with self.subTest(name):
                self.assertNotEqual(verify.content_hash({**self.PRODUCT, name: value}), self.CONTENT)

    def test_n02_tier_fingerprint(self):
        spec = {
            "tier": "T2", "model": "gemini-decision-2", "model_version": "2026-12", "prompt_version": "p1",
            "schema_version": "s1", "input_rule_version": "i1", "artifact_sha256": "c" * 64,
        }
        self.assertEqual(verify.tier_fingerprint(spec, ["0" * 64]), self.FINGERPRINT)

    def test_n03_idempotency_key(self):
        self.assertEqual(
            verify.idempotency_key("sku-1", self.CONTENT, "tax-1", "T2", self.FINGERPRINT),
            "1619fd5f00814932fdf9e9ed27f414e24c8ab37a9ad611cae44f2d29e4c93d7a",
        )
        with self.assertRaises(ValueError):
            verify.idempotency_key("sku\x1f1", self.CONTENT, "tax-1", "T2", self.FINGERPRINT)

    def test_n04_backoff(self):
        for arguments, seconds in (
            ((0, 1.0, 0), 1), ((3, 0.5, 0), 4), ((10, 1.0, 0), 60), ((2, 0.25, 30), 30), ((0, 0.25), 0.25),
        ):
            with self.subTest(arguments):
                self.assert_close(verify.backoff_seconds(self.cc2, *arguments), seconds)

    def test_n05_next_share(self):
        for events, expected in (
            (["throttled"], 0.49),
            (["throttled"] * 2, 0.343),
            (["throttled"] * 6, 0.1),
            (["throttled", "clear_minute"], 0.54),
            (["clear_minute"], 0.7),
        ):
            with self.subTest(events):
                share = 0.7
                for event in events:
                    share = verify.next_share(self.cc2, share, event)
                self.assert_close(share, expected)
        with self.assertRaises(ValueError):
            verify.next_share(self.cc2, 0.7, "slow")

    def test_n06_and_n07_provider_breaker(self):
        breaker = verify.ProviderBreaker(self.cc2)
        for call in range(49):
            self.assertTrue(breaker.allow(call / 10))
            self.assertEqual(breaker.record(call / 10, call % 2 == 0), "CLOSED")
        self.assertEqual(breaker.record(4.9, False), "OPEN")
        self.assertFalse(breaker.allow(34.8))
        self.assertTrue(breaker.allow(34.9))
        self.assertEqual(breaker.state, "HALF_OPEN")

        self.assertEqual([breaker.allow(35) for _ in range(10)], [True] * 9 + [False])
        for ok in [True] * 7 + [False] * 3:
            breaker.record(36, ok)
        self.assertEqual((breaker.state, breaker.open_for), ("OPEN", 60))
        self.assertFalse(breaker.allow(95.9))
        self.assertTrue(breaker.allow(96))
        for ok in [True] * 8 + [False] * 2:
            breaker.record(97, ok)
        self.assertEqual((breaker.state, breaker.open_for), ("CLOSED", 30))

    def test_provider_breaker_counts_the_last_minute(self):
        """60초보다 오래된 결과와 닫히기 전의 결과는 세지 않고, 절반이 실패해야 엽니다."""
        breaker = verify.ProviderBreaker(self.cc2)
        for _ in range(49):
            self.assertEqual(breaker.record(0, False), "CLOSED")
        for now in (61, 100):
            for ok in [True] * 26 + [False] * 25:
                self.assertEqual(breaker.record(now, ok), "CLOSED")
            self.assertEqual(breaker.record(now, False), "OPEN")
            self.assertTrue(breaker.allow(now + 30))
            for _ in range(10):
                breaker.record(now + 30, True)

    def test_n08_batch_windows(self):
        for queue, expected in (
            (0, (2, 0, 690_000)),
            (1_000_000_000, (2, 270_108, 419_892)),
            (5_000_000_000, (1, 675_270, 14_730)),
            (15_000_000_000, (1, 690_000, 0)),
        ):
            with self.subTest(queue):
                plan = verify.plan_t4_windows(690_000, 6664, queue, 500_000, 0.9)
                self.assertEqual((plan["windows"], plan["sol_calls"], plan["claude_calls"]), expected)
        self.assertEqual(verify.plan_t4_windows(0, 6664, 0, 500_000, 0.9)["windows"], 0)

    def test_n09_critical_path(self):
        busy = [8, 15, 22]
        self.assert_close(verify.critical_path(busy, 100), 22.23)
        for open_waves, hours in ((4, 22.23), (2, 22.72), (1, 45)):
            with self.subTest(open_waves):
                self.assert_close(verify.simulate_stream(busy, 100, open_waves), hours)

    def test_n10_next_state(self):
        self.assertEqual(verify.next_state(self.cc2, "T2", "accepted"), "COMMITTED")
        self.assertEqual(verify.next_state(self.cc2, "T2", "escalated_no_tiles"), "T4")
        self.assertEqual(verify.next_state(self.cc2, "DLQ", "requeued", "T3"), "T3")
        for arguments in (("DLQ", "requeued"), ("DLQ", "requeued", "OCR"), ("T5", "accepted")):
            with self.subTest(arguments), self.assertRaises(ValueError):
                verify.next_state(self.cc2, *arguments)

    def test_terminal_states_are_final(self):
        machine = self.cc2["state_machine"]
        events = sorted({transition["event"] for transition in machine["transitions"].values()})
        for state, entry in machine["states"].items():
            with self.subTest(state):
                if not entry["terminal"]:
                    self.assertEqual(verify.next_state(self.cc2, state, "superseded"), "SUPERSEDED")
                    continue
                for event in events:
                    with self.assertRaises(ValueError):
                        verify.next_state(self.cc2, state, event)

    def test_n11_experiment_assignment(self):
        self.assertFalse(verify.in_experiment("exp-1", "sku-1", 5722))
        self.assertTrue(verify.in_experiment("exp-1", "sku-1", 5723))
        assigned = sum(verify.in_experiment("exp-1", f"sku-{number}", 500) for number in range(100_000))
        self.assertEqual(assigned, 5052)

    def test_raising_the_share_keeps_assigned_products(self):
        products = [f"product-{number}" for number in range(10_000)]
        chosen = {
            share: {product for product in products if verify.in_experiment("exp-2", product, share)}
            for share in (0, 100, 500, 10_000)
        }
        self.assertEqual(chosen[0], set())
        self.assertTrue(chosen[100])
        self.assertLess(chosen[100], chosen[500])
        self.assertEqual(chosen[10_000], set(products))

    def test_n12_quality(self):
        self.assert_close(verify.quality_after(self.cc1, "conservative", None, 0.09), 0.822485)
        self.assert_close(verify.quality_after(self.cc1, "base"), 0.882200)

    def test_n13_sync_minutes(self):
        for model, calls, minutes in (
            ("claude-sonnet-5-6", 15_600, 61.594667),
            ("gpt-6.2-sol", 39_000, 91.154568),
            ("claude-sonnet-5-6", 39_000, 93.151071),
            ("claude-sonnet-5-6", 0, 0),
        ):
            with self.subTest(model=model, calls=calls):
                self.assert_close(verify.sync_minutes(self.cc2, model, calls, 8330, 1200), minutes)
        # 출력 토큰의 분당 한도가 더 빠듯하면 그 한도를 따릅니다.
        minutes = verify.sync_minutes(self.cc2, "claude-sonnet-5-6", 39_000, 8330, 4000)
        self.assert_close(minutes, 131.990225)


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


if __name__ == "__main__":
    unittest.main()
