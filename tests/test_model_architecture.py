"""CC1 모델 계약, 설계서, 검증 스크립트를 테스트합니다.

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
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "verify_model_architecture.py"
CONTRACT = ROOT / "docs" / "contracts" / "cc1-model-contract.json"
DOC = ROOT / "docs" / "1-1-model-architecture.md"

CHECK_IDS = [f"C{number:02d}" for number in range(1, 14)]
SCENARIOS = {"optimistic": "낙관", "base": "기본", "conservative": "보수"}
TOTAL_COST = "cost.cc1_total_krw"
REMOVED = object()


def load_script():
    spec = importlib.util.spec_from_file_location("verify_model_architecture", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


verify = load_script()


# ----------------------------------------------------------------------------------------------
# 임시 사본을 만들고 돌리는 도구
# ----------------------------------------------------------------------------------------------


def read_contract():
    return json.loads(CONTRACT.read_text(encoding="utf-8"))


def read_doc():
    return DOC.read_text(encoding="utf-8")


def changed_contract(changes):
    """JSON Pointer가 가리키는 값을 바꾼 계약입니다. REMOVED는 지우고, 함수는 지금 값에 적용합니다."""
    contract = read_contract()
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


def changed_sensitivity(name, **fields):
    """민감도 항목 하나의 필드를 바꾼 계약입니다."""
    contract = read_contract()
    [item] = [item for item in contract["sensitivity"] if item["id"] == name]
    item.update(fields)
    return contract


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
def copies(contract=None, doc=None):
    """임시 사본을 만들고 그 경로를 명령줄 인자로 돌려줍니다. 주지 않은 쪽은 지금 파일 그대로입니다."""
    if contract is None:
        contract = read_contract()
    if not isinstance(contract, str):
        contract = json.dumps(contract, ensure_ascii=False)
    with tempfile.TemporaryDirectory() as folder:
        contract_path, doc_path = Path(folder, "contract.json"), Path(folder, "design.md")
        contract_path.write_text(contract, encoding="utf-8")
        doc_path.write_text(read_doc() if doc is None else doc, encoding="utf-8")
        yield ["--contract", str(contract_path), "--doc", str(doc_path)]


def run_script(*arguments, cwd=ROOT):
    """검증 스크립트를 새 프로세스로 돌립니다."""
    command = [sys.executable, str(SCRIPT), *arguments]
    return subprocess.run(command, cwd=cwd, capture_output=True, encoding="utf-8")


def run_copies(contract=None, doc=None, *options):
    with copies(contract, doc) as arguments:
        return run_script(*arguments, *options)


def check_copies(contract=None, doc=None):
    """이 프로세스에서 명령줄 진입점을 부르고, 검사 ID마다 결과를 돌려줍니다."""
    output = io.StringIO()
    with copies(contract, doc) as arguments, contextlib.redirect_stdout(output):
        verify.main([*arguments, "--json"])
    return {check["id"]: check for check in json.loads(output.getvalue())["checks"]}


def statuses(result):
    """검사 결과 13줄에서 읽은 검사 ID별 PASS, FAIL, SKIP입니다."""
    return {line.split()[1]: line.split()[0] for line in result.stdout.splitlines()[:13]}


# ----------------------------------------------------------------------------------------------
# 실패 주입
# ----------------------------------------------------------------------------------------------


class FailureInjectionTest(unittest.TestCase):
    """실패 주입 F01부터 F21까지입니다. 변경을 하나 넣은 사본을 명령줄로 돌립니다."""

    def assert_fails(self, check_id, contract=None, doc=None):
        result = run_copies(contract, doc)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertRegex(result.stdout, f"(?m)^FAIL {check_id} ")

    def assert_contract_fails(self, check_id, changes):
        self.assert_fails(check_id, contract=changed_contract(changes))

    def assert_not_started(self, result):
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertTrue(result.stderr.strip())

    def test_f01_shares_add_up_to_more_than_one(self):
        self.assert_contract_fails("C03", {"/parameters/route.t2_accept/base": 0.80})

    def test_f02_negative_share(self):
        self.assert_contract_fails(
            "C03", {"/parameters/route.t4_accept/base": -0.01, "/parameters/route.t3_accept/base": 0.22}
        )

    def test_f03_recall_below_final_accuracy(self):
        self.assert_contract_fails("C04", {"/parameters/quality.recall_at_k/base": 0.85})

    def test_f04_first_reading_above_final_accuracy(self):
        self.assert_contract_fails("C04", {"/parameters/quality.t1_top1/base": 0.95})

    def test_f05_total_cost_over_the_cap(self):
        self.assert_contract_fails("C08", {"/parameters/price.arbiter_input_per_mtok/base": 10})

    def test_f06_cap_and_reserve_differ_from_the_budget(self):
        self.assert_contract_fails("C08", {"/budget/cc2_reserved_krw": 40_000_000})

    def test_f07_missing_evidence(self):
        self.assert_contract_fails("C02", {"/evidence/V02": REMOVED})

    def test_f08_token_parts_differ_from_the_limit(self):
        self.assert_contract_fails("C05", {"/tiers/T2/input_budget_tokens/candidates": 3000})

    def test_f09_second_reader_from_the_same_family(self):
        self.assert_contract_fails("C06", {"/tiers/T2/primary/family": "qwen"})

    def test_f10_wrong_derived_total(self):
        self.assert_contract_fails("C07", {f"/derived/base/{TOTAL_COST}": lambda total: total + 1000})

    def test_f11_entry_above_the_limit(self):
        self.assert_contract_fails("C09", {"/tiers/T4/max_entry_ratio": 0.10})

    def test_f12_missing_scenario_value(self):
        self.assert_contract_fails("C01", {"/parameters/fx.usd_krw/base": REMOVED})

    def test_f13_wrong_cap_flag(self):
        self.assert_fails("C10", contract=changed_sensitivity("S10", within_cc1_cap=True))

    def test_f14_wrong_number_in_the_ledger(self):
        self.assert_fails("C11", doc=changed_doc("| `fx.usd_krw` |", ("1,450", "1,300")))

    def test_f15_renamed_section(self):
        self.assert_fails("C12", doc=changed_doc("## 10. 엣지 케이스", "## 10. 기타"))

    def test_f16_missing_edge_case(self):
        self.assert_fails("C12", doc=changed_doc("| X07 |"))

    def test_f17_em_dash(self):
        self.assert_fails("C13", doc=doc_with("후보를 줄입니다 \u2014 비용 때문입니다."))

    def test_f18_plain_ending(self):
        self.assert_fails("C13", doc=doc_with("이 구조는 충분하다."))

    def test_f19_amount_without_evidence(self):
        self.assert_fails("C13", doc=doc_with("비용은 300만 원입니다."))

    def test_f20_broken_json(self):
        self.assert_not_started(run_copies(contract="{"))

    def test_f21_missing_contract(self):
        self.assert_not_started(run_script("--contract", str(ROOT / "docs" / "no-such-contract.json")))

    def test_other_unreadable_inputs(self):
        self.assert_not_started(run_copies(contract="[]"))
        self.assert_not_started(run_script("--contract", str(ROOT)))
        self.assert_not_started(run_script("--doc", str(ROOT / "docs" / "no-such-document.md")))


class ConditionTest(unittest.TestCase):
    """검사마다 통과 조건을 하나씩 어깁니다. 사전의 키는 그 검사가 내야 하는 이유입니다."""

    def assert_reason(self, check_id, reason, contract=None, doc=None):
        with self.subTest(reason):
            check = check_copies(contract, doc)[check_id]
            self.assertEqual(check["status"], "FAIL")
            self.assertIn(reason, "\n".join(check["messages"]))

    def assert_contract_reasons(self, check_id, cases):
        for reason, changes in cases.items():
            self.assert_reason(check_id, reason, contract=changed_contract(changes))

    def assert_doc_reasons(self, check_id, cases):
        for reason, edit in cases.items():
            self.assert_reason(check_id, reason, doc=changed_doc(*edit))

    def test_c01_schema(self):
        self.assert_contract_reasons("C01", {
            "최상위: 빠진 키 capacity": {"/capacity": REMOVED},
            "최상위: 정하지 않은 키 notes": {"/notes": "메모"},
            "tiers: 빠진 키 T5": {"/tiers/T5": REMOVED},
            "gates: 정하지 않은 키 G8": {"/gates/G8": {}},
            "sensitivity: ID가": {"/sensitivity": lambda items: items[::-1]},
            "parameters: 빠진 키 train.runs": {"/parameters/train.runs": REMOVED},
            "parameters: 정하지 않은 키 train.hours": {"/parameters/train.hours": {}},
            "fx.usd_krw: 빠진 키 evidence": {"/parameters/fx.usd_krw/evidence": REMOVED},
            "fx.usd_krw: 정하지 않은 키 note": {"/parameters/fx.usd_krw/note": ""},
            "fx.usd_krw: 단위가": {"/parameters/fx.usd_krw/unit": "USD/KRW"},
            "fx.usd_krw: base 값 '1450'": {"/parameters/fx.usd_krw/base": "1450"},
            "fx.usd_krw: base 값 nan": {"/parameters/fx.usd_krw/base": math.nan},
            "fx.usd_krw: base 값 True": {"/parameters/fx.usd_krw/base": True},
            "이유 코드 15개가": {"/output_record/reason_codes/enum": lambda codes: codes[::-1]},
        })

    def test_c02_evidence(self):
        self.assert_contract_reasons("C02", {
            "fx.usd_krw: 근거가 없습니다": {"/parameters/fx.usd_krw/evidence": []},
            "fx.usd_krw: 근거 V99가": {"/parameters/fx.usd_krw/evidence": ["V99"]},
            "evidence: 정하지 않은 키 V33": {"/evidence/V33": {}},
            "evidence.V01: 빠진 키 checked_on": {"/evidence/V01/checked_on": REMOVED},
            "evidence.V01: kind가": {"/evidence/V01/kind": "assumption"},
            "evidence.V01: claim이": {"/evidence/V01/claim": " "},
            "evidence.V01: sources가": {"/evidence/V01/sources": []},
            "evidence.V01: sources에": {"/evidence/V01/sources": ["http://example.com"]},
            "evidence.V01: checked_on이": {"/evidence/V01/checked_on": "2026-13-01"},
            "evidence.A01: 빠진 키 basis": {"/evidence/A01/basis": REMOVED},
            "evidence.A01: basis가": {"/evidence/A01/basis": ""},
        })

    def test_c03_routing(self):
        self.assert_contract_reasons("C03", {
            "낙관: 승인 비율과 기권 비율의 합": {"/parameters/route.t5_abstain/optimistic": 0.021},
            "보수: route.t2_accept 1.01": {
                "/parameters/route.t2_accept/conservative": 1.01,
                "/parameters/route.t3_accept/conservative": -0.14,
            },
        })

    def test_c04_accuracy(self):
        self.assert_contract_reasons("C04", {
            "quality.recall_at_k 1.0100이 상한": {"/parameters/quality.recall_at_k/optimistic": 1.01},
            "quality.t3_precision 0.9500이 quality.t2_precision": {
                "/parameters/quality.t3_precision/base": 0.95,
            },
            "quality.t4_precision 0.8500이 quality.t3_precision": {
                "/parameters/quality.t4_precision/base": 0.85,
            },
            "quality.t5_best_guess 0.7500이 quality.t4_precision": {
                "/parameters/quality.t5_best_guess/base": 0.75,
            },
            "보수: T2 정밀도 0.93이 바닥값 0.94": {"/acceptance/floors/T2": 0.94},
            "보수: T3 정밀도 0.76이 바닥값 0.77": {"/acceptance/floors/T3": 0.77},
            "보수: T4 정밀도 0.6이 바닥값 0.61": {"/acceptance/floors/T4": 0.61},
            "최종 정확도가 낙관, 기본, 보수 순서로": {
                "/parameters/quality.t2_precision/conservative": 0.99,
                "/parameters/quality.t3_precision/conservative": 0.93,
            },
        })

    def test_c05_limits(self):
        self.assert_contract_reasons("C05", {
            "T4 구성 토큰 합": {"/tiers/T4/max_input_tokens": 8331},
            "T2 대표 이미지 토큰": {"/tiers/T2/image_limits/max_tokens_per_image": 1000},
            "T3 상세 타일 토큰": {"/tiers/T3/image_limits/max_tiles": 9},
            "교사 구성 토큰 합": {"/training/teacher_max_input_tokens": 5000},
            "하드 네거티브 비율 합": {"/training/hard_negative_mix/sibling": 0.5},
            "기본 라벨 풀 합": {"/training/label_pool/per_leaf": 81},
            "기본 정답 분할 합": {"/training/gold_split/test": 4000},
            "T3 타일 상한 8보다": {"/parameters/t3.tiles_per_product/conservative": 9},
            "T4 OCR 타일 상한 7보다": {"/tiers/T4/ocr/max_tiles": 7},
            "T4 출력 상한 1,200보다": {"/parameters/t4.output_tokens_per_call/conservative": 1201},
        })

    def test_c06_families(self):
        self.assert_contract_reasons("C06", {
            "기본 조합의 T1, T2, T4 계열이": {"/tiers/T4/primary/family": "google"},
            "예비 조합의 T1, T2, T4 계열이": {"/tiers/T4/fallback/family": "openai"},
            "T1 기본 모델의 계열": {"/tiers/T1/primary/family": "alibaba"},
            "T3의 primary가": {"/tiers/T3/primary/model": "gemini-decision-1"},
            "T3의 fallback가": {"/tiers/T3/fallback": None},
            "T4의 계열 openai가 중재 교사": {"/training/adjudicator/family": "openai"},
        })
        for role in ("teachers/0", "teachers/1", "adjudicator"):
            contract = changed_contract({f"/training/{role}/family": "google"})
            self.assert_reason("C06", "T2의 계열 google가 교사나", contract=contract)

    def test_c07_derived(self):
        self.assert_contract_reasons("C07", {
            "derived: 빠진 키 units": {"/derived/units": REMOVED},
            "derived.units가": {"/derived/units/t1.cost_usd": "KRW"},
            "derived.base: 빠진 키 t1.cost_usd": {"/derived/base/t1.cost_usd": REMOVED},
            "derived.base: 정하지 않은 키 t5.cost_usd": {"/derived/base/t5.cost_usd": 0},
            "derived.base[route.t3_entry]": {"/derived/base/route.t3_entry": 0.2602},
            "derived.breakeven: 정하지 않은 키 worst": {"/derived/breakeven/worst": {}},
            "derived.breakeven.base[tiles_per_product]": {
                "/derived/breakeven/base/tiles_per_product": 57.1,
            },
            "derived.breakeven.base[t4_entry_ratio]": {"/derived/breakeven/base/t4_entry_ratio": 0.3},
            "derived.breakeven.conservative[t4_entry_ratio]": {
                "/derived/breakeven/conservative/t4_entry_ratio": None,
            },
        })

    def test_c08_budget(self):
        self.assert_contract_reasons("C08", {
            "보수: 총비용 70,061,607원이 CC1 상한": {
                "/parameters/human.review_queue_items/conservative": 19_000,
            },
            "총비용이 낙관, 기본, 보수 순서로": {"/parameters/human.review_queue_items/optimistic": 200_000},
            "추론, 학습, 사람 배분의 합이": {"/budget/guideline_krw/human": 18_000_000},
            "보수: 추론 비용": {
                "/budget/guideline_krw/inference": 31_000_000, "/budget/guideline_krw/training": 22_000_000,
            },
            "보수: 학습 비용": {
                "/budget/guideline_krw/training": 19_000_000, "/budget/guideline_krw/inference": 34_000_000,
            },
            "보수: 사람 비용": {
                "/budget/guideline_krw/human": 15_000_000, "/budget/guideline_krw/inference": 34_000_000,
            },
            "G6의 기준": {"/gates/G6/threshold": 3984},
            "G7의 기준": {"/gates/G7/threshold": 20},
        })

    def test_c09_entry_limits(self):
        self.assert_contract_reasons("C09", {
            "보수: T3 진입 비율 0.3800이 상한 0.37": {"/tiers/T3/max_entry_ratio": 0.37},
        })

    def test_c10_sensitivity(self):
        for reason, fields in {
            "S01: 총비용": {"expected_total_krw": 48_068_786},
            "S01: within_total_budget가": {"within_total_budget": False},
            "S01: label이": {"label": ""},
            "KeyError": {"overrides": {"/parameters/no.such.id/base": 1}},
        }.items():
            self.assert_reason("C10", reason, contract=changed_sensitivity("S01", **fields))

    def test_c11_document_numbers(self):
        self.assert_doc_reasons("C11", {
            "fx.usd_krw의 낙관": ("| `fx.usd_krw` |", ("1,400", "1,401")),
            "route.t3_entry의 보수": ("| `route.t3_entry` |", ("0.3800", "0.3801")),
            "human.gold_items 행이 0번": ("| `human.gold_items` |",),
            "human.gold_items 행이 2번": ("| `human.gold_items` |", "{line}", "{line}"),
            "cost.training_krw의 기본": ("| `cost.training_krw` | 학습", ("11,197,198", "11,197,199")),
            "S01의 총비용(KRW)": ("| S01 |", ("48,068,786", "48,068,787")),
            "S10의 CC1 상한": ("| S10 |", ("초과", "이내")),
            "G6의 기준": ("| G6 |", ("3,985달러", "3,984달러")),
        })
        self.assert_contract_reasons("C11", {"G1의 기준": {"/gates/G1/threshold": 0.9}})
        renamed = read_doc().replace("| ID | 단위 | 낙관 |", "| ID | 단위 | 최선 |")
        self.assert_reason("C11", "표에 낙관, 기본, 보수 열이 없습니다", doc=renamed)

    def test_c12_document_structure(self):
        self.assert_doc_reasons("C12", {
            "H1 제목이": ("# 1-1 ", "# 1-1 모델 설계서"),
            "빠진 제목 ['10. 엣지 케이스']": ("## 10. ", "## 10. 기타"),
            "정하지 않은 제목 ['17. 덧붙임']": ("## 16. ", "## 17. 덧붙임", "", "{line}"),
            "D15 행이 0번": ("| D15 |",),
            "X07 행이 2번": ("| X07 |", "{line}", "{line}"),
            "X07: 코드가": ("| X07 |", ("`bundle`", "`bundles`")),
        })
        first, second = "## 12. 예산과 처리 시간", "## 13. 민감도와 운영 한도"
        swapped = read_doc().replace(first, "## 자리").replace(second, first).replace("## 자리", second)
        self.assert_reason("C12", "H2 제목이 정한 목록이나 순서와", doc=swapped)

    def test_c13_document_format(self):
        table = "| 항목 | 근거 |\n| -- | -- |\n"
        for reason, paragraph in (
            ("U+00B7", "상품명\u00b7이미지를 읽습니다."),
            ("AI 표기가", "Co-Authored-By: someone"),
            ("AI 표기가", "Generated with a tool"),
            ("AI 표기가", "\U0001f916 표시입니다."),
            ("AI 표기가", "AI 생성 문서입니다."),
            ("AI 표기가", "AI-generated 문서입니다."),
            ("'Linear'이 있습니다", "Linear에서 확인합니다."),
            ("'댓글'이 있습니다", "댓글에 있습니다."),
            ("'부록'이 있습니다", "부록에 있습니다."),
            ("근거가 없습니다", "정확도는 90%입니다."),
            ("근거가 없습니다", "단가는 3달러입니다(V99)."),
            ("근거가 없습니다", "* 약 1억 원입니다.\n* 근거는 다른 항목에 있습니다(계산)."),
            ("근거가 없습니다", "```코드``` 뒤의 300만 원입니다."),
            ("문단에 물결표가", "10~20자와 30~40자를 봅니다."),
            ("한 칸에 물결표가", f"{table}| 1~2장과 3~4장 | 규칙 |"),
            ("표에 근거 열이", "| 항목 | 값 |\n| -- | -- |\n| 상품 | 1 |"),
            ("근거 칸이 비어 있거나", f"{table}| 상품 | |"),
            ("근거 칸이 비어 있거나", f"{table}| 상품 |"),
            ("존댓말이 아닌", f"{table}| 이 구조는 충분하다. | 규칙 |"),
        ):
            self.assert_reason("C13", reason, doc=doc_with(paragraph))
        self.assert_doc_reasons("C13", {
            "V14: 근거 칸이 계약의": ("| V14 |", ("2026-12-31]", "2026-12-30]")),
            "A16: 근거 칸이 계약의": ("| A16 |", ("[Conservative Bound / ", "[")),
        })
        self.assert_contract_reasons("C13", {"U+2014": {"/evidence/A01/claim": "환율 \u2014 가정"}})

    def test_c13_covers_the_python_files(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "test_file.py")
            path.write_text("# 첫 줄\n# \u00b7\n", encoding="utf-8")
            with mock.patch.object(verify, "TEST_FILE", path):
                self.assert_reason("C13", "테스트 2행에 U+00B7")

    def test_boundary_values_pass(self):
        """조건에 딱 맞는 값은 통과합니다."""
        for check_id, changes in (
            ("C03", {
                "/parameters/route.t2_accept/base": 1,
                "/parameters/route.t3_accept/base": 0,
                "/parameters/route.t4_accept/base": 0,
                "/parameters/route.t5_abstain/base": 0,
            }),
            ("C04", {"/acceptance/floors": {"T2": 0.93, "T3": 0.76, "T4": 0.6}}),
            ("C07", {"/derived/base/route.t3_entry": 0.26009}),
            ("C09", {"/tiers/T3/max_entry_ratio": 0.38}),
        ):
            with self.subTest(check_id):
                self.assertEqual(check_copies(changed_contract(changes))[check_id]["status"], "PASS")

    def test_well_formed_paragraphs_pass(self):
        """C13은 근거가 있는 금액, 물결표 하나, 코드 블록 안의 글을 막지 않습니다."""
        for paragraph in (
            "비용은 300만 원입니다(계산).",
            "비용은 300만 원입니다(A16).",
            f"`{TOTAL_COST}`는 45,151,536원입니다.",
            "글자 수는 10~20자입니다.",
            "```text\n이 구조는 충분하다. 300만 원, 1~2장, 3~4장\n```",
            "| 비용 | 근거 |\n| -- | -- |\n| 300만 원 | V01 |",
        ):
            with self.subTest(paragraph):
                check = check_copies(doc=doc_with(paragraph))["C13"]
                self.assertEqual((check["status"], check["messages"]), ("PASS", []))


# ----------------------------------------------------------------------------------------------
# 명령줄 동작
# ----------------------------------------------------------------------------------------------


class CommandLineTest(unittest.TestCase):
    """정상 입력, 출력 형식, 예외와 C01 실패의 처리입니다."""

    def test_current_files_pass(self):
        result = run_script()
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        self.assertEqual(statuses(result), dict.fromkeys(CHECK_IDS, "PASS"))
        lines = result.stdout.splitlines()
        self.assertEqual(lines[0], "PASS C01 계약 스키마")
        self.assertEqual(lines[-1], "결과: 13개 중 13개 통과")

        contract = read_contract()
        for scenario, label in SCENARIOS.items():
            derived = contract["derived"][scenario]
            [line] = [line for line in lines if line.startswith(f"  {label}: ")]
            self.assertIn(f"{derived[TOTAL_COST]:,.0f}원", line)
            self.assertIn(f"{derived['quality.final_leaf_accuracy']:.4f}", line)
            self.assertIn(f"{derived['time.full_run_hours']:.2f}시간", line)
        for item in contract["sensitivity"]:
            [line] = [line for line in lines if line.startswith(f"  {item['id']} ")]
            self.assertIn(f"{item['expected_total_krw']:,.0f}원", line)

    def test_same_result_from_another_folder(self):
        with tempfile.TemporaryDirectory() as folder:
            elsewhere = run_script(cwd=folder)
        self.assertEqual((elsewhere.returncode, elsewhere.stdout), (0, run_script().stdout))

    def test_json_output(self):
        for contract, returncode, failed in (
            (None, 0, []),
            (changed_contract({"/parameters/route.t2_accept/base": 0.80}), 1, ["C03"]),
        ):
            with self.subTest(failed):
                result = run_copies(contract, None, "--json")
                report = json.loads(result.stdout)
                self.assertEqual((result.returncode, result.stderr), (returncode, ""))
                self.assertEqual(list(report), ["ok", "checks"])
                self.assertIs(report["ok"], returncode == 0)
                self.assertEqual([check["id"] for check in report["checks"]], CHECK_IDS)
                for check in report["checks"]:
                    self.assertEqual(list(check), ["id", "name", "status", "messages"])
                    self.assertIs(bool(check["messages"]), check["status"] != "PASS")
                    self.assertTrue(all(isinstance(message, str) for message in check["messages"]))
                for check_id in failed:
                    self.assertEqual(report["checks"][CHECK_IDS.index(check_id)]["status"], "FAIL")

    def test_failed_line_shows_up_to_three_reasons(self):
        names = ["fx.usd_krw", "run.reprocess_factor", "run.cap_fill_ratio", "route.t2_accept"]
        reasons = [f"{name}: 근거가 없습니다" for name in names]
        for count, ending in ((3, ""), (4, " / 그 밖에 1건")):
            with self.subTest(count):
                changes = {f"/parameters/{name}/evidence": [] for name in names[:count]}
                lines = run_copies(changed_contract(changes)).stdout.splitlines()
                self.assertEqual(lines[1], f"FAIL C02 근거 참조: {' / '.join(reasons[:3])}{ending}")

    def test_schema_failure_skips_the_other_checks(self):
        result = run_copies(changed_contract({"/budget": REMOVED}))
        self.assertEqual(result.returncode, 1)
        self.assertEqual(statuses(result), {**dict.fromkeys(CHECK_IDS, "SKIP"), "C01": "FAIL"})
        self.assertEqual(result.stdout.splitlines()[-1], "결과: 13개 중 0개 통과")

    def test_missing_model_fails_only_the_family_check(self):
        result = run_copies(changed_contract({"/tiers/T2/primary": None}))
        self.assertEqual(result.returncode, 1)
        self.assertEqual(statuses(result), {**dict.fromkeys(CHECK_IDS, "PASS"), "C06": "FAIL"})

    def test_exception_does_not_stop_the_other_checks(self):
        result = run_copies(changed_contract({"/tiers/T2/max_input_tokens": REMOVED}))
        self.assertEqual((result.returncode, result.stderr), (1, ""))
        raised = re.findall(r"(?m)^FAIL (C\d\d) .*KeyError", result.stdout)
        self.assertEqual(raised, ["C04", "C05", "C07", "C08", "C09", "C10"])
        passed = [check_id for check_id, status in statuses(result).items() if status == "PASS"]
        self.assertEqual(passed, ["C01", "C02", "C03", "C06", "C11", "C12", "C13"])
        self.assertEqual(result.stdout.splitlines()[-1], "결과: 13개 중 7개 통과")


# ----------------------------------------------------------------------------------------------
# 비용 모델과 지표 함수
# ----------------------------------------------------------------------------------------------


class ModelTest(unittest.TestCase):
    """비용 모델의 성질입니다."""

    def total(self, scenario, overrides):
        return verify.derive(verify.with_overrides(read_contract(), overrides), scenario)[TOTAL_COST]

    def test_breakeven_meets_the_cap(self):
        """손익분기 값을 넣으면 총비용이 CC1 상한과 같습니다."""
        contract = read_contract()
        cap = contract["budget"]["cc1_cap_krw"]
        for scenario in SCENARIOS:
            with self.subTest(scenario):
                point = verify.breakeven(contract, scenario)
                tiles = {f"/parameters/t3.tiles_per_product/{scenario}": point["tiles_per_product"]}
                self.assertAlmostEqual(self.total(scenario, tiles), cap, delta=1)

                # T4 진입 비율은 T3의 승인을 T4로 옮겨 늘립니다. None이면 모두 옮겨도 상한 안입니다.
                t3_entry = 1 - contract["parameters"]["route.t2_accept"][scenario]
                t4_entry = point["t4_entry_ratio"]
                moved = {f"/parameters/route.t3_accept/{scenario}": t3_entry - (t4_entry or t3_entry)}
                if t4_entry is None:
                    self.assertLess(self.total(scenario, moved), cap)
                else:
                    self.assertAlmostEqual(self.total(scenario, moved), cap, delta=1)

    def test_overrides_do_not_change_the_contract(self):
        contract = read_contract()
        changed = verify.with_overrides(contract, {"/parameters/fx.usd_krw/base": 1})
        self.assertEqual(changed["parameters"]["fx.usd_krw"]["base"], 1)
        self.assertEqual(contract, read_contract())


class MetricTest(unittest.TestCase):
    """설계서 11.4절의 계산 예와 지표 함수의 경계입니다."""

    PARENT = {"A": None, "A1": "A", "a": "A1", "b": "A1", "c": "A", "B": None, "B1": "B", "d": "B1", "e": "B"}
    ROWS = [("a", "a"), ("a", "b"), ("c", "a"), ("d", "d"), ("e", "c")]

    def assert_close(self, found, expected):
        self.assertAlmostEqual(found, expected, delta=1e-6)

    def test_example_1_hierarchy_calibration_and_coverage(self):
        hierarchical = verify.hierarchical_prf(self.ROWS, self.PARENT)
        self.assert_close(hierarchical["precision"], 0.642857)
        self.assert_close(hierarchical["recall"], 0.692308)
        self.assert_close(hierarchical["f1"], 0.666667)
        self.assert_close(verify.lca_f1(self.ROWS, self.PARENT), 0.646667)
        self.assert_close(verify.leaf_f1(self.ROWS)["micro"], 0.4)
        self.assert_close(verify.leaf_f1(self.ROWS)["macro"], 0.375)

        confidences = [0.95, 0.65, 0.55, 0.85, 0.35]
        correct = [gold == predicted for gold, predicted in self.ROWS]
        self.assert_close(verify.expected_calibration_error(confidences, correct), 0.35)
        curve = verify.coverage_accuracy(confidences, correct)
        expected = [(0.2, 1.0), (0.4, 1.0), (0.6, 0.666667), (0.8, 0.5), (1.0, 0.4)]
        self.assertEqual(len(curve), len(expected))
        for point, expected_point in zip(curve, expected):
            self.assert_close(point[0], expected_point[0])
            self.assert_close(point[1], expected_point[1])

    def test_example_2_thresholds(self):
        scores = [0.95] * 200 + [0.80] * 100 + [0.60] * 100
        correct = [True] * 196 + [False] * 4 + [True] * 85 + [False] * 15 + [True] * 50 + [False] * 50
        for floor, threshold, bound in ((0.92, 0.81, 0.954820), (0.90, 0.61, 0.908451)):
            self.assertEqual(verify.select_threshold(scores, correct, floor), threshold)
            accepted = [hit for score, hit in zip(scores, correct) if score >= threshold]
            self.assert_close(verify.clopper_pearson_lower(sum(accepted), len(accepted)), bound)
        self.assertIsNone(verify.select_threshold(scores, correct, 0.99))
        self.assertIsNone(verify.select_threshold([], [], 0.55))

    def test_example_3_recall_with_any_container(self):
        candidates = [["L3", "L2", "L1"], ["a", "c"], ["c", "a", "b"], ["d"], []]
        allowed = [["L1", "L2"], ["ab"], ["b"], ["d", "e"], ["d"]]
        for golds in (
            [{"L1", "L2"}, "ab", ["b"], ("d", "e"), "d"],
            allowed,
            [tuple(leaves) for leaves in allowed],
            [set(leaves) for leaves in allowed],
        ):
            for k, expected in ((1, 0.2), (2, 0.4), (3, 0.6)):
                with self.subTest(golds=golds, k=k):
                    self.assert_close(verify.recall_at_k(candidates, golds, k), expected)

    def test_clopper_pearson_boundaries(self):
        self.assertEqual(verify.clopper_pearson_lower(0, 10), 0.0)
        self.assert_close(verify.clopper_pearson_lower(10, 10), 0.741134)

    def test_clopper_pearson_is_the_exact_binomial_bound(self):
        """참 비율이 하한과 같으면, 관측만큼 성공할 확률이 1 - 신뢰수준입니다."""
        cases = ((1, 10, 0.95), (7, 20, 0.9), (196, 200, 0.95), (281, 300, 0.95))
        for successes, trials, confidence in cases:
            with self.subTest(successes=successes, trials=trials):
                rate = verify.clopper_pearson_lower(successes, trials, confidence)
                tail = math.fsum(
                    math.comb(trials, count) * rate**count * (1 - rate) ** (trials - count)
                    for count in range(successes, trials + 1)
                )
                self.assertAlmostEqual(tail, 1 - confidence, delta=1e-9)

    def test_full_confidence_shares_the_last_bin(self):
        self.assert_close(verify.expected_calibration_error([1.0, 0.95], [False, True]), 0.475)

    def test_equal_confidences_become_one_point(self):
        curve = verify.coverage_accuracy([0.8, 0.9, 0.1, 0.8], [False, True, False, True])
        self.assertEqual(curve, [(0.25, 1.0), (0.75, 2 / 3), (1.0, 0.5)])

    def test_unusable_samples_are_rejected(self):
        """빈 표본이나 짝이 맞지 않는 입력으로는 값을 내지 않습니다."""
        for name, arguments in (
            ("hierarchical_prf", ([], self.PARENT)),
            ("hierarchical_prf", ([("a", "없는 노드")], self.PARENT)),
            ("lca_f1", ([], self.PARENT)),
            ("leaf_f1", ([],)),
            ("recall_at_k", ([], [], 1)),
            ("recall_at_k", ([["a"]], ["a", "b"], 1)),
            ("recall_at_k", ([["a"]], ["a"], 0)),
            ("expected_calibration_error", ([], [])),
            ("expected_calibration_error", ([1.2], [True])),
            ("clopper_pearson_lower", (11, 10)),
        ):
            with self.subTest(name, arguments=arguments), self.assertRaises(ValueError):
                getattr(verify, name)(*arguments)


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
