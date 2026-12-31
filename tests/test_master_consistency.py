"""최종 마스터 설계서와 교차 감사 스크립트를 테스트합니다.

사용법(저장소 루트에서):
    python3 -m unittest discover -s tests -v

실패 주입은 임시 폴더의 사본이나 메모리의 글로 합니다. 저장소의 파일은 바꾸지 않습니다. 이 파일도 감사 대상이라,
금지한 문자와 표기는 이스케이프나 조각으로 만들어 넣습니다.
"""

import ast
import contextlib
import copy
import functools
import hashlib
import importlib.util
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = "scripts/verify_master_consistency.py"
DOC = "docs/category-classifier-master-design.md"
CC1_CONTRACT = "docs/contracts/cc1-model-contract.json"
CC2_CONTRACT = "docs/contracts/cc2-pipeline-contract.json"
CC3_CONTRACT = "docs/contracts/cc3-roadmap-contract.json"
CC1_DOC = "docs/1-1-model-architecture.md"
CC2_DOC = "docs/1-1-production-pipeline-cost.md"
CC3_DOC = "docs/1-2-evolution-deployment-roadmap.md"
OLD_SCRIPTS = {
    "cc1": "scripts/verify_model_architecture.py",
    "cc2": "scripts/verify_pipeline_budget.py",
    "cc3": "scripts/verify_roadmap_flywheel.py",
}

CHECK_IDS = [f"MA{number:02d}" for number in range(1, 19)]
DOC_CHECKS = CHECK_IDS[8:]
SKIPPED_BY_CHAIN = {"MA03", "MA04", "MA05", "MA06", "MA07", "MA08", "MA10", "MA11"}


def load_script():
    spec = importlib.util.spec_from_file_location("verify_master_consistency", ROOT / SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


audit = load_script()


# ----------------------------------------------------------------------------------------------
# 사본을 만들고 돌리는 도구
# ----------------------------------------------------------------------------------------------


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


@functools.lru_cache(maxsize=None)
def baseline():
    """저장소 파일로 만든 감사의 기준과 마스터 설계서입니다. 기존 세 검증은 한 번만 돌립니다.

    새 파이썬 파일은 넣지 않습니다. 그 두 파일의 형식은 명령줄로 돌리는 테스트가 확인합니다.
    """
    reference, master = audit.load(audit._parser().parse_args([]))
    reference.runs = {name: functools.lru_cache(maxsize=None)(run) for name, run in reference.runs.items()}
    reference.sources = {}
    reference.plain = functools.lru_cache(maxsize=None)(reference.plain)
    return reference, master


def failed(text, only=None, reference=None):
    """그 글로 감사했을 때 통과하지 못한 {검사 ID: 결과}입니다."""
    results = audit.run_checks(reference or baseline()[0], audit.Master(text), only)
    return {result["id"]: result for result in results if result["status"] != "PASS"}


def section_range(lines, section):
    """그 절의 첫 줄과 마지막 줄 다음입니다. H2를 주면 그 아래의 H3까지 봅니다."""
    pattern = re.compile(rf"(#{{2,3}}) {re.escape(section)}\.? ")
    [first] = [index for index, line in enumerate(lines) if pattern.match(line)]
    level = pattern.match(lines[first])[1]
    ends = [
        index for index, line in enumerate(lines)
        if index > first and re.match(r"#{2,3} ", line) and len(line.split(" ")[0]) <= len(level)
    ]
    return first, min(ends, default=len(lines))


def section_text(section, text=None):
    lines = (text or read(DOC)).split("\n")
    first, last = section_range(lines, section)
    return "\n".join(lines[first:last])


def edited(section, old, new, path=DOC):
    """그 절에서 처음 나오는 old를 new로 바꾼 글입니다."""
    lines = read(path).split("\n")
    first, last = section_range(lines, section)
    body = "\n".join(lines[first:last])
    if old not in body or old == new:
        raise AssertionError(f"{path} {section}절에서 {old!r}을 {new!r}으로 바꿀 수 없습니다")
    return "\n".join([*lines[:first], body.replace(old, new, 1), *lines[last:]])


def edited_row(path, section, start, old, new):
    """그 절에서 start로 시작하고 old가 있는 단 한 줄의 old를 new로 바꾼 글입니다."""
    lines = section_text(section, read(path)).split("\n")
    [row] = [line for line in lines if line.startswith(start) and line.count(old) == 1]
    return edited(section, row, row.replace(old, new), path)


def with_paragraph(paragraph):
    """2.1절 끝에 문단을 하나 더한 마스터 설계서입니다."""
    return edited("2.1", "### 2.1 문제\n", f"### 2.1 문제\n\n{paragraph}\n")


def tables_of(text):
    """글에 있는 표마다 칸의 목록입니다. 구분선은 뺍니다."""
    tables = [[]]
    for line in text.split("\n"):
        if line.startswith("|"):
            tables[-1].append([cell.strip() for cell in line.strip().strip("|").split(" | ")])
        elif tables[-1]:
            tables.append([])
    return [[row for index, row in enumerate(table) if index != 1] for table in tables if table]


def changed_contract(path, pointer, value):
    """그 자리의 값을 바꾼 계약입니다. 함수를 주면 지금 값에 적용합니다."""
    contract = json.loads(read(path))
    *parents, last = pointer
    node = contract
    for key in parents:
        node = node[key]
    node[last] = value(node[last]) if callable(value) else value
    return contract


def other_digit(text, position=-1):
    """그 자리의 숫자(16진수) 하나를 다른 숫자로 바꿉니다."""
    position %= len(text)
    digit = format((int(text[position], 16) + 1) % 10, "d")
    return text[:position] + digit + text[position + 1:]


@contextlib.contextmanager
def files(**contents):
    """{옵션 이름: 글이나 바이트나 JSON}을 임시 파일로 적고 명령줄 인자를 돌려줍니다."""
    with tempfile.TemporaryDirectory() as folder:
        arguments = []
        for name, content in contents.items():
            path = Path(folder, name)
            if not isinstance(content, (str, bytes)):
                content = json.dumps(content, ensure_ascii=False)
            path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
            arguments += [f"--{name.replace('_', '-')}", str(path)]
        yield arguments


def report(*arguments):
    """이 프로세스에서 명령줄 진입점을 부르고 (종료 코드, --json 결과)를 돌려줍니다."""
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        code = audit.main([*arguments, "--json"])
    return code, json.loads(output.getvalue())


def run_script(*arguments, root=ROOT, cwd=ROOT, script=SCRIPT):
    """스크립트를 새 프로세스로 돌립니다."""
    command = [sys.executable, str(Path(root, script)), *map(str, arguments)]
    return subprocess.run(command, cwd=cwd, capture_output=True, encoding="utf-8")


def run_together(function, items):
    with ThreadPoolExecutor() as pool:
        return list(pool.map(function, items))


def by_status(checks, status):
    return {check["id"] for check in checks if check["status"] == status}


@contextlib.contextmanager
def repository_copy():
    """감사에 필요한 파일을 같은 구조로 복사한 임시 저장소입니다."""
    with tempfile.TemporaryDirectory() as folder:
        for path in (*audit.PINNED, SCRIPT, DOC):
            target = Path(folder, path)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / path, target)
        yield Path(folder)


class AuditTest(unittest.TestCase):
    maxDiff = None

    def assert_only(self, text, check_id):
        """그 글에서 다른 검사는 모두 통과하고 이 검사만 실패합니다."""
        found = failed(text)
        shown = {name: result["problems"][:2] for name, result in found.items()}
        self.assertEqual([(name, result["status"]) for name, result in found.items()], [(check_id, "FAIL")], shown)
        return found[check_id]["problems"]


# ----------------------------------------------------------------------------------------------
# 명령줄
# ----------------------------------------------------------------------------------------------


class CommandLineTest(AuditTest):
    """정상 입력, 출력 형식, 입력 오류입니다."""

    def test_current_files_pass(self):
        result = run_script()
        lines = result.stdout.splitlines()
        self.assertEqual((result.returncode, result.stderr, len(lines)), (0, "", 19), result.stdout)
        self.assertEqual([line.split()[:2] for line in lines[:18]], [["PASS", name] for name in CHECK_IDS])
        self.assertEqual(lines[-1], "결과: 18개 중 18개 통과")

    def test_json_and_another_folder(self):
        with tempfile.TemporaryDirectory() as folder:
            here, elsewhere = run_together(lambda cwd: run_script("--json", cwd=cwd), (ROOT, folder))
        found, other = json.loads(here.stdout), json.loads(elsewhere.stdout)
        self.assertEqual((here.returncode, elsewhere.returncode), (0, 0))
        self.assertEqual(found["checks"], other["checks"])
        self.assertEqual(set(found), {"passed", "checks", "summary"})
        self.assertIs(found["passed"], True)
        for check in found["checks"]:
            self.assertEqual(set(check), {"id", "name", "status", "problems"})
        numbers = found["summary"].pop("master_numbers")
        self.assertEqual(numbers, sum(map(len, audit.LEDGER.values())))
        self.assertEqual(found["summary"], {
            "upstream_tables": 36, "upstream_cells": 920, "master_tables": 19, "master_cells": 593, "diagrams": 3,
            "overrides": [],
        })

    def test_overrides_are_shown(self):
        with files(doc=read(DOC)) as arguments:
            result = run_script(*arguments)
            code, found = report(*arguments)
        self.assertEqual((result.returncode, code), (0, 0))
        self.assertEqual(result.stdout.splitlines()[-2], f"바꾼 입력: {' '.join(arguments)}")
        self.assertEqual(found["summary"]["overrides"], [" ".join(arguments)])
        self.assertEqual(report("--doc", str(ROOT / DOC))[1]["summary"]["overrides"], [])

    def test_repository_is_not_changed(self):
        def snapshot():
            return {
                path: (path.stat().st_mtime_ns, hashlib.sha256(path.read_bytes()).hexdigest())
                for folder in ("docs", "scripts", "tests") for path in (ROOT / folder).rglob("*") if path.is_file()
            }

        before = snapshot()
        self.assertEqual(run_script().returncode, 0)
        self.assertEqual(snapshot(), before)

    def test_input_errors(self):
        options = [f"--{name}-{kind}" for name in ("cc1", "cc2", "cc3") for kind in ("contract", "doc")] + ["--doc"]
        with tempfile.TemporaryDirectory() as folder:
            broken = {"json": b"{", "array": b"[]", "bytes": b"\xff"}
            for name, content in broken.items():
                Path(folder, name).write_bytes(content)
            cases = [(option, Path(folder, "none")) for option in options]
            cases += [(option, Path(folder, name)) for option in options if "contract" in option for name in broken]
            results = run_together(lambda case: run_script(*case), cases)
        self.assertEqual(len(results), 16)
        for (option, path), result in zip(cases, results):
            with self.subTest(option, file=path.name):
                self.assertEqual((result.returncode, result.stdout), (2, ""))
                self.assertRegex(result.stderr, r"\A오류: [^\n]+\n\Z")

    def test_unknown_option(self):
        for option in ("--unknown", "--cc1"):
            with self.subTest(option):
                result = run_script(option, "value")
                self.assertEqual((result.returncode, result.stdout), (2, ""))
                self.assertNotIn("Traceback", result.stderr)

    def test_missing_default_document(self):
        with repository_copy() as root:
            self.assertEqual(run_script(root=root, cwd=root).returncode, 0)
            (root / DOC).unlink()
            result = run_script(root=root, cwd=root)
        self.assertEqual((result.returncode, result.stdout), (2, ""))
        self.assertRegex(result.stderr, r"\A오류: [^\n]+\n\Z")

    def test_only_standard_library(self):
        allowed = {
            SCRIPT: {
                "__future__", "argparse", "collections", "decimal", "functools", "hashlib", "importlib", "json",
                "pathlib", "re", "sys", "typing",
            },
            "tests/test_master_consistency.py": {
                "ast", "collections", "concurrent", "contextlib", "copy", "functools", "hashlib", "importlib", "io",
                "json", "pathlib", "re", "shutil", "subprocess", "sys", "tempfile", "unittest",
            },
        }
        for path, names in allowed.items():
            with self.subTest(path):
                nodes = list(ast.walk(ast.parse(read(path))))
                imports = [node for node in nodes if isinstance(node, ast.Import)]
                found = {name.name.split(".")[0] for node in imports for name in node.names}
                found |= {node.module.split(".")[0] for node in nodes if isinstance(node, ast.ImportFrom)}
                self.assertEqual(found, names)


# ----------------------------------------------------------------------------------------------
# 계약의 사슬, 확정 파일, 기존 검증 (J01부터 J05까지)
# ----------------------------------------------------------------------------------------------


class FoundationTest(AuditTest):
    def assert_chain_broken(self, **contents):
        with files(**contents) as arguments:
            code, found = report(*arguments)
        self.assertEqual(code, 1)
        self.assertEqual(by_status(found["checks"], "FAIL"), {"MA01"})
        self.assertEqual(by_status(found["checks"], "SKIP"), SKIPPED_BY_CHAIN)
        self.assertEqual([found["summary"][key] for key in ("upstream_cells", "master_cells", "master_numbers")],
                         [None] * 3)

    def test_j01_cc2_depends_on(self):
        self.assert_chain_broken(cc2_contract=changed_contract(CC2_CONTRACT, ("depends_on", "sha256"), other_digit))

    def test_j02_cc3_depends_on_and_frozen_files(self):
        contract = json.loads(read(CC3_CONTRACT))
        pointers = [("depends_on", index, "sha256") for index in range(len(contract["depends_on"]))]
        pointers += [("frozen_files", path) for path in contract["frozen_files"]]
        self.assertEqual(len(pointers), 10)
        for pointer in pointers:
            with self.subTest(pointer):
                self.assert_chain_broken(cc3_contract=changed_contract(CC3_CONTRACT, pointer, other_digit))

    def test_j03_cc1_value(self):
        pointer = ("parameters", "route.t4_accept", "base")
        self.assert_chain_broken(cc1_contract=changed_contract(CC1_CONTRACT, pointer, lambda value: value + 0.01))

    def test_j04_pinned_files(self):
        changes = {
            "newline": lambda path: path.write_bytes(path.read_bytes() + b"\n"),
            "letter": lambda path: path.write_bytes(path.read_bytes() + b"x"),
            "byte": lambda path: path.write_bytes(path.read_bytes() + b"\xff"),
            "missing": Path.unlink,
        }

        def run(case):
            path, change = case
            with repository_copy() as root:
                changes[change](root / path)
                return run_script("--json", root=root, cwd=root)

        cases = [(path, change) for path in audit.PINNED for change in changes]
        self.assertEqual(len(cases), 48)
        for (path, change), result in zip(cases, run_together(run, cases)):
            with self.subTest(path, change=change):
                self.assertEqual((result.returncode, result.stderr), (1, ""))
                checks = json.loads(result.stdout)["checks"]
                self.assertEqual(by_status(checks, "FAIL"), {"MA02"})
                self.assertEqual(by_status(checks, "SKIP"), set(CHECK_IDS) - {"MA02"})
                self.assertEqual([name for name in audit.PINNED if name in result.stdout], [path])

    def test_pinned_files_come_before_input_errors(self):
        with repository_copy() as root:
            with open(root / CC1_DOC, "ab") as document:
                document.write(b"\n")
            result = run_script("--doc", root / "none", root=root, cwd=root)
        self.assertEqual((result.returncode, result.stderr), (1, ""))
        self.assertEqual(Counter(line.split()[0] for line in result.stdout.splitlines()[:18]),
                         {"FAIL": 1, "SKIP": 17})
        self.assertIn(f"FAIL MA02 확정 파일 12개: {CC1_DOC}", result.stdout)

    def test_j05_existing_checks(self):
        original, _ = baseline()
        for name, count in (("MA03", 13), ("MA04", 16), ("MA05", 16)):
            results = original.runs[name]()
            self.assertEqual([result["status"] for result in results], ["PASS"] * count)
            samples = {
                "FAIL": [{**results[0], "status": "FAIL"}, *results[1:]],
                "SKIP": [*results[:-1], {**results[-1], "status": "SKIP"}],
                "하나 빠짐": results[1:],
            }
            for label, sample in samples.items():
                with self.subTest(name, sample=label):
                    reference = copy.copy(original)
                    reference.runs = {**original.runs, name: lambda sample=sample: sample}
                    found = failed(read(DOC), reference=reference)
                    self.assertEqual({key: result["status"] for key, result in found.items()}, {name: "FAIL"})


# ----------------------------------------------------------------------------------------------
# 상세 설계서의 요약 표 (J06부터 J08까지)
# ----------------------------------------------------------------------------------------------

CHANGED_CELLS = {
    "cc1": ("MA06", CC1_DOC, (
        ("1.2", "| 최종 leaf 정확도", "0.8822", "0.8823"),
        ("12.1", "| 사람 정답과 검수 | 1,500 |", "1,500", "1,501"),
    )),
    "cc2": ("MA07", CC2_DOC, (
        ("1.1", "| 본 실행(", "48.4시간", "48.5시간"),
        ("4.3", "| DB |", "169.6", "169.7"),
        ("8.3", "| 기본 | 1,000,000,000 |", "270,108", "270,109"),
        ("14.4", "| **100만 건 변동비** |", "2,349", "2,348"),
        ("20.2", "| T1 모델 |", "11,237", "11,238"),
    )),
    "cc3": ("MA08", CC3_DOC, (
        ("1.1", "| 상시 운영비(", "2,217만 원", "2,218만 원"),
        ("6.4", "| `ACTIVE` 뒤 관찰(PH4) |", "125일째", "126일째"),
        ("7.4", "| 기본 | CVR |", "21,490 / 201,882", "21,490 / 201,883"),
        ("9.3", "| 하루 용량(상품) |", "942", "943"),
        ("13.4", "| 비용 절감 |", "61.8%", "61.9%"),
    )),
}

# 2.11의 "비교하는 범위"에서 칸의 앞부분만 보는 열입니다. 값은 칸에서 비교하는 부분을 찾는 정규식입니다.
COMPARED_PART = {
    ("cc1", "7.2", "입력 토큰 상한과 구성"): r"[^=]*",
    ("cc1", "7.2", "후보"): r"\d*",
    ("cc3", "5.3", "단계(배정 bps, 기간)"): r"[^.]*",
}


class UpstreamTest(AuditTest):
    def test_j06_j07_j08_changed_cells(self):
        def run(case):
            name, _, path, cell = case
            with files(**{f"{name}_doc": edited_row(path, *cell)}) as arguments:
                return run_script(*arguments, "--json"), run_script("--doc", arguments[1], script=OLD_SCRIPTS[name])

        cases = [(name, check_id, path, cell) for name, (check_id, path, cells) in CHANGED_CELLS.items()
                 for cell in cells]
        for (_, check_id, path, cell), (after, before) in zip(cases, run_together(run, cases)):
            with self.subTest(path, section=cell[0]):
                self.assertEqual((after.returncode, after.stderr), (1, ""))
                checks = json.loads(after.stdout)["checks"]
                self.assertEqual((by_status(checks, "FAIL"), by_status(checks, "SKIP")), ({check_id}, set()))
                # 기존 검증은 이 칸을 보지 않습니다. 새 감사가 메우는 빈 곳입니다.
                self.assertEqual(before.returncode, 0, before.stdout)

    def test_every_number_in_summary_tables(self):
        reference, master = baseline()
        cells, numbers, missed = Counter(), Counter(), []
        for name, groups in reference.groups.items():
            self.assertEqual(audit._upstream_problems(name, reference, master), [])
            for group in groups:
                for part in group.parts:
                    table = reference.docs[name].tables[group.section][part.index]
                    for row, column, is_value in self.compared_cells(reference, group, part, table):
                        cells[name] += is_value
                        for changed in self.mutated(row, column, table, group):
                            numbers[name] += 1
                            if not audit._upstream_problems(name, reference, master):
                                missed.append((name, group.section, row.line, changed))
        self.assertEqual(missed, [])
        # CC1의 62칸 가운데 넷은 표가 아니라 계약 안의 합을 봅니다.
        self.assertEqual(cells, {"cc1": 62 - 4, "cc2": 292, "cc3": 566})
        self.assertGreater(sum(numbers.values()), 1000)

    @staticmethod
    def compared_cells(reference, group, part, table):
        """(행, 열 번호, 값을 견주는 칸인지)입니다. 행을 찾는 열쇠 칸도 바뀌면 걸려야 합니다."""
        header = [reference.plain(title) for title in table.header]
        key_columns = () if part.keys is None else [header.index(key) for key in part.keys] or [0]
        for order, row in enumerate(table.rows):
            key = tuple(reference.plain(row.cells[column]) for column in key_columns)
            expected = part.rows.get(str(order) if part.keys is None else key if part.keys else key[0])
            if expected is None:
                if group.whole:
                    raise AssertionError(f"{group.section}절 {row.line}행을 견주지 않습니다")
                continue
            for column, title in enumerate(header):
                if title in expected or column in key_columns:
                    yield row, column, title in expected

    @staticmethod
    def mutated(row, column, table, group):
        """칸에 있는 숫자의 마지막 자리를 하나씩 바꿔 놓고, 바꾼 글을 돌려줍니다."""
        cell = row.cells[column]
        compared = COMPARED_PART.get((group.doc, group.section, table.header[column]), r".*")
        try:
            for match in re.finditer(r"\d+(?:[.,]\d+)*", re.match(compared, cell)[0]):
                row.cells[column] = other_digit(cell[:match.end()]) + cell[match.end():]
                yield row.cells[column]
        finally:
            row.cells[column] = cell


# ----------------------------------------------------------------------------------------------
# 마스터 설계서에 넣는 실패 (J09부터 J19까지)
# ----------------------------------------------------------------------------------------------


class InjectionTest(AuditTest):
    def test_harmless_paragraph_passes(self):
        self.assertEqual(failed(with_paragraph("이 문단은 다른 검사를 건드리지 않습니다.")), {})

    def test_j09_removed_sections(self):
        lines = read(DOC).split("\n")
        titles = [line.split(" ")[1].rstrip(".") for line in lines if re.match(r"#{2,3} ", line)]
        self.assertEqual(len(titles), 47)
        for title in titles:
            with self.subTest(title):
                first, last = section_range(lines, title)
                self.assert_only("\n".join(lines[:first] + lines[last:]), "MA09")

    def test_j09_changed_headings_order_and_length(self):
        text = read(DOC)
        for heading in audit.HEADINGS:
            with self.subTest(heading):
                self.assert_only(text.replace(f"{heading}\n", f"{heading[:-1]}\n", 1), "MA09")
        first, second = section_text("8.1"), section_text("8.2")
        for name, changed in {
            "순서": text.replace(f"{first}\n{second}", f"{second}\n{first}"),
            "길이": text + "\n\n글을 길게 늘입니다." * 2500,
            "더한 제목": text + "\n\n### 덧붙임\n\n이 문서에 없던 제목입니다.",
        }.items():
            with self.subTest(name):
                self.assertNotEqual(changed, text)
                self.assert_only(changed, "MA09")

    def test_j10_canonical_values(self):
        for section, old, new in (
            ("4.2", "5,440만 원", "5,441만 원"),
            ("4.3", "48.4시간", "48.5시간"),
            ("6.2", "125일째", "126일째"),
            ("3.3", "26%", "27%"),
            ("1.2", "0.8822", "0.8823"),
        ):
            with self.subTest(section):
                self.assert_only(edited(section, old, new), "MA10")

    def test_j10_canonical_rows_and_columns(self):
        self.assertEqual(len(audit.CANONICAL_SECTIONS), 19)
        for section in sorted(audit.CANONICAL_SECTIONS):
            body = section_text(section)
            rows = [line for line in body.split("\n") if line.startswith("|")]
            table = "\n".join(rows)
            self.assertIn(table, body)
            swapped = "\n".join(
                "|".join([cells[0], cells[2], cells[1], *cells[3:]]) for cells in (row.split("|") for row in rows)
            )
            for name, changed in {
                "행 삭제": "\n".join(rows[:-1]),
                "행 추가": "\n".join([*rows, rows[-1]]),
                "열 바꾸기": swapped,
                "표 삭제": "",
            }.items():
                with self.subTest(section, change=name):
                    self.assert_only(edited(section, table, changed), "MA10")

    def test_j11_numbers_in_prose(self):
        for name, (section, old, new) in {
            "금액": ("1.1", "5,440만 원", "5,441만 원"),
            "시간": ("1.1", "48.4시간", "48.5시간"),
            "일정": ("1.1", "125일", "126일"),
            "비율": ("1.1", "61.8%", "61.9%"),
            "단위": ("4.5", "599만 원", "599억 원"),
            "순서": ("4.1", "63.5시간이 걸릴 기본 시나리오가 48.4시간", "48.4시간이 걸릴 기본 시나리오가 63.5시간"),
            "이웃": ("1.1", "48.4시간, 최종 leaf 정확도는 0.8822", "0.8822, 최종 leaf 정확도는 48.4시간"),
        }.items():
            with self.subTest(name):
                self.assert_only(edited(section, old, new), "MA11")
        self.assert_only(with_paragraph("모두 3번 확인합니다."), "MA11")

    def test_j12_numbers_in_diagrams(self):
        for section, old, new in (
            ("3.2", "승인 74%", "승인 75%"), ("5.1", "2,900ms", "2,800ms"), ("7.1", "20%, 50%", "50%, 20%"),
        ):
            with self.subTest(section):
                self.assert_only(edited(section, old, new), "MA11")

    def test_j13_broken_diagrams(self):
        for section, arrow in (("3.2", "    IN --> T0\n"), ("5.1", "    PG --> GUARD\n"), ("7.1", "    LAB --> DIS\n")):
            block = re.search(r"```mermaid\n.*?\n```\n", section_text(section), re.S)[0]
            for name, changed in {
                "닫는 표시": block[:-len("```\n")],
                "종류": block.replace("flowchart", "flowchrt"),
                "따옴표": block.replace('"]', "]", 1),
                "화살표": block.replace(arrow, ""),
                "블록": "",
                "화살표 방향": block.replace(arrow, "    {2} --> {0}\n".format(*arrow.split())),
            }.items():
                with self.subTest(section, change=name):
                    self.assertNotEqual(changed, block)
                    self.assert_only(edited(section, block, changed), "MA12")

    def test_j13_duplicated_and_unlinked_nodes(self):
        node = '    LAB["학습 라벨"]\n'
        for name, changed in {
            "두 번 정의": node * 2,
            "정의 없음": "",
            "이어지지 않음": node + '    ZZZ["새 노드"]\n',
            "정한 문법 밖": node + "    LAB -.-> DIS\n",
        }.items():
            with self.subTest(name):
                self.assert_only(edited("7.1", node, changed), "MA12")

    def test_other_code_blocks(self):
        self.assertEqual(failed(with_paragraph("```text\n그대로 둡니다.\n```")), {})
        self.assert_only(with_paragraph("```python\n허용하지 않은 언어입니다.\n```"), "MA12")
        self.assert_only(with_paragraph('```mermaid\nflowchart LR\n    A["가"]\n    B["나"]\n    A --> B\n```'), "MA12")

    def test_j14_references(self):
        for name, (section, old, new) in {
            "이 문서의 절": ("3.4", "9.1절", "9.9절"),
            "상세 설계서의 절": ("3.1", "CC1 6.4절", "CC1 99.4절"),
            "식별자": ("6.3", "PG14", "PG34"),
            "경로": ("10.1", f"`{CC1_DOC}`", "`docs/none.md`"),
            "링크": ("10.1", "(1-1-model-architecture.md)", "(none.md)"),
        }.items():
            with self.subTest(name):
                self.assert_only(edited(section, old, new), "MA13")
        self.assert_only(with_paragraph("P1 계획으로 시작합니다."), "MA13")
        self.assertEqual(failed(with_paragraph("프로필 P1 계획으로 시작합니다.")), {})

    def test_j14_risk_numbers(self):
        for listed in RISK_GATES:
            names = listed.split(", ")
            for name in names:
                with self.subTest(name):
                    rest = ", ".join(other for other in names if other != name)
                    [problem] = self.assert_only(edited("9.2", f"| {listed} |", f"| {rest} |"), "MA13")
                    self.assertIn(f"{name}가 0번", problem)

    def test_j15_characters(self):
        for character in "\u2014\u00b7":
            with self.subTest(f"U+{ord(character):04X}"):
                self.assert_only(with_paragraph(f"비용{character}시간을 봅니다."), "MA14")

    def test_j16_plain_endings(self):
        for sentence in ("이 규칙을 지켜야 한다.", "이것이 규칙이다.", "이것이 규칙임.", "규칙을 지킨다"):
            with self.subTest(sentence):
                self.assert_only(with_paragraph(sentence), "MA15")
        glossary = "| 용어 | 뜻 |\n| -- | -- |\n"
        self.assertEqual(failed(edited("2.2", glossary, f"{glossary}| 문턱 | 넘으면 승인합니다 |\n")), {})
        self.assert_only(edited("2.2", glossary, f"{glossary}| 문턱 | 넘으면 승인한다 |\n"), "MA15")

    def test_j17_ai_marks(self):
        for mark in baseline()[0].cc1_script.AI_MARKS:
            with self.subTest(mark):
                self.assert_only(with_paragraph(f"이 문서에 {mark.upper()} 표기를 넣었습니다."), "MA16")

    def test_j18_home_paths_and_secrets(self):
        for text in (*(f"/{folder}/someone/work" for folder in ("Users", "home")), "AKIA" + "Q" * 16, "sk-" + "a" * 24):
            with self.subTest(text[:6]):
                self.assert_only(with_paragraph(f"`{text}`에 있습니다."), "MA17")

    def test_j19_copied_sentences(self):
        reference, master = baseline()
        ordinary = re.compile(r"[가-힣 ,]{29,}니다\.")
        copied = [sentence for sentence in sorted(reference.sentences) if ordinary.fullmatch(sentence)]
        own = [
            sentence for line in master.prose if line.kind == audit.TEXT
            for sentence in audit.long_sentences(line.text, reference.plain) if ordinary.fullmatch(sentence)
        ]
        self.assertGreater(min(len(copied), len(own)), 5)
        for sentence in (*copied[:5], *own[:5]):
            with self.subTest(sentence):
                self.assert_only(with_paragraph(sentence), "MA18")


# ----------------------------------------------------------------------------------------------
# 전수 변이와 계약 연결
# ----------------------------------------------------------------------------------------------


class MutationTest(AuditTest):
    def test_every_number_in_master(self):
        """숫자 하나를 바꿀 때마다 그 자리를 맡은 검사 하나만 실패합니다."""
        master = baseline()[1]
        lines = master.text.split("\n")
        counts, wrong = Counter(), []
        for line in master.lines:
            canonical = line.kind == audit.TABLE and line.section in audit.CANONICAL_SECTIONS
            if line.kind == audit.FENCE:
                continue
            check_id = "MA09" if line.kind == audit.HEAD else "MA10" if canonical else "MA11"
            # 정본 표에서는 식별자와 절 참조도 MA10이 보므로 빼지 않고 바꿉니다.
            for match in re.finditer(r"\d{4}-\d\d-\d\d|\d+(?:[.,]\d+)*",
                                     line.text if canonical else audit.countable(line.text)):
                changed = other_digit(line.text[:match.end()]) + line.text[match.end():]
                text = "\n".join([*lines[:line.number - 1], changed, *lines[line.number:]])
                counts[check_id] += 1
                if list(failed(text, DOC_CHECKS)) != [check_id]:
                    wrong.append((line.number, match[0], list(failed(text, DOC_CHECKS))))
        self.assertEqual(wrong, [])
        self.assertGreaterEqual(sum(counts.values()), 700, counts)
        self.assertEqual(counts["MA11"], sum(map(len, audit.LEDGER.values())))


class ContractLinkTest(AuditTest):
    """문서와 대장의 숫자가 계약에서 옵니다."""

    def test_changed_contract_values(self):
        original, master = baseline()
        for path, *pointer in (
            ("cc2", "derived", "base", "ledger.total_krw"),
            ("cc1", "derived", "base", "quality.final_leaf_accuracy"),
            ("cc2", "derived", "base", "time.makespan_hours"),
            ("cc2", "online", "slo_ms", "p95"),
            ("cc3", "derived", "base", "time.first_release_days"),
            ("cc3", "distill_cases", "1m", "base", "one_cycle_payback_months"),
            ("cc3", "derived", "base", "hitl.load"),
            ("cc3", "derived", "base", "taxonomy.affected_ratio"),
        ):
            with self.subTest(path, pointer=pointer):
                changed = changed_contract(audit.CONTRACT_FILES[path], pointer, lambda value: value * 2)
                contracts = {**original.contracts, path: changed}
                docs = {name: doc.text for name, doc in original.docs.items()}
                reference = audit.Reference(original.cc3_script, contracts, original.digests, docs, {}, {})
                found = audit.check_canonical(reference, master) + audit.check_ledger(reference, master)
                self.assertNotEqual(found, [])

    def test_no_copied_numbers_in_definitions(self):
        """정본 표와 대장을 만드는 코드의 글에 단위, 쉼표, 소수점이 붙은 숫자나 세 자리 이상의 숫자가 없습니다."""
        tree = ast.parse(read(SCRIPT))
        [ledger] = [
            node.value for node in tree.body
            if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", None) == "LEDGER"
        ]
        functions = {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef)}
        builders = [
            functions[name] for name in (
                "canonical_tables", "_overview_tables", "_tier_tables", "_cost_tables", "_online_tables",
                "_operation_tables", "_copied_tables", "_gate_rows", "_schedule_name", "_affected", "schedule",
                "ledger_values",
            )
        ]
        constants = [node.value for root in (ledger, *builders) for node in ast.walk(root)
                     if isinstance(node, ast.Constant)]
        self.assertGreater(len(constants), 400)
        copied = [
            (text, match[0]) for text in constants if isinstance(text, str) and text not in audit.SECTIONS
            for match in audit._NUMBER.finditer(audit.countable(text)) if not re.fullmatch(r"\d{1,2}", match[0])
        ]
        self.assertEqual(copied, [])
        # 남는 수는 표시 자릿수, 충격의 번호, 천을 만 건으로 바꾸는 배율입니다.
        numbers = {value for value in constants if isinstance(value, (int, float)) and not isinstance(value, bool)}
        self.assertLessEqual(numbers, {0, 1, 2, 3, 4, 10, 11, 19, 20, 1000})

    def test_every_ledger_entry_is_shown(self):
        reference, master = baseline()
        for section, entries in reference.ledger.items():
            with self.subTest(section):
                self.assertEqual([text for _, text in master.numbers[section]], [entry.text for entry in entries])


# ----------------------------------------------------------------------------------------------
# 마스터 설계서에 있어야 하는 내용
# ----------------------------------------------------------------------------------------------

REQUIRED_NUMBERS = {
    "1.1": "500만 건 / 10,000개 / 1억 원 / 5,440만 원 / 9,401만 원 / 48.4시간 / 0.8822 / 125일 / 2,217만 원 / 9개월 / 61.8%",
    "2.1": "500만 건 / 10,000개 / 1억 원 / 7,000만 원 / 3,000만 원",
    "4.1": "50,000건 / 4개 / 63.5시간 / 48.4시간",
    "4.4": "9,700만 원 / 9,850만 원 / 1억 원",
    "4.5": "599만 원 / 9,956만 원",
    "5.2": "50,000건 / 4개 / 120초 / 30초 / 3번 / 5분",
    "5.3": "1,000ms / 2,000ms / 3,000ms / 2,900ms / 300초 / 26시간",
    "6.3": "1,000건 / 0.90 / 0.92 / 1,077건",
    "7.2": "0.85 / 1,305건 / 0.36근무일 / 2.41근무일",
    "7.3": "12개월 / 533만 건",
    "7.4": "30% / 10개",
    "8.2": "4,786만 원 / 2,427만 원",
    "10.3": "18개 / 13개 / 16개 / 16개 / 36개 / 920칸",
}

RISK_GATES = {
    "R01, R05, R07, R18": "G1, G2, PG01",
    "R02, R03": "G3, G4",
    "R04, R09, R23": "G6, DR07, DR10",
    "R06, R15": "PF11, O03",
    "R11, R12, R16": "PF08, O09",
    "R08, R13, R14": "PF01, PF02, PF11",
    "R10": "PG03, O02, RB2",
    "R19, R26": "PG07, RT01, RT06",
    "R20, R21, R22": "PG15, DR09",
    "R17, R24, R25": "DR06, PG16",
}

# 10.2절의 항목마다 있어야 하는 글입니다. 무엇이 어긋나 보이는지와 어느 값을 쓰는지를 함께 봅니다.
READING_RULES = (
    ("G6", "G7", "파일럿", "PF11"),
    ("PF11", "20,000건", "50,000건", "통과 조건의 건수를 쓰고"),
    ("10,000건", "낙관에는 5,000건을 씁니다"),
    ("2.3절", "본 실행 시간을 씁니다"),
    ("16.6시간", "21.7시간", "CC2의 값을 씁니다"),
    ("CC1 15.2절", "언제나 CC3의 뜻입니다"),
    ("0.92", "PG12", "0.90", "RT03"),
    ("0.9076", "G3", "0.94와 비교합니다"),
    ("첫 출시", "W31", "상시 운영에 씁니다"),
    ("U35", "W07", "씁니다"),
    ("T5만", "CC3의 값만 쓰고"),
    ("2,614달러", "2,221달러", "G6", "씁니다"),
    ("1억 원", "더하지 않습니다"),
    ("반기", "7개월째", "반기에 한 번으로 나눈 값을 씁니다"),
    ("프로필 P1", "쓰지 않습니다"),
)


class ContentTest(AuditTest):
    def assert_words(self, text, words):
        for word in words:
            with self.subTest(word):
                self.assertIn(word, text)

    def test_required_numbers(self):
        numbers = baseline()[1].numbers
        for section, required in REQUIRED_NUMBERS.items():
            with self.subTest(section):
                missing = Counter(required.split(" / ")) - Counter(text for _, text in numbers[section])
                self.assertEqual(missing, {})

    def test_flywheel_is_a_loop(self):
        block = re.search(r"```mermaid\n(.*?)\n```", section_text("7.1"), re.S)[1]
        arrows = set(re.findall(r"^\s*(\w+) -->(?:\|[^|]*\|)? (\w+)$", block, re.M))
        self.assertEqual(len(arrows), 22)

        def reachable(start, goal):
            seen, waiting = set(), [start]
            while waiting:
                node = waiting.pop()
                following = {after for before, after in arrows if before == node} - seen
                seen |= following
                waiting += following
            return goal in seen

        self.assertTrue(reachable("LIVE", "LAB"))
        for path in (("LAB", "DIS", "CAND", "SHA", "CAN", "LIVE"), ("CAN", "BACK", "LIVE")):
            self.assertLessEqual(set(zip(path, path[1:])), arrows)

    def test_two_answers_and_decisions(self):
        paragraphs = [line for line in section_text("1.1").split("\n")[1:] if line]
        self.assertEqual([line[:6] for line in paragraphs], ["**1-1:", "**1-2:"])
        [decisions] = tables_of(section_text("1.3"))
        self.assertEqual(len(decisions), 1 + 4)
        for name, when, _, gates in decisions[1:]:
            with self.subTest(name):
                self.assertRegex(when, r"때|전|마다")
                self.assertRegex(gates, r"\b(?:G|PF|PG)\d")

    def test_readers_and_glossary(self):
        preamble = read(DOC).split("## 1. ")[0]
        self.assertIn(json.loads(read(CC1_CONTRACT))["as_of"], preamble)
        self.assertEqual([row[0] for row in tables_of(preamble)[0]], ["읽는 사람", "경영진", "아키텍트", "팀원"])
        [glossary] = tables_of(section_text("2.2"))
        self.assertEqual(len(glossary), 1 + 12)

    def test_reasons(self):
        reasons = section_text("3.1")
        self.assertEqual(re.findall(r"^\* \*\*(.+?)\*\*: ", reasons, re.M), [
            "단일 분류기", "전체 목록 직접 분류", "대형 VLM 전수 판정", "Top-Down 라우팅", "증류 단독",
            "학습 없이 공개 인코더와 판정 모델",
        ])
        self.assert_words(reasons, ("모델 하나는", "계열이 다른 두 모델이"))
        self.assertEqual(re.findall(r"^\* \*\*(\S+?)[은는] ", section_text("4.1"), re.M), ["비용", "시간", "안전"])
        self.assert_words(section_text("6.1"), ("기준 번들 `B0`", "비교할 이전 모델이 없습니다"))
        self.assert_words(section_text("6.3"), ("한 번만 판정합니다",))
        self.assert_words(section_text("6.4"), ("포인터 하나를 이전 값으로",))

    def test_unfavorable_facts(self):
        self.assert_words(section_text("4.5"), ("보수 시나리오의 여유는 599만 원뿐", "1억 원을 넘을 수 있습니다"))
        self.assert_words(section_text("3.4"), ("실제 데이터로 재기 전의 계획값",))
        self.assert_words(section_text("7.3"), ("보수에서는 월 100만 건으로는 증류 비용을 회수하지 못하고",))
        self.assert_words(section_text("2.3"), ("두 금액은 더하지 않습니다",))
        self.assert_words(section_text("8.1"), ("전수 처리 예산 1억 원과는 별개입니다",))

    def test_risks_and_gates(self):
        [risks] = tables_of(section_text("9.2"))
        self.assertEqual(risks[0], ["위험", "먼저 보이는 신호", "막는 장치", "확인하는 관문", "책임", "원래 위험"])
        self.assertEqual({row[5]: row[3] for row in risks[1:]}, RISK_GATES)
        self.assertEqual(len(risks), 1 + 10)
        self.assertLessEqual({row[4] for row in risks[1:]}, {"ML", "플랫폼", "데이터", "셀러UX", "MD"})

    def test_reading_rules(self):
        rules = re.findall(r"^\d+\. (.+)$", section_text("10.2"), re.M)
        self.assertEqual(len(rules), len(READING_RULES))
        for index, (rule, words) in enumerate(zip(rules, READING_RULES), start=1):
            with self.subTest(index):
                self.assertEqual([word for word in words if word not in rule], [])

    def test_names(self):
        text = read(DOC)
        for line in text.split("\n"):
            if "드라이런" in line:
                self.assertIn("PF11", line)
        [gates] = tables_of(section_text("9.1"))
        for row in gates[1:]:
            self.assertEqual("파일럿" in row[3], row[0] in ("G6", "G7"), row)
        self.assertNotRegex(text, r"(?<![A-Za-z0-9])(?:S0\d|P[3-9])(?![A-Za-z0-9])")

    def test_links_to_design_documents(self):
        self.assert_words(section_text("10.1"), (*audit.DESIGN_DOCS.values(), *audit.CONTRACT_FILES.values()))
        for chapter in range(3, 10):
            with self.subTest(chapter):
                self.assertRegex(section_text(str(chapter)), r"CC[123] \d+(?:\.\d+)?절")


if __name__ == "__main__":
    unittest.main()
