#!/usr/bin/env python3
"""CC1 모델 계약과 설계서를 검증합니다.

계약(JSON)의 파생값을 다시 계산해 라우팅, 정확도, 토큰 상한, 모델 계열, 예산, 민감도가 서로 맞는지 보고,
설계서(Markdown)의 수치, 구조, 형식이 계약과 맞는지 확인합니다. 표준 라이브러리만 쓰고 네트워크에
접속하지 않습니다.

사용법:
    python3 scripts/verify_model_architecture.py [--contract PATH] [--doc PATH] [--json]

종료 코드:
    0  검사 13개를 모두 통과했습니다.
    1  실패한 검사가 있습니다.
    2  파일이 없거나 계약이 JSON 객체가 아닙니다. 이유는 표준 오류에 씁니다.

지표 함수 8개는 설계서 11절의 정의를 구현한 것이고, 평가 코드에서 불러 쓸 수 있습니다.
"""

from __future__ import annotations

import argparse
import copy
import datetime
import functools
import json
import math
import re
import sys
from bisect import bisect_right
from collections import Counter
from decimal import Decimal
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONTRACT = ROOT / "docs" / "contracts" / "cc1-model-contract.json"
DEFAULT_DOC = ROOT / "docs" / "1-1-model-architecture.md"
TEST_FILE = ROOT / "tests" / "test_model_architecture.py"


# ----------------------------------------------------------------------------------------------
# 계약과 설계서가 지켜야 하는 목록
# ----------------------------------------------------------------------------------------------


def _numbered(prefix: str, last: int) -> tuple[str, ...]:
    return tuple(f"{prefix}{number:02d}" for number in range(1, last + 1))


SCENARIOS = {"optimistic": "낙관", "base": "기본", "conservative": "보수"}

TOP_LEVEL_KEYS = (
    "schema_version", "contract_id", "issue", "as_of", "problem", "tiers", "acceptance", "capacity",
    "training", "parameters", "budget", "gates", "sensitivity", "evidence", "output_record", "derived",
)
TIER_IDS = ("T0", "T1", "T2", "T3", "T4", "T5")
GATE_IDS = ("G1", "G2", "G3", "G4", "G5", "G6", "G7")
SENSITIVITY_IDS = _numbered("S", 17)
EVIDENCE_IDS = _numbered("V", 32) + _numbered("A", 18)
REASON_CODES = (
    "title_unusable", "title_spam", "image_unusable", "detail_image_only", "detail_without_text",
    "accessory_conflict", "bundle", "duplicate_copied", "new_brand", "new_leaf",
    "image_title_conflict", "no_usable_input", "instruction_in_input", "out_of_candidates",
    "model_unavailable",
)

PARAMETER_FIELDS = ("unit", "optimistic", "base", "conservative", "evidence")
PARAMETER_UNITS = {
    "fx.usd_krw": "KRW/USD",
    "run.reprocess_factor": "ratio",
    "run.cap_fill_ratio": "ratio",
    "route.t2_accept": "ratio",
    "route.t3_accept": "ratio",
    "route.t4_accept": "ratio",
    "route.t5_abstain": "ratio",
    "quality.t1_top1": "ratio",
    "quality.recall_at_k": "ratio",
    "quality.t2_precision": "ratio",
    "quality.t3_precision": "ratio",
    "quality.t4_precision": "ratio",
    "quality.t5_best_guess": "ratio",
    "t1.full_passes": "passes",
    "t1.tokens_per_second_per_gpu": "tokens/s",
    "price.gpu_l40s_hour": "USD/GPU-hour",
    "price.decision_input_per_mtok": "USD/1M tokens",
    "t3.tiles_per_product": "tiles",
    "t4.ocr_tiles_per_second_per_gpu": "tiles/s",
    "price.gpu_a100_hour": "USD/GPU-hour",
    "t4.output_tokens_per_call": "tokens",
    "price.arbiter_input_per_mtok": "USD/1M tokens",
    "price.arbiter_output_per_mtok": "USD/1M tokens",
    "train.runs": "runs",
    "train.examples_per_run": "products",
    "train.epochs": "epochs",
    "train.tokens_per_second_per_gpu": "tokens/s",
    "price.gpu_h100_hour": "USD/GPU-hour",
    "teacher.pool_items": "products",
    "teacher.models_per_item": "models",
    "teacher.output_tokens_per_call": "tokens",
    "teacher.adjudication_ratio": "ratio",
    "price.teacher_input_per_mtok": "USD/1M tokens",
    "price.teacher_output_per_mtok": "USD/1M tokens",
    "definition.calls": "calls",
    "human.gold_items": "products",
    "human.labels_per_gold_item": "labels",
    "human.minutes_per_label": "minutes",
    "human.review_queue_items": "products",
    "human.hourly_cost_krw": "KRW/hour",
}
DERIVED_UNITS = {
    "route.t3_entry": "ratio",
    "route.t4_entry": "ratio",
    "t1.gpu_hours": "GPU-hour",
    "t1.cost_usd": "USD",
    "t2.input_tokens": "tokens",
    "t2.cost_usd": "USD",
    "t3.input_tokens": "tokens",
    "t3.cost_usd": "USD",
    "t4.calls": "calls",
    "t4.ocr_tiles": "tiles",
    "t4.ocr_gpu_hours": "GPU-hour",
    "t4.ocr_cost_usd": "USD",
    "t4.api_cost_usd": "USD",
    "train.gpu_hours": "GPU-hour",
    "train.cost_usd": "USD",
    "teacher.cost_usd": "USD",
    "definition.cost_usd": "USD",
    "unit.t1_usd_per_1000": "USD/1000 products",
    "unit.t2_usd_per_1000": "USD/1000 products",
    "unit.t3_usd_per_1000": "USD/1000 products",
    "unit.t4_usd_per_1000": "USD/1000 products",
    "cost.inference_krw": "KRW",
    "cost.training_krw": "KRW",
    "cost.human_krw": "KRW",
    "cost.cc1_total_krw": "KRW",
    "cost.inference_usd_per_million_products": "USD",
    "time.t1_pass_hours": "hour",
    "time.decision_api_hours": "hour",
    "time.ocr_hours": "hour",
    "time.full_run_hours": "hour",
    "time.hours_per_million_products": "hour",
    "time.training_hours": "hour",
    "quality.final_leaf_accuracy": "ratio",
    "quality.auto_accept_precision": "ratio",
    "quality.decision_accuracy": "ratio",
    "quality.retrieval_gap": "ratio",
    "quality.decision_gap": "ratio",
}
CONTRACT_IDS = {**PARAMETER_UNITS, **DERIVED_UNITS}

# 설계서 표에 적는 파생값의 소수 자릿수입니다.
UNIT_DIGITS = {
    "KRW": 0, "tokens": 0, "calls": 0, "tiles": 0,
    "USD": 2, "GPU-hour": 2, "hour": 2,
    "ratio": 4, "USD/1000 products": 4,
}

DOC_TITLE = "1-1 모델 아키텍처 설계서"
EVIDENCE_SECTION = "3. 근거 목록"
EDGE_CASE_SECTION = "10. 엣지 케이스"
SENSITIVITY_SECTION = "13. 민감도와 운영 한도"
LEDGER_SECTION = "14. 계약 수치 대조표"
GATE_SECTION = "15. 파일럿 관문과 위험"

_RULES = _numbered("D", 35)
# H2 제목과, 그 절의 표에 정확히 한 번씩 있어야 하는 행의 첫 칸입니다.
DOC_SECTIONS = {
    "1. 결론": (),
    "2. 문제와 가정": (
        "leaf", "Recall@K", "q", "승인 문턱", "버킷", "타일", "중복 묶음", "D_cal", "D_test", "D_leaf",
    ),
    EVIDENCE_SECTION: EVIDENCE_IDS,
    "4. 데이터 현실": (),
    "5. 상세페이지의 비용과 가치": (),
    "6. 대안 비교": ("P1", "P2", "P3", "P4", "P5", "P6", "P7", "B1", "B2", "B3", "B4", "B5"),
    "7. 아키텍처": TIER_IDS + _RULES[:14],
    "8. 라벨과 학습": _RULES[14:28],
    "9. 보정, 승인, 기권": _RULES[28:],
    EDGE_CASE_SECTION: _numbered("X", 15),
    "11. 오프라인 평가 계약": _numbered("M", 12),
    "12. 예산과 처리 시간": (),
    SENSITIVITY_SECTION: SENSITIVITY_IDS,
    LEDGER_SECTION: tuple(CONTRACT_IDS),
    GATE_SECTION: GATE_IDS + _numbered("R", 7),
    "16. 후속 이슈 인터페이스": ("CKD-36", "CKD-37", "CKD-38"),
}

MODEL_FAMILIES = ("qwen", "google", "openai", "anthropic")
ROUTE_SHARES = ("route.t2_accept", "route.t3_accept", "route.t4_accept", "route.t5_abstain")
TOTAL_COST = "cost.cc1_total_krw"

SHARE_TOLERANCE = 1e-9
VALUE_TOLERANCE = 1e-4
VALUE_DIGITS = 4


# ----------------------------------------------------------------------------------------------
# 오프라인 평가 지표(설계서 11절)
# ----------------------------------------------------------------------------------------------

# 승인 문턱 후보: 0.50부터 0.99까지 0.01 간격입니다.
THRESHOLD_GRID = tuple(step / 100 for step in range(50, 100))


def _sampled(rows) -> list:
    """빈 표본으로 낸 지표가 관문을 통과하는 일을 막습니다."""
    rows = list(rows)
    if not rows:
        raise ValueError("표본이 하나도 없어 지표를 구할 수 없습니다.")
    return rows


def _paired(left, right) -> list[tuple]:
    left, right = list(left), list(right)
    if len(left) != len(right):
        raise ValueError(f"두 목록의 길이가 다릅니다: {len(left)}, {len(right)}")
    return list(zip(left, right))


def _path_to_top(node, parent) -> list:
    """노드에서 대분류까지의 경로입니다. 자신을 포함하고 가상 루트는 뺍니다."""
    path = []
    while True:
        if node not in parent:
            raise ValueError(f"카테고리 트리에 없는 노드입니다: {node!r}")
        if node in path:
            raise ValueError(f"카테고리 트리에 순환이 있습니다: {node!r}")
        path.append(node)
        node = parent[node]
        if node is None:
            return path


def hierarchical_prf(rows, parent) -> dict[str, float]:
    """계층 정밀도, 재현율, F1입니다. 예측과 정답 경로가 겹치는 노드 수를 전 상품에서 더해 나눕니다."""
    overlap = predicted_nodes = gold_nodes = 0
    for gold, predicted in _sampled(rows):
        gold_path = _path_to_top(gold, parent)
        predicted_path = _path_to_top(predicted, parent)
        overlap += len(set(gold_path) & set(predicted_path))
        gold_nodes += len(gold_path)
        predicted_nodes += len(predicted_path)
    return {
        "precision": overlap / predicted_nodes,
        "recall": overlap / gold_nodes,
        "f1": 2 * overlap / (predicted_nodes + gold_nodes),
    }


def lca_f1(rows, parent) -> float:
    """최저 공통 조상에서 예측까지, 정답까지의 경로로 상품마다 F1을 구해 평균합니다."""
    scores = []
    for gold, predicted in _sampled(rows):
        gold_path = _path_to_top(gold, parent)
        predicted_path = _path_to_top(predicted, parent)
        shared = len(set(gold_path) & set(predicted_path))
        # 두 경로에서 겹치는 노드는 최저 공통 조상 하나뿐입니다. 대분류가 다르면(shared가 0) 가상 루트입니다.
        gold_length = len(gold_path) - shared + 1
        predicted_length = len(predicted_path) - shared + 1
        scores.append(2 / (gold_length + predicted_length))
    return math.fsum(scores) / len(scores)


def leaf_f1(rows) -> dict[str, float]:
    """leaf Micro-F1(최종 leaf 정확도)과, 정답에 나온 leaf마다 구한 F1의 단순 평균인 Macro-F1입니다."""
    rows = _sampled(rows)
    gold_counts = Counter(gold for gold, _ in rows)
    predicted_counts = Counter(predicted for _, predicted in rows)
    hits = Counter(gold for gold, predicted in rows if gold == predicted)
    per_leaf = [2 * hits[leaf] / (gold_counts[leaf] + predicted_counts[leaf]) for leaf in gold_counts]
    return {"micro": sum(hits.values()) / len(rows), "macro": math.fsum(per_leaf) / len(per_leaf)}


def recall_at_k(candidates, golds, k) -> float:
    """점수가 높은 후보 k개와 허용 leaf 집합이 하나라도 겹치는 상품의 비율입니다.

    golds의 원소는 허용 leaf ID를 모은 list, tuple, set이고, 하나뿐이면 str로 줘도 됩니다.
    str은 글자로 쪼개지 않고 leaf ID 하나로 봅니다.
    """
    if k < 1:
        raise ValueError(f"k는 1 이상이어야 합니다: {k}")
    hits = []
    for ranked, gold in _sampled(_paired(candidates, golds)):
        allowed = {gold} if isinstance(gold, str) else set(gold)
        hits.append(not allowed.isdisjoint(ranked[:k]))
    return sum(hits) / len(hits)


def expected_calibration_error(confidences, correct, bins=15) -> float:
    """q를 폭이 같은 칸으로 나눠, 칸마다 평균 q와 정확도의 차를 표본 수로 가중 평균합니다."""
    pairs = _sampled(_paired(confidences, correct))
    edges = [step / bins for step in range(1, bins)]
    gaps = [0.0] * bins
    for confidence, is_correct in pairs:
        if not 0 <= confidence <= 1:
            raise ValueError(f"확률은 0 이상 1 이하여야 합니다: {confidence}")
        # 경계값은 위 칸에 들어가고, 1은 마지막 칸에 들어갑니다.
        gaps[bisect_right(edges, confidence)] += confidence - bool(is_correct)
    return math.fsum(abs(gap) for gap in gaps) / len(pairs)


def coverage_accuracy(confidences, correct) -> list[tuple[float, float]]:
    """q가 높은 순서로 받아들일 때의 (누적 비율, 누적 정확도)입니다. q가 같으면 한 점으로 묶습니다."""
    pairs = sorted(_paired(confidences, correct), key=lambda pair: pair[0], reverse=True)
    curve = []
    hits = 0
    for accepted, (confidence, is_correct) in enumerate(pairs, start=1):
        hits += bool(is_correct)
        if accepted == len(pairs) or pairs[accepted][0] != confidence:
            curve.append((accepted / len(pairs), hits / accepted))
    return curve


def _probability_of_at_least(successes: int, trials: int, rate: float) -> float:
    """성공 확률이 rate일 때 trials번 가운데 successes번 이상 성공할 확률입니다."""
    term = math.exp(
        math.lgamma(trials + 1) - math.lgamma(successes + 1) - math.lgamma(trials - successes + 1)
        + successes * math.log(rate) + (trials - successes) * math.log1p(-rate)
    )
    total = term
    for count in range(successes, trials):
        term *= (trials - count) / (count + 1) * rate / (1 - rate)
        total += term
        if term <= total * 1e-17:
            break
    return total


def clopper_pearson_lower(successes, trials, confidence=0.95) -> float:
    """성공 비율의 단측 Clopper-Pearson 하한입니다. successes가 0이면 0.0입니다."""
    if not 0 <= successes <= trials:
        raise ValueError(f"성공 수는 0 이상 시행 수 이하여야 합니다: {successes}, {trials}")
    if not 0.5 <= confidence < 1:
        raise ValueError(f"신뢰수준은 0.5 이상 1 미만이어야 합니다: {confidence}")
    if successes == 0:
        return 0.0
    # 관측 비율에서는 꼬리 확률이 0.5 이상이므로, 하한은 언제나 0과 관측 비율 사이에 있습니다.
    low, high = 0.0, successes / trials
    while high - low > 1e-12:
        middle = (low + high) / 2
        if _probability_of_at_least(successes, trials, middle) < 1 - confidence:
            low = middle
        else:
            high = middle
    return low


def select_threshold(scores, correct, floor, confidence=0.95) -> float | None:
    """q가 문턱 이상인 표본의 정밀도 하한이 floor 이상이 되는 가장 작은 문턱입니다. 없으면 None입니다."""
    pairs = _paired(scores, correct)
    for threshold in THRESHOLD_GRID:
        accepted = [bool(is_correct) for score, is_correct in pairs if score >= threshold]
        if accepted and clopper_pearson_lower(sum(accepted), len(accepted), confidence) >= floor:
            return threshold
    return None


# ----------------------------------------------------------------------------------------------
# 비용, 시간, 정확도 모델(설계서 12절의 식)
# ----------------------------------------------------------------------------------------------


def derive(contract: dict, scenario: str) -> dict[str, float]:
    """계약의 파생값 37개를 구합니다. 반올림하지 않은 값입니다."""
    p = {name: entry[scenario] for name, entry in contract["parameters"].items()}
    t1, t2, t3, t4 = (contract["tiers"][tier] for tier in ("T1", "T2", "T3", "T4"))
    training, capacity = contract["training"], contract["capacity"]

    products = contract["problem"]["products_total"]
    millions = products / 10**6
    handled = products * p["run.reprocess_factor"]
    fill = p["run.cap_fill_ratio"]
    tiles = p["t3.tiles_per_product"]
    t2_tokens = t2["max_input_tokens"] * fill
    t3_tokens = t2_tokens + (
        tiles * t3["input_budget_tokens"]["detail_tiles"] / t3["image_limits"]["max_tiles"]
    )
    arbiter_call_usd = (
        t4["max_input_tokens"] * fill * p["price.arbiter_input_per_mtok"]
        + p["t4.output_tokens_per_call"] * p["price.arbiter_output_per_mtok"]
    ) / 10**6
    teacher_call_usd = (
        training["teacher_max_input_tokens"] * fill * p["price.teacher_input_per_mtok"]
        + p["teacher.output_tokens_per_call"] * p["price.teacher_output_per_mtok"]
    ) / 10**6
    accepted_correct = (
        p["route.t2_accept"] * p["quality.t2_precision"]
        + p["route.t3_accept"] * p["quality.t3_precision"]
        + p["route.t4_accept"] * p["quality.t4_precision"]
    )

    d = {}
    d["route.t3_entry"] = 1 - p["route.t2_accept"]
    d["route.t4_entry"] = d["route.t3_entry"] - p["route.t3_accept"]

    d["t1.gpu_hours"] = (
        handled * p["t1.full_passes"] * t1["max_input_tokens"] * fill
        / p["t1.tokens_per_second_per_gpu"] / 3600
    )
    d["t1.cost_usd"] = d["t1.gpu_hours"] * p["price.gpu_l40s_hour"]
    d["t2.input_tokens"] = handled * t2_tokens
    d["t2.cost_usd"] = d["t2.input_tokens"] * p["price.decision_input_per_mtok"] / 10**6
    d["t3.input_tokens"] = handled * d["route.t3_entry"] * t3_tokens
    d["t3.cost_usd"] = d["t3.input_tokens"] * p["price.decision_input_per_mtok"] / 10**6
    d["t4.calls"] = handled * d["route.t4_entry"]
    d["t4.ocr_tiles"] = d["t4.calls"] * tiles
    d["t4.ocr_gpu_hours"] = d["t4.ocr_tiles"] / p["t4.ocr_tiles_per_second_per_gpu"] / 3600
    d["t4.ocr_cost_usd"] = d["t4.ocr_gpu_hours"] * p["price.gpu_a100_hour"]
    d["t4.api_cost_usd"] = d["t4.calls"] * arbiter_call_usd

    d["train.gpu_hours"] = (
        p["train.runs"] * p["train.examples_per_run"] * p["train.epochs"]
        * t1["max_input_tokens"] * fill / p["train.tokens_per_second_per_gpu"] / 3600
    )
    d["train.cost_usd"] = d["train.gpu_hours"] * p["price.gpu_h100_hour"]
    d["teacher.cost_usd"] = p["teacher.pool_items"] * (
        p["teacher.models_per_item"] * teacher_call_usd
        + p["teacher.adjudication_ratio"] * arbiter_call_usd
    )
    d["definition.cost_usd"] = (
        p["definition.calls"]
        * (
            training["definition_max_input_tokens"] * p["price.arbiter_input_per_mtok"]
            + training["definition_max_output_tokens"] * p["price.arbiter_output_per_mtok"]
        )
        / 10**6
    )

    d["unit.t1_usd_per_1000"] = (
        1000 * t1["max_input_tokens"] * fill / p["t1.tokens_per_second_per_gpu"] / 3600
        * p["price.gpu_l40s_hour"]
    )
    d["unit.t2_usd_per_1000"] = t2_tokens * p["price.decision_input_per_mtok"] / 1000
    d["unit.t3_usd_per_1000"] = t3_tokens * p["price.decision_input_per_mtok"] / 1000
    d["unit.t4_usd_per_1000"] = 1000 * (
        arbiter_call_usd
        + tiles / p["t4.ocr_tiles_per_second_per_gpu"] / 3600 * p["price.gpu_a100_hour"]
    )

    d["cost.inference_krw"] = (
        d["t1.cost_usd"] + d["t2.cost_usd"] + d["t3.cost_usd"]
        + d["t4.ocr_cost_usd"] + d["t4.api_cost_usd"]
    ) * p["fx.usd_krw"]
    d["cost.training_krw"] = (
        d["train.cost_usd"] + d["teacher.cost_usd"] + d["definition.cost_usd"]
    ) * p["fx.usd_krw"]
    d["cost.human_krw"] = (
        (p["human.gold_items"] * p["human.labels_per_gold_item"] + p["human.review_queue_items"])
        * p["human.minutes_per_label"] / 60 * p["human.hourly_cost_krw"]
    )
    d[TOTAL_COST] = d["cost.inference_krw"] + d["cost.training_krw"] + d["cost.human_krw"]
    d["cost.inference_usd_per_million_products"] = (
        d["cost.inference_krw"] / p["fx.usd_krw"] / millions
    )

    d["time.t1_pass_hours"] = d["t1.gpu_hours"] / p["t1.full_passes"] / capacity["t1_gpus"]
    d["time.decision_api_hours"] = (d["t2.input_tokens"] + d["t3.input_tokens"]) / (
        capacity["decision_tokens_per_minute"] * capacity["decision_planned_utilization"] * 60
    )
    d["time.ocr_hours"] = d["t4.ocr_gpu_hours"] / capacity["ocr_gpus"]
    d["time.full_run_hours"] = (
        d["time.t1_pass_hours"] + d["time.decision_api_hours"] + d["time.ocr_hours"]
        + capacity["t4_batch_window_hours"]
    )
    d["time.hours_per_million_products"] = d["time.full_run_hours"] / millions
    d["time.training_hours"] = d["train.gpu_hours"] / capacity["train_gpus"]

    d["quality.final_leaf_accuracy"] = (
        accepted_correct + p["route.t5_abstain"] * p["quality.t5_best_guess"]
    )
    d["quality.auto_accept_precision"] = accepted_correct / (1 - p["route.t5_abstain"])
    d["quality.decision_accuracy"] = d["quality.final_leaf_accuracy"] / p["quality.recall_at_k"]
    d["quality.retrieval_gap"] = 1 - p["quality.recall_at_k"]
    d["quality.decision_gap"] = p["quality.recall_at_k"] - d["quality.final_leaf_accuracy"]
    return d


def with_overrides(contract: dict, overrides: dict) -> dict:
    """JSON Pointer가 가리키는 값만 바꾼 사본입니다. 계약에 없는 위치를 가리키면 예외를 냅니다."""
    changed = copy.deepcopy(contract)
    for pointer, value in overrides.items():
        if not pointer.startswith("/"):
            raise ValueError(f"JSON Pointer가 아닙니다: {pointer}")
        keys = [key.replace("~1", "/").replace("~0", "~") for key in pointer[1:].split("/")]
        node = changed
        for key in keys[:-1]:
            node = node[key]
        if keys[-1] not in node:
            raise KeyError(pointer)
        node[keys[-1]] = value
    return changed


def breakeven(contract: dict, scenario: str) -> dict[str, float | None]:
    """총비용이 CC1 상한에 닿는 타일 수와 T4 진입 비율입니다.

    T3에 들어온 상품을 모두 T4로 보내도 상한 안이면 T4 진입 비율은 None입니다.
    """
    current = derive(contract, scenario)
    room = contract["budget"]["cc1_cap_krw"] - current[TOTAL_COST]

    def extra_cost(steps: dict[str, float]) -> float:
        overrides = {
            f"/parameters/{name}/{scenario}": contract["parameters"][name][scenario] + step
            for name, step in steps.items()
        }
        return derive(with_overrides(contract, overrides), scenario)[TOTAL_COST] - current[TOTAL_COST]

    tiles = contract["parameters"]["t3.tiles_per_product"][scenario]
    t4_entry = current["route.t4_entry"] + 0.01 * room / extra_cost(
        {"route.t3_accept": -0.01, "route.t4_accept": 0.01}
    )
    return {
        "tiles_per_product": tiles + room / extra_cost({"t3.tiles_per_product": 1}),
        "t4_entry_ratio": t4_entry if t4_entry <= current["route.t3_entry"] else None,
    }


# ----------------------------------------------------------------------------------------------
# 설계서 읽기
# ----------------------------------------------------------------------------------------------

_FENCE = re.compile(r"^\s*(`{3,}|~{3,})(.*)$")
_QUOTE = re.compile(r"^\s*(?:>\s?)+")
_HEADING = re.compile(r"^ {0,3}(#{1,6})(?:\s+(.*?))??(?:\s+#+)?\s*$")
_LIST_ITEM = re.compile(r"^\s*(?:[-*+]|\d{1,9}[.)])\s+")
_TABLE_RULE = re.compile(r"^\s*\|?\s*:?-+:?\s*(?:\|\s*:?-+:?\s*)*\|?\s*$")
_CELL_BORDER = re.compile(r"(?<!\\)\|")


class Row(NamedTuple):
    line: int
    cells: list[str]

    @property
    def name(self) -> str:
        """행의 이름, 곧 백틱과 별표를 뺀 첫 칸입니다."""
        return plain(self.cells[0])


class Table(NamedTuple):
    section: str
    line: int
    header: list[str]
    rows: list[Row]

    def cell(self, row: Row, column: str) -> str | None:
        """열 이름으로 칸을 찾습니다. 열이 없거나 칸이 모자라면 None입니다."""
        if column not in self.header:
            return None
        index = self.header.index(column)
        return row.cells[index] if index < len(row.cells) else None


class Document(NamedTuple):
    headings: list[tuple[int, str]]  # (단계, 제목)
    tables: list[Table]
    blocks: list[tuple[int, str]]  # 표와 코드 블록 밖의 문단과 목록 항목 (줄 번호, 글)
    lines: list[tuple[int, str]]  # 코드 블록 밖의 모든 줄 (줄 번호, 줄)


def plain(cell: str) -> str:
    return re.sub(r"[`*]", "", cell).strip()


def _split_cells(line: str) -> list[str]:
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|") and not line.endswith("\\|"):
        line = line[:-1]
    return [cell.strip() for cell in _CELL_BORDER.split(line)]


def parse_document(text: str) -> Document:
    """설계서를 제목, 표, 문단으로 나눕니다. 코드 블록 안의 글은 버립니다."""
    headings, tables, blocks, visible = [], [], [], []
    fence = ""
    for number, line in enumerate(text.split("\n"), start=1):
        mark = _FENCE.match(line)
        if fence:
            if mark and mark[1].startswith(fence) and not mark[2].strip():
                fence = ""
        elif mark and not (mark[1][0] == "`" and "`" in mark[2]):
            fence = mark[1]
            visible.append((number, ""))  # 코드 블록은 앞뒤 문단을 끊습니다.
        else:
            visible.append((number, _QUOTE.sub("", line)))

    section = ""
    table = None
    paragraph: list[str] = []
    for index, (number, line) in enumerate(visible):
        heading = _HEADING.match(line)
        if heading or not line.strip() or _LIST_ITEM.match(line):
            table = None
            paragraph = []
        if heading:
            title = (heading[2] or "").strip()
            headings.append((len(heading[1]), title))
            if len(heading[1]) <= 2:
                section = title
        elif not line.strip():
            continue
        elif table:
            if number > table.line + 1:
                table.rows.append(Row(number, _split_cells(line)))
        elif _starts_table(visible, index):
            table = Table(section, number, [plain(cell) for cell in _split_cells(line)], [])
            tables.append(table)
            paragraph = []
        elif paragraph:
            paragraph.append(line)
            blocks[-1] = (blocks[-1][0], "\n".join(paragraph))
        else:
            paragraph = [line]
            blocks.append((number, line))
    return Document(headings, tables, blocks, visible)


def _starts_table(visible: list[tuple[int, str]], index: int) -> bool:
    """다음 줄이 구분선(`| -- | -- |`)이면 표의 머리글입니다."""
    if "|" not in visible[index][1] or index + 1 == len(visible):
        return False
    following = visible[index + 1][1]
    return "|" in following and _TABLE_RULE.match(following) is not None


# ----------------------------------------------------------------------------------------------
# 검사 C01부터 C13까지. 검사 함수는 어긴 내용을 목록으로 돌려주고, 비어 있으면 통과입니다.
# ----------------------------------------------------------------------------------------------


class Source:
    """검사 대상인 계약과 설계서입니다."""

    def __init__(self, contract: dict, doc_text: str) -> None:
        self.contract = contract
        self.doc_text = doc_text

    @functools.cached_property
    def document(self) -> Document:
        return parse_document(self.doc_text)

    def parameter(self, name: str, scenario: str) -> float:
        return self.contract["parameters"][name][scenario]


def _is_finite_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _is_text(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _at_most(value: float, limit: float) -> bool:
    """이진 소수의 끝자리 오차를 뺀 value <= limit입니다. NaN이 섞이면 거짓입니다."""
    return value <= limit + SHARE_TOLERANCE


def _same_value(found, expected) -> bool:
    if found is None or expected is None:
        return found is expected
    return _is_finite_number(found) and abs(found - expected) <= VALUE_TOLERANCE


def _key_problems(label: str, node, expected) -> list[str]:
    if not isinstance(node, dict):
        return [f"{label}: 객체가 아닙니다"]
    problems = []
    missing = [key for key in expected if key not in node]
    extra = [key for key in node if key not in expected]
    if missing:
        problems.append(f"{label}: 빠진 키 {', '.join(missing)}")
    if extra:
        problems.append(f"{label}: 정하지 않은 키 {', '.join(extra)}")
    return problems


def check_schema(source: Source) -> list[str]:
    """C01"""
    contract = source.contract
    problems = _key_problems("최상위", contract, TOP_LEVEL_KEYS)
    if problems:
        return problems
    problems += _key_problems("tiers", contract["tiers"], TIER_IDS)
    problems += _key_problems("gates", contract["gates"], GATE_IDS)
    problems += _key_problems("parameters", contract["parameters"], PARAMETER_UNITS)
    if [item["id"] for item in contract["sensitivity"]] != list(SENSITIVITY_IDS):
        problems.append("sensitivity: ID가 S01부터 S17까지의 순서와 다릅니다")
    if contract["output_record"]["reason_codes"]["enum"] != list(REASON_CODES):
        problems.append("output_record.reason_codes: 이유 코드 15개가 정한 값이나 순서와 다릅니다")
    if problems:
        return problems
    for name, unit in PARAMETER_UNITS.items():
        entry = contract["parameters"][name]
        field_problems = _key_problems(name, entry, PARAMETER_FIELDS)
        if field_problems:
            problems += field_problems
            continue
        if entry["unit"] != unit:
            problems.append(f"{name}: 단위가 {unit}이 아니라 {entry['unit']!r}입니다")
        for scenario in SCENARIOS:
            if not _is_finite_number(entry[scenario]):
                problems.append(f"{name}: {scenario} 값 {entry[scenario]!r}이 유한한 수가 아닙니다")
    return problems


def check_evidence(source: Source) -> list[str]:
    """C02"""
    evidence = source.contract["evidence"]
    problems = _key_problems("evidence", evidence, EVIDENCE_IDS)
    for name, entry in source.contract["parameters"].items():
        references = entry["evidence"]
        if not isinstance(references, list) or not references:
            problems.append(f"{name}: 근거가 없습니다")
            continue
        for reference in references:
            if reference not in evidence:
                problems.append(f"{name}: 근거 {reference}가 evidence에 없습니다")
    for name, entry in evidence.items():
        problems += _evidence_problems(name, entry)
    return problems


def _evidence_problems(name: str, entry) -> list[str]:
    verified = name.startswith("V")
    fields = ("kind", "claim", "sources", "checked_on") if verified else ("kind", "claim", "basis")
    problems = _key_problems(f"evidence.{name}", entry, fields)
    if problems:
        return problems
    kind = "verified" if verified else "assumption"
    if entry["kind"] != kind:
        problems.append(f"evidence.{name}: kind가 {kind}가 아닙니다")
    if not _is_text(entry["claim"]):
        problems.append(f"evidence.{name}: claim이 비어 있습니다")
    if verified:
        sources = entry["sources"]
        if not isinstance(sources, list) or not sources:
            problems.append(f"evidence.{name}: sources가 비어 있습니다")
        elif not all(isinstance(url, str) and re.fullmatch(r"https://[^\s/]+\S*", url) for url in sources):
            problems.append(f"evidence.{name}: sources에 https URL이 아닌 값이 있습니다")
        if not _is_date(entry["checked_on"]):
            problems.append(f"evidence.{name}: checked_on이 YYYY-MM-DD 날짜가 아닙니다")
    elif not _is_text(entry["basis"]):
        problems.append(f"evidence.{name}: basis가 비어 있습니다")
    return problems


def _is_date(value) -> bool:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        return False
    try:
        datetime.date.fromisoformat(value)
    except ValueError:
        return False
    return True


def check_routing(source: Source) -> list[str]:
    """C03"""
    problems = []
    for scenario, label in SCENARIOS.items():
        shares = {name: source.parameter(name, scenario) for name in ROUTE_SHARES}
        total = math.fsum(shares.values())
        if not abs(total - 1) <= SHARE_TOLERANCE:
            problems.append(f"{label}: 승인 비율과 기권 비율의 합이 {total:.6f}입니다")
        for name, share in shares.items():
            if not 0 <= share <= 1:
                problems.append(f"{label}: {name} {share}이 0과 1 사이가 아닙니다")
    return problems


def check_accuracy(source: Source) -> list[str]:
    """C04"""
    problems = []
    floors = source.contract["acceptance"]["floors"]
    finals = {}
    for scenario, label in SCENARIOS.items():
        final = finals[scenario] = derive(source.contract, scenario)["quality.final_leaf_accuracy"]
        chain = [
            ("quality.t1_top1", source.parameter("quality.t1_top1", scenario)),
            ("quality.final_leaf_accuracy", final),
            ("quality.recall_at_k", source.parameter("quality.recall_at_k", scenario)),
            ("상한", 1),
        ]
        precisions = [
            (name, source.parameter(name, scenario))
            for name in (
                "quality.t5_best_guess", "quality.t4_precision",
                "quality.t3_precision", "quality.t2_precision",
            )
        ]
        for ordered in (chain, precisions):
            for (low_name, low), (high_name, high) in zip(ordered, ordered[1:]):
                if not _at_most(low, high):
                    problems.append(f"{label}: {low_name} {low:.4f}이 {high_name} {high:.4f}보다 큽니다")
        for tier in ("T2", "T3", "T4"):
            precision = source.parameter(f"quality.{tier.lower()}_precision", scenario)
            if not _at_most(floors[tier], precision):
                problems.append(f"{label}: {tier} 정밀도 {precision}이 바닥값 {floors[tier]}보다 작습니다")
    if not (
        _at_most(finals["base"], finals["optimistic"])
        and _at_most(finals["conservative"], finals["base"])
    ):
        problems.append("최종 정확도가 낙관, 기본, 보수 순서로 커지는 곳이 있습니다")
    return problems


def check_budgets(source: Source) -> list[str]:
    """C05"""
    contract = source.contract
    tiers, training = contract["tiers"], contract["training"]
    problems = []

    def expect(label: str, found: float, expected: float) -> None:
        if not abs(found - expected) <= SHARE_TOLERANCE:
            problems.append(f"{label}: {found:,}이고 {expected:,}이어야 합니다")

    for name, tier in tiers.items():
        parts = tier["input_budget_tokens"]
        expect(f"{name} 구성 토큰 합", sum(parts.values()), tier["max_input_tokens"])
        if name in ("T1", "T2", "T3", "T4"):
            limits = tier["image_limits"]
            per_image = limits["max_tokens_per_image"]
            expect(f"{name} 대표 이미지 토큰", parts["main_image"], per_image)
            if "detail_tiles" in parts:
                expect(f"{name} 상세 타일 토큰", parts["detail_tiles"], limits["max_tiles"] * per_image)
    expect(
        "교사 구성 토큰 합",
        sum(training["teacher_input_budget_tokens"].values()),
        training["teacher_max_input_tokens"],
    )
    expect("하드 네거티브 비율 합", math.fsum(training["hard_negative_mix"].values()), 1)

    pool = training["label_pool"]
    pool_total = pool["random"] + pool["per_leaf"] * contract["problem"]["leaf_classes"] + pool["relabel"]
    gold_total = sum(training["gold_split"].values())
    for scenario, label in SCENARIOS.items():
        expect(f"{label} 라벨 풀 합", pool_total, source.parameter("teacher.pool_items", scenario))
        expect(f"{label} 정답 분할 합", gold_total, source.parameter("human.gold_items", scenario))
        for name, limit_name, limit in (
            ("t3.tiles_per_product", "T3 타일 상한", tiers["T3"]["image_limits"]["max_tiles"]),
            ("t3.tiles_per_product", "T4 OCR 타일 상한", tiers["T4"]["ocr"]["max_tiles"]),
            ("t4.output_tokens_per_call", "T4 출력 상한", tiers["T4"]["max_output_tokens"]),
        ):
            value = source.parameter(name, scenario)
            if not _at_most(value, limit):
                problems.append(f"{label}: {name} {value:,}이 {limit_name} {limit:,}보다 큽니다")
    return problems


def check_families(source: Source) -> list[str]:
    """C06"""
    tiers, training = source.contract["tiers"], source.contract["training"]
    problems = []

    def family(label: str, model) -> str:
        found = model.get("family") if isinstance(model, dict) else None
        if found not in MODEL_FAMILIES:
            problems.append(f"{label} 모델의 계열 {found!r}이 {', '.join(MODEL_FAMILIES)} 가운데 하나가 아닙니다")
        return found

    primary = {tier: family(f"{tier} 기본", tiers[tier]["primary"]) for tier in ("T1", "T2", "T4")}
    fallback = {
        "T1": primary["T1"],
        "T2": family("T2 예비", tiers["T2"]["fallback"]),
        "T4": family("T4 예비", tiers["T4"]["fallback"]),
    }
    teachers = [family("교사", model) for model in training["teachers"]]
    adjudicator = family("중재 교사", training["adjudicator"])

    for label, families in (("기본", primary), ("예비", fallback)):
        if len(set(families.values())) != len(families):
            problems.append(f"{label} 조합의 T1, T2, T4 계열이 겹칩니다: {', '.join(map(str, families.values()))}")
    for role in ("primary", "fallback"):
        if tiers["T3"][role] != tiers["T2"][role]:
            problems.append(f"T3의 {role}가 T2와 다릅니다")
    if primary["T2"] in teachers + [adjudicator]:
        problems.append(f"T2의 계열 {primary['T2']}가 교사나 중재 교사의 계열과 같습니다")
    if primary["T4"] == adjudicator:
        problems.append(f"T4의 계열 {primary['T4']}가 중재 교사의 계열과 같습니다")
    return problems


def check_derived(source: Source) -> list[str]:
    """C07"""
    derived = source.contract["derived"]
    problems = _key_problems("derived", derived, ("units", *SCENARIOS, "breakeven"))
    if problems:
        return problems
    if derived["units"] != DERIVED_UNITS:
        problems.append("derived.units가 정한 ID와 단위와 다릅니다")
    problems += _key_problems("derived.breakeven", derived["breakeven"], SCENARIOS)
    for scenario in SCENARIOS:
        for label, recorded, expected in (
            (f"derived.{scenario}", derived[scenario], derive(source.contract, scenario)),
            (
                f"derived.breakeven.{scenario}",
                derived["breakeven"].get(scenario),
                breakeven(source.contract, scenario),
            ),
        ):
            key_problems = _key_problems(label, recorded, expected)
            if key_problems:
                problems += key_problems
                continue
            for name, value in expected.items():
                value = None if value is None else round(value, VALUE_DIGITS)
                if not _same_value(recorded[name], value):
                    problems.append(f"{label}[{name}]: {recorded[name]!r}, 다시 계산한 값은 {value!r}입니다")
    return problems


def check_cost(source: Source) -> list[str]:
    """C08"""
    contract = source.contract
    budget, gates = contract["budget"], contract["gates"]
    cap, guideline = budget["cc1_cap_krw"], budget["guideline_krw"]
    derived = {scenario: derive(contract, scenario) for scenario in SCENARIOS}
    totals = {scenario: values[TOTAL_COST] for scenario, values in derived.items()}
    problems = []
    for scenario, label in SCENARIOS.items():
        if not _at_most(totals[scenario], cap):
            problems.append(f"{label}: 총비용 {totals[scenario]:,.0f}원이 CC1 상한 {cap:,}원을 넘습니다")
    if not (
        _at_most(totals["optimistic"], totals["base"])
        and _at_most(totals["base"], totals["conservative"])
    ):
        problems.append("총비용이 낙관, 기본, 보수 순서로 작아지는 곳이 있습니다")
    if cap + budget["cc2_reserved_krw"] != contract["problem"]["budget_total_krw"]:
        problems.append("CC1 상한과 CC2 예약의 합이 총예산과 다릅니다")
    if sum(guideline.values()) != cap:
        problems.append("추론, 학습, 사람 배분의 합이 CC1 상한과 다릅니다")
    worst = derived["conservative"]
    for part, label in (("inference", "추론"), ("training", "학습"), ("human", "사람")):
        spent = worst[f"cost.{part}_krw"]
        if not _at_most(spent, guideline[part]):
            problems.append(f"보수: {label} 비용 {spent:,.0f}원이 배분 {guideline[part]:,}원을 넘습니다")
    for gate, name in (
        ("G6", "cost.inference_usd_per_million_products"),
        ("G7", "time.hours_per_million_products"),
    ):
        expected = math.ceil(round(worst[name], VALUE_DIGITS))
        if gates[gate]["threshold"] != expected:
            problems.append(f"{gate}의 기준 {gates[gate]['threshold']}이 보수 파생값을 올림한 {expected}과 다릅니다")
    return problems


def check_entry_limits(source: Source) -> list[str]:
    """C09"""
    problems = []
    for scenario, label in SCENARIOS.items():
        derived = derive(source.contract, scenario)
        for tier in ("T3", "T4"):
            entry = derived[f"route.{tier.lower()}_entry"]
            limit = source.contract["tiers"][tier]["max_entry_ratio"]
            if not _at_most(entry, limit):
                problems.append(f"{label}: {tier} 진입 비율 {entry:.4f}이 상한 {limit}보다 큽니다")
    return problems


def sensitivity_total(contract: dict, item: dict) -> float:
    """민감도 항목 하나의 값을 덮어쓰고 다시 계산한 총비용입니다."""
    return derive(with_overrides(contract, item["overrides"]), item["scenario"])[TOTAL_COST]


def check_sensitivity(source: Source) -> list[str]:
    """C10"""
    contract = source.contract
    problems = []
    for item in contract["sensitivity"]:
        total = sensitivity_total(contract, item)
        if not _same_value(item["expected_total_krw"], round(total, VALUE_DIGITS)):
            problems.append(
                f"{item['id']}: 총비용 {item['expected_total_krw']!r}, "
                f"다시 계산한 값은 {round(total, VALUE_DIGITS)!r}입니다"
            )
        for flag, limit in (
            ("within_cc1_cap", contract["budget"]["cc1_cap_krw"]),
            ("within_total_budget", contract["problem"]["budget_total_krw"]),
        ):
            if item[flag] is not (total <= limit):
                problems.append(f"{item['id']}: {flag}가 다시 계산한 결과와 다릅니다")
        if not _is_text(item["label"]):
            problems.append(f"{item['id']}: label이 비어 있습니다")
    return problems


def _parse_number(cell: str | None) -> Decimal | None:
    text = plain(cell or "")
    if not re.fullmatch(r"-?[0-9][0-9,]*(?:\.[0-9]+)?", text):
        return None
    return Decimal(text.replace(",", ""))


def check_document_numbers(source: Source) -> list[str]:
    """C11"""
    contract, problems = source.contract, []
    sensitivity = {item["id"]: item for item in contract["sensitivity"]}
    ledger = Counter()

    def compare(row: Row, column: str, found, expected) -> None:
        if found != expected:
            problems.append(f"{row.line}행 {row.name}의 {column}: 문서 {found}, 계약 {expected}")

    for table in source.document.tables:
        in_ledger = table.section == LEDGER_SECTION
        has_scenarios = all(label in table.header for label in SCENARIOS.values())
        for row in table.rows:
            name = row.name
            if name in CONTRACT_IDS:
                ledger[name] += in_ledger
                if has_scenarios:
                    for scenario, label in SCENARIOS.items():
                        if name in PARAMETER_UNITS:
                            expected = Decimal(str(source.parameter(name, scenario)))
                        else:
                            digits = UNIT_DIGITS[DERIVED_UNITS[name]]
                            expected = Decimal(f"{contract['derived'][scenario][name]:.{digits}f}")
                        compare(row, label, _parse_number(table.cell(row, label)), expected)
                elif in_ledger:
                    problems.append(f"{row.line}행 {name}: 표에 낙관, 기본, 보수 열이 없습니다")
            elif table.section == SENSITIVITY_SECTION and name in sensitivity:
                item = sensitivity[name]
                cost = Decimal(f"{item['expected_total_krw']:.0f}")
                compare(row, "총비용(KRW)", _parse_number(table.cell(row, "총비용(KRW)")), cost)
                within = "이내" if item["within_cc1_cap"] else "초과"
                compare(row, "CC1 상한", plain(table.cell(row, "CC1 상한") or ""), within)
            elif table.section == GATE_SECTION and name in GATE_IDS:
                first = re.search(r"[0-9][0-9,]*(?:\.[0-9]+)?", table.cell(row, "기준") or "")
                threshold = Decimal(str(contract["gates"][name]["threshold"]))
                compare(row, "기준", _parse_number(first[0]) if first else None, threshold)
    for name in CONTRACT_IDS:
        if ledger[name] != 1:
            problems.append(f"'{LEDGER_SECTION}' 절에 {name} 행이 {ledger[name]}번 있습니다")
    return problems


def check_document_structure(source: Source) -> list[str]:
    """C12"""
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
    reason_codes = source.contract["output_record"]["reason_codes"]["enum"]
    codes = dict(zip(DOC_SECTIONS[EDGE_CASE_SECTION], reason_codes))
    for table in document.tables:
        for row in table.rows:
            if table.section == EDGE_CASE_SECTION and row.name in codes:
                if plain(table.cell(row, "코드") or "") != codes[row.name]:
                    problems.append(f"{row.line}행 {row.name}: 코드가 {codes[row.name]}이 아닙니다")
    return problems


FORBIDDEN_CHARACTERS = {"\u2014": "U+2014", "\u00b7": "U+00B7"}
AI_MARKS = ("Co-Authored-By", "Generated with", "\U0001f916", "AI 생성", "AI-generated")
OUTSIDE_WORDS = ("Linear", "댓글", "부록")
_PLAIN_ENDING = re.compile(r"(?<!니)다\.(?=\s|$)")
_AMOUNT = re.compile(r"[0-9][0-9,.]*\s?(만 원|억 원|원|달러|%)")
# 한글 조사가 바로 붙을 수 있어 \b를 쓰지 않습니다. A100이나 A10G 같은 이름은 근거 ID가 아닙니다.
_EVIDENCE_ID = re.compile(r"(?<![A-Za-z0-9_])[VA][0-9]{2}(?![A-Za-z0-9_])")
_CODE_SPAN = re.compile(r"`([^`]+)`")


def check_document_format(source: Source) -> list[str]:
    """C13"""
    document, evidence = source.document, source.contract["evidence"]
    problems = []

    def has_evidence(text: str) -> bool:
        return "계산" in text or "규칙" in text or any(
            reference in evidence for reference in _EVIDENCE_ID.findall(text)
        )

    for label, text in _checked_files(source):
        for number, line in enumerate(text.split("\n"), start=1):
            for character, name in FORBIDDEN_CHARACTERS.items():
                if character in line:
                    problems.append(f"{label} {number}행에 {name} 글자가 있습니다")
    for number, line in enumerate(source.doc_text.split("\n"), start=1):
        for mark in AI_MARKS:
            if mark.lower() in line.lower():
                problems.append(f"{number}행에 AI 표기가 있습니다")
        for word in OUTSIDE_WORDS:
            if word in line:
                problems.append(f"{number}행에 문서 밖을 가리키는 말 '{word}'이 있습니다")
    for number, line in document.lines:
        if _PLAIN_ENDING.search(line):
            problems.append(f"{number}행에 존댓말이 아닌 문장이 있습니다")
    for number, text in document.blocks:
        if text.count("~") > 1:
            problems.append(f"{number}행 문단에 물결표가 두 개 이상 있습니다")
        if _AMOUNT.search(text) and not has_evidence(text):
            if not any(span in CONTRACT_IDS for span in _CODE_SPAN.findall(text)):
                problems.append(f"{number}행 문단의 금액이나 백분율에 근거가 없습니다")
    for table in document.tables:
        if "근거" not in table.header:
            problems.append(f"{table.line}행 표에 근거 열이 없습니다")
        for row in table.rows:
            basis = table.cell(row, "근거") or ""
            if table.section == EVIDENCE_SECTION and row.name in EVIDENCE_IDS:
                if basis != _evidence_mark(row.name, evidence.get(row.name)):
                    problems.append(f"{row.line}행 {row.name}: 근거 칸이 계약의 근거 표기와 다릅니다")
            elif "근거" in table.header and not has_evidence(basis):
                problems.append(f"{row.line}행 {row.name}: 근거 칸이 비어 있거나 근거 ID, 계산, 규칙이 없습니다")
        for cells in [Row(table.line, table.header), *table.rows]:
            if any(cell.count("~") > 1 for cell in cells.cells):
                problems.append(f"{cells.line}행의 한 칸에 물결표가 두 개 이상 있습니다")
    return problems


def _checked_files(source: Source) -> list[tuple[str, str]]:
    # 계약은 이스케이프로 적은 글자도 찾도록 풀어서 봅니다.
    files = [
        ("계약", json.dumps(source.contract, ensure_ascii=False, indent=2)),
        ("설계서", source.doc_text),
    ]
    for label, path in (("검증 스크립트", Path(__file__)), ("테스트", TEST_FILE)):
        if path.is_file():
            files.append((label, path.read_text(encoding="utf-8")))
    return files


def _evidence_mark(name: str, entry) -> str | None:
    """설계서 3절의 근거 칸에 적어야 하는 글입니다."""
    if not isinstance(entry, dict):
        return None
    if name.startswith("V"):
        return f"[Verified: {', '.join([*entry['sources'], entry['checked_on']])}]"
    return f"[Conservative Bound / Assumption: {entry['basis']}]"


CHECKS = (
    ("C01", "계약 스키마", check_schema),
    ("C02", "근거 참조", check_evidence),
    ("C03", "라우팅 보존", check_routing),
    ("C04", "정확도 상한 분해", check_accuracy),
    ("C05", "상한과 구성 합", check_budgets),
    ("C06", "모델 계열 분리", check_families),
    ("C07", "파생값 재계산", check_derived),
    ("C08", "예산", check_cost),
    ("C09", "진입 상한", check_entry_limits),
    ("C10", "민감도", check_sensitivity),
    ("C11", "문서 수치 대조", check_document_numbers),
    ("C12", "문서 구조", check_document_structure),
    ("C13", "문서 형식과 근거 표기", check_document_format),
)


# ----------------------------------------------------------------------------------------------
# 실행과 출력
# ----------------------------------------------------------------------------------------------


class InputError(Exception):
    """검사를 시작할 수 없는 입력입니다."""


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise InputError(f"파일을 읽을 수 없습니다: {path}: {error}") from error


def load_source(contract_path: Path, doc_path: Path) -> Source:
    contract_text, doc_text = read_text(contract_path), read_text(doc_path)
    try:
        contract = json.loads(contract_text)
    except (ValueError, RecursionError) as error:
        raise InputError(f"계약이 올바른 JSON이 아닙니다: {contract_path}: {error}") from error
    if not isinstance(contract, dict):
        raise InputError(f"계약의 최상위 값이 JSON 객체가 아닙니다: {contract_path}")
    return Source(contract, doc_text)


def run_checks(source: Source) -> list[dict]:
    """검사를 차례로 돌립니다. 예외가 난 검사는 FAIL이고, C01이 실패하면 나머지는 SKIP입니다."""
    results = []
    for check_id, name, check in CHECKS:
        if results and results[0]["status"] == "FAIL":
            status, messages = "SKIP", ["C01이 실패해 건너뛰었습니다"]
        else:
            try:
                messages = check(source)
            except Exception as error:  # 검사 하나의 예외로 나머지 검사를 잃지 않습니다.
                messages = [f"검사하다 예외가 났습니다: {type(error).__name__}: {error}"]
            status = "FAIL" if messages else "PASS"
        results.append({"id": check_id, "name": name, "status": status, "messages": messages})
    return results


def result_line(result: dict, limit: int = 3) -> str:
    line = f"{result['status']} {result['id']} {result['name']}"
    messages = result["messages"]
    if not messages:
        return line
    reason = " / ".join(messages[:limit])
    if len(messages) > limit:
        reason += f" / 그 밖에 {len(messages) - limit}건"
    return f"{line}: {' '.join(reason.split())}"


def scenario_lines(contract: dict) -> list[str]:
    lines = ["시나리오별 결과"]
    for scenario, label in SCENARIOS.items():
        d = derive(contract, scenario)
        lines.append(
            f"  {label}: CC1 총비용 {d[TOTAL_COST]:,.0f}원"
            f"(추론 {d['cost.inference_krw']:,.0f} / 학습 {d['cost.training_krw']:,.0f}"
            f" / 사람 {d['cost.human_krw']:,.0f}),"
            f" 최종 leaf 정확도 {d['quality.final_leaf_accuracy']:.4f},"
            f" 전수 처리 {d['time.full_run_hours']:.2f}시간"
        )
    lines.append("민감도")
    limits = (
        ("CC1 상한", contract["budget"]["cc1_cap_krw"]),
        ("총예산", contract["problem"]["budget_total_krw"]),
    )
    for item in contract["sensitivity"]:
        total = sensitivity_total(contract, item)
        within = ", ".join(f"{name} {'이내' if total <= limit else '초과'}" for name, limit in limits)
        label = f"{SCENARIOS[item['scenario']]}, {item['label']}"
        lines.append(f"  {item['id']} {label}: {total:,.0f}원, {within}")
    return lines


def report_lines(contract: dict, results: list[dict]) -> list[str]:
    lines = [result_line(result) for result in results]
    if results[0]["status"] == "FAIL":
        lines.append("계약 스키마가 맞지 않아 시나리오별 결과를 계산하지 않았습니다.")
    else:
        try:
            lines += scenario_lines(contract)
        except Exception as error:  # 결과를 못 구해도 검사 결과와 마지막 줄은 냅니다.
            lines.append(f"시나리오별 결과를 계산하지 못했습니다: {type(error).__name__}: {error}")
    passed = sum(result["status"] == "PASS" for result in results)
    lines.append(f"결과: {len(results)}개 중 {passed}개 통과")
    return lines


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):  # 터미널 설정과 관계없이 한글을 같은 바이트로 냅니다.
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="CC1 모델 계약과 설계서를 검증합니다.")
    parser.add_argument("--contract", type=Path, default=DEFAULT_CONTRACT, help="계약 JSON 경로")
    parser.add_argument("--doc", type=Path, default=DEFAULT_DOC, help="설계서 Markdown 경로")
    parser.add_argument("--json", action="store_true", help="결과를 JSON 객체 하나로 냅니다")
    options = parser.parse_args(argv)
    try:
        source = load_source(options.contract, options.doc)
    except InputError as error:
        print(f"오류: {error}", file=sys.stderr)
        return 2
    results = run_checks(source)
    passed = all(result["status"] == "PASS" for result in results)
    if options.json:
        print(json.dumps({"ok": passed, "checks": results}, ensure_ascii=False, indent=2))
    else:
        print("\n".join(report_lines(source.contract, results)))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
