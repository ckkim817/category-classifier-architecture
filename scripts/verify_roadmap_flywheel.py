#!/usr/bin/env python3
"""CC3 로드맵 계약과 설계서를 CC1, CC2 계약과 함께 검증합니다.

배포 단계와 관문, 실험의 표본 수, 검수 큐, 라벨의 경계, 증류의 회수 기간, 택소노미 재판정, 드리프트 문턱을 CC1과
CC2의 계약에서부터 다시 계산해 계약(JSON)과 견줍니다. 설계서(Markdown)의 수치, 구성, 형식이 계약과 맞는지도
확인합니다. 표준 라이브러리만 쓰고 네트워크에 접속하지 않습니다.

사용법:
    python3 scripts/verify_roadmap_flywheel.py [--contract PATH] [--cc1-contract PATH] [--cc2-contract PATH]
                                               [--doc PATH] [--json]

종료 코드:
    0  검사 16개를 모두 통과했습니다.
    1  실패한 검사가 있습니다.
    2  파일이 없거나 UTF-8이 아니거나 계약이 JSON 객체가 아닙니다. 이유는 표준 오류에 씁니다.

공개 함수는 설계서의 규칙을 구현한 것이고, 운영 코드와 CKD-38에서 불러 쓸 수 있습니다. 인자가 정의역을 벗어나면
ValueError를 냅니다.
"""

from __future__ import annotations

import argparse
import functools
import hashlib
import importlib.util
import json
import math
import re
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path
from statistics import NormalDist
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONTRACT = ROOT / "docs" / "contracts" / "cc3-roadmap-contract.json"
DEFAULT_CC1_CONTRACT = ROOT / "docs" / "contracts" / "cc1-model-contract.json"
DEFAULT_CC2_CONTRACT = ROOT / "docs" / "contracts" / "cc2-pipeline-contract.json"
DEFAULT_DOC = ROOT / "docs" / "1-2-evolution-deployment-roadmap.md"
TEST_FILE = ROOT / "tests" / "test_roadmap_flywheel.py"


def _load_cc2_script():
    path = Path(__file__).resolve().with_name("verify_pipeline_budget.py")
    spec = importlib.util.spec_from_file_location("verify_pipeline_budget", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


CC2 = _load_cc2_script()
CC1 = CC2.CC1  # CC2 스크립트가 불러온 CC1 스크립트입니다.
clopper_pearson_lower = CC1.clopper_pearson_lower
in_experiment = CC2.in_experiment
parse_document = CC1.parse_document


# ----------------------------------------------------------------------------------------------
# 계약과 설계서가 지켜야 하는 목록
# ----------------------------------------------------------------------------------------------

_numbered = CC2._numbered
SCENARIOS = CC2.SCENARIOS

TOP_LEVEL_KEYS = (
    "schema_version", "contract_id", "issue", "as_of", "depends_on", "frozen_files", "parameters", "phases",
    "ramp", "observe_days_after_active", "short_ramps", "ramp_by_scope", "experiment", "gates", "kpis",
    "triggers", "hitl", "label_policy", "seller", "distill", "taxonomy", "drift", "records", "evidence",
    "derived", "experiment_cases", "regression_cases", "distill_cases", "queue_cases", "taxonomy_cases",
    "stress",
)
IDENTITY = {
    "schema_version": "1.0.0",
    "contract_id": "cc3-roadmap-contract",
    "issue": "CKD-37",
    "as_of": "2026-12-31",
}
FROZEN_FILES = (
    "docs/1-1-model-architecture.md",
    "docs/contracts/cc1-model-contract.json",
    "scripts/verify_model_architecture.py",
    "tests/test_model_architecture.py",
    "docs/1-1-production-pipeline-cost.md",
    "docs/contracts/cc2-pipeline-contract.json",
    "scripts/verify_pipeline_budget.py",
    "tests/test_pipeline_budget.py",
)
PHASE_IDS = ("PH0", "PH1", "PH2", "PH3", "PH4", "PH5")
GATE_IDS = _numbered("PG", 17)
KPI_IDS = _numbered("KP", 8)
TRIGGER_IDS = _numbered("RT", 8)
LABEL_IDS = _numbered("LB", 9)
REGISTRATION_IDS = _numbered("RG", 7)
CHANGE_IDS = _numbered("TX", 4)
DETECTOR_IDS = _numbered("DR", 10)
ACTION_IDS = ("TR1", "TR2", "TR3", "TR4", "TR5", "TR6")
QUEUE_IDS = _numbered("QC", 12)
STRESS_IDS = _numbered("Z", 30, first=21)
EVIDENCE_IDS = _numbered("V", 219, first=201) + _numbered("A", 213, first=201)
LIFECYCLE_IDS = ("NL0", "NL1", "NL2", "NL3")
POLICY_IDS = ("AP1", "AP2", "AP3", "AP4", "AP5")

RECORDS = ("feedback_event", "category_assignment")
RECORD_TYPES = ("string", "integer", "number", "boolean", "array", "object")

PARAMETER_FIELDS = CC2.PARAMETER_FIELDS
PARAMETER_UNITS = {
    "hitl.hours_per_day": "hour/workday",
    "hitl.utilization": "ratio",
    "hitl.workdays_per_week": "day",
    "hitl.double_review_ratio": "ratio",
    "hitl.probe_ratio": "ratio",
    "hitl.random_audit_per_week": "products/week",
    "hitl.release_items_per_month": "products/month",
    "hitl.cs_ticket_ratio": "ratio",
    "hitl.new_leaf_items_per_month": "products/month",
    "hitl.active_ratio": "ratio",
    "hitl.seller_audit_ratio": "ratio",
    "kpi.seller_edit_rate": "ratio",
    "kpi.ctr": "ratio",
    "kpi.cvr": "ratio",
    "kpi.impressions_per_product_day": "impressions",
    "kpi.intra_product_correlation": "ratio",
    "distill.gap_close_per_cycle": "ratio",
    "distill.residual_floor": "ratio",
    "distill.gap_reopen_per_month": "ratio",
    "distill.examples": "products",
    "distill.epochs": "epochs",
    "distill.runs": "runs",
    "distill.label_items": "products",
    "distill.gold_items": "products",
    "distill.pair_items": "products",
    "distill.reprocess_ratio": "ratio",
    "distill.contingency": "ratio",
    "reprocess.hardness": "ratio",
    "taxonomy.changed_leaves_per_quarter": "leaves",
    "taxonomy.popularity_factor": "ratio",
    "taxonomy.overlap_factor": "ratio",
}
DERIVED_UNITS = {
    "hitl.labels_per_item": "labels/product",
    "hitl.capacity_items_day": "products/workday",
    "hitl.random_audit_month": "products/month",
    "hitl.release_check_month": "products/month",
    "hitl.cs_ticket_month": "products/month",
    "hitl.new_leaf_month": "products/month",
    "hitl.t5_month": "products/month",
    "hitl.active_learning_month": "products/month",
    "hitl.seller_audit_month": "products/month",
    "hitl.mandatory_month": "products/month",
    "hitl.elastic_month": "products/month",
    "hitl.capacity_month": "products/month",
    "hitl.load": "ratio",
    "hitl.mandatory_load": "ratio",
    "hitl.required_hours_per_day": "hour/workday",
    "hitl.cost_krw_month": "KRW/month",
    "reprocess.hard_usd_per_million": "USD",
    "distill.train_usd": "USD",
    "distill.label_usd": "USD",
    "distill.evaluate_usd": "USD",
    "distill.compare_usd": "USD",
    "distill.reprocess_usd": "USD",
    "distill.gold_krw": "KRW",
    "distill.cycle_krw": "KRW",
    "distill.max_saving_krw_month": "KRW/month",
    "distill.residual_month12": "ratio",
    "distill.saving_krw_month12": "KRW/month",
    "distill.t3_entry_month12": "ratio",
    "distill.t4_entry_month12": "ratio",
    "distill.accuracy_month12": "ratio",
    "distill.breakeven_products_month": "products/month",
    "taxonomy.affected_ratio": "ratio",
    "taxonomy.affected_products": "products",
    "taxonomy.release_usd": "USD",
    "taxonomy.full_usd": "USD",
    "taxonomy.saving_ratio": "ratio",
    "taxonomy.release_hours": "hour",
    "taxonomy.full_hours": "hour",
    "drift.probe_usd_month": "USD/month",
    "ops.inference_krw_month": "KRW/month",
    "ops.distill_krw_month": "KRW/month",
    "ops.taxonomy_krw_month": "KRW/month",
    "ops.probe_krw_month": "KRW/month",
    "ops.total_krw_month": "KRW/month",
    "time.first_release_days": "day",
}
CONTRACT_IDS = {**PARAMETER_UNITS, **DERIVED_UNITS}

# 설계서 표에 적는 파생값의 소수 자릿수입니다.
UNIT_DIGITS = {
    "KRW": 0, "KRW/month": 0, "USD": 0, "USD/month": 0, "products": 0, "products/month": 0,
    "products/workday": 0, "day": 0, "hour": 1, "hour/workday": 2, "ratio": 4, "labels/product": 4,
}

# T4 승인 결과(LB01부터 LB03까지)를 뺀 출처가 가져야 하는 (split, label_kind)입니다.
FIXED_LABELS = {
    "LB04": ("excluded", []),
    "LB05": ("train", ["adjudicated"]),
    "LB06": ("train", ["consensus"]),
    "LB07": ("eval", ["human"]),
    "LB08": ("train", ["weak"]),
    "LB09": ("excluded", []),
}
LABEL_FIELDS = (
    "id", "source", "profile", "t4_family", "second_reader", "arbiter", "label_kind", "split",
)

DOC_TITLE = "1-2 고도화와 프로덕션 배포 로드맵"
EVIDENCE_SECTION = "3. 근거 목록"
GATE_SECTION = "7. 관문과 판정 규칙"
QUEUE_SECTION = "9. 사람 검수"
DISTILL_SECTION = "12. 증류와 재학습"
STRESS_SECTION = "16. 위험과 스트레스"
LEDGER_SECTION = "17. 계약 수치 대조표"

# 설계서의 H2와, 그 절의 표에서 첫 칸에 정확히 한 번 있어야 하는 이름입니다.
DOC_SECTIONS = {
    "1. 결론": (),
    "2. 문제와 용어": (
        "B0", "번들", "램프", "비열등", "MDE", "수문", "증류", "챔피언", "한계 회수", "골든셋", "대응표",
        "판 번호", "임시 카테고리",
    ),
    EVIDENCE_SECTION: EVIDENCE_IDS,
    "4. 선행 설계의 요약": (
        *CC1.TIER_IDS, *CC1.GATE_IDS, *CC2.PREFLIGHT_IDS, *CC2.ROLLBACK_IDS, *CC2.OBJECTIVE_IDS,
    ),
    "5. 배포 원칙과 적용 규칙": (*_numbered("W", 7), "W45", *POLICY_IDS),
    "6. 단계별 로드맵": (),
    GATE_SECTION: (*GATE_IDS, *_numbered("W", 12, first=8), "W47", "W48"),
    "8. KPI와 되돌림": (*KPI_IDS, *TRIGGER_IDS),
    QUEUE_SECTION: (*_numbered("W", 19, first=13), *QUEUE_IDS),
    "10. 셀러와 고객의 신호": (*_numbered("W", 27, first=20), "W46", *REGISTRATION_IDS),
    "11. 라벨의 경계와 평가 표본": (*LABEL_IDS, *_numbered("W", 32, first=28)),
    DISTILL_SECTION: _numbered("W", 36, first=33),
    "13. 카테고리 체계의 변경": (*CHANGE_IDS, *_numbered("W", 41, first=37), *LIFECYCLE_IDS),
    "14. 드리프트와 재보정": (*DETECTOR_IDS, *ACTION_IDS, *_numbered("W", 44, first=42)),
    "15. 대안 비교": _numbered("Y", 20, first=12),
    STRESS_SECTION: (*_numbered("R", 26, first=17), *STRESS_IDS),
    LEDGER_SECTION: tuple(CONTRACT_IDS),
    "18. 후속 이슈 인터페이스": (),
}

VALUE_TOLERANCE = 1e-4
VALUE_DIGITS = 4
SHARE_TOLERANCE = 1e-9
MONTH_DAYS = 30
POSTGRES_INT_MAX = 2**31 - 1

# 검사가 견주는 표본과 문턱입니다. 설계서의 해당 규칙에 같은 값이 있습니다.
MIN_JOINT_PASS = 0.8  # 네 지표를 함께 통과할 확률(대안 Y13)
SAMPLE_PRODUCTS = 4000  # 배정이 단조로운지 볼 상품 ID의 수
CONSENSUS_ACCURACIES = (0.70, 0.75, 0.85)  # 셀러 한 명의 정확도(W22)
MAX_MANDATORY_LOAD = 0.5
MAX_EMERGENCY_RATIO = 0.05  # 긴급 변경이 건드려도 되는 상품의 비율(W38)
PSI_SAMPLES = (70_000, 280_000)  # 월 100만 건에서 7일과 28일(DR01)
LEAF_PSI_SAMPLES = (33_333, 233_333)


# ----------------------------------------------------------------------------------------------
# 표본 수와 통계
# ----------------------------------------------------------------------------------------------


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _require_open(**rates) -> None:
    """0과 1 사이(양 끝은 뺌)여야 하는 비율을 확인합니다."""
    for name, rate in rates.items():
        _require(0 < rate < 1, f"{name}은 0보다 크고 1보다 작아야 합니다: {rate}")


def _require_share(**rates) -> None:
    for name, rate in rates.items():
        _require(0 <= rate <= 1, f"{name}은 0 이상 1 이하여야 합니다: {rate}")


def _require_count(minimum: int = 0, **counts) -> None:
    for name, count in counts.items():
        whole = isinstance(count, int) and not isinstance(count, bool)
        _require(whole and count >= minimum, f"{name}은 {minimum} 이상의 정수여야 합니다: {count!r}")


def _z(probability: float) -> float:
    return NormalDist().inv_cdf(probability)


def _ceil(value: float) -> int:
    """부동소수점 오차로 한 건이 늘지 않도록 소수 6자리로 반올림한 뒤 올림합니다."""
    return math.ceil(round(value, 6))


def two_arm_size(rate: float, margin: float, alpha: float, power: float, ratio: float) -> int:
    """비열등 검정에서 실험군에 필요한 표본 수입니다(W08). margin은 절대 차이, ratio는 대조군 ÷ 실험군입니다."""
    _require_open(rate=rate, alpha=alpha, power=power)
    _require(margin > 0 and ratio > 0, f"margin과 ratio는 0보다 커야 합니다: {margin}, {ratio}")
    return _ceil((_z(1 - alpha) + _z(power)) ** 2 * rate * (1 - rate) * (1 + 1 / ratio) / margin**2)


def one_arm_size(rate: float, floor: float, alpha: float, power: float) -> int:
    """실제 비율이 rate일 때 단측 하한이 floor를 넘는 것을 확인하는 데 필요한 표본 수입니다."""
    _require_open(rate=rate, floor=floor, alpha=alpha, power=power)
    _require(rate > floor, f"rate({rate})가 floor({floor})보다 커야 합니다")
    spread = _z(1 - alpha) * math.sqrt(floor * (1 - floor)) + _z(power) * math.sqrt(rate * (1 - rate))
    return _ceil((spread / (rate - floor)) ** 2)


def paired_size(discordant: float, margin: float, alpha: float, power: float) -> int:
    """두 번들을 짝지어 견줄 때 필요한 표본 수입니다. discordant는 답이 갈린 비율입니다."""
    _require_open(discordant=discordant, alpha=alpha, power=power)
    _require(margin > 0, f"margin은 0보다 커야 합니다: {margin}")
    return _ceil((_z(1 - alpha) + _z(power)) ** 2 * discordant / margin**2)


def srm_p(treated: int, control: int, bps: int) -> float:
    """배정된 상품 수가 정한 비율에서 왔는지 보는 카이제곱 검정(자유도 1)의 p값입니다."""
    _require_count(treated=treated, control=control)
    _require(0 < bps < 10_000, f"배정은 0보다 크고 10,000bps보다 작아야 합니다: {bps}")
    total = treated + control
    _require(total > 0, "배정된 상품이 하나도 없습니다")
    expected = total * bps / 10_000
    chi2 = (treated - expected) ** 2 / expected + (control - total + expected) ** 2 / (total - expected)
    return math.erfc(math.sqrt(chi2 / 2))


def psi(expected, actual) -> float:
    """칸별 건수로 구한 PSI입니다. 0건인 칸은 0.5건으로 봅니다(W42)."""
    expected, actual = list(expected), list(actual)
    _require(len(expected) == len(actual) > 0, "두 분포의 칸 수가 같고 하나 이상이어야 합니다")
    _require(min(*expected, *actual) >= 0, "건수는 0 이상이어야 합니다")
    before, after = sum(expected), sum(actual)
    _require(before > 0 and after > 0, "두 분포에 모두 표본이 있어야 합니다")
    total = 0.0
    for old, new in zip(expected, actual):
        a, b = max(old, 0.5) / before, max(new, 0.5) / after
        total += (b - a) * math.log(b / a)
    return total


def chi2_quantile(p: float, k: int) -> float:
    """카이제곱 분포의 분위수입니다(Wilson-Hilferty 근사)."""
    _require_open(p=p)
    _require(k > 0, f"자유도는 0보다 커야 합니다: {k}")
    return k * (1 - 2 / (9 * k) + _z(p) * math.sqrt(2 / (9 * k))) ** 3


def psi_noise(bins: int, n: int, m: int, p: float = 0.999) -> float:
    """분포가 그대로일 때 표본 n건과 m건의 PSI가 넘지 않을 상한입니다."""
    _require_count(2, bins=bins)
    _require(n > 0 and m > 0, f"표본은 0보다 커야 합니다: {n}, {m}")
    return chi2_quantile(p, bins - 1) * (1 / n + 1 / m)


def cohens_kappa(pairs) -> float:
    """두 사람의 라벨 쌍으로 구한 kappa입니다. 우연 일치가 1이면 1입니다."""
    pairs = list(pairs)
    _require(bool(pairs), "라벨 쌍이 하나도 없습니다")
    agreed = sum(first == second for first, second in pairs) / len(pairs)
    left, right = Counter(first for first, _ in pairs), Counter(second for _, second in pairs)
    chance = sum(count * right[label] for label, count in left.items()) / len(pairs) ** 2
    return 1.0 if chance == 1 else (agreed - chance) / (1 - chance)


def flip_alarm(items: int, rate: float, false_alarm: float) -> int:
    """고정 문항 items개에서 우연히 넘을 확률이 false_alarm 이하인 가장 작은 변화 수입니다(W44)."""
    _require_count(1, items=items)
    _require_open(rate=rate, false_alarm=false_alarm)
    below = 0.0
    for count in range(items + 1):
        if 1 - below <= false_alarm:
            return count
        below += math.comb(items, count) * rate**count * (1 - rate) ** (items - count)
    return items + 1


def poisson_limit(mean: float, tail: float = 0.001) -> int:
    """기대 건수가 mean일 때 우연히 넘을 확률이 tail 이하인 가장 작은 건수입니다(RT04)."""
    _require(math.isfinite(mean) and mean >= 0, f"기대 건수는 0 이상이어야 합니다: {mean}")
    _require_open(tail=tail)
    count, below = 0, 0.0
    while 1 - below > tail:
        below += math.exp(count * math.log(mean) - mean - math.lgamma(count + 1)) if mean else 1.0
        count += 1
    return count


def vote_precision(accuracy: float, sellers: int, agree: int, same_wrong: float) -> float:
    """셀러 sellers명 가운데 agree명 이상이 같은 leaf를 골랐을 때 그 leaf가 맞을 확률입니다(W22)."""
    _require_share(accuracy=accuracy, same_wrong=same_wrong)
    _require_count(1, sellers=sellers, agree=agree)
    _require(agree <= sellers, f"합의 인원({agree})이 셀러 수({sellers})보다 많습니다")
    right = wrong = 0.0
    for votes in range(agree, sellers + 1):
        ways = math.comb(sellers, votes)
        right += ways * accuracy**votes * (1 - accuracy) ** (sellers - votes)
        wrong += (
            ways * (1 - accuracy) ** votes * accuracy ** (sellers - votes) * same_wrong ** (votes - 1)
        )
    _require(right + wrong > 0, "합의가 나올 수 없는 조건입니다")
    return right / (right + wrong)


# ----------------------------------------------------------------------------------------------
# 운영 규칙
# ----------------------------------------------------------------------------------------------


def priority(cc3: dict, q, exposure: float, median: float, bucket: str, stage) -> float:
    """검수 후보의 우선순위 점수입니다(W13). q가 None이면 확신이 없는 것으로 봅니다."""
    rules = cc3["hitl"]["priority"]
    if q is not None:
        _require_share(q=q)
    _require(exposure >= 0, f"노출은 0 이상이어야 합니다: {exposure}")
    _require(median > 0, f"노출 중앙값은 0보다 커야 합니다: {median}")
    _require(bucket in rules["bucket_bonus"], f"모르는 버킷입니다: {bucket!r}")
    stage = "NL3" if stage is None else stage
    # NL0은 카나리 전이라 후보에 나올 수 없으므로 보너스 표에 없습니다.
    _require(stage in rules["new_leaf_bonus"], f"후보에 나올 수 없는 신규 leaf 상태입니다: {stage!r}")
    weight = min(rules["exposure_cap"], 1 + math.log2(1 + exposure / median))
    doubt = 1 if q is None else 1 - q
    return doubt * weight * rules["bucket_bonus"][bucket] * rules["new_leaf_bonus"][stage]


class RefreshPlan(NamedTuple):
    new_test: int
    new_cal: int
    retired_cal: int


def refresh_plan(
    removed_test: int, removed_cal: int, step: int = 500, size: int = 5000
) -> RefreshPlan:
    """평가 표본을 갱신할 때 새로 만들 정답과 물러나는 정답의 수입니다(W30).

    갱신 뒤에 D_test와 D_cal이 저마다 size건이 되도록 정합니다. 택소노미만 바뀐 릴리스는 step이 0입니다.
    """
    _require_count(removed_test=removed_test, removed_cal=removed_cal, step=step)
    _require_count(1, size=size)
    _require(removed_cal <= size, f"D_cal에서 빠진 정답({removed_cal})이 표본({size})보다 많습니다")
    # D_test에 남은 정답이 step보다 적으면 가장 오래된 step건을 D_cal로 옮길 수 없습니다.
    _require(
        removed_test <= size - step,
        f"D_test에서 빠진 정답({removed_test})이 많아 {step}건을 옮길 수 없습니다",
    )
    pool = size - removed_cal + step
    new_cal = max(step, size - pool)
    return RefreshPlan(step + removed_test, new_cal, pool + new_cal - size)


def reclassify_revision(current: int, slots: int = 1000) -> int:
    """입력이 그대로인 상품을 다시 판정할 때의 판 번호입니다(W45). 순번이 다 차면 원천 판을 올려야 합니다."""
    _require_count(1, current=current, slots=slots)
    _require(current % slots != slots - 1, f"원천 판 {current // slots}의 재판정 순번이 다 찼습니다")
    _require(current < POSTGRES_INT_MAX, f"판 번호가 저장할 수 있는 값을 넘습니다: {current}")
    return current + 1


def next_input_revision(current, slots: int = 1000) -> int:
    """상품 내용이 바뀌어 원천 판을 올릴 때의 판 번호입니다(W45). 처음이면 current가 None입니다."""
    _require_count(1, slots=slots)
    if current is not None:
        _require_count(current=current)
    revision = slots if current is None else (current // slots + 1) * slots
    _require(revision + slots - 1 <= POSTGRES_INT_MAX, f"판 번호가 저장할 수 있는 값을 넘습니다: {revision}")
    return revision


def registration_rule(cc3: dict, result_state: str, status=None, tier=None, overdue: bool = False) -> str:
    """등록 흐름에서 따를 RG 규칙의 ID입니다(W46).

    status가 있으면 확정 결과입니다. 확정 결과가 늦게 와도 RG03부터 RG06까지를 따르므로 overdue보다 먼저 봅니다.
    """
    rules = cc3["seller"]["registration"]
    states = {state for rule in rules.values() for state in rule["result_state"]}
    _require(result_state in states, f"모르는 응답 상태입니다: {result_state!r}")
    if status is not None:
        found = [
            name for name, rule in rules.items()
            if rule["stage"] == "confirmed" and status in rule["status"] and tier in rule["tier"]
        ]
    else:
        _require(tier is None, "status 없이 tier만 줄 수 없습니다")
        # final은 언제나 output_record와 함께 오므로 기다릴 확정 결과가 없습니다.
        _require(result_state != "final", "final 응답에는 status가 있어야 합니다")
        found = [
            name for name, rule in rules.items()
            if (rule["stage"] == "overdue" if overdue
                else rule["stage"] == "response" and result_state in rule["result_state"])
        ]
    _require(len(found) == 1, f"규칙 하나로 정할 수 없습니다: {result_state}, {status}, {tier}, {found}")
    return found[0]


def _model_families(cc1: dict) -> dict[str, str]:
    """CC1 계약에 나오는 모델의 계열입니다."""
    models = [
        tier[role] for tier in cc1["tiers"].values() for role in ("primary", "fallback") if tier[role]
    ]
    models += [*cc1["training"]["teachers"], cc1["training"]["adjudicator"]]
    return {model["model"]: model["family"] for model in models}


def label_problems(cc1: dict, cc2: dict, cc3: dict) -> list[str]:
    """어떤 출처가 어떤 라벨이 될 수 있는지 정한 표(LB01부터 LB09까지)가 어긴 규칙의 목록입니다."""
    rows = cc3["label_policy"]["rows"]
    if [row.get("id") for row in rows] != list(LABEL_IDS):
        return ["label_policy.rows: LB01부터 LB09까지가 순서대로 한 번씩 있지 않습니다"]
    problems = []
    families = _model_families(cc1)
    profiles = cc2["providers"]["profiles"]
    label = cc2["queues"]["active_learning_event"]["label_kind"]["enum"]
    weights = cc1["training"]["label_weights"]

    t4_rows = [row for row in rows if row["id"] not in FIXED_LABELS]
    if [row.get("profile") for row in t4_rows] != list(profiles):
        problems.append("T4 승인 결과의 행이 CC2 프로필마다 하나씩 있지 않습니다")
    for row in rows:
        name = row["id"]
        fields = CC2._key_problems(name, row, LABEL_FIELDS)
        if fields:
            problems += fields
            continue
        kinds, split = row["label_kind"], row["split"]
        unknown = [kind for kind in kinds if kind not in label]
        if unknown:
            problems.append(f"{name}: CC2에 없는 label_kind입니다: {', '.join(map(str, unknown))}")
        if ("human" in kinds) != (split == "eval"):
            problems.append(f"{name}: 사람 정답(human)은 평가에만 쓰고, 평가에는 사람 정답만 씁니다(CC1 D26)")
        if split == "train" and (not kinds or any(kind not in weights for kind in kinds)):
            problems.append(f"{name}: 학습에 쓰는데 CC1의 가중치가 있는 label_kind가 아닙니다")
        if (split == "excluded") != (not kinds):
            problems.append(f"{name}: label_kind가 없으면 쓰지 않고, 있으면 쓰임을 정해야 합니다")
        if name in FIXED_LABELS:
            if (split, kinds) != FIXED_LABELS[name]:
                problems.append(f"{name}: 쓰임과 label_kind가 정한 값 {FIXED_LABELS[name]}과 다릅니다")
            if any(row[field] is not None for field in ("t4_family", "second_reader", "arbiter")):
                problems.append(f"{name}: T4 승인 결과가 아닌데 판독 모델이 적혀 있습니다")
        elif row["profile"] in profiles:
            problems += _t4_label_problems(row, profiles[row["profile"]], families, cc1)
    return problems


def _t4_label_problems(row: dict, models: dict, families: dict, cc1: dict) -> list[str]:
    """T4의 답을 라벨로 쓰려면 T4, T2와 다른 계열의 교사가 따로 확인해야 합니다(CC1 D12, D13)."""
    name, reader, arbiter = row["id"], row["second_reader"], row["arbiter"]
    used = {families[models["T2"]], families[models["T4"]]}
    problems = []
    if row["t4_family"] != families[models["T4"]]:
        problems.append(f"{name}: T4 계열이 {row['profile']}의 T4 모델({models['T4']})과 다릅니다")
    for role, model in (("둘째 판독", reader), ("중재", arbiter)):
        if model is None:
            continue
        if model not in families:
            problems.append(f"{name}: {role} 모델 {model!r}이 CC1 계약에 없습니다")
        elif families[model] in used:
            problems.append(f"{name}: {role} 모델의 계열 {families[model]}이 T4나 T2와 같습니다")
    if reader is None:
        free = [t["model"] for t in cc1["training"]["teachers"] if t["family"] not in used]
        if free:
            problems.append(f"{name}: 둘째 판독으로 쓸 수 있는 교사가 있는데 비어 있습니다: {', '.join(free)}")
    if arbiter is not None and arbiter == reader:
        problems.append(f"{name}: 중재가 둘째 판독과 같은 모델입니다")
    kinds = []
    if reader is not None:
        kinds = ["consensus"] if arbiter is None else ["consensus", "adjudicated"]
    if row["label_kind"] != kinds or row["split"] != ("train" if kinds else "excluded"):
        problems.append(f"{name}: 판독 모델이 낼 수 있는 라벨은 {kinds}입니다")
    return problems


# ----------------------------------------------------------------------------------------------
# 비용, 회수, 시간 모델(설계서 12절, 13절, 17절의 식)
# ----------------------------------------------------------------------------------------------


def _inputs(cc1: dict, cc2: dict, cc3: dict, scenario: str) -> tuple[dict, dict]:
    """세 계약의 파라미터와, CC1과 CC2 스크립트가 돌려준 반올림하지 않은 파생값입니다."""
    _require(scenario in SCENARIOS, f"모르는 시나리오입니다: {scenario!r}")
    parameters = {**cc1["parameters"], **cc2["parameters"], **cc3["parameters"]}
    p = {name: entry[scenario] for name, entry in parameters.items()}
    return p, {**CC1.derive(cc1, scenario), **CC2.derive(cc1, cc2, scenario)}


def planning_volume(cc2: dict, cc3: dict) -> int:
    """계획의 기준이 되는 월 신규 상품 수입니다."""
    return cc2["online"]["monthly_volumes"][cc3["experiment"]["planning_volume"]]


def _residuals(p: dict, cycles, horizon: int) -> list[float]:
    closed, values = 0.0, []
    for month in range(1, horizon + 1):
        if month in cycles:
            closed += p["distill.gap_close_per_cycle"] * (1 - closed)
        values.append(1 - (1 - p["distill.residual_floor"]) * closed)
        closed *= 1 - p["distill.gap_reopen_per_month"]
    return values


def residual(cc3: dict, scenario: str, cycles, horizon: int) -> list[float]:
    """처음을 1로 둔 T3, T4 진입 비율입니다. 1월부터 horizon월까지의 목록입니다."""
    _require(scenario in SCENARIOS, f"모르는 시나리오입니다: {scenario!r}")
    _require_count(1, horizon=horizon)
    return _residuals({name: entry[scenario] for name, entry in cc3["parameters"].items()}, cycles, horizon)


def _full_saving(p: dict, c: dict, volume: float) -> float:
    """T3와 T4에 아무도 가지 않을 때 줄어드는 월 추론비(원)입니다."""
    return c["rerun.t3_usd_per_million"] * volume / 1e6 * p["fx.usd_krw"]


def _hard_usd(p: dict, c: dict) -> float:
    """다시 고른 상품 100만 건을 T2부터 판정하는 비용입니다. 평균보다 T3와 T4에 자주 들어갑니다."""
    hardness = p["reprocess.hardness"]
    return 1000 * (
        c["unit.t2_usd_per_1000"]
        + min(1, hardness * c["route.t3_entry"]) * c["unit.t3_usd_per_1000"]
        + min(1, hardness * c["route.t4_entry"]) * c["unit.t4_usd_per_1000"]
    )


def _cycle_costs(cc3: dict, p: dict, c: dict) -> dict[str, float]:
    """증류 한 번의 비용 항목입니다."""
    rules, catalog = cc3["distill"], cc3["taxonomy"]["catalog_products"]
    d = {}
    d["distill.train_usd"] = (
        c["train.cost_usd"] / p["train.runs"] * p["distill.runs"]
        * p["distill.examples"] / p["train.examples_per_run"] * p["distill.epochs"] / p["train.epochs"]
    )
    d["distill.label_usd"] = c["teacher.cost_usd"] / p["teacher.pool_items"] * p["distill.label_items"]
    d["distill.evaluate_usd"] = (
        rules["eval_full_items"] / 1000
        * (c["unit.t2_usd_per_1000"] + c["unit.t3_usd_per_1000"] + c["unit.t4_usd_per_1000"])
        + rules["eval_routed_items"] / 1e6 * c["rerun.t1_usd_per_million"]
    )
    d["distill.compare_usd"] = (
        (rules["shadow_items"] + p["distill.pair_items"]) / 1e6 * c["rerun.t1_usd_per_million"]
    )
    d["distill.reprocess_usd"] = (
        catalog / 1000 * c["unit.t1_usd_per_1000"]
        + catalog / 1e6 * p["distill.reprocess_ratio"] * _hard_usd(p, c)
    )
    usd = sum(d.values())
    d["distill.gold_krw"] = (
        p["distill.gold_items"] * p["human.labels_per_gold_item"] * p["human.minutes_per_label"] / 60
        * p["human.hourly_cost_krw"]
    )
    d["distill.cycle_krw"] = (
        (usd * p["fx.usd_krw"] + d["distill.gold_krw"]) * (1 + p["distill.contingency"])
    )
    return d


def _payback(p: dict, monthly: float, cost: float, cycles, horizon: int) -> dict:
    """달마다 투자와 절감을 더해, 절감이 투자를 앞선 뒤 다시 뒤지지 않는 첫 달을 찾습니다."""
    invest = saving = 0.0
    month_found = None
    for month, left in enumerate(_residuals(p, cycles, horizon), start=1):
        if month in cycles:
            invest += cost
        saving += (1 - left) * monthly
        if saving < invest:
            month_found = None
        elif month_found is None:
            month_found = month
    return {
        "payback_months": month_found, "invest_krw": invest, "saving_krw": saving,
        "net_krw": saving - invest,
    }


def simulate_distill(cc1: dict, cc2: dict, cc3: dict, scenario: str, volume: float, cycles) -> dict:
    """증류를 cycles의 달마다 돌릴 때의 투자, 절감, 순이익과 회수 기간입니다. 회수하지 못하면 None입니다."""
    _require(volume > 0, f"물량은 0보다 커야 합니다: {volume}")
    p, c = _inputs(cc1, cc2, cc3, scenario)
    cost = _cycle_costs(cc3, p, c)["distill.cycle_krw"]
    return _payback(p, _full_saving(p, c, volume), cost, cycles, cc3["distill"]["horizon_months"])


def marginal_payback(
    cc1: dict, cc2: dict, cc3: dict, scenario: str, volume: float, closed_before: float
) -> int | None:
    """이번 증류가 더 줄이는 몫만으로 비용을 되찾는 달입니다(W34). 120개월 안에 못 찾으면 None입니다."""
    _require_share(closed_before=closed_before)
    _require(volume > 0, f"물량은 0보다 커야 합니다: {volume}")
    p, c = _inputs(cc1, cc2, cc3, scenario)
    cost = _cycle_costs(cc3, p, c)["distill.cycle_krw"]
    monthly = (1 - p["distill.residual_floor"]) * _full_saving(p, c, volume)
    gain, saved = p["distill.gap_close_per_cycle"] * (1 - closed_before), 0.0
    for month in range(1, 121):
        saved += gain * monthly
        if saved >= cost:
            return month
        gain *= 1 - p["distill.gap_reopen_per_month"]
    return None


def taxonomy_release(cc1: dict, cc2: dict, cc3: dict, scenario: str, leaves: float) -> dict[str, float]:
    """leaf를 leaves개 바꾼 릴리스에서 다시 판정할 상품, 비용, 시간입니다(W37)."""
    _require(leaves >= 0, f"바뀌는 leaf 수는 0 이상이어야 합니다: {leaves}")
    p, c = _inputs(cc1, cc2, cc3, scenario)
    rules = cc3["taxonomy"]
    ratio = min(
        1,
        leaves * rules["candidates"] / rules["leaves"]
        * p["taxonomy.popularity_factor"] / p["taxonomy.overlap_factor"],
    )
    affected = ratio * rules["catalog_products"]
    full_usd = rules["catalog_products"] / 1e6 * c["rerun.t2_usd_per_million"]
    release_usd = min(full_usd, affected / 1e6 * _hard_usd(p, c))
    makespan, stream = c["time.makespan_hours"], c["time.stream_hours"]
    return {
        "affected_ratio": ratio,
        "affected_products": affected,
        "release_usd": release_usd,
        "full_usd": full_usd,
        "saving_ratio": 1 - release_usd / full_usd,
        "release_hours": makespan - stream + stream * min(1, ratio * p["reprocess.hardness"]),
        "full_hours": makespan,
    }


def _review_flows(p: dict, volume: float) -> dict[str, float]:
    """검수에 들어오는 일곱 흐름의 월 상품 수입니다."""
    return {
        "random_audit": p["hitl.random_audit_per_week"] * 52 / 12,
        "release_check": p["hitl.release_items_per_month"],
        "cs_ticket": volume * p["hitl.cs_ticket_ratio"],
        "new_leaf": p["hitl.new_leaf_items_per_month"],
        "t5": volume * p["route.t5_abstain"] * p["online.review_ratio_of_t5"],
        "active_learning": volume * p["hitl.active_ratio"],
        "seller_audit": volume * p["kpi.seller_edit_rate"] * p["hitl.seller_audit_ratio"],
    }


def _review_capacity(cc1: dict, p: dict) -> tuple[float, float]:
    """상품 한 건에 붙는 라벨 수와, 근무일 하루에 볼 수 있는 상품 수입니다."""
    # 두 사람이 본 상품은 라벨이 하나 더 붙고, 일치하지 않은 몫(1 - G1)에는 셋째 라벨이 붙습니다.
    labels = (
        1 + p["hitl.double_review_ratio"] * (2 - cc1["gates"]["G1"]["threshold"]) + p["hitl.probe_ratio"]
    )
    minutes = p["hitl.hours_per_day"] * 60 * p["hitl.utilization"]
    return labels, minutes / p["human.minutes_per_label"] / labels


def derive(cc1: dict, cc2: dict, cc3: dict, scenario: str, volume=None) -> dict[str, float]:
    """계약의 파생값 45개를 구합니다. 반올림하지 않은 값이고, volume은 월 신규 상품 수입니다."""
    p, c = _inputs(cc1, cc2, cc3, scenario)
    volume = planning_volume(cc2, cc3) if volume is None else volume
    _require(volume > 0, f"물량은 0보다 커야 합니다: {volume}")
    fx, workdays = p["fx.usd_krw"], p["hitl.workdays_per_week"] * 52 / 12
    d = {}

    flows = _review_flows(p, volume)
    labels, capacity = _review_capacity(cc1, p)
    mandatory = sum(flows[name] for name in cc3["hitl"]["mandatory"])
    elastic = sum(flows[name] for name in cc3["hitl"]["elastic"])
    d["hitl.labels_per_item"] = labels
    d["hitl.capacity_items_day"] = capacity
    d.update({f"hitl.{name}_month": items for name, items in flows.items()})
    d["hitl.mandatory_month"] = mandatory
    d["hitl.elastic_month"] = elastic
    d["hitl.capacity_month"] = capacity * workdays
    d["hitl.load"] = (mandatory + elastic) / d["hitl.capacity_month"]
    d["hitl.mandatory_load"] = mandatory / d["hitl.capacity_month"]
    d["hitl.required_hours_per_day"] = (
        (mandatory + elastic) * labels * p["human.minutes_per_label"] / 60 / p["hitl.utilization"]
        / workdays / cc3["hitl"]["plan_utilization_max"]
    )
    d["hitl.cost_krw_month"] = p["hitl.hours_per_day"] * workdays * p["human.hourly_cost_krw"]

    d["reprocess.hard_usd_per_million"] = _hard_usd(p, c)
    d.update(_cycle_costs(cc3, p, c))
    cost, monthly = d["distill.cycle_krw"], _full_saving(p, c, volume)
    left = _residuals(p, cc3["distill"]["default_cycles"], 12)[-1]
    d["distill.max_saving_krw_month"] = (1 - p["distill.residual_floor"]) * monthly
    d["distill.residual_month12"] = left
    d["distill.saving_krw_month12"] = (1 - left) * monthly
    d["distill.t3_entry_month12"] = left * c["route.t3_entry"]
    d["distill.t4_entry_month12"] = left * c["route.t4_entry"]
    d["distill.accuracy_month12"] = _accuracy(p, left)
    first_year = sum(1 - value for value in _residuals(p, [1], 12)) * _full_saving(p, c, 1e6)
    d["distill.breakeven_products_month"] = cost / first_year * 1e6 if first_year else math.inf

    changed = p["taxonomy.changed_leaves_per_quarter"]
    release = taxonomy_release(cc1, cc2, cc3, scenario, changed)
    d.update({f"taxonomy.{name}": value for name, value in release.items()})

    probes = cc3["drift"]["probes"]
    d["drift.probe_usd_month"] = 365 / 12 / 1000 * sum(
        probes[f"{tier}_items"] * c[f"unit.{tier}_usd_per_1000"] for tier in ("t2", "t3", "t4")
    )

    d["ops.inference_krw_month"] = _online_usd(cc1, cc2, scenario, volume) * fx
    d["ops.distill_krw_month"] = len(cc3["distill"]["default_cycles"]) * cost / 12
    d["ops.taxonomy_krw_month"] = release["release_usd"] * fx / 3
    d["ops.probe_krw_month"] = d["drift.probe_usd_month"] * fx
    d["ops.total_krw_month"] = (
        d["ops.inference_krw_month"] + d["hitl.cost_krw_month"] + d["ops.distill_krw_month"]
        + d["ops.taxonomy_krw_month"] + d["ops.probe_krw_month"] - d["distill.saving_krw_month12"]
    )
    d["time.first_release_days"] = (
        c["time.calendar_days"] + sum(step["days"] for step in cc3["ramp"].values())
        + cc3["observe_days_after_active"]
    )
    return {name: d[name] for name in DERIVED_UNITS}


def _online_usd(cc1: dict, cc2: dict, scenario: str, volume: float) -> float:
    """월 물량이 volume일 때 CC2 온라인 서빙의 월 비용입니다. GPU 수가 물량을 따라가므로 CC2의 식으로 구합니다."""
    online = {**cc2["online"], "monthly_volumes": {"plan": volume}}
    return CC2.derive(cc1, {**cc2, "online": online}, scenario)[f"{CC2.MONTHLY_COST}plan"]


def _accuracy(p: dict, left: float) -> float:
    """T3와 T4에 가는 비율이 처음의 left배일 때 최종 leaf 정확도입니다. 줄어든 몫은 T2가 승인합니다."""
    escalated = 1 - p["route.t2_accept"]
    return (1 - left * escalated) * p["quality.t2_precision"] + left * (
        p["route.t3_accept"] * p["quality.t3_precision"]
        + p["route.t4_accept"] * p["quality.t4_precision"]
        + p["route.t5_abstain"] * p["quality.t5_best_guess"]
    )


# ----------------------------------------------------------------------------------------------
# 검수 큐와 실험 표본
# ----------------------------------------------------------------------------------------------


def simulate_queue(
    cc1: dict, cc2: dict, cc3: dict, scenario: str, volume=None, days: int = 182, guarded: bool = True,
    arrival=None, staff=None, elastic_all_t5: bool = False,
) -> dict[str, float]:
    """검수 큐를 하루씩 돌립니다(설계서 9절). 0일은 월요일입니다.

    arrival과 staff는 (시작 날, 기간, 배수)이고, 그동안 유입이나 인원에 배수를 곱합니다. guarded가 거짓이면 수문
    없이 선택 과제를 모두 넣고, elastic_all_t5면 t5 흐름에 T5 상품을 전부 넣습니다.
    """
    p, _ = _inputs(cc1, cc2, cc3, scenario)
    volume = planning_volume(cc2, cc3) if volume is None else volume
    _require(volume > 0, f"물량은 0보다 커야 합니다: {volume}")
    _require_count(35, days=days)  # 하루 증가는 28일 떨어진 두 주를 견줍니다.
    rules, flows = cc3["hitl"], _review_flows(p, volume)
    if elastic_all_t5:
        flows["t5"] = volume * p["route.t5_abstain"]
    workdays = p["hitl.workdays_per_week"]
    _, capacity = _review_capacity(cc1, p)
    daily = 12 / 365
    mandatory_in = sum(flows[name] for name in rules["mandatory"]) * daily
    elastic_in = sum(flows[name] for name in rules["elastic"]) * daily

    def shock(event, day: int) -> float:
        if event is None:
            return 1
        start, length, factor = event
        return factor if start <= day < start + length else 1

    must = optional = waiting = 0.0
    offered = admitted = longest_wait = 0.0
    backlog = []
    for day in range(days):
        inflow, crew = shock(arrival, day), capacity * shock(staff, day)
        must += mandatory_in * inflow
        waiting += elastic_in * inflow
        offered += elastic_in * inflow
        working = day % 7 < workdays
        accepted = 0.0
        if not guarded:
            accepted = waiting
        elif working:
            room = rules["plan_utilization_max"] * crew - must - optional
            accepted = min(waiting, max(0, room))
        optional += accepted
        admitted += accepted
        waiting -= accepted
        if guarded and day % 7 == workdays - 1:
            waiting = 0.0  # 그 주에 넣지 못한 상품은 쌓지 않습니다(W19).
        if working:
            done = min(must, crew)
            must -= done
            optional -= min(optional, crew - done)
        longest_wait = max(longest_wait, must / crew)
        backlog.append(must + optional)
    return {
        "max_backlog": max(backlog),
        "end_backlog": backlog[-1],
        "mandatory_wait_days": longest_wait,
        "admitted_ratio": admitted / offered,
        "growth_per_day": (max(backlog[-7:]) - max(backlog[-35:-28])) / 28,
    }


KPI_RATES = {"seller_edit": "kpi.seller_edit_rate", "cs_report": "hitl.cs_ticket_ratio",
             "ctr": "kpi.ctr", "cvr": "kpi.cvr"}


def _effective(products: float, events: float, correlation: float) -> float:
    """상품 하나에 events번 일어난 일을 독립 표본으로 환산한 수입니다(W12)."""
    return products * events / (1 + max(0, events - 1) * correlation)


def experiment_table(
    cc1: dict, cc2: dict, cc3: dict, scenario: str, volume: float, first: bool
) -> dict[str, dict]:
    """카나리 단계와 지표마다 필요한 표본, 가진 표본, 판정할 수 있는지, 알아볼 수 있는 차이입니다(W08)."""
    _require(volume > 0, f"물량은 0보다 커야 합니다: {volume}")
    p, _ = _inputs(cc1, cc2, cc3, scenario)
    rules = cc3["experiment"]
    alpha, power, margins = rules["alpha"], rules["power"], rules["margins_relative"]
    table = {}
    for step, ramp in cc3["ramp"].items():
        if ramp["mode"] != "canary":
            continue
        share, days = ramp["traffic_bps"] / 10_000, ramp["days"]
        control_ratio = (1 - share) / share
        new = volume / MONTH_DAYS * days * share
        catalog = cc3["taxonomy"]["catalog_products"] * share if first else 0
        views = p["kpi.impressions_per_product_day"] * days
        clicks = views * p["kpi.ctr"]
        correlation = p["kpi.intra_product_correlation"]
        # 새 상품은 기간 동안 고르게 들어오므로 평균 절반만 노출됩니다.
        have = {
            "seller_edit": new,
            "cs_report": new + catalog,
            "ctr": _effective(catalog, views, correlation) + _effective(new, views / 2, correlation),
            "cvr": _effective(catalog, clicks, correlation) + _effective(new, clicks / 2, correlation),
        }
        table[step] = {}
        for metric, parameter in KPI_RATES.items():
            rate = p[parameter]
            need = two_arm_size(rate, rate * margins[metric], alpha, power, control_ratio)
            spread = math.sqrt(rate * (1 - rate) * (1 + 1 / control_ratio) / have[metric])
            table[step][metric] = {
                "need": need,
                "have": have[metric],
                "decidable": have[metric] >= need,
                "detectable_relative": (_z(1 - alpha) + _z(power)) * spread / rate,
            }
    return table


def regression_plan(cc1: dict, cc3: dict) -> dict[str, dict]:
    """PG15의 판정 단위마다 한계, 가진 비교 수, 필요한 비교 수입니다."""
    rules = cc3["experiment"]
    p, shares = rules["regression"], rules["regression"]["bucket_share"]
    power = 1 - p["familywise_false_reject"] / p["units"]

    def need(margin: float) -> int:
        return paired_size(p["disagreement"], margin, rules["alpha"], power)

    overall = cc1["training"]["gold_split"]["test"] + _ceil(
        rules["paired"]["decided_items"] / p["disagreement"]
    )
    bucket, category = p["bucket_margin"], p["category_margin"]
    return {
        "overall": {"margin": p["overall_margin"], "have": overall, "need": need(p["overall_margin"])},
        "head": {
            "margin": bucket, "have": math.floor(overall * shares["head_products"]), "need": need(bucket),
        },
        "torso": {"margin": bucket, "have": shares["torso_leaves"], "need": need(bucket)},
        "tail_few": {"margin": bucket, "have": shares["tail_few_leaves"], "need": need(bucket)},
        # 대분류는 모자란 만큼 채워서 판정하므로(W47) 가진 수가 필요한 수와 같습니다.
        "category": {"margin": category, "have": need(category), "need": need(category)},
    }


# ----------------------------------------------------------------------------------------------
# 계약에 저장하는 결과표
# ----------------------------------------------------------------------------------------------


def experiment_cases(cc1: dict, cc2: dict, cc3: dict) -> dict:
    volume = planning_volume(cc2, cc3)
    return {
        release: {
            scenario: experiment_table(cc1, cc2, cc3, scenario, volume, first) for scenario in SCENARIOS
        }
        for release, first in (("first", True), ("later", False))
    }


def distill_cases(cc1: dict, cc2: dict, cc3: dict) -> dict:
    return {
        name: {
            scenario: _distill_case(cc1, cc2, cc3, scenario, cc2["online"]["monthly_volumes"][name])
            for scenario in SCENARIOS
        }
        for name in cc3["distill"]["volumes"]
    }


def _distill_case(cc1: dict, cc2: dict, cc3: dict, scenario: str, volume: float) -> dict:
    cycles = cc3["distill"]["default_cycles"]
    once = simulate_distill(cc1, cc2, cc3, scenario, volume, cycles[:1])
    twice = simulate_distill(cc1, cc2, cc3, scenario, volume, cycles)
    p = {name: entry[scenario] for name, entry in cc3["parameters"].items()}
    marginal, closed = [], 0.0
    for _ in range(4):  # 반년마다 네 번 잇습니다.
        marginal.append(marginal_payback(cc1, cc2, cc3, scenario, volume, closed))
        closed += p["distill.gap_close_per_cycle"] * (1 - closed)
        closed *= (1 - p["distill.gap_reopen_per_month"]) ** 6
    return {
        "one_cycle_payback_months": once["payback_months"],
        "default_payback_months": twice["payback_months"],
        "invest_krw": twice["invest_krw"],
        "saving_krw": twice["saving_krw"],
        "net_krw": twice["net_krw"],
        "marginal_payback_months": marginal,
    }


def queue_case(cc1: dict, cc2: dict, cc3: dict, case: dict) -> dict:
    """계약의 시나리오와 args로 다시 돌린 검수 큐입니다."""
    result = simulate_queue(cc1, cc2, cc3, case["scenario"], **case["args"])
    return {"scenario": case["scenario"], "change": case["change"], "args": case["args"], **result}


TAXONOMY_SIZES = (1, 10, 60, 150, 600)


def taxonomy_cases(cc1: dict, cc2: dict, cc3: dict) -> dict:
    return {
        str(leaves): {
            scenario: taxonomy_release(cc1, cc2, cc3, scenario, leaves) for scenario in SCENARIOS
        }
        for leaves in TAXONOMY_SIZES
    }


def stress_case(cc1: dict, cc2: dict, cc3: dict, item: dict) -> dict:
    """계약의 값을 덮어쓰고 처음부터 다시 계산한 스트레스 결과입니다."""
    scenario = item["scenario"]
    cc1 = CC2._with_values(cc1, scenario, item["cc1"])
    cc3 = CC2._with_values(cc3, scenario, item["cc3"])
    d = derive(cc1, cc2, cc3, scenario)
    cycles, volume = cc3["distill"]["default_cycles"], planning_volume(cc2, cc3)
    return {
        "scenario": scenario,
        "change": item["change"],
        "cc1": item["cc1"],
        "cc3": item["cc3"],
        "cycle_krw": d["distill.cycle_krw"],
        "one_cycle_payback_months": simulate_distill(
            cc1, cc2, cc3, scenario, volume, cycles[:1]
        )["payback_months"],
        "default_payback_months": simulate_distill(
            cc1, cc2, cc3, scenario, volume, cycles
        )["payback_months"],
        "breakeven_products_month": d["distill.breakeven_products_month"],
        "hitl_load": d["hitl.load"],
        "total_krw_month": d["ops.total_krw_month"],
    }


def stored(value):
    """계산 결과를 계약에 적는 모양(소수 4자리)으로 바꿉니다."""
    if isinstance(value, dict):
        return {key: stored(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [stored(item) for item in value]
    if isinstance(value, float):
        rounded = round(value, VALUE_DIGITS)
        return int(rounded) if rounded.is_integer() else rounded
    return value


# ----------------------------------------------------------------------------------------------
# 검사 F01부터 F16까지. 검사 함수는 어긴 내용을 목록으로 돌려주고, 비어 있으면 통과입니다.
# ----------------------------------------------------------------------------------------------


class Source:
    """검사 대상인 세 계약과 설계서입니다."""

    def __init__(self, contract: dict, cc1: dict, cc2: dict, digests: dict, doc_text: str) -> None:
        self.contract = contract
        self.cc1 = cc1
        self.cc2 = cc2
        self.digests = digests  # 명령줄로 받은 CC1과 CC2 계약의 sha256(계약 ID로 찾음)
        self.doc_text = doc_text

    @property
    def contracts(self) -> tuple[dict, dict, dict]:
        return self.cc1, self.cc2, self.contract

    @functools.cached_property
    def document(self):
        return parse_document(self.doc_text)

    @functools.cached_property
    def derived(self) -> dict[str, dict]:
        return {scenario: derive(*self.contracts, scenario) for scenario in SCENARIOS}


_is_text = CC2._is_text
_is_number = CC2._is_finite_number
_key_problems = CC2._key_problems


def _table_problems(label: str, node, names, fields) -> list[str]:
    """ID마다 정한 필드에 빈칸이 아닌 글이 있는 표인지 봅니다."""
    problems = _key_problems(label, node, names)
    for name in names:
        if not isinstance(node, dict) or name not in node:
            continue
        entry = node[name]
        problems += _key_problems(f"{label}.{name}", entry, fields)
        if isinstance(entry, dict):
            empty = [field for field in fields if field in entry and not _is_text(entry[field])]
            problems += [f"{label}.{name}.{field}: 글이 비어 있습니다" for field in empty]
    return problems


def _differences(label: str, found, expected) -> list[str]:
    """저장된 표를 다시 계산한 값과 견줍니다. 실수는 0.0001 안에서, 나머지는 정확히 같아야 합니다."""
    if isinstance(expected, dict):
        problems = _key_problems(label, found, expected)
        if isinstance(found, dict):
            for key, value in expected.items():
                if key in found:
                    problems += _differences(f"{label}.{key}", found[key], value)
        return problems
    if isinstance(expected, (list, tuple)):
        if not isinstance(found, list) or len(found) != len(expected):
            return [f"{label}: {found!r}, 다시 계산한 값은 {list(expected)!r}입니다"]
        return [
            problem
            for index, value in enumerate(expected)
            for problem in _differences(f"{label}[{index}]", found[index], value)
        ]
    if isinstance(expected, float):
        same = _is_number(found) and abs(found - expected) <= VALUE_TOLERANCE
    else:
        same = type(found) is type(expected) and found == expected
    return [] if same else [f"{label}: {found!r}, 다시 계산한 값은 {stored(expected)!r}입니다"]


def _parameter_problems(parameters) -> list[str]:
    problems = _key_problems("parameters", parameters, PARAMETER_UNITS)
    if not isinstance(parameters, dict):
        return problems
    for name, unit in PARAMETER_UNITS.items():
        if name not in parameters:
            continue
        entry = parameters[name]
        fields = _key_problems(name, entry, PARAMETER_FIELDS)
        if fields:
            problems += fields
            continue
        if entry["unit"] != unit:
            problems.append(f"{name}: 단위가 다릅니다(계약 {entry['unit']!r}, 정한 단위 {unit})")
        for scenario in SCENARIOS:
            if not _is_number(entry[scenario]):
                problems.append(f"{name}: {scenario} 값이 유한한 수가 아닙니다({entry[scenario]!r})")
        references = entry["evidence"]
        if not isinstance(references, list) or not references or not all(map(_is_text, references)):
            problems.append(f"{name}: evidence가 근거 ID의 목록이 아닙니다")
    return problems


def _record_problems(records) -> list[str]:
    problems = _key_problems("records", records, RECORDS)
    if not isinstance(records, dict):
        return problems
    for record, fields in records.items():
        if not isinstance(fields, dict) or not fields:
            problems.append(f"records.{record}: 필드가 없습니다")
            continue
        for name, field in fields.items():
            label = f"records.{record}.{name}"
            has_enum = isinstance(field, dict) and "enum" in field
            shape = ("type", "nullable", "rule", *(("enum",) if has_enum else ()))
            missing = _key_problems(label, field, shape)
            if missing:
                problems += missing
                continue
            if field["type"] not in RECORD_TYPES:
                problems.append(f"{label}: 모르는 type입니다({field['type']!r})")
            if not isinstance(field["nullable"], bool) or not _is_text(field["rule"]):
                problems.append(f"{label}: nullable은 참이나 거짓이고 rule은 글이어야 합니다")
            if has_enum:
                values = field["enum"]
                if not isinstance(values, list) or not values or not all(map(_is_text, values)):
                    problems.append(f"{label}: enum이 글의 목록이 아닙니다")
                elif len(set(values)) != len(values):
                    problems.append(f"{label}: enum에 같은 값이 두 번 있습니다")
    return problems


def check_schema(source: Source) -> list[str]:
    """F01"""
    contract = source.contract
    problems = _key_problems("최상위", contract, TOP_LEVEL_KEYS)
    if problems:
        return problems
    for name, value in IDENTITY.items():
        if contract[name] != value:
            problems.append(f"{name}: {contract[name]!r}, 정한 값은 {value!r}입니다")
    return problems + _parameter_problems(contract["parameters"]) + _record_problems(contract["records"])


def check_links(source: Source) -> list[str]:
    """F02"""
    contract, problems = source.contract, []
    frozen = contract["frozen_files"]
    problems += _key_problems("frozen_files", frozen, FROZEN_FILES)
    for path in FROZEN_FILES:
        file = ROOT / path
        actual = hashlib.sha256(file.read_bytes()).hexdigest() if file.is_file() else None
        if frozen.get(path) != actual:
            problems.append(f"{path}: sha256이 frozen_files와 다릅니다({actual or '파일 없음'})")
    links = contract["depends_on"]
    given = (("CC1", source.cc1, FROZEN_FILES[1]), ("CC2", source.cc2, FROZEN_FILES[5]))
    if not isinstance(links, list) or len(links) != len(given):
        return [*problems, "depends_on: CC1과 CC2 계약이 차례로 하나씩 있어야 합니다"]
    for link, (label, upstream, path) in zip(links, given):
        expected = {
            "contract_id": upstream.get("contract_id"),
            "schema_version": upstream.get("schema_version"),
            "path": path,
            "sha256": source.digests[label],
        }
        problems += _differences(f"depends_on {label}", link, expected)
    return problems


def check_evidence(source: Source) -> list[str]:
    """F03"""
    contract = source.contract
    evidence = contract["evidence"]
    problems = _key_problems("evidence", evidence, EVIDENCE_IDS)
    for name, entry in evidence.items():
        problems += CC2._evidence_problems(name, entry, contract["as_of"])
    known = {**source.cc1["evidence"], **source.cc2["evidence"], **evidence}
    for name, entry in contract["parameters"].items():
        unknown = [reference for reference in entry["evidence"] if reference not in known]
        if unknown:
            problems.append(f"{name}: 세 계약의 evidence에 없는 근거입니다: {', '.join(unknown)}")
    return problems


_RULE_ID = re.compile(r"[A-Z]+[0-9]+")


def _known_gates(source: Source) -> set[str]:
    """관문과 되돌림으로 가리킬 수 있는 ID입니다."""
    cc1, cc2, cc3 = source.contracts
    slo = cc2["slo"]
    return {
        *cc1["gates"], *cc2["preflight"], *slo["objectives"], *slo["rollback"], *cc3["gates"],
        *cc3["triggers"],
    }


def _phase_problems(source: Source) -> list[str]:
    contract, problems = source.contract, []
    phases, ramp, known = contract["phases"], contract["ramp"], _known_gates(source)
    if list(phases) != list(PHASE_IDS):
        return [f"phases: {', '.join(PHASE_IDS)}가 순서대로 있어야 합니다"]
    for index, (name, phase) in enumerate(phases.items()):
        if index and PHASE_IDS[index - 1] not in phase["entry"]:
            problems.append(f"{name}: 앞 단계 {PHASE_IDS[index - 1]}이 진입 조건에 없습니다")
        named = [item for item in phase["entry"] if _RULE_ID.fullmatch(item)]
        for reference in [*named, *phase["exit"], *phase["rollback"]]:
            if reference not in known and not (reference in named and reference in PHASE_IDS):
                problems.append(f"{name}: 세 계약에 없는 ID {reference}를 가리킵니다")
        days = sum(ramp[step]["days"] for step in phase["ramp"])
        if name == "PH4":
            days += contract["observe_days_after_active"]
        if phase["min_days"] != (days or None):
            problems.append(f"{name}: 최소 기간 {phase['min_days']}이 램프 기간의 합 {days}과 다릅니다")
    if [step for phase in phases.values() for step in phase["ramp"]] != list(ramp):
        problems.append("램프의 단계가 배포 단계에 순서대로 한 번씩 있지 않습니다")
    required = [("PH0", "exit", source.cc1["gates"]), ("PH0", "exit", source.cc2["preflight"])]
    required += [(name, "rollback", source.cc2["slo"]["rollback"]) for name in ("PH2", "PH3", "PH4")]
    for name, field, identifiers in required:
        missing = [item for item in identifiers if item not in phases[name][field]]
        if missing:
            problems.append(f"{name}의 {field}에 {', '.join(missing)}이 없습니다")
    return problems


def _ramp_problems(label: str, ramp: dict, whole_weeks: bool) -> list[str]:
    """Shadow로 시작해 카나리를 거치고, 배정이 늘기만 하는지 봅니다."""
    problems = []
    steps = list(ramp.values())
    modes, shares = [step["mode"] for step in steps], [step["traffic_bps"] for step in steps]
    if len(steps) < 2 or modes != ["shadow"] + ["canary"] * (len(steps) - 1):
        problems.append(f"{label}: Shadow로 시작해 카나리를 하나 이상 거쳐야 합니다({', '.join(modes)})")
    if not shares or shares[0] != 0 or shares[-1] > 5000 or any(a >= b for a, b in zip(shares, shares[1:])):
        problems.append(f"{label}: 배정이 0에서 5,000bps 이하로 늘기만 해야 합니다({shares})")
    for name, step in ramp.items():
        if step["days"] < 1 or (whole_weeks and step["days"] % 7):
            problems.append(f"{label} {name}: 기간 {step['days']}일이 7일의 배수가 아닙니다")
    products = [f"product-{number}" for number in range(SAMPLE_PRODUCTS)]
    previous: set[str] = set()
    for name, step in ramp.items():
        chosen = {item for item in products if in_experiment(label, item, step["traffic_bps"])}
        if not previous <= chosen:
            problems.append(f"{label} {name}: 앞 단계에 배정된 상품이 빠졌습니다")
        previous = chosen
    return problems


def check_rollout(source: Source) -> list[str]:
    """F04"""
    contract, cc2 = source.contract, source.cc2
    problems = _table_problems("gates", contract["gates"], GATE_IDS, ("name", "pass", "fail"))
    problems += _table_problems("kpis", contract["kpis"], KPI_IDS, ("name", "definition", "unit", "use"))
    problems += _table_problems(
        "triggers", contract["triggers"], TRIGGER_IDS, ("signal", "mode", "action", "owner")
    )
    problems += _phase_problems(source)
    short = contract["short_ramps"]
    problems += _key_problems("short_ramps", short, ("light", "emergency"))
    problems += _ramp_problems("ramp", contract["ramp"], whole_weeks=True)
    for name, ramp in short.items():
        problems += _ramp_problems(f"short_ramps.{name}", ramp, whole_weeks=name != "emergency")
    scopes = contract["ramp_by_scope"]
    problems += _key_problems("ramp_by_scope", scopes, cc2["hooks"]["change_scopes"])
    for scope, ramp in scopes.items():
        if ramp not in ("full", *short):
            problems.append(f"ramp_by_scope.{scope}: 없는 램프 {ramp!r}입니다")
    if "ACTIVE" in cc2["bundle"]["state_moves"]["SHADOW"]:
        problems.append("CC2 state_moves가 카나리를 거치지 않는 SHADOW → ACTIVE를 허용합니다")
    return problems


def check_experiment(source: Source) -> list[str]:
    """F05"""
    cc1, _, contract = source.contracts
    rules, ramp = contract["experiment"], contract["ramp"]
    alpha, power, paired = rules["alpha"], rules["power"], rules["paired"]
    problems = _key_problems("experiment.margins_relative", rules["margins_relative"], KPI_RATES)
    if alpha > 0.05:
        problems.append(f"유의수준 {alpha}가 0.05보다 큽니다")
    joint = 1 - len(rules["margins_relative"]) * (1 - power)
    if joint < MIN_JOINT_PASS - SHARE_TOLERANCE:
        problems.append(f"모든 지표를 함께 통과할 확률이 {joint:.2f}로 {MIN_JOINT_PASS}보다 작습니다")

    precision = rules["precision"]
    first = experiment_cases(*source.contracts)
    for scenario, label in SCENARIOS.items():
        rate = cc1["parameters"]["quality.t2_precision"][scenario]
        need = one_arm_size(rate, precision["floor"], alpha, power)
        if need > precision["items_per_step"]:
            problems.append(f"{label}: 정밀도 판정에 {need:,}건이 필요해 단계마다 보는 표본보다 많습니다")
        for metric, case in first["first"][scenario]["S4"].items():
            if not case["decidable"]:
                problems.append(f"{label}: 첫 배포의 S4에서 {metric}을 판정할 표본이 모자랍니다")
        edit_rate = contract["parameters"]["kpi.seller_edit_rate"][scenario]
        if edit_rate >= rules["seller_edit_first_max"]:
            problems.append(f"{label}: 셀러 수정률 {edit_rate}가 첫 배포의 상한보다 작지 않습니다")

    decided = one_arm_size(paired["win_share"], 0.5, alpha, power)
    if paired["decided_items"] != decided:
        problems.append(f"쌍비교 표본 {paired['decided_items']}이 다시 계산한 {decided}과 다릅니다")
    regression = rules["regression"]
    records = _ceil(paired["decided_items"] / regression["disagreement"])
    if records > ramp["S0"]["shadow_items"]:
        problems.append(f"갈린 상품을 모으려면 S0의 기록보다 많은 {records:,}건이 필요합니다")
    units = 4 + contract["drift"]["psi"]["bins"]  # 전체 1, 버킷 3, 대분류
    if regression["units"] != units:
        problems.append(f"PG15의 판정 단위 {regression['units']}가 4 + 대분류 수({units})와 다릅니다")
    plan = regression_plan(cc1, contract)
    for name, unit in plan.items():
        if unit["have"] < unit["need"]:
            problems.append(f"PG15 {name}: 가진 비교 {unit['have']:,}건이 필요한 {unit['need']:,}건보다 적습니다")
    problems += _differences("regression_cases", contract["regression_cases"], plan)
    return problems + _differences("experiment_cases", contract["experiment_cases"], first)


def check_review_load(source: Source) -> list[str]:
    """F06"""
    cc1, cc2, contract = source.contracts
    rules, problems = contract["hitl"], []
    if abs(sum(rules["elastic"].values()) - 1) > SHARE_TOLERANCE:
        problems.append(f"선택 과제의 몫을 더하면 {sum(rules['elastic'].values()):.4f}로 1이 아닙니다")
    if rules["quality"]["agreement_min"] != cc1["gates"]["G1"]["threshold"]:
        problems.append("이중 검수의 일치율 기준이 CC1 G1과 다릅니다")
    flows = [*rules["mandatory"], *rules["elastic"]]
    problems += _key_problems("hitl.source_map", rules["source_map"], flows)
    allowed = cc2["queues"]["review_task"]["source"]["enum"]
    for flow, name in rules["source_map"].items():
        if name not in allowed:
            problems.append(f"source_map.{flow}: CC2 review_task.source에 없는 값 {name!r}입니다")
    for scenario, label in SCENARIOS.items():
        for name, limit in (
            ("hitl.load", rules["plan_utilization_max"]), ("hitl.mandatory_load", MAX_MANDATORY_LOAD),
        ):
            load = source.derived[scenario][name]
            if load > limit + SHARE_TOLERANCE:
                problems.append(f"{label}: {name}가 {load:.4f}로 상한 {limit}를 넘습니다")
    return problems


def check_queue(source: Source) -> list[str]:
    """F07"""
    contract, problems = source.contract, []
    cases, limit = contract["queue_cases"], contract["hitl"]["mandatory_wait_days_max"]
    problems += _key_problems("queue_cases", cases, QUEUE_IDS)
    for name, case in cases.items():
        result = queue_case(*source.contracts, case)
        problems += _differences(f"queue_cases.{name}", case, result)
        growth, wait = result["growth_per_day"], result["mandatory_wait_days"]
        if case["args"].get("guarded", True):
            if wait > limit:
                problems.append(f"{name}: 필수 과제가 {wait:.2f}근무일을 기다려 {limit}근무일을 넘습니다")
            if abs(growth) >= 1:
                problems.append(f"{name}: 수문이 있는데 하루에 {growth:.1f}건씩 달라집니다")
        elif growth <= 1:
            problems.append(f"{name}: 수문이 없는데 큐가 늘지 않습니다({growth:.1f}건)")
    return problems


def check_labels(source: Source) -> list[str]:
    """F08"""
    cc1, _, contract = source.contracts
    policy, seller, rules = contract["label_policy"], contract["seller"], contract["experiment"]
    problems = label_problems(*source.contracts)
    model_share, replay_share = policy["max_model_derived_share"], policy["min_replay_share"]
    if min(model_share, replay_share) <= 0 or model_share + replay_share > 1:
        problems.append("모델 라벨의 상한과 처음 라벨 풀의 하한을 함께 지킬 수 없습니다")

    floor = cc1["training"]["pseudo_label_min_precision"]
    if seller["min_precision"] != floor:
        problems.append(f"셀러 합의의 정밀도 기준이 CC1의 {floor}와 다릅니다")
    unanimous, panel = seller["distinct_sellers_unanimous"], seller["distinct_sellers_majority"]
    for accuracy in CONSENSUS_ACCURACIES:
        for sellers, agree in ((unanimous, unanimous), (panel, seller["majority_min"])):
            precision = vote_precision(accuracy, sellers, agree, seller["same_wrong_answer"])
            if precision < floor:
                problems.append(
                    f"셀러 정확도 {accuracy}에서 {sellers}명 가운데 {agree}명 합의의 정밀도가 {precision:.4f}입니다"
                )

    evaluation, gold = policy["evaluation"], cc1["training"]["gold_split"]
    if evaluation["sizes"] != {"D_cal": gold["calibration"], "D_test": gold["test"]}:
        problems.append("평가 표본의 크기가 CC1 gold_split과 다릅니다")
    regression = rules["regression"]
    first_look = paired_size(
        regression["disagreement"], regression["overall_margin"], rules["alpha"],
        regression["first_look_power"],
    )
    if evaluation["min_test_items"] != first_look:
        problems.append(f"min_test_items {evaluation['min_test_items']}이 다시 계산한 {first_look}과 다릅니다")
    if evaluation["min_test_items"] > evaluation["sizes"]["D_test"]:
        problems.append("D_test가 1차 판정에 필요한 표본보다 작습니다")
    return problems + _registration_problems(source)


def _registration_problems(source: Source) -> list[str]:
    """CC2의 응답 상태와 CC1의 확정 결과가 저마다 등록 규칙 하나에 걸리는지 봅니다."""
    cc1, cc2, contract = source.contracts
    rules = contract["seller"]["registration"]
    problems = _key_problems("seller.registration", rules, REGISTRATION_IDS)
    policies = contract["records"]["category_assignment"]["policy"]["enum"]
    for name, rule in rules.items():
        problems += _key_problems(name, rule, ("stage", "result_state", "status", "tier", "policy"))
        if rule.get("policy") not in policies or rule.get("policy") not in POLICY_IDS:
            problems.append(f"{name}: 적용 규칙 {rule.get('policy')!r}이 AP1부터 AP5까지에 없습니다")
    output = cc1["output_record"]
    tiers = output["decided_by_tier"]["enum"]
    wanted = [(state, None, None) for state in cc2["online"]["response"]["result_state"]["enum"]
              if state != "final"]
    for status in output["status"]["enum"]:
        accepted = status == "auto_accepted"
        wanted += [("final", status, tier) for tier in tiers if (tier != "T5") == accepted]
    for state, status, tier in wanted:
        try:
            registration_rule(contract, state, status, tier)
        except ValueError as error:
            problems.append(f"등록 규칙이 {state}, {status}, {tier}을 덮지 못합니다: {error}")
    if sum(rule.get("stage") == "overdue" for rule in rules.values()) != 1:
        problems.append("확정이 늦어질 때의 등록 규칙이 하나가 아닙니다")
    return problems


def check_distill(source: Source) -> list[str]:
    """F09"""
    cc1, _, contract = source.contracts
    ours, theirs = contract["parameters"], cc1["parameters"]
    problems = []
    accept, lowest = theirs["route.t2_accept"], 1 - theirs["route.t2_accept"]["optimistic"]
    for scenario, label in SCENARIOS.items():
        for name, limit in (
            ("distill.examples", "train.examples_per_run"), ("distill.epochs", "train.epochs"),
            ("distill.runs", "train.runs"),
        ):
            if ours[name][scenario] > theirs[limit][scenario]:
                problems.append(f"{label}: {name}가 CC1 {limit}의 {theirs[limit][scenario]:,}을 넘습니다")
        after = source.derived[scenario]["distill.accuracy_month12"]
        before = CC1.derive(cc1, scenario)["quality.final_leaf_accuracy"]
        if after < before - SHARE_TOLERANCE:
            problems.append(f"{label}: 12개월째 정확도 {after:.4f}가 처음의 {before:.4f}보다 낮습니다")
        entry = (1 - accept[scenario]) * ours["distill.residual_floor"][scenario]
        if scenario != "optimistic" and entry < lowest - SHARE_TOLERANCE:
            problems.append(f"{label}: T3 진입의 바닥 {entry:.4f}가 CC1 낙관값 {lowest:.4f}보다 낮습니다")
    return problems + _differences(
        "distill_cases", contract["distill_cases"], distill_cases(*source.contracts)
    )


def check_taxonomy(source: Source) -> list[str]:
    """F10"""
    cc1, _, contract = source.contracts
    rules, problems = contract["taxonomy"], []
    problems += _table_problems(
        "taxonomy.changes", rules["changes"], CHANGE_IDS, ("name", "mapping", "index", "rerun", "labels")
    )
    for name, expected in (
        ("leaves", cc1["problem"]["leaf_classes"]),
        ("catalog_products", cc1["problem"]["products_total"]),
        ("candidates", cc1["tiers"]["T1"]["max_candidates"]),
    ):
        if rules[name] != expected:
            problems.append(f"taxonomy.{name} {rules[name]:,}이 CC1의 {expected:,}과 다릅니다")
    lifecycle = rules["lifecycle"]
    problems += _key_problems("taxonomy.lifecycle", lifecycle, LIFECYCLE_IDS)
    labels = [lifecycle[stage]["verified_labels_min"] for stage in LIFECYCLE_IDS]
    if labels != sorted(labels):
        problems.append(f"수명 주기의 검증 라벨 수가 줄어드는 곳이 있습니다({labels})")
    if lifecycle["NL2"]["verified_labels_min"] != cc1["acceptance"]["min_examples_for_head"]:
        problems.append("NL2의 검증 라벨 수가 CC1 min_examples_for_head와 다릅니다")
    slots, last = rules["reclassify"]["slots"], rules["reclassify"]["max_input_revision"]
    if slots < 2:
        problems.append(f"판 번호의 칸이 {slots}개라 다시 판정할 자리가 없습니다")
    if last * slots + slots - 1 > POSTGRES_INT_MAX:
        problems.append("가장 큰 판 번호가 PostgreSQL int를 넘습니다")
    for scenario, label in SCENARIOS.items():
        ratio = taxonomy_release(*source.contracts, scenario, rules["emergency_leaves_max"])["affected_ratio"]
        if ratio > MAX_EMERGENCY_RATIO + SHARE_TOLERANCE:
            problems.append(f"{label}: 긴급 변경의 영향이 {ratio:.1%}로 {MAX_EMERGENCY_RATIO:.0%}를 넘습니다")
    return problems + _differences(
        "taxonomy_cases", contract["taxonomy_cases"], taxonomy_cases(*source.contracts)
    )


def check_drift(source: Source) -> list[str]:
    """F11"""
    contract = source.contract
    drift, problems = contract["drift"], []
    detectors, actions, limits = drift["detectors"], drift["actions"], drift["psi"]
    problems += _table_problems(
        "drift.detectors", detectors, DETECTOR_IDS, ("signal", "measure", "warn", "act", "action")
    )
    problems += _table_problems("drift.actions", actions, ACTION_IDS, ("name", "do", "scope", "cost"))
    noise = psi_noise(limits["bins"], *PSI_SAMPLES)
    if noise >= limits["warn"] / 10:
        problems.append(f"PSI {limits['bins']:,}칸의 잡음 {noise:.4f}가 주의 문턱의 10분의 1보다 작지 않습니다")
    leaf_noise = psi_noise(contract["taxonomy"]["leaves"], *LEAF_PSI_SAMPLES)
    if leaf_noise <= limits["act"]:
        problems.append(f"leaf 단위 PSI의 잡음 {leaf_noise:.4f}가 조치 문턱을 넘지 않습니다")

    probes = drift["probes"]
    items = [probes[f"{tier}_items"] for tier in ("t2", "t3", "t4")]
    alarms = [flip_alarm(count, probes["baseline_flip_rate"], probes["false_alarm"]) for count in items]
    for field, expected in (("measure", items), ("act", alarms)):
        text = detectors["DR07"][field]
        found = [int(number.replace(",", "")) for number in re.findall(r"([0-9][0-9,]*)건", text)]
        if found != expected:
            problems.append(f"DR07의 {field}에 적힌 건수 {found}이 다시 계산한 {expected}과 다릅니다")
    for name, detector in detectors.items():
        if detector["action"] not in actions:
            problems.append(f"{name}: 없는 조치 {detector['action']!r}을 가리킵니다")
    return problems


def check_derived(source: Source) -> list[str]:
    """F12"""
    return _differences(
        "derived", source.contract["derived"], {"units": DERIVED_UNITS, **source.derived}
    )


def check_stress(source: Source) -> list[str]:
    """F13"""
    stress = source.contract["stress"]
    problems = _key_problems("stress", stress, STRESS_IDS)
    for name, item in stress.items():
        problems += _differences(f"stress.{name}", item, stress_case(*source.contracts, item))
    return problems


# ----------------------------------------------------------------------------------------------
# 설계서 검사 F14부터 F16까지
# ----------------------------------------------------------------------------------------------

VOLUME_NAMES = {"300k": "30만 건", "1m": "100만 건", "3m": "300만 건", "10m": "1,000만 건"}
REGRESSION_NAMES = {
    "전체": "overall", "Head": "head", "Torso": "torso", "Tail과 Few": "tail_few", "대분류마다": "category",
}


def _written(value, digits: int) -> str:
    """계약 값을 설계서에 적는 모양(천 단위 쉼표, 정한 자릿수)으로 바꿉니다."""
    return f"{Decimal(format(value, f'.{digits}f')):,f}"


def _months(value, missing: str = "회수 못 함") -> str:
    return missing if value is None else f"{value}개월"


def _parameter_cells(contract: dict, name: str) -> dict[str, str]:
    values = contract["parameters"][name]
    return {label: f"{Decimal(str(values[scenario])):,f}" for scenario, label in SCENARIOS.items()}


def _derived_cells(contract: dict, name: str) -> dict[str, str]:
    digits = UNIT_DIGITS[DERIVED_UNITS[name]]
    return {
        label: _written(contract["derived"][scenario][name], digits)
        for scenario, label in SCENARIOS.items()
    }


def _queue_cells(case: dict) -> dict[str, str]:
    return {
        "시나리오": SCENARIOS[case["scenario"]],
        "최대 잔량(상품)": _written(case["max_backlog"], 0),
        "필수 과제 최대 대기(근무일)": _written(case["mandatory_wait_days"], 2),
        "선택 과제 수용률": f"{_written(case['admitted_ratio'] * 100, 1)}%",
        "하루 증가": _written(case["growth_per_day"], 0).replace("-0", "0"),
    }


def _payback_cells(case: dict) -> dict[str, str]:
    marginal = [_months(value, "못 함").replace("개월", "") for value in case["marginal_payback_months"]]
    return {
        "1회": _months(case["one_cycle_payback_months"]),
        "2회": _months(case["default_payback_months"]),
        "36개월 순이익(만 원)": _written(case["net_krw"] / 10_000, 0),
        "한계 회수(개월)": " / ".join(marginal),
    }


def _stress_cells(item: dict) -> dict[str, str]:
    return {
        "시나리오": SCENARIOS[item["scenario"]],
        "한 번의 비용(원)": _written(item["cycle_krw"], 0),
        "1회 회수": _months(item["one_cycle_payback_months"]),
        "2회 회수": _months(item["default_payback_months"]),
        "12개월 본전 물량(월)": _written(item["breakeven_products_month"], 0),
        "검수 부하": _written(item["hitl_load"], 4),
        "월 운영비(원)": _written(item["total_krw_month"], 0),
    }


def _regression_cells(unit: dict) -> dict[str, str]:
    return {"가진 비교 수": _written(unit["have"], 0), "필요한 비교 수": _written(unit["need"], 0)}


def check_document_numbers(source: Source) -> list[str]:
    """F14"""
    contract, problems = source.contract, []
    seen: Counter = Counter()
    volumes = {label: name for name, label in VOLUME_NAMES.items()}
    scenarios = {label: name for name, label in SCENARIOS.items()}

    for table in source.document.tables:
        has_scenarios = all(label in table.header for label in SCENARIOS.values())
        for row in table.rows:
            name, key, expected = row.name, None, {}
            if name in CONTRACT_IDS and has_scenarios:
                key = name if table.section == LEDGER_SECTION else None
                cells = _parameter_cells if name in PARAMETER_UNITS else _derived_cells
                expected = cells(contract, name)
                if table.section == LEDGER_SECTION:
                    expected["단위"] = CONTRACT_IDS[name]
            elif table.section == QUEUE_SECTION and name in QUEUE_IDS:
                key, expected = name, _queue_cells(contract["queue_cases"][name])
            elif table.section == STRESS_SECTION and name in STRESS_IDS:
                key, expected = name, _stress_cells(contract["stress"][name])
            elif table.section == GATE_SECTION and "필요한 비교 수" in table.header and name in REGRESSION_NAMES:
                key = REGRESSION_NAMES[name]
                expected = _regression_cells(contract["regression_cases"][key])
            elif table.section == DISTILL_SECTION and "월 물량" in table.header:
                volume = volumes.get(name)
                scenario = scenarios.get(CC1.plain(table.cell(row, "시나리오") or ""))
                if volume and scenario:
                    key = (volume, scenario)
                    expected = _payback_cells(contract["distill_cases"][volume][scenario])
            if key:
                seen[key] += 1
            for column, value in expected.items():
                cell = table.cell(row, column)
                found = None if cell is None else CC1.plain(cell)
                shown = (found or "").replace(",", "")
                # 대분류의 가진 수는 "채워서 1,689"처럼 앞말을 붙여 적을 수 있습니다.
                if key == "category":
                    shown = shown.removeprefix("채워서 ")
                if shown != value.replace(",", ""):
                    problems.append(f"{row.line}행 {name}의 {column}: 문서 {found}, 계약 {value}")

    paybacks = [(volume, scenario) for volume in VOLUME_NAMES for scenario in SCENARIOS]
    for key in [*CONTRACT_IDS, *QUEUE_IDS, *STRESS_IDS, *REGRESSION_NAMES.values(), *paybacks]:
        if seen[key] != 1:
            shown = key if isinstance(key, str) else f"{VOLUME_NAMES[key[0]]} {SCENARIOS[key[1]]}"
            problems.append(f"계약과 견줄 {shown} 행이 {seen[key]}번 있습니다")
    return problems


def check_document_structure(source: Source) -> list[str]:
    """F15"""
    document, problems = source.document, []
    for level, expected in ((1, [DOC_TITLE]), (2, list(DOC_SECTIONS))):
        found = [title for depth, title in document.headings if depth == level]
        if found != expected:
            missing = [title for title in expected if title not in found]
            extra = [title for title in found if title not in expected]
            problems.append(
                f"H{level} 제목이 정한 목록이나 순서와 다릅니다"
                f"(빠진 제목 {missing or '없음'}, 정하지 않은 제목 {extra or '없음'})"
            )
    rows = Counter((table.section, row.name) for table in document.tables for row in table.rows)
    for section, names in DOC_SECTIONS.items():
        for name in names:
            if rows[section, name] != 1:
                problems.append(f"'{section}' 절에 {name} 행이 {rows[section, name]}번 있습니다")
    return problems


_PLAIN_ENDING = CC2._PLAIN_ENDING
_AMOUNT = CC2._AMOUNT
_EVIDENCE_ID = CC2._EVIDENCE_ID
_CODE_SPAN = CC2._CODE_SPAN
# "CC1 D13, D16"처럼 앞 문서의 규칙 번호를 가리키는 말입니다.
_UPSTREAM_RULE = re.compile(r"CC([12]) ((?:[A-Z]+[0-9]+(?:, )?)+)")
UPSTREAM_RULES = {
    "1": {
        *CC1.GATE_IDS, *CC1.EVIDENCE_IDS, *_numbered("D", 35), *_numbered("X", 15), *_numbered("M", 12),
        *_numbered("R", 7), *CC1.SENSITIVITY_IDS,
    },
    "2": {
        *CC2.TRANSITION_IDS, *CC2.OBJECTIVE_IDS, *CC2.ROLLBACK_IDS, *CC2.PREFLIGHT_IDS, *CC2.EVIDENCE_IDS,
        *CC2.LEVEL_IDS, *CC2.MITIGATION_IDS, *CC2.STRESS_IDS, *_numbered("U", 38), *_numbered("H", 14),
        *_numbered("R", 16, first=8), "Q1", "Q2", "Q3", "Q4", "Q5", "Q6",
    },
}


def check_document_format(source: Source) -> list[str]:
    """F16"""
    return _text_problems(source) + _basis_problems(source)


def _text_problems(source: Source) -> list[str]:
    """네 파일에 있으면 안 되는 글자와 비밀, 설계서에 있으면 안 되는 말입니다."""
    problems = []
    for label, text in _checked_files(source):
        for number, line in enumerate(text.split("\n"), start=1):
            for character, name in CC1.FORBIDDEN_CHARACTERS.items():
                if character in line:
                    problems.append(f"{label} {number}행에 {name} 글자가 있습니다")
            for name, pattern in CC2._SECRETS.items():
                if pattern.search(line):
                    problems.append(f"{label} {number}행에 {name}로 보이는 글이 있습니다")
    for number, line in enumerate(source.doc_text.split("\n"), start=1):
        if any(mark.lower() in line.lower() for mark in CC1.AI_MARKS):
            problems.append(f"{number}행에 AI 표기가 있습니다")
        for word in CC1.OUTSIDE_WORDS:
            if word in line:
                problems.append(f"{number}행에 문서 밖을 가리키는 말 '{word}'이 있습니다")
    for number, line in source.document.lines:
        if _PLAIN_ENDING.search(line):
            problems.append(f"{number}행에 존댓말이 아닌 문장이 있습니다")
    return problems


def _basis_problems(source: Source) -> list[str]:
    """표의 근거 열, 문단의 금액에 붙는 근거, 물결표를 봅니다."""
    cc1, cc2, contract = source.contracts
    document, evidence, problems = source.document, contract["evidence"], []
    known = {**cc1["evidence"], **cc2["evidence"], **evidence}
    identifiers = {*CONTRACT_IDS}
    for upstream in (cc1, cc2):
        identifiers |= {*upstream["parameters"], *upstream["derived"]["units"]}

    def has_basis(text: str) -> bool:
        return "계산" in text or "규칙" in text or any(name in known for name in _EVIDENCE_ID.findall(text))

    def has_rule(text: str) -> bool:
        return any(
            rule in UPSTREAM_RULES[number]
            for number, rules in _UPSTREAM_RULE.findall(text) for rule in rules.split(", ")
        )

    for number, text in document.blocks:
        if text.count("~") > 1:
            problems.append(f"{number}행 문단에 물결표가 두 개 이상 있습니다")
        if _AMOUNT.search(text) and not has_basis(text):
            if not any(span in identifiers for span in _CODE_SPAN.findall(text)):
                problems.append(f"{number}행 문단의 금액이나 백분율에 근거가 없습니다")
    for table in document.tables:
        in_evidence = table.section == EVIDENCE_SECTION
        column = "표기" if in_evidence else "근거"
        if column not in table.header:
            problems.append(f"{table.line}행 표에 {column} 열이 없습니다")
            continue
        for row in table.rows:
            basis = table.cell(row, column) or ""
            if in_evidence:
                if basis != _evidence_mark(row.name, evidence.get(row.name)):
                    problems.append(f"{row.line}행 {row.name}: 표기 칸이 계약의 근거와 다릅니다")
            elif not has_basis(basis) and not has_rule(basis):
                problems.append(f"{row.line}행 {row.name}: 근거 칸에 근거 ID, 계산, 규칙이 모두 없습니다")
        for cells in [CC1.Row(table.line, table.header), *table.rows]:
            if any(cell.count("~") > 1 for cell in cells.cells):
                problems.append(f"{cells.line}행의 한 칸에 물결표가 두 개 이상 있습니다")
    return problems


def _checked_files(source: Source) -> list[tuple[str, str]]:
    # 계약은 이스케이프로 적은 글자도 찾도록 풀어서 봅니다.
    files = [("계약", json.dumps(source.contract, ensure_ascii=False, indent=2)), ("설계서", source.doc_text)]
    for label, path in (("검증 스크립트", Path(__file__)), ("테스트", TEST_FILE)):
        if path.is_file():
            files.append((label, path.read_text(encoding="utf-8")))
    return files


_evidence_mark = CC2._evidence_mark


CHECKS = (
    ("F01", "계약 스키마", check_schema),
    ("F02", "선행 계약의 고정", check_links),
    ("F03", "근거", check_evidence),
    ("F04", "단계와 배정", check_rollout),
    ("F05", "표본과 검정력", check_experiment),
    ("F06", "검수 부하", check_review_load),
    ("F07", "검수 큐", check_queue),
    ("F08", "라벨의 경계", check_labels),
    ("F09", "증류", check_distill),
    ("F10", "택소노미", check_taxonomy),
    ("F11", "드리프트", check_drift),
    ("F12", "파생값", check_derived),
    ("F13", "스트레스", check_stress),
    ("F14", "문서 수치", check_document_numbers),
    ("F15", "문서 구성", check_document_structure),
    ("F16", "문서 형식", check_document_format),
)


# ----------------------------------------------------------------------------------------------
# 실행과 출력
# ----------------------------------------------------------------------------------------------


def load_source(contract_path: Path, cc1_path: Path, cc2_path: Path, doc_path: Path) -> Source:
    contract, _ = CC2.read_contract(contract_path)
    cc1, cc1_sha256 = CC2.read_contract(cc1_path)
    cc2, cc2_sha256 = CC2.read_contract(cc2_path)
    doc_text, _ = CC2.read_file(doc_path)
    return Source(contract, cc1, cc2, {"CC1": cc1_sha256, "CC2": cc2_sha256}, doc_text)


def run_checks(source: Source) -> list[dict]:
    """검사를 차례로 돌립니다. 예외가 난 검사는 FAIL이고, F01이 실패하면 나머지는 SKIP입니다."""
    results = []
    for check_id, name, check in CHECKS:
        if results and results[0]["status"] == "FAIL":
            status, problems = "SKIP", ["F01이 실패해 건너뛰었습니다"]
        else:
            try:
                problems = check(source)
            except Exception as error:  # 검사 하나의 예외로 나머지 검사를 잃지 않습니다.
                problems = [f"검사하다 예외가 났습니다: {type(error).__name__}: {error}"]
            status = "FAIL" if problems else "PASS"
        results.append({"id": check_id, "name": name, "status": status, "problems": problems})
    return results


def summarize(source: Source) -> dict[str, dict]:
    """시나리오마다 운영비, 회수 기간, 검수 큐, 택소노미 영향을 다시 계산해 모읍니다."""
    cc1, cc2, contract = source.contracts
    volume, cycles = planning_volume(cc2, contract), contract["distill"]["default_cycles"]
    summary = {}
    for scenario in SCENARIOS:
        d = source.derived[scenario]
        once, twice = (
            simulate_distill(cc1, cc2, contract, scenario, volume, months)["payback_months"]
            for months in (cycles[:1], cycles)
        )
        ratio, limit = d["taxonomy.affected_ratio"], contract["taxonomy"]["max_affected_ratio_per_release"]
        summary[scenario] = stored({
            "ops_total_krw_month": d["ops.total_krw_month"],
            "hitl_load": d["hitl.load"],
            "queue_mandatory_wait_days": simulate_queue(cc1, cc2, contract, scenario)["mandatory_wait_days"],
            "one_cycle_payback_months": once,
            "default_payback_months": twice,
            "first_distill_within_limit": (
                once is not None and once <= contract["distill"]["payback_max_months"]
            ),
            "taxonomy_affected_ratio": ratio,
            "taxonomy_separate_budget": ratio > limit + SHARE_TOLERANCE,
            "derived": d,
        })
    return summary


def result_line(result: dict) -> str:
    return CC2.result_line({**result, "messages": result["problems"]})


def summary_lines(contract: dict, summary: dict) -> list[str]:
    limit = contract["distill"]["payback_max_months"]
    lines = [f"시나리오별 결과(월 신규 상품 {VOLUME_NAMES[contract['experiment']['planning_volume']]})"]
    for scenario, label in SCENARIOS.items():
        values = summary[scenario]
        within = "이내" if values["first_distill_within_limit"] else "초과"
        budget = ", 별도 예산" if values["taxonomy_separate_budget"] else ""
        lines.append(
            f"  {label}: 월 운영비 {values['ops_total_krw_month']:,.0f}원,"
            f" 증류 회수 1회 {_months(values['one_cycle_payback_months'])}({limit}개월 {within}),"
            f" 2회 {_months(values['default_payback_months'])},"
            f" 검수 부하 {values['hitl_load']:.4f}(필수 대기 {values['queue_mandatory_wait_days']:.2f}근무일),"
            f" 분기 택소노미 영향 {values['taxonomy_affected_ratio']:.1%}{budget}"
        )
    return lines


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):  # 터미널 설정과 관계없이 한글을 같은 바이트로 냅니다.
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(description="CC3 로드맵 계약과 설계서를 CC1, CC2 계약과 함께 검증합니다.")
    parser.add_argument("--contract", type=Path, default=DEFAULT_CONTRACT, help="CC3 계약 JSON 경로")
    parser.add_argument("--cc1-contract", type=Path, default=DEFAULT_CC1_CONTRACT, help="CC1 계약 JSON 경로")
    parser.add_argument("--cc2-contract", type=Path, default=DEFAULT_CC2_CONTRACT, help="CC2 계약 JSON 경로")
    parser.add_argument("--doc", type=Path, default=DEFAULT_DOC, help="설계서 Markdown 경로")
    parser.add_argument("--json", action="store_true", help="결과를 JSON 객체 하나로 냅니다")
    options = parser.parse_args(argv)
    try:
        source = load_source(options.contract, options.cc1_contract, options.cc2_contract, options.doc)
    except CC2.InputError as error:
        print(f"오류: {error}", file=sys.stderr)
        return 2
    results = run_checks(source)
    passed = all(result["status"] == "PASS" for result in results)
    summary, note = {}, "계약 스키마가 맞지 않아 시나리오별 결과를 계산하지 않았습니다."
    if results[0]["status"] == "PASS":
        try:
            summary = summarize(source)
        except Exception as error:  # 결과를 못 구해도 검사 결과와 마지막 줄은 냅니다.
            note = f"시나리오별 결과를 계산하지 못했습니다: {type(error).__name__}: {error}"
    if options.json:
        print(json.dumps(
            {"passed": passed, "checks": results, "summary": summary}, ensure_ascii=False, indent=2
        ))
    else:
        lines = [result_line(result) for result in results]
        lines += summary_lines(source.contract, summary) if summary else [note]
        lines.append(f"결과: {len(results)}개 중 {sum(r['status'] == 'PASS' for r in results)}개 통과")
        print("\n".join(lines))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
