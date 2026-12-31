#!/usr/bin/env python3
"""CC2 파이프라인 계약과 설계서를 CC1 계약과 함께 검증합니다.

계약(JSON)의 파생값을 CC1 계약에서부터 다시 계산해 1억 원 예산, 스트레스와 조치, 처리 시간, 제공자 한도,
지연 예산이 맞는지 보고, 상태 머신과 원장을 장애 시뮬레이션으로 돌려 봅니다. 설계서(Markdown)의 수치, 구조,
형식이 계약과 맞는지도 확인합니다. 표준 라이브러리만 쓰고 네트워크에 접속하지 않습니다.

사용법:
    python3 scripts/verify_pipeline_budget.py [--contract PATH] [--cc1-contract PATH] [--doc PATH] [--json]

종료 코드:
    0  검사 16개를 모두 통과했습니다.
    1  실패한 검사가 있습니다.
    2  파일이 없거나 UTF-8이 아니거나 계약이 JSON 객체가 아닙니다. 이유는 표준 오류에 씁니다.

공개 함수와 ProviderBreaker는 설계서의 규칙을 구현한 것이고, 파이프라인 코드와 CKD-37에서 불러 쓸 수 있습니다.
"""

from __future__ import annotations

import argparse
import functools
import hashlib
import importlib.util
import json
import math
import random
import re
import sys
import unicodedata
from collections import Counter, deque
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONTRACT = ROOT / "docs" / "contracts" / "cc2-pipeline-contract.json"
DEFAULT_CC1_CONTRACT = ROOT / "docs" / "contracts" / "cc1-model-contract.json"
DEFAULT_DOC = ROOT / "docs" / "1-1-production-pipeline-cost.md"
TEST_FILE = ROOT / "tests" / "test_pipeline_budget.py"


def _load_cc1_script():
    path = Path(__file__).resolve().with_name("verify_model_architecture.py")
    spec = importlib.util.spec_from_file_location("verify_model_architecture", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


CC1 = _load_cc1_script()


# ----------------------------------------------------------------------------------------------
# 계약과 설계서가 지켜야 하는 목록
# ----------------------------------------------------------------------------------------------


def _numbered(prefix: str, last: int, first: int = 1, width: int = 2) -> tuple[str, ...]:
    return tuple(f"{prefix}{number:0{width}d}" for number in range(first, last + 1))


SCENARIOS = {"optimistic": "낙관", "base": "기본", "conservative": "보수"}

TOP_LEVEL_KEYS = (
    "schema_version", "contract_id", "issue", "as_of", "depends_on", "parameters", "pipeline", "providers",
    "state_machine", "idempotency", "budget", "online", "bundle", "hooks", "queues", "slo", "preflight",
    "stress", "evidence", "derived",
)
STAGE_IDS = ("INGEST", "T0", "T1", "T2", "T3", "OCR", "T4", "FINALIZE")
PROFILE_IDS = ("P0", "P1", "P2")
STATE_IDS = (
    "PENDING", "T0", "T1", "T2", "T3", "OCR", "T4", "T4_WAIT", "DUP_WAIT", "T5", "DLQ", "COMMITTED",
    "ABSTAINED", "SUPERSEDED",
)
TRANSITION_IDS = _numbered("E", 24)
LEVEL_IDS = ("L0", "L1", "L2", "L3", "L4")
MITIGATION_IDS = ("MT1", "MT2", "MT3")
BREAKER_CASE_IDS = _numbered("BK", 8)
STRESS_IDS = _numbered("Z", 20)
OBJECTIVE_IDS = _numbered("O", 11)
ROLLBACK_IDS = ("RB1", "RB2", "RB3", "RB4")
PREFLIGHT_IDS = _numbered("PF", 12)
EVIDENCE_IDS = _numbered("V", 135, first=101) + _numbered("A", 119, first=101)

# 묶음의 위치마다 있어야 하는 ID와, 항목마다 있어야 하는 필드입니다.
GROUPS = {
    ("pipeline", "stages"): (
        STAGE_IDS,
        (
            "name", "compute", "workers", "concurrency_per_worker", "microbatch_items", "journal_items",
            "backpressure",
        ),
    ),
    ("providers", "profiles"): (PROFILE_IDS, ("T2", "T3", "T4", "use_when")),
    ("state_machine", "states"): (STATE_IDS, ("terminal", "output_status", "meaning")),
    ("state_machine", "transitions"): (TRANSITION_IDS, ("from", "event", "to", "when")),
    ("budget", "levels"): (LEVEL_IDS, ("when", "action")),
    ("budget", "mitigations"): (MITIGATION_IDS, ("name", "rule", "set")),
    ("budget", "breaker_cases"): (
        BREAKER_CASE_IDS,
        (
            "scenario", "shock_wave", "change", "cc1", "cc2", "unguarded_krw", "final_krw", "level",
            "first_action_wave", "t3_entry", "t4_entry", "waves_done",
        ),
    ),
    ("slo", "objectives"): (OBJECTIVE_IDS, ("sli", "objective", "window", "alert", "action")),
    ("slo", "rollback"): (ROLLBACK_IDS, ("signal", "threshold", "action")),
    ("preflight",): (PREFLIGHT_IDS, ("check", "pass", "fail")),
    ("stress",): (
        STRESS_IDS,
        (
            "scenario", "change", "cc1", "cc2", "cc2_krw", "total_krw", "mitigations", "t3_cap", "t4_cap",
            "after_krw", "after_accuracy",
        ),
    ),
}
T4_PLAN_FIELDS = ("scenario", "sol_queue_tokens", "windows", "sol_calls", "claude_calls")
T4_PLAN_QUEUES = (0, 1_000_000_000, 5_000_000_000, 15_000_000_000)

PARAMETER_FIELDS = ("unit", "optimistic", "base", "conservative", "evidence")
PARAMETER_UNITS = {
    "img.main_raw_kb": "KB/product",
    "img.detail_raw_kb": "KB/product",
    "img.detail_objects": "objects/product",
    "img.main_derived_kb": "KB/product",
    "img.tile_kb": "KB/tile",
    "net.text_kb": "KB/call",
    "net.inline_factor": "ratio",
    "storage.months": "months",
    "price.storage_gb_month": "USD/GB-month",
    "price.put_per_1000": "USD/1000 requests",
    "price.get_per_1000": "USD/1000 requests",
    "price.egress_gb": "USD/GB",
    "price.source_egress_gb": "USD/GB",
    "ingest.mb_per_second": "MB/s",
    "cpu.t0_seconds": "vCPU-seconds/product",
    "cpu.recut_seconds": "vCPU-seconds/product",
    "cpu.api_seconds": "vCPU-seconds/call",
    "cpu.utilization": "ratio",
    "price.vcpu_hour": "USD/vCPU-hour",
    "t0.vcpus": "vCPU",
    "gpu.boot_hours": "hours/launch",
    "gpu.t1_node_launches": "launches",
    "gpu.ocr_node_launches": "launches",
    "gpu.train_node_launches": "launches",
    "gpu.idle_ratio": "ratio",
    "ocr.tiles_per_second_p4d": "tiles/s",
    "campaign.days": "days",
    "db.hourly_usd": "USD/hour",
    "db.storage_gb": "GB",
    "price.db_storage_gb_month": "USD/GB-month",
    "control.hourly_usd": "USD/hour",
    "vector.hourly_usd": "USD/hour",
    "vector.build_gpu_hours": "GPU-hours",
    "obs.log_gb": "GB",
    "price.log_gb": "USD/GB",
    "obs.fixed_usd_month": "USD/month",
    "misc.usd_month": "USD/month",
    "rehearsal.items": "products",
    "rehearsal.calibration_items": "products",
    "rehearsal.staging_usd": "USD",
    "retry.t4_sync_ratio": "ratio",
    "retry.duplicate_ratio": "ratio",
    "contingency.ratio": "ratio",
    "tax.vat_ratio": "ratio",
    "time.barrier_hours": "hours",
    "time.warmup_hours": "hours",
    "time.batch_tail_hours": "hours",
    "time.finalize_hours": "hours",
    "time.gate_days": "days",
    "labor.hours_per_day": "hours/day",
    "online.platform_usd_month": "USD/month",
    "online.min_gpu_replicas": "GPUs",
    "online.peak_factor": "ratio",
    "online.peak_hours_ratio": "ratio",
    "online.t1_utilization": "ratio",
    "online.log_gb_per_million": "GB/1M products",
    "online.derived_months": "months",
    "online.review_ratio_of_t5": "ratio",
}
DERIVED_UNITS = {
    "volume.raw_gb": "GB",
    "volume.derived_gb": "GB",
    "volume.put_requests": "requests",
    "volume.get_requests": "requests",
    "volume.egress_gb": "GB",
    "volume.vcpu_hours": "vCPU-hour",
    "ocr.p4d_gpu_hours": "GPU-hour",
    "gpu.extra_l40s_hours": "GPU-hour",
    "gpu.extra_a100_hours": "GPU-hour",
    "gpu.extra_h100_hours": "GPU-hour",
    "cost.storage_usd": "USD",
    "cost.requests_usd": "USD",
    "cost.egress_usd": "USD",
    "cost.cpu_usd": "USD",
    "cost.gpu_extra_usd": "USD",
    "cost.database_usd": "USD",
    "cost.control_usd": "USD",
    "cost.vector_usd": "USD",
    "cost.observability_usd": "USD",
    "cost.rehearsal_usd": "USD",
    "cost.retry_usd": "USD",
    "cost.misc_usd": "USD",
    "cost.subtotal_usd": "USD",
    "cost.contingency_usd": "USD",
    "ledger.cc1_krw": "KRW",
    "ledger.cc2_krw": "KRW",
    "ledger.total_krw": "KRW",
    "ledger.headroom_krw": "KRW",
    "ledger.closeout_krw": "KRW",
    "rate.t2_requests_per_minute": "requests/min",
    "rate.t3_requests_per_minute": "requests/min",
    "time.waves": "waves",
    "time.ingest_hours": "hour",
    "time.t0_hours": "hour",
    "time.prepare_hours": "hour",
    "time.t1_busy_hours": "hour",
    "time.decision_busy_hours": "hour",
    "time.ocr_busy_hours": "hour",
    "time.stream_hours": "hour",
    "time.makespan_hours": "hour",
    "time.end_to_end_hours": "hour",
    "time.makespan_hours_per_million": "hour",
    "t4.batch_files": "files",
    "t4.queue_tokens_one_window": "tokens",
    "t4.windows_without_sol": "windows",
    "time.makespan_worst_hours": "hour",
    "time.calendar_days": "day",
    "rate.ingest_products_per_hour": "products/hour",
    "rate.t0_products_per_hour": "products/hour",
    "rate.t1_products_per_hour": "products/hour",
    "rate.decision_products_per_hour": "products/hour",
    "rate.ocr_products_per_hour": "products/hour",
    "rate.api_vcpus": "vCPU",
    "rate.api_egress_gbps": "Gbps",
    "microbatch.t0_seconds": "second",
    "microbatch.t1_seconds": "second",
    "microbatch.t2_seconds": "second",
    "microbatch.t3_seconds": "second",
    "microbatch.ocr_seconds": "second",
    "rerun.t4_usd_per_million": "USD",
    "rerun.t3_usd_per_million": "USD",
    "rerun.t2_usd_per_million": "USD",
    "rerun.t1_usd_per_million": "USD",
    "online.egress_gb_per_million": "GB",
    "online.infra_usd_per_million": "USD",
    "online.variable_usd_per_million": "USD",
    "online.fixed_usd_month": "USD",
    "online.t1_products_per_second_per_gpu": "products/s",
    "online.monthly_usd_300k": "USD",
    "online.monthly_usd_1m": "USD",
    "online.monthly_usd_3m": "USD",
    "online.monthly_usd_10m": "USD",
    "online.review_krw_per_million": "KRW",
}
CONTRACT_IDS = {**PARAMETER_UNITS, **DERIVED_UNITS}
# 병목을 고를 때 견주는 자원입니다. 이름은 derived.bottleneck에 적는 값입니다.
BUSY_HOURS = {
    "t1": "time.t1_busy_hours", "decision": "time.decision_busy_hours", "ocr": "time.ocr_busy_hours",
}
MONTHLY_COST = "online.monthly_usd_"

# 설계서 표에서 정수로 적는 단위와, 손익분기를 적는 소수 자릿수입니다. 나머지 단위는 소수 2자리입니다.
WHOLE_UNITS = (
    "KRW", "tokens", "requests", "files", "waves", "windows", "GB", "products/hour", "requests/min",
)
BREAKEVEN_DIGITS = {
    "image_size_factor": 2,
    "source_egress_usd_per_gb": 3,
    "campaign_days": 1,
    "gpu_idle_ratio": 2,
    "fx_krw_per_usd": 0,
    "reprocess_factor": 2,
    "t4_price_factor": 2,
    "decision_price_factor": 2,
}

# 필드 정의 묶음 여섯 개의 형태입니다. 물음표는 null을 허용한다는 뜻이고, 괄호 안은 고를 수 있는 값입니다.
_STATUS_SHAPE = "string(auto_accepted, review_queued, best_guess, unclassifiable)"
FIELD_SHAPES = {
    ("online", "response"): {
        "request_id": "string",
        "product_id": "string",
        "revision": "integer",
        "bundle_id": "string",
        "result_state": "string(final, provisional, accepted)",
        "leaf_id": "string?",
        "confidence": "number?",
        "output_record": "object?",
        "final_by": "string?",
    },
    ("bundle", "manifest"): {
        "bundle_id": "string",
        "taxonomy_version": "string",
        "previous_taxonomy_version": "string?",
        "taxonomy_mapping_uri": "string?",
        "leaf_index_uri": "string",
        "leaf_index_sha256": "string",
        "tier_fingerprints": "object",
        "calibration_uri": "string",
        "profile": "string(P0, P1, P2)",
        "created_at": "string",
    },
    ("hooks", "experiment"): {
        "experiment_id": "string",
        "mode": "string(shadow, canary)",
        "candidate_bundle_id": "string",
        "traffic_bps": "integer",
        "max_usd": "number",
        "started_at": "string",
        "stop_at": "string?",
    },
    ("hooks", "comparison_record"): {
        "experiment_id": "string",
        "product_id": "string",
        "content_hash": "string",
        "active_bundle_id": "string",
        "candidate_bundle_id": "string",
        "active_leaf_id": "string?",
        "candidate_leaf_id": "string?",
        "active_status": _STATUS_SHAPE,
        "candidate_status": _STATUS_SHAPE,
        "candidate_cost_usd": "number",
        "candidate_latency_ms": "number?",
    },
    ("queues", "review_task"): {
        "task_id": "string",
        "product_id": "string",
        "content_hash": "string",
        "taxonomy_version": "string",
        "bundle_id": "string",
        "source": "string(t5, canary_disagreement, drift_sample, gate_recheck)",
        "group_id": "string",
        "group_size": "integer",
        "q": "number?",
        "predicted_leaf_id": "string?",
        "candidates": "array",
        "evidence": "array",
        "reason_codes": f"array({', '.join(CC1.REASON_CODES)})",
        "state": "string(open, claimed, adjudication, closed, expired)",
        "labels": "array",
        "resolution": "object?",
        "created_at": "string",
        "due_at": "string?",
    },
    ("queues", "active_learning_event"): {
        "event_id": "string",
        "product_id": "string",
        "content_hash": "string",
        "taxonomy_version": "string",
        "group_id": "string",
        "signal": (
            "string(low_margin, t1_t2_disagree, other_selected, rare_leaf, human_corrected,"
            " shadow_disagree)"
        ),
        "q": "number?",
        "margin": "number?",
        "label_leaf_id": "string?",
        "label_kind": "string?(human, adjudicated, consensus, weak)",
        "split": "string(train, D_cal, D_test, D_leaf, excluded)",
        "created_at": "string",
    },
}
# 바꾸는 범위마다 어느 티어부터 다시 돌리는지입니다. 문턱만 바꾸면 저장된 판독을 다시 씁니다.
CHANGE_SCOPES = {"threshold": None, "t4": "T4", "t3": "T3", "t2": "T2", "t1": "T1", "taxonomy": "T2"}
LATENCY_STAGES = ("gateway", "t0", "t1", "t2", "commit")

DOC_TITLE = "1-1 프로덕션 파이프라인과 비용 설계서"
EVIDENCE_SECTION = "3. 근거 목록"
BACKFILL_SECTION = "5. 전수 백필"
BUDGET_SECTION = "11. 예산 원장과 서킷브레이커"
STRESS_SECTION = "13. 스트레스와 손익분기"
LEDGER_SECTION = "19. 계약 수치 대조표"

# 설계서의 H2와, 그 절의 표에서 첫 칸에 정확히 한 번 있어야 하는 이름입니다.
DOC_SECTIONS = {
    "1. 결론": (),
    "2. 문제와 전제": (
        "wave", "마이크로배치", "저널 단위", "lease", "fence", "멱등 키", "revision", "원장", "프로필", "배치 창",
        "번들",
    ),
    EVIDENCE_SECTION: EVIDENCE_IDS,
    "4. 전체 구조": (),
    BACKFILL_SECTION: (*STAGE_IDS, *_numbered("U", 6), "U08"),
    "6. 처리 시간과 Critical Path": (),
    "7. 이미지 처리와 메모리 격리": ("U07",),
    "8. 제공자 한도와 장애 전환": (*PROFILE_IDS, *_numbered("U", 14, first=9)),
    "9. 상태 머신과 멱등성": (*TRANSITION_IDS, *_numbered("U", 22, first=15)),
    "10. 장애 모드와 복구": _numbered("H", 14),
    BUDGET_SECTION: (*_numbered("U", 27, first=23), *LEVEL_IDS, *MITIGATION_IDS, *BREAKER_CASE_IDS),
    "12. 1억 원 예산 실증": (),
    STRESS_SECTION: (*STRESS_IDS, *BREAKEVEN_DIGITS),
    "14. 온라인 서빙과 단위 원가": _numbered("U", 32, first=28),
    "15. 색인과 택소노미 무중단 교체": _numbered("U", 36, first=33),
    "16. 관측성과 SLO": (*OBJECTIVE_IDS, *ROLLBACK_IDS, "U37", "U38"),
    "17. 대안 비교": _numbered("Y", 11),
    "18. 시작 전 점검과 위험": (*PREFLIGHT_IDS, *_numbered("R", 16, first=8)),
    LEDGER_SECTION: tuple(CONTRACT_IDS),
    "20. 후속 이슈 인터페이스": ("CKD-37", "CKD-38"),
}

VALUE_TOLERANCE = 1e-4
VALUE_DIGITS = 4
FLOAT_TOLERANCE = 1e-9


# ----------------------------------------------------------------------------------------------
# 비용과 시간 모델(설계서 12절의 식)
# ----------------------------------------------------------------------------------------------


def _over(numerator: float, denominator: float) -> float:
    """나눗셈입니다. 분모가 0이면 0입니다."""
    return numerator / denominator if denominator else 0.0


def critical_path(busy, waves: int) -> float:
    """자원마다 일하는 시간이 busy일 때, wave를 겹쳐 돌려 모두 끝내는 시간의 닫힌 식입니다."""
    return _over(sum(busy), waves) + _over(waves - 1, waves) * max(busy)


def simulate_stream(busy, waves: int, open_waves: int) -> float:
    """critical_path와 같은 시간을 점화식으로 구합니다. 한꺼번에 여는 wave 수를 제한합니다.

    wave의 단계는 같은 wave의 앞 단계와 앞 wave의 같은 단계가 끝나야 시작하고, 첫 단계는 open_waves만큼 앞선
    wave의 마지막 단계도 기다립니다.
    """
    finished: list[list[float]] = []
    for wave in range(waves):
        previous = finished[-1] if finished else [0.0] * len(busy)
        ready = finished[wave - open_waves][-1] if wave >= open_waves else 0.0
        stages = []
        for hours, resource_free in zip(busy, previous):
            ready = max(ready, resource_free) + hours / waves
            stages.append(ready)
        finished.append(stages)
    return finished[-1][-1] if finished else 0.0


def plan_t4_windows(
    calls: int, tokens_per_call, sol_queue_tokens, claude_queue_requests, fill
) -> dict[str, int]:
    """T4 호출을 Sol과 Claude의 배치 대기열에 나눠 넣을 때 필요한 24시간 창의 수와 나눌 건수입니다(U14)."""
    sol = math.floor(sol_queue_tokens * fill / tokens_per_call)
    claude = math.floor(claude_queue_requests * fill)
    if calls <= sol:
        windows, sol_calls = min(calls, 1), calls
    else:
        windows = math.ceil(calls / (sol + claude))
        sol_calls = min(calls, sol * windows)
    return {"windows": windows, "sol_calls": sol_calls, "claude_calls": calls - sol_calls}


def sync_minutes(cc2: dict, model: str, calls: int, input_tokens, output_tokens) -> float:
    """늦은 T4를 동기 API로 다시 부르는 데 걸리는 분입니다. 분당 한도와 증가 규칙(U10)을 지킵니다."""
    providers = cc2["providers"]
    limits, ramp = providers["limits"][model], providers["ramp"]
    if "output_tokens_per_minute" in limits:
        by_tokens = min(
            limits["tokens_per_minute"] / input_tokens, limits["output_tokens_per_minute"] / output_tokens
        )
    else:
        by_tokens = limits["tokens_per_minute"] / (input_tokens + output_tokens)
    ceiling = providers["pacing"]["planned_share"] * min(limits["requests_per_minute"], by_tokens)
    rate = ceiling
    if model in ramp["applies_to"]:
        rate = min(ceiling, ramp["start_tokens_per_minute"] / input_tokens)
    minutes, left = 0, calls
    while rate < ceiling and left > rate * ramp["interval_minutes"] > 0:
        left -= rate * ramp["interval_minutes"]
        minutes += ramp["interval_minutes"]
        rate = min(ceiling, rate * (1 + ramp["increase_ratio"]))
    return minutes + left / rate


def _entry_shares(planned: dict, t3_cap=None, t4_cap=None) -> tuple[float, float]:
    """진입 상한을 낮췄을 때 T3와 T4에 계획의 몇 배가 들어가는지입니다. planned는 CC1의 파생값입니다."""
    t3_entry, t4_entry = planned["route.t3_entry"], planned["route.t4_entry"]
    t3_share = 1 if t3_cap is None else _over(min(t3_entry, t3_cap), t3_entry)
    t4_share = t3_share if t4_cap is None else _over(min(t4_entry * t3_share, t4_cap), t4_entry)
    return t3_share, t4_share


def derive(cc1: dict, cc2: dict, scenario: str, caps: dict | None = None) -> dict[str, float]:
    """계약의 파생값 73개를 구합니다. 반올림하지 않은 값이고, 이름은 설계서 12절의 식과 같습니다.

    caps는 {"t2": T2를 돌리는 비율, "t3": T3 진입 상한, "t4": T4 진입 상한}이고, 주지 않은 값은 계획 그대로입니다.
    """
    caps = caps or {}
    c = CC1.derive(cc1, scenario)
    parameters = {**cc1["parameters"], **cc2["parameters"]}
    p = {name: entry[scenario] for name, entry in parameters.items()}
    tiers, capacity = cc1["tiers"], cc1["capacity"]
    stages, budget, providers = cc2["pipeline"]["stages"], cc2["budget"], cc2["providers"]
    products = cc1["problem"]["products_total"]
    d = {}

    # 물량
    r2 = 1 if caps.get("t2") is None else caps["t2"]
    r3, r4 = _entry_shares(c, caps.get("t3"), caps.get("t4"))
    R = products * p["run.reprocess_factor"]
    n3 = R * c["route.t3_entry"] * r3
    n4 = R * c["route.t4_entry"] * r4
    K = p["t3.tiles_per_product"]
    J = tiers["T4"]["image_limits"]["max_tiles"]
    fill = p["run.cap_fill_ratio"]
    text = p["net.text_kb"]
    kb2 = p["img.main_derived_kb"] * p["net.inline_factor"] + text
    kb3 = (p["img.main_derived_kb"] + K * p["img.tile_kb"]) * p["net.inline_factor"] + text
    kb4 = p["img.main_derived_kb"] + J * p["img.tile_kb"] + text
    calls_per_item = p["teacher.models_per_item"] + p["teacher.adjudication_ratio"]
    teacher_calls = p["teacher.pool_items"] * calls_per_item
    d["volume.raw_gb"] = products * (p["img.main_raw_kb"] + p["img.detail_raw_kb"]) / 1e6
    d["volume.derived_gb"] = products * p["img.main_derived_kb"] / 1e6
    d["volume.put_requests"] = products * (2 + p["img.detail_objects"]) + n4 * J
    d["volume.get_requests"] = (
        R * (1 + p["img.detail_objects"]) + R * (p["t1.full_passes"] + r2)
        + n3 * (1 + p["img.detail_objects"]) + n4 * (1 + J)
    )
    d["volume.egress_gb"] = (
        R * r2 * kb2 + n3 * kb3 + n4 * kb4 + teacher_calls * (p["img.main_derived_kb"] + text)
    ) / 1e6
    cpu_seconds = (
        R * p["cpu.t0_seconds"] + (n3 + n4) * p["cpu.recut_seconds"]
        + (R * r2 + n3 + n4) * p["cpu.api_seconds"]
    )
    d["volume.vcpu_hours"] = _over(cpu_seconds / 3600, p["cpu.utilization"])

    # GPU 추가분(CC1이 센 GPU 시간 밖)
    d["ocr.p4d_gpu_hours"] = _over(n4 * K, p["ocr.tiles_per_second_p4d"]) / 3600
    d["gpu.extra_l40s_hours"] = (
        p["gpu.t1_node_launches"] * p["gpu.boot_hours"] + p["gpu.idle_ratio"] * c["t1.gpu_hours"]
    )
    d["gpu.extra_a100_hours"] = (
        p["gpu.ocr_node_launches"] * 8 * p["gpu.boot_hours"]
        + p["gpu.idle_ratio"] * d["ocr.p4d_gpu_hours"]
        + max(0, d["ocr.p4d_gpu_hours"] - c["t4.ocr_gpu_hours"] * r4)
    )
    d["gpu.extra_h100_hours"] = (
        p["gpu.train_node_launches"] * 8 * p["gpu.boot_hours"] + p["gpu.idle_ratio"] * c["train.gpu_hours"]
    )

    # 비용(달러)
    hours = p["campaign.days"] * 24
    months = p["campaign.days"] / 30
    d["cost.storage_usd"] = (
        (d["volume.raw_gb"] + d["volume.derived_gb"]) * p["storage.months"] * p["price.storage_gb_month"]
    )
    d["cost.requests_usd"] = (
        d["volume.put_requests"] * p["price.put_per_1000"]
        + d["volume.get_requests"] * p["price.get_per_1000"]
    ) / 1000
    d["cost.egress_usd"] = (
        d["volume.egress_gb"] * p["price.egress_gb"] + d["volume.raw_gb"] * p["price.source_egress_gb"]
    )
    d["cost.cpu_usd"] = d["volume.vcpu_hours"] * p["price.vcpu_hour"]
    d["cost.gpu_extra_usd"] = (
        d["gpu.extra_l40s_hours"] * p["price.gpu_l40s_hour"]
        + d["gpu.extra_a100_hours"] * p["price.gpu_a100_hour"]
        + d["gpu.extra_h100_hours"] * p["price.gpu_h100_hour"]
    )
    d["cost.database_usd"] = (
        hours * p["db.hourly_usd"] + p["db.storage_gb"] * p["price.db_storage_gb_month"] * months
    )
    d["cost.control_usd"] = hours * p["control.hourly_usd"]
    d["cost.vector_usd"] = (
        hours * p["vector.hourly_usd"] + p["vector.build_gpu_hours"] * p["price.gpu_l40s_hour"]
    )
    d["cost.observability_usd"] = p["obs.log_gb"] * p["price.log_gb"] + p["obs.fixed_usd_month"] * months
    d["cost.rehearsal_usd"] = (
        p["rehearsal.items"] * c["cost.inference_usd_per_million_products"] / 1e6
        + p["rehearsal.calibration_items"]
        * (c["unit.t2_usd_per_1000"] + c["unit.t3_usd_per_1000"] + c["unit.t4_usd_per_1000"]) / 1000
        + p["rehearsal.staging_usd"]
    )
    d["cost.retry_usd"] = (
        n4 * p["retry.t4_sync_ratio"] * 2 * _over(c["t4.api_cost_usd"], c["t4.calls"])
        + p["retry.duplicate_ratio"] * (c["t2.cost_usd"] * r2 + c["t3.cost_usd"] * r3)
    )
    d["cost.misc_usd"] = p["misc.usd_month"] * months
    d["cost.subtotal_usd"] = (
        d["cost.storage_usd"] + d["cost.requests_usd"] + d["cost.egress_usd"] + d["cost.cpu_usd"]
        + d["cost.gpu_extra_usd"] + d["cost.database_usd"] + d["cost.control_usd"] + d["cost.vector_usd"]
        + d["cost.observability_usd"] + d["cost.rehearsal_usd"] + d["cost.retry_usd"] + d["cost.misc_usd"]
    )
    d["cost.contingency_usd"] = d["cost.subtotal_usd"] * p["contingency.ratio"]

    # 통합 원장(원)
    fx = p["fx.usd_krw"]
    d["ledger.cc1_krw"] = c["cost.cc1_total_krw"] - fx * (
        c["t2.cost_usd"] * (1 - r2) + c["t3.cost_usd"] * (1 - r3)
        + (c["t4.api_cost_usd"] + c["t4.ocr_cost_usd"]) * (1 - r4)
    )
    d["ledger.cc2_krw"] = (d["cost.subtotal_usd"] + d["cost.contingency_usd"]) * fx
    d["ledger.total_krw"] = (d["ledger.cc1_krw"] + d["ledger.cc2_krw"]) * (1 + p["tax.vat_ratio"])
    d["ledger.headroom_krw"] = cc1["problem"]["budget_total_krw"] - d["ledger.total_krw"]
    always_on = p["db.hourly_usd"] + p["control.hourly_usd"] + p["vector.hourly_usd"]
    d["ledger.closeout_krw"] = (
        _over(c["t1.cost_usd"], p["t1.full_passes"]) + budget["closeout_hours"] * always_on
    ) * (1 + p["contingency.ratio"]) * fx

    # 처리량과 시간(시간)
    tpm = capacity["decision_tokens_per_minute"] * capacity["decision_planned_utilization"]
    tokens2 = tiers["T2"]["max_input_tokens"] * fill
    tokens3 = tokens2 + _over(
        K * tiers["T3"]["input_budget_tokens"]["detail_tiles"], tiers["T3"]["image_limits"]["max_tiles"]
    )
    tokens4 = tiers["T4"]["max_input_tokens"] * fill
    d["rate.t2_requests_per_minute"] = _over(tpm, tokens2)
    d["rate.t3_requests_per_minute"] = _over(tpm, tokens3)
    # 올림하기 전에 건수를 정수로 맞춥니다. 비율의 부동소수점 오차가 한 건을 더하지 않게 합니다.
    waves = d["time.waves"] = math.ceil(math.floor(R + 0.5) / cc2["pipeline"]["wave_products"])
    d["time.ingest_hours"] = _over(d["volume.raw_gb"] * 1000, p["ingest.mb_per_second"]) / 3600
    d["time.t0_hours"] = _over(_over(R * p["cpu.t0_seconds"], p["cpu.utilization"]), p["t0.vcpus"]) / 3600
    d["time.prepare_hours"] = max(d["time.ingest_hours"], d["time.t0_hours"]) + p["time.barrier_hours"]
    d["time.t1_busy_hours"] = c["time.t1_pass_hours"]
    d["time.decision_busy_hours"] = _over(c["t2.input_tokens"] * r2 + c["t3.input_tokens"] * r3, tpm * 60)
    d["time.ocr_busy_hours"] = _over(d["ocr.p4d_gpu_hours"], capacity["ocr_gpus"])
    d["time.stream_hours"] = critical_path([d[name] for name in BUSY_HOURS.values()], waves)
    d["time.makespan_hours"] = (
        p["time.warmup_hours"] + d["time.stream_hours"] + capacity["t4_batch_window_hours"]
        + p["time.batch_tail_hours"] + p["time.finalize_hours"]
    )
    d["time.end_to_end_hours"] = d["time.prepare_hours"] + d["time.makespan_hours"]
    d["time.makespan_hours_per_million"] = _over(d["time.makespan_hours"], products / 1e6)
    calls4 = math.floor(n4 + 0.5)
    d["t4.batch_files"] = math.ceil(calls4 / cc2["pipeline"]["t4_requests_per_file"])
    d["t4.queue_tokens_one_window"] = _over(n4 * tokens4, providers["queue_fill"])
    claude_queue = providers["limits"]["claude-sonnet-5-6"]["batch_queue_requests"]
    without_sol = plan_t4_windows(calls4, tokens4, 0, claude_queue, providers["queue_fill"])
    d["t4.windows_without_sol"] = without_sol["windows"]
    d["time.makespan_worst_hours"] = (
        d["time.makespan_hours"] + capacity["t4_batch_window_hours"] * (d["t4.windows_without_sol"] - 1)
    )
    d["time.calendar_days"] = (
        _over(
            (p["human.gold_items"] * p["human.labels_per_gold_item"] + p["human.review_queue_items"])
            * p["human.minutes_per_label"] / 60,
            p["labor.hours_per_day"],
        )
        + d["time.makespan_hours"] / 24 + p["time.gate_days"]
    )
    d["rate.ingest_products_per_hour"] = _over(products, d["time.ingest_hours"])
    d["rate.t0_products_per_hour"] = _over(R, d["time.t0_hours"])
    d["rate.t1_products_per_hour"] = _over(R, d["time.t1_busy_hours"])
    d["rate.decision_products_per_hour"] = _over(R, d["time.decision_busy_hours"])
    d["rate.ocr_products_per_hour"] = _over(R, d["time.ocr_busy_hours"])
    decision_seconds = d["time.decision_busy_hours"] * 3600
    api_seconds = R * r2 * p["cpu.api_seconds"] + n3 * (p["cpu.api_seconds"] + p["cpu.recut_seconds"])
    d["rate.api_vcpus"] = _over(_over(api_seconds, decision_seconds), p["cpu.utilization"])
    d["rate.api_egress_gbps"] = _over((R * r2 * kb2 + n3 * kb3) * 8 / 1e6, decision_seconds)

    # 마이크로배치 하나의 처리 시간(초)
    d["microbatch.t0_seconds"] = _over(
        _over(stages["T0"]["microbatch_items"] * p["cpu.t0_seconds"], p["cpu.utilization"]),
        stages["T0"]["concurrency_per_worker"],
    )
    tokens1 = tiers["T1"]["max_input_tokens"] * fill
    d["microbatch.t1_seconds"] = _over(
        stages["T1"]["microbatch_items"] * tokens1, p["t1.tokens_per_second_per_gpu"]
    )
    for tier in ("t2", "t3"):
        stage = stages[tier.upper()]
        d[f"microbatch.{tier}_seconds"] = _over(
            stage["microbatch_items"] * stage["workers"] * 60, d[f"rate.{tier}_requests_per_minute"]
        )
    d["microbatch.ocr_seconds"] = _over(
        stages["OCR"]["microbatch_items"] * K, p["ocr.tiles_per_second_p4d"]
    )

    # 다시 돌리는 단가(그 티어부터 끝까지, 상품 100만 건당 달러)와 온라인 원가
    a3, a4 = c["route.t3_entry"], c["route.t4_entry"]
    d["rerun.t4_usd_per_million"] = 1000 * a4 * c["unit.t4_usd_per_1000"]
    d["rerun.t3_usd_per_million"] = d["rerun.t4_usd_per_million"] + 1000 * a3 * c["unit.t3_usd_per_1000"]
    d["rerun.t2_usd_per_million"] = d["rerun.t3_usd_per_million"] + 1000 * c["unit.t2_usd_per_1000"]
    d["rerun.t1_usd_per_million"] = d["rerun.t2_usd_per_million"] + 1000 * c["unit.t1_usd_per_1000"]
    d["online.egress_gb_per_million"] = kb2 + a3 * kb3 + a4 * kb4
    online_cpu = _over(
        1e6 * (
            p["cpu.t0_seconds"] + (a3 + a4) * p["cpu.recut_seconds"] + (1 + a3 + a4) * p["cpu.api_seconds"]
        ) / 3600,
        p["cpu.utilization"],
    ) * p["price.vcpu_hour"]
    online_requests = 1000 * (
        (1 + J * a4) * p["price.put_per_1000"]
        + ((1 + a3) * (1 + p["img.detail_objects"]) + (1 + J) * a4) * p["price.get_per_1000"]
    )
    d["online.infra_usd_per_million"] = (
        d["online.egress_gb_per_million"] * p["price.egress_gb"]
        + p["img.main_derived_kb"] * p["price.storage_gb_month"] * p["online.derived_months"]
        + online_cpu + online_requests + p["online.log_gb_per_million"] * p["price.log_gb"]
    )
    d["online.variable_usd_per_million"] = (
        d["rerun.t2_usd_per_million"] + d["online.infra_usd_per_million"]
    )
    d["online.fixed_usd_month"] = (
        p["online.platform_usd_month"] + 730 * p["online.min_gpu_replicas"] * p["price.gpu_l40s_hour"]
    )
    d["online.t1_products_per_second_per_gpu"] = _over(
        p["online.t1_utilization"] * p["t1.tokens_per_second_per_gpu"], tokens1
    )
    for name, volume in cc2["online"]["monthly_volumes"].items():
        peak = volume / (30 * 86400) * p["online.peak_factor"]
        gpus = math.ceil(_over(peak, d["online.t1_products_per_second_per_gpu"])) + 1
        d[f"{MONTHLY_COST}{name}"] = (
            d["online.fixed_usd_month"]
            + 730 * p["online.peak_hours_ratio"] * max(0, gpus - p["online.min_gpu_replicas"])
            * p["price.gpu_l40s_hour"]
            + volume / 1e6 * d["online.variable_usd_per_million"]
        )
    d["online.review_krw_per_million"] = (
        1e6 * p["route.t5_abstain"] * p["online.review_ratio_of_t5"] * p["human.minutes_per_label"] / 60
        * p["human.hourly_cost_krw"]
    )
    return d


def _bottleneck(derived: dict) -> str:
    return max(BUSY_HOURS, key=lambda name: derived[BUSY_HOURS[name]])


def _with_values(contract: dict, scenario: str, values: dict) -> dict:
    """한 시나리오의 파라미터 값을 바꾼 사본입니다. 계약에 없는 파라미터를 가리키면 예외를 냅니다."""
    overrides = {f"/parameters/{name}/{scenario}": value for name, value in values.items()}
    return {**contract, **CC1.with_overrides({"parameters": contract["parameters"]}, overrides)}


def _total(cc1: dict, cc2: dict, scenario: str, caps: dict | None = None) -> float:
    return derive(cc1, cc2, scenario, caps)["ledger.total_krw"]


def quality_after(cc1: dict, scenario: str, t3_cap=None, t4_cap=None) -> float:
    """진입 상한을 낮췄을 때의 최종 정확도입니다. 들어가지 못한 상품은 T5의 최선 추정으로 셉니다."""
    p = {name: entry[scenario] for name, entry in cc1["parameters"].items()}
    t3_share, t4_share = _entry_shares(CC1.derive(cc1, scenario), t3_cap, t4_cap)
    accepted = {
        "t2": p["route.t2_accept"],
        "t3": p["route.t3_accept"] * t3_share,
        "t4": p["route.t4_accept"] * t4_share,
    }
    correct = sum(share * p[f"quality.{tier}_precision"] for tier, share in accepted.items())
    return correct + (1 - sum(accepted.values())) * p["quality.t5_best_guess"]


# ----------------------------------------------------------------------------------------------
# 조치, 손익분기, 예산 차단기
# ----------------------------------------------------------------------------------------------


def _caps_below(entry: float, step: float) -> list[float]:
    """entry보다 작은 step의 배수를 큰 것부터 0까지 늘어놓습니다."""
    count = math.ceil(entry / step - FLOAT_TOLERANCE)
    return [round(index * step, 10) for index in reversed(range(count))]


def _mitigated(rule: dict, value: float, planned: float) -> float:
    """완화의 set 규칙 하나를 값에 적용합니다. planned는 충격을 넣기 전의 계획값입니다."""
    if "at_most" in rule:
        return min(value, rule["at_most"])
    if "times" in rule:
        return value * rule["times"]
    if rule.get("plan"):
        return min(value, planned)
    raise ValueError(f"모르는 완화 규칙입니다: {rule}")


def plan_actions(cc1: dict, cc2: dict, scenario: str, cc1_values: dict, cc2_values: dict) -> dict:
    """파라미터를 바꾼 상황에서 총합을 target_krw 이하로 되돌리는 조치를 고릅니다(설계서 13절).

    운영 완화를 차례로 넣어 보고, 그래도 넘으면 T4, T3 순서로 진입 상한을 낮춥니다. 끝까지 넘으면 refused가 참이고,
    실행을 시작하지 않습니다.
    """
    budget = cc2["budget"]
    target = budget["target_krw"]
    shocked = _with_values(cc1, scenario, cc1_values)
    values = dict(cc2_values)
    derived = derive(shocked, _with_values(cc2, scenario, values), scenario)
    before = after = derived["ledger.total_krw"]

    mitigations = []
    for name, mitigation in budget["mitigations"].items():
        if after <= target:
            break
        tried = dict(values)
        for parameter, rule in mitigation["set"].items():
            planned = cc2["parameters"][parameter][scenario]
            tried[parameter] = _mitigated(rule, values.get(parameter, planned), planned)
        total = _total(shocked, _with_values(cc2, scenario, tried), scenario)
        if total < after - 0.5:
            values, after = tried, total
            mitigations.append(name)

    caps = {"t3": None, "t4": None}
    if after > target:
        planned, operated = CC1.derive(shocked, scenario), _with_values(cc2, scenario, values)
        t4_caps = _caps_below(planned["route.t4_entry"], budget["t4_cap_step"])
        t3_caps = _caps_below(planned["route.t3_entry"], budget["t3_cap_step"])
        lower = [{"t3": None, "t4": cap} for cap in t4_caps] + [{"t3": cap, "t4": 0.0} for cap in t3_caps]
        for caps in lower:
            after = _total(shocked, operated, scenario, caps)
            if after <= target:
                break
    return {
        "cc2_krw": derived["ledger.cc2_krw"],
        "total_krw": before,
        "mitigations": mitigations,
        "t3_cap": caps["t3"],
        "t4_cap": caps["t4"],
        "after_krw": after,
        "after_accuracy": quality_after(shocked, scenario, caps["t3"], caps["t4"]),
        "refused": after > target,
    }


IMAGE_SIZES = ("img.main_raw_kb", "img.detail_raw_kb", "img.main_derived_kb", "img.tile_kb")

# 손익분기 이름마다 움직이는 파라미터입니다. 배수는 계획값에 곱하고, 나머지는 그 값으로 바꿉니다.
BREAKEVEN_FACTORS = {
    "image_size_factor": ("cc2", IMAGE_SIZES),
    "t4_price_factor": ("cc1", ("price.arbiter_input_per_mtok", "price.arbiter_output_per_mtok")),
    "decision_price_factor": ("cc1", ("price.decision_input_per_mtok",)),
}
BREAKEVEN_VALUES = {
    "source_egress_usd_per_gb": ("cc2", "price.source_egress_gb"),
    "campaign_days": ("cc2", "campaign.days"),
    "gpu_idle_ratio": ("cc2", "gpu.idle_ratio"),
    "fx_krw_per_usd": ("cc1", "fx.usd_krw"),
    "reprocess_factor": ("cc1", "run.reprocess_factor"),
}


def _breakeven_total(cc1: dict, cc2: dict, scenario: str, name: str, value: float) -> float:
    """손익분기 항목 하나를 value로 두고 나머지는 그대로 둔 총합입니다."""
    contracts = {"cc1": cc1, "cc2": cc2}
    if name in BREAKEVEN_FACTORS:
        owner, parameters = BREAKEVEN_FACTORS[name]
        planned = contracts[owner]["parameters"]
        values = {parameter: planned[parameter][scenario] * value for parameter in parameters}
    else:
        owner, parameter = BREAKEVEN_VALUES[name]
        values = {parameter: value}
    contracts[owner] = _with_values(contracts[owner], scenario, values)
    return _total(contracts["cc1"], contracts["cc2"], scenario)


def breakeven(cc1: dict, cc2: dict, scenario: str) -> dict[str, float]:
    """다른 값을 그대로 두고 총합이 1억 원에 닿는 값입니다. 총합이 그 값의 1차식이라 두 점으로 구합니다."""
    limit = cc2["budget"]["hard_limit_krw"]
    found = {}
    for name in BREAKEVEN_DIGITS:
        first, second = (_breakeven_total(cc1, cc2, scenario, name, value) for value in (1, 2))
        found[name] = 1 + (limit - first) / (second - first)
    return found


def _wave_costs(cc1: dict, cc2: dict, scenario: str) -> tuple[float, tuple[float, float, float]]:
    """유료 판정이 없을 때의 총합과, 모든 상품이 T2, T3, T4에 들어갈 때 티어마다 더해지는 금액입니다."""
    planned = CC1.derive(cc1, scenario)
    fixed = _total(cc1, cc2, scenario, {"t2": 0, "t3": 0, "t4": 0})
    with_t2 = _total(cc1, cc2, scenario, {"t3": 0, "t4": 0})
    with_t3 = _total(cc1, cc2, scenario, {"t4": 0})
    full = _total(cc1, cc2, scenario)
    return fixed, (
        with_t2 - fixed,
        _over(with_t3 - with_t2, planned["route.t3_entry"]),
        _over(full - with_t3, planned["route.t4_entry"]),
    )


def simulate_budget(cc1: dict, cc2: dict, case: dict, guarded: bool = True) -> dict:
    """실행 도중에 단가가 바뀌는 상황에서 예산 차단기를 돌립니다(설계서 11절).

    case는 {"scenario", "shock_wave", "cc1", "cc2"}이고, cc1과 cc2는 shock_wave부터 바뀌는 파라미터 값입니다.
    guarded가 거짓이면 예상 총액을 보지 않고 끝까지 돌립니다.
    """
    return _run_breaker(cc1, cc2, case, guarded)


def _run_breaker(cc1: dict, cc2: dict, case: dict, guarded: bool = True, observed_waves: int = 0) -> dict:
    """simulate_budget의 본체입니다.

    observed_waves가 0이면 바뀐 단가를 바로 알고, 0보다 크면 직전 wave 그만큼의 평균 단가로 예상합니다. 어느 쪽이든
    예약 한도는 실제 단가로 지킵니다.
    """
    scenario, budget = case["scenario"], cc2["budget"]
    planned = CC1.derive(cc1, scenario)
    waves = derive(cc1, cc2, scenario)["time.waves"]
    spent, plan = _wave_costs(cc1, cc2, scenario)
    _, shocked = _wave_costs(
        _with_values(cc1, scenario, case["cc1"]), _with_values(cc2, scenario, case["cc2"]), scenario
    )
    t3_cap, t4_cap = planned["route.t3_entry"], planned["route.t4_entry"]
    level, first_action, done = 0, None, 0
    known, history = plan, []

    def wave_cost(prices, t3: float, t4: float) -> float:
        return (prices[0] + t3 * prices[1] + t4 * prices[2]) / waves

    def forecast(t3: float, t4: float) -> float:
        return spent + (waves - done) * wave_cost(known, t3, t4)

    for wave in range(1, waves + 1):
        actual = shocked if wave >= case["shock_wave"] else plan
        if guarded:
            if not observed_waves:
                known = actual
            elif len(history) >= observed_waves:
                known = [sum(prices) / observed_waves for prices in zip(*history[-observed_waves:])]
            if forecast(t3_cap, t4_cap) > budget["warn_krw"]:
                level = max(level, 1)
            if forecast(t3_cap, t4_cap) > budget["target_krw"]:
                first_action = first_action or wave
                steps = [(2, t3_cap, cap) for cap in _caps_below(t4_cap, budget["t4_cap_step"])]
                steps += [(3, cap, 0.0) for cap in _caps_below(t3_cap, budget["t3_cap_step"])]
                within = (step for step in steps if forecast(*step[1:]) <= budget["target_krw"])
                needed, t3_cap, t4_cap = next(within, (3, 0.0, 0.0))
                level = max(level, needed)
            limit = budget["hard_limit_krw"] - budget["closeout_reserve_krw"]
            if spent + wave_cost(actual, t3_cap, t4_cap) > limit:
                level = 4
                spent += budget["closeout_reserve_krw"]
                break
        spent += wave_cost(actual, t3_cap, t4_cap)
        history.append(actual)
        done = wave
    return {
        "final_krw": spent,
        "level": f"L{level}",
        "first_action_wave": first_action,
        "t3_entry": t3_cap,
        "t4_entry": t4_cap,
        "waves_done": done,
    }


# ----------------------------------------------------------------------------------------------
# 멱등 키, 상태, 재시도, 차단기, 실험 배정
# ----------------------------------------------------------------------------------------------

SEPARATOR = "\x1f"  # 키의 필드를 잇는 U+001F입니다.
DEAD_LETTER = "DLQ"
ORIGIN = "@origin"  # DLQ에서 되돌릴 때, 들어오기 직전의 상태로 간다는 뜻입니다.


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical_json(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def content_hash(product: dict) -> str:
    """분류에 쓰는 내용의 해시입니다. 가격이나 재고처럼 분류에 쓰지 않는 필드는 무시합니다."""

    def normalized(text) -> str:
        return " ".join(unicodedata.normalize("NFC", text or "").split())

    content = {
        "title": normalized(product.get("title")),
        "detail_text": normalized(product.get("detail_text")),
        "main_image": product.get("main_image_sha256"),
        "detail_images": list(product.get("detail_image_sha256") or ()),
    }
    return _sha256(_canonical_json(content).encode("utf-8"))


def tier_fingerprint(spec: dict, upstream) -> str:
    """티어의 모델, 프롬프트, 입력 규칙과 앞 티어의 fingerprint를 함께 해시합니다. 앞이 바뀌면 뒤도 모두 바뀝니다."""
    return _sha256(_canonical_json({"spec": spec, "upstream": list(upstream)}).encode("utf-8"))


def idempotency_key(
    product_id: str, content: str, taxonomy_version: str, tier: str, fingerprint: str
) -> str:
    """판독 하나의 멱등 키입니다. content는 content_hash가 돌려준 값입니다."""
    fields = (product_id, content, taxonomy_version, tier, fingerprint)
    if any(SEPARATOR in field for field in fields):
        raise ValueError("멱등 키의 값에 구분자 U+001F가 있습니다")
    return _sha256(SEPARATOR.join(fields).encode("utf-8"))


def _transition(contract: dict, state: str, event: str) -> tuple[str, dict]:
    """상태와 사건에 맞는 전이의 ID와 내용입니다."""
    for name, transition in contract["state_machine"]["transitions"].items():
        if event == transition["event"] and state in transition["from"]:
            return name, transition
    raise ValueError(f"{state} 상태에서 {event} 사건은 정하지 않은 전이입니다")


def _states_into(contract: dict, state: str) -> list[str]:
    """한 번에 state로 갈 수 있는 상태입니다."""
    into = [item for item in contract["state_machine"]["transitions"].values() if item["to"] == state]
    return [source for transition in into for source in transition["from"]]


def next_state(contract: dict, state: str, event: str, origin: str | None = None) -> str:
    """상품의 다음 상태입니다. 없는 전이면 ValueError입니다.

    origin은 DLQ에 들어오기 직전 상태이고, DLQ에서 되돌릴 때만 씁니다.
    """
    _, transition = _transition(contract, state, event)
    if transition["to"] != ORIGIN:
        return transition["to"]
    if origin not in _states_into(contract, state):
        raise ValueError(f"{state}에서 되돌릴 상태가 아닙니다: {origin!r}")
    return origin


def backoff_seconds(contract: dict, attempt: int, unit: float, retry_after: float = 0.0) -> float:
    """일시 오류 뒤에 기다릴 시간입니다(U11). attempt는 0부터 세고, unit은 0 이상 1 이하의 난수입니다."""
    retry = contract["providers"]["retry"]
    return max(retry_after, min(retry["cap_seconds"], retry["base_seconds"] * 2**attempt) * unit)


def next_share(contract: dict, share: float, event: str) -> float:
    """제공자 한도에서 쓰는 비율을 조절합니다(U10). event는 throttled나 clear_minute입니다."""
    pacing = contract["providers"]["pacing"]
    if event == "throttled":
        return max(pacing["floor_share"], share * pacing["on_throttle_factor"])
    if event == "clear_minute":
        return min(pacing["planned_share"], share + pacing["recover_step"])
    raise ValueError(f"모르는 사건입니다: {event!r}")


class ProviderBreaker:
    """제공자 하나의 서킷브레이커입니다(U12). 시각은 초이고, 줄어들지 않는 시계의 값을 넣습니다.

    allow가 참을 돌려준 호출은 시간 초과까지 포함해 결과를 모두 record로 알려야 합니다. 429는 실패가 아니라
    페이싱(next_share)으로 다루므로 ok를 참으로 넣습니다.
    """

    def __init__(self, contract: dict) -> None:
        self._settings = contract["providers"]["breaker"]
        self.state = "CLOSED"
        self.open_for = self._settings["open_seconds"]
        self._recent: deque[tuple[float, bool]] = deque()  # CLOSED에서 최근 결과 (시각, 성공 여부)
        self._failures = 0  # 그 가운데 실패한 수
        self._reopen_at = 0.0
        self._probes = 0  # HALF_OPEN에서 보낸 시험 호출 수
        self._probe_results: list[bool] = []

    def allow(self, now: float) -> bool:
        """지금 호출해도 되는지입니다. 대기 시간이 지났으면 시험 호출을 받는 HALF_OPEN으로 바뀝니다."""
        if self.state == "OPEN" and now >= self._reopen_at - FLOAT_TOLERANCE:
            self.state, self._probes, self._probe_results = "HALF_OPEN", 0, []
        if self.state == "HALF_OPEN":
            self._probes += 1
            return self._probes <= self._settings["half_open_probes"]
        return self.state == "CLOSED"

    def record(self, now: float, ok: bool) -> str:
        """호출 결과를 반영하고 바뀐 상태를 돌려줍니다. OPEN일 때 늦게 온 결과는 버립니다."""
        settings = self._settings
        if self.state == "CLOSED":
            self._recent.append((now, ok))
            self._failures += not ok
            while self._recent[0][0] < now - settings["window_seconds"]:
                self._failures -= not self._recent.popleft()[1]
            enough = len(self._recent) >= settings["min_requests"]
            if enough and self._failures >= settings["open_error_ratio"] * len(self._recent):
                self._open(now)
        elif self.state == "HALF_OPEN":
            self._probe_results.append(ok)
            if len(self._probe_results) == settings["half_open_probes"]:
                if sum(self._probe_results) >= settings["half_open_min_success"]:
                    self.state, self.open_for = "CLOSED", settings["open_seconds"]
                else:
                    self.open_for = min(self.open_for * 2, settings["open_max_seconds"])
                    self._open(now)
        return self.state

    def _open(self, now: float) -> None:
        self.state, self._reopen_at = "OPEN", now + self.open_for
        self._recent.clear()
        self._failures = 0


def in_experiment(experiment_id: str, product_id: str, traffic_bps: int) -> bool:
    """상품을 실험에 넣을지입니다. 비율을 늘려도 이미 들어간 상품은 빠지지 않습니다."""
    digest = _sha256(f"{experiment_id}{SEPARATOR}{product_id}".encode("utf-8"))
    return int(digest[:16], 16) % 10000 < traffic_bps


# ----------------------------------------------------------------------------------------------
# 장애 시뮬레이션(설계서 9절의 저장소 규칙과 불변식 9개)
# ----------------------------------------------------------------------------------------------

# 하나씩 끌 수 있는 규칙입니다. 끄면 불변식이 깨져야 시뮬레이션이 그 규칙을 정말로 시험한다고 볼 수 있습니다.
SIMULATION_RULES = ("unique_key", "fence", "suspect", "intent", "release", "stale_ledger", "admit")

# 계약에 없는 시뮬레이션만의 값입니다. 승인 비율은 entry_caps에 닿는 상품이 나올 만큼으로 잡았습니다.
ACCEPT_RATES = {"T2": 0.74, "T3": 0.54, "T4": 0.58}
SAME_TOP1_RATE = 0.9  # 중복 상품의 T1 1순위가 대표와 같을 비율
REPEAT_VIOLATION_RATE = 0.3  # 형식을 어긴 답이 다시 불러도 형식을 어길 비율
LATE_TICKS = (60, 300)  # 늦게 준비되는 원본 스냅샷이 도착하는 시각의 범위
UPDATE_TICKS = (2, 160)  # 새 revision이 들어오는 시각의 범위
PARTIAL_WAIT_TICKS = {"T4": 8}  # 덜 찬 묶음을 닫기까지 기다리는 시간. 나머지 단계는 3입니다.
QUIET_TICKS = 100  # 이만큼 아무 일도 없으면 끝나지 않는 실행으로 봅니다.
MAX_TICKS = 5000

IDLE, BUSY, SUBMITTED = "idle", "busy", "submitted"  # 프로세스가 yield로 알리는 자기 상태


class _WorkerDied(Exception):
    """독약 상품이 워커를 죽였습니다."""


class _Row:
    """시뮬레이션 저장소의 한 행입니다."""

    def __init__(self, **columns) -> None:
        self.__dict__.update(columns)


class _Simulation:
    """메모리 안의 저장소와 제공자, 그리고 그 위에서 도는 워커입니다.

    저장소를 바꾸는 함수 하나가 트랜잭션 하나이고, 프로세스는 yield에서만 죽거나 멈춥니다. 그래서 과금 직후와 커밋
    직후에 죽는 경우가 모두 나옵니다. 제공자의 답은 부를 때마다 달라질 수 있어, 상태는 저장된 결과로만 정해야 합니다.
    """

    def __init__(self, contract: dict, seed: int, limit: int | None, disable) -> None:
        self.contract = contract
        self.test = test = contract["state_machine"]["failure_test"]
        self.rates = test["rates"]
        self.reserve_price = test["reserve_micros"]
        self.call_price = test["cost_micros"]
        self.disable = disable
        self.rng = random.Random(seed)
        self.tick = self.changed_at = 0

        transitions = contract["state_machine"]["transitions"]
        self.transition_ids = {(s, t["event"]): name for name, t in transitions.items() for s in t["from"]}
        self.used: dict[str, None] = {}
        states = contract["state_machine"]["states"]
        self.terminal = [name for name, state in states.items() if state["terminal"]]

        # 저장소
        self.by_state: dict[str, dict[_Row, None]] = {name: {} for name in states}  # item 표의 색인
        self.latest: dict[str, _Row] = {}  # 상품마다 가장 큰 revision
        self.groups: list[_Row] = []
        self.batches: list[_Row] = []  # microbatch
        self.open: dict[int, _Row] = {}  # 그 가운데 DONE이 아닌 묶음
        self.results: list[tuple[str, dict]] = []  # tier_result의 행
        self.stored: dict[str, dict] = {}  # 멱등 키로 찾은 첫 결과
        self.jobs: dict[int, _Row] = {}  # batch_job
        self.records: dict[tuple[str, int], dict] = {}  # outbox로 나간 출력
        self.writes: Counter = Counter()
        self.outputs: dict[str, tuple[int, dict]] = {}  # output_record
        self.copies: list[tuple[_Row, _Row]] = []
        self.finalized = False

        # 원장과 진입 할당
        self.limit = math.inf if limit is None else limit
        self.reserved = self.settled = self.suspect = self.ledger_total = 0
        self.ledger_problems: dict[str, None] = {}
        self.stopped, self.pending_at_stop = False, 0
        self.passed_t2 = 0
        self.entered = {"T3": 0, "T4": 0}
        self.t4_calls = self.t4_sync_calls = 0

        # 제공자가 아는 것과, 불변식을 확인하려고 세는 것
        self.sent: list[_Row] = []  # 제공자가 받은 배치
        self.billed = 0
        self.calls: Counter = Counter()  # 멱등 키마다 청구된 호출 수
        self.recorded_violations: Counter = Counter()  # 원장에 적고 다시 부른 호출 수
        self.crashes = self.lost_paid_leases = self.late_commits = 0

        self._create_products()

    # 난수는 random()만 씁니다. Python 버전이 달라도 같은 시드에서 같은 결과가 나옵니다.

    def _chance(self, rate: float) -> bool:
        return self.rng.random() < rate

    def _pick(self, count: int) -> int:
        return int(self.rng.random() * count)

    def _between(self, bounds: tuple[int, int]) -> int:
        return bounds[0] + self._pick(bounds[1] - bounds[0])

    def _shuffled(self, values) -> list:
        return sorted(values, key=lambda _: self.rng.random())

    # ------------------------------------------------------------------------------------------
    # 상품과 상태
    # ------------------------------------------------------------------------------------------

    def _create_products(self) -> None:
        test = self.test
        late = dict.fromkeys(self._shuffled(range(test["products"]))[: test["late_products"]])
        items: list[_Row] = []
        for index in range(test["products"]):
            item = self._add(f"p{index}", 1, self._between(LATE_TICKS) if index in late else 0)
            if items and self._chance(self.rates["duplicate"]):
                original = items[self._pick(len(items) // 4 + 1)]  # 앞쪽에 몰아서 셋 이상인 묶음도 만듭니다.
                if original.group is None:
                    original.group = _Row(representative=original, members=[original])
                    self.groups.append(original.group)
                item.group = original.group
                item.group.members.append(item)
            items.append(item)
        grouped = [item.product for item in items if item.group]
        alone = [item.product for item in items if not item.group]
        half = test["updated_products"] // 2
        updated = self._shuffled(grouped)[:half]
        updated += self._shuffled(alone)[: test["updated_products"] - len(updated)]
        self.arrivals = sorted((self._between(UPDATE_TICKS), product) for product in updated)
        self.last_event = max([item.ready_at for item in items] + [tick for tick, _ in self.arrivals])

    def _add(self, product: str, revision: int, ready_at: int) -> _Row:
        item = _Row(
            product=product, revision=revision, state="PENDING", origin=None, since=self.tick,
            ready_at=ready_at, batch=None, group=None, copy_of=None, tries=0, keys={},
            empty=self._chance(self.rates["empty"]),
            has_tiles=not self._chance(self.rates["no_tiles"]),
            poison=("T1", "T2")[self._pick(2)] if self._chance(self.rates["poison"]) else None,
            rank=self.rng.random(),  # 진입 할당과 검수 순서에 쓰는 점수
        )
        self.latest[product] = item
        self.by_state["PENDING"][item] = None
        return item

    def _move(self, item: _Row, event: str, record: dict | None = None) -> None:
        """상태를 바꾸고, 출력이 있으면 output_record와 outbox에 함께 씁니다(U15)."""
        target = next_state(self.contract, item.state, event, item.origin)
        self.used[self.transition_ids[item.state, event]] = None
        del self.by_state[item.state][item]
        self.by_state[target][item] = None
        item.state, item.since, self.changed_at = target, self.tick, self.tick
        if record is not None:
            self.records[item.product, item.revision] = record
            self.writes[item.product, item.revision] += 1
            if self.outputs.get(item.product, (0,))[0] < item.revision:
                self.outputs[item.product] = (item.revision, record)

    def _key(self, item: _Row, tier: str) -> str:
        if tier not in item.keys:
            content = content_hash({"title": f"{item.product} {item.revision}"})
            item.keys[tier] = idempotency_key(
                item.product, content, "taxonomy-1", tier, f"fingerprint-{tier}"
            )
        return item.keys[tier]

    def _result(self, item: _Row, tier: str) -> dict | None:
        return self.stored.get(self._key(item, tier))

    def arrive(self) -> None:
        """새 revision을 반영하고, 처리 중이던 옛 revision을 버립니다(U19)."""
        while self.arrivals and self.arrivals[0][0] <= self.tick:
            _, product = self.arrivals.pop(0)
            old = self.latest[product]
            if old.state not in self.terminal:
                self._move(old, "superseded")
            self._add(product, old.revision + 1, self.tick)

    def admit(self) -> None:
        """원본 스냅샷이 준비된 상품을 받습니다. 예산이 멈춰도 받습니다(E01)."""
        if self.stopped and "admit" in self.disable:
            return
        for item in list(self.by_state["PENDING"]):
            if item.ready_at <= self.tick:
                self._move(item, "admitted")

    def follow_groups(self) -> None:
        """대표가 끝났으면 결과를 복사하고, 대표가 빠졌으면 다음 상품을 대표로 올립니다(U21)."""
        for group in self.groups:
            representative = group.representative
            waiting = [item for item in group.members if item.state == "DUP_WAIT"]
            if representative.state in ("COMMITTED", "ABSTAINED"):
                for item in waiting:
                    self._copy(item)
            unread = representative.state == "ABSTAINED" and not self._result(representative, "T1")
            if representative.state in ("SUPERSEDED", DEAD_LETTER) or unread:
                before_t1 = [item for item in group.members if item.state in ("PENDING", "T0", "T1")]
                if waiting:
                    self._move(waiting[0], "promoted")
                for item in waiting[1:]:
                    item.copy_of = waiting[0]
                group.representative = (waiting + before_t1 + [representative])[0]

    def _copy(self, item: _Row) -> None:
        source = item.copy_of
        event = "copied_accepted" if source.state == "COMMITTED" else "copied_abstained"
        self._move(item, event, dict(self.records[source.product, source.revision]))
        self.copies.append((item, source))

    def resolve_dead_letters(self) -> None:
        """담당자가 원인을 고쳐 실패한 단계로 되돌리거나, T1 결과가 있으면 포기하고 T5로 보냅니다(U20)."""
        for item in list(self.by_state[DEAD_LETTER]):
            if self.tick - item.since >= 5:
                item.poison = None
                give_up = self._result(item, "T1") is not None and self._chance(0.5)
                self._move(item, "given_up" if give_up else "requeued")

    def finalize(self) -> None:
        """남은 상품이 T5와 그 복사 대기뿐이면 검수 대상과 최선 추정을 정합니다(U22)."""
        waiting_copies = all(item.copy_of.state == "T5" for item in self.by_state["DUP_WAIT"])
        settled_states = [*self.terminal, "T5", *(["DUP_WAIT"] if waiting_copies else [])]
        if self.finalized or self.arrivals or any(job.state != "COLLECTED" for job in self.jobs.values()):
            return
        if any(items for state, items in self.by_state.items() if state not in settled_states):
            return
        # 묶음이 큰 상품부터 검수합니다.
        group_size = {item: len(item.group.members) if item.group else 1 for item in self.by_state["T5"]}
        ranked = sorted(group_size, key=lambda item: (-group_size[item], item.rank))
        for index, item in enumerate(ranked):
            status = "review_queued" if index < self.test["review_items"] else "best_guess"
            self._move(item, "finalized", {"status": status, "leaf": self._result(item, "T1")["leaf"]})
        for item in list(self.by_state["DUP_WAIT"]):
            self._copy(item)
        self.finalized = True

    # ------------------------------------------------------------------------------------------
    # 원장
    # ------------------------------------------------------------------------------------------

    def _reserve(self, batch: _Row, amount: int) -> bool:
        """한도 안에서만 예약합니다. 한 번 거절하면 L4로 멈추고, 그 뒤의 유료 예약은 모두 거절합니다(U23)."""
        if self.stopped or self.settled + self.suspect + self.reserved + amount > self.limit:
            if not self.stopped:
                self.stopped, self.pending_at_stop = True, len(self.by_state["PENDING"])
            return False
        self.reserved += amount
        batch.reserved += amount
        self._audit(reserving=True)
        return True

    def _audit(self, reserving: bool = False) -> None:
        """커밋마다 합계가 한도 안인지, 새로 예약할 때만 커지는지 봅니다."""
        total = self.settled + self.suspect + self.reserved
        if total > self.limit:
            self.ledger_problems["확정, SUSPECT, 예약의 합이 한도를 넘었습니다"] = None
        if total > self.ledger_total and not reserving:
            self.ledger_problems["예약하지 않았는데 확정, SUSPECT, 예약의 합이 커졌습니다"] = None
        self.ledger_total, self.changed_at = total, self.tick

    def _settle(self, batch: _Row, amount: int) -> None:
        self.settled += amount
        batch.recorded += amount

    def _bill(self, batch: _Row, item: _Row, price: str) -> None:
        """제공자의 청구입니다. 워커가 죽어도 되돌릴 수 없습니다."""
        self.billed += self.call_price[price]
        batch.billed += self.call_price[price]
        self.calls[self._key(item, batch.tier)] += 1

    # ------------------------------------------------------------------------------------------
    # 묶음(microbatch)
    # ------------------------------------------------------------------------------------------

    def _make_batch(self, stage: str, items: list[_Row]) -> None:
        batch = _Row(
            id=len(self.batches) + 1, stage=stage, tier="T4" if stage == "T4_SYNC" else stage, items=items,
            state="READY", lease_until=0, fence=0, attempt=0, reserved=0,
            recorded=0, billed=0,  # 이 묶음으로 원장에 적은 금액(확정 + SUSPECT)과 제공자가 청구한 금액
        )
        self.batches.append(batch)
        for item in items:
            item.batch = batch
        self.open[batch.id] = batch

    def _close(self, batch: _Row) -> list[_Row]:
        """묶음을 DONE으로 바꾸고, 그 단계에 아직 있는 상품을 돌려줍니다."""
        batch.state, self.changed_at = "DONE", self.tick
        del self.open[batch.id]
        items = [item for item in batch.items if item.batch is batch]
        for item in items:
            item.batch = None
        return [item for item in items if item.state == batch.tier]

    def plan(self) -> None:
        """기다리는 상품을 묶음으로 나눕니다."""
        size = self.test["microbatch_items"]
        for stage in ("T0", "T1", "T2", "T3", "OCR"):
            waiting = [item for item in self.by_state[stage] if item.batch is None]
            if stage == "T1":  # 대표가 T1을 마친 뒤에 나머지를 배정합니다(U03).
                waiting = [
                    item for item in waiting
                    if item.group is None or item.group.representative is item
                    or self._result(item.group.representative, "T1")
                ]
            self._split_waiting(stage, waiting, size)
        # T4에서 되돌아온 상품은 누적 호출의 5%까지 동기로, 나머지는 다음 배치로 부릅니다(H08).
        retry = self.contract["providers"]["retry"]
        allowed = math.floor(retry["t4_sync_max_ratio"] * self.t4_calls) - self.t4_sync_calls
        sync, batched = [], []
        for item in self.by_state["T4"]:
            if item.batch is None:
                again = self._result(item, "T4") or (item.tries and len(sync) < allowed)
                (sync if again else batched).append(item)
        self.t4_sync_calls += len(sync)
        if sync:
            self._make_batch("T4_SYNC", sync)
        self._split_waiting("T4", batched, self.test["t4_file_items"])

    def _split_waiting(self, stage: str, waiting: list[_Row], size: int) -> None:
        for start in range(0, len(waiting), size):
            items = waiting[start:start + size]
            if len(items) == size or self.tick - items[0].since >= PARTIAL_WAIT_TICKS.get(stage, 3):
                self._make_batch(stage, items)

    def sweep(self) -> None:
        """L4로 멈춘 뒤, 진행 중인 호출이 없는 유료 단계의 상품을 T5로 보냅니다(E22)."""
        if not self.stopped:
            return
        for batch in list(self.open.values()):
            if batch.state == "READY" and batch.stage not in ("T0", "T1"):
                self._close(batch)
        for state in ("T2", "T3", "OCR", "T4"):
            for item in list(self.by_state[state]):
                if item.batch is None:
                    self._move(item, "budget_stopped")

    def claim(self) -> _Row | None:
        """Q1과 Q2: 묶음 하나를 잡고, 결과가 없는 상품만큼 예약합니다. 예약이 거절되면 잡지 않습니다."""
        ready = [batch for batch in self.open.values() if batch.state == "READY" and batch.stage != "T4"]
        if not ready:
            return None
        batch = ready[self._pick(len(ready))]
        amount = len(self.look(batch, batch.items)) * self.reserve_price.get(batch.stage, 0)
        if amount and not self._reserve(batch, amount):
            return None
        batch.state, batch.lease_until = "LEASED", self.tick + self.test["lease_ticks"]
        batch.fence += 1
        batch.attempt += 1
        return batch

    def look(self, batch: _Row, items: list[_Row]) -> list[_Row]:
        """이 단계에 아직 있고 결과가 없는 상품입니다. 저널을 부르기 직전에도 다시 봅니다(U05)."""
        return [
            item for item in items
            if item.batch is batch and item.state == batch.tier and self._result(item, batch.tier) is None
        ]

    def _owns(self, batch: _Row, fence: int) -> bool:
        return batch.state == "LEASED" and (batch.fence == fence or "fence" in self.disable)

    def _store(self, item: _Row, tier: str, payload: dict) -> None:
        key = self._key(item, tier)
        if key not in self.stored or "unique_key" in self.disable:
            self.results.append((key, payload))
            self.stored.setdefault(key, payload)

    def commit(self, batch: _Row, fence: int, answers: list, called: int, violated: list[_Row]) -> bool:
        """Q3: 결과는 언제나 남기고, lease가 그대로일 때만 정산합니다. lease를 잃었으면 거짓입니다.

        violated는 형식을 어겨 다시 부를 상품입니다. 다시 부르기 전에 앞 호출의 금액부터 적습니다(U17).
        """
        for item, payload in answers:
            self._store(item, batch.tier, payload)
        cost = called * self.call_price.get(batch.stage, 0)
        if not self._owns(batch, fence):
            self.late_commits += 1
            if "stale_ledger" in self.disable:
                self._settle(batch, cost)
                self._audit()
            return False
        held = called * self.reserve_price.get(batch.stage, 0)
        batch.lease_until = self.tick + self.test["lease_ticks"]
        batch.reserved -= held
        self.reserved -= held
        self._settle(batch, cost)
        self.recorded_violations.update(self._key(item, batch.tier) for item in violated)
        self._audit()
        return True

    def reserve_again(self, batch: _Row, fence: int, count: int) -> bool | None:
        """다시 부를 호출을 새로 예약합니다(Q2). lease를 잃었으면 None, 예산이 거절하면 거짓입니다."""
        if not self._owns(batch, fence):
            return None
        return self._reserve(batch, count * self.reserve_price[batch.stage])

    def finish(self, batch: _Row, fence: int) -> None:
        """Q5: 부르지 않은 상품의 예약을 풀고, 저장된 결과로 상품의 상태를 정합니다."""
        if not self._owns(batch, fence):
            return
        if batch.reserved > 0 and "release" not in self.disable:
            self.reserved -= batch.reserved
            batch.reserved = 0
            self._audit()
        read = [(item, self._result(item, batch.tier)) for item in self._close(batch)]
        decide = {
            "T0": self._after_t0, "T1": self._after_t1, "T2": self._after_t2, "T3": self._after_t3,
            "OCR": self._after_ocr, "T4_SYNC": self._after_t4,
        }
        # 예산이 다시 부르기를 거절한 상품은 결과가 없어 그 단계에 남고, sweep이 T5로 보냅니다.
        decide[batch.stage]([(item, payload) for item, payload in read if payload is not None])

    def reclaim(self) -> None:
        """Q4: 만료된 lease의 예약을 풀고, 저널 하나의 금액을 SUSPECT로 확정합니다. 제출한 배치는 두고 봅니다."""
        for batch in list(self.open.values()):
            if batch.state != "LEASED" or batch.lease_until >= self.tick or batch.id in self.jobs:
                continue
            price = self.reserve_price.get(batch.stage, 0)
            self.lost_paid_leases += price > 0
            self.reserved -= batch.reserved
            if "suspect" not in self.disable:
                doubtful = min(batch.reserved, self.test["journal_items"] * price)
                self.suspect += doubtful
                batch.recorded += doubtful
            batch.reserved = 0
            self._audit()
            if batch.attempt < self.contract["pipeline"]["max_attempts"]:
                batch.state = "READY"
            else:
                self._isolate(batch)

    def _isolate(self, batch: _Row) -> None:
        """세 번 실패한 묶음을 반으로 나누고, 한 건까지 좁혀도 실패하면 DLQ로 보냅니다(U20)."""
        items = self._close(batch)
        if len(items) > 1:
            middle = len(items) // 2
            self._make_batch(batch.stage, items[:middle])
            self._make_batch(batch.stage, items[middle:])
        for item in items if len(items) == 1 else ():
            if batch.stage == "OCR":  # OCR만 실패한 상품은 글 없이 T4로 보냅니다(E15).
                self._move(item, "text_ready")
            else:
                item.origin = item.state
                self._move(item, "poisoned")

    # ------------------------------------------------------------------------------------------
    # 단계마다 저장된 결과로 다음 상태를 정하는 규칙
    # ------------------------------------------------------------------------------------------

    def _after_t0(self, read: list) -> None:
        for item, payload in read:
            if payload["usable"]:
                self._move(item, "usable")
            else:
                self._move(item, "no_usable_input", {"status": "unclassifiable", "leaf": None})

    def _after_t1(self, read: list) -> None:
        for item, payload in read:
            representative = item.group.representative if item.group else item
            top = self._result(representative, "T1")
            if representative is item:
                self._move(item, "representative")
            elif top is None or representative.state in ("SUPERSEDED", DEAD_LETTER):
                continue  # 새 대표가 T1을 마칠 때까지 T1에 둡니다(U21).
            elif top["leaf"] == payload["leaf"]:
                item.copy_of = representative
                self._move(item, "duplicate")
            else:
                self._move(item, "representative")

    def _after_t2(self, read: list) -> None:
        self.passed_t2 += len(read)
        for item in self._not_accepted(read):
            if item.has_tiles and self._enter("T3"):
                self._move(item, "escalated")
            elif not item.has_tiles and self._enter("T3", "T4"):
                self._move(item, "escalated_no_tiles")
            else:
                self._move(item, "entry_cap_reached")

    def _after_t3(self, read: list) -> None:
        for item in self._not_accepted(read):
            self._move(item, "escalated" if self._enter("T4") else "entry_cap_reached")

    def _after_ocr(self, read: list) -> None:
        for item, _ in read:
            self._move(item, "text_ready")

    def _after_t4(self, read: list) -> None:
        for item, payload in read:
            if payload["accepted"]:
                self._move(item, "accepted", {"status": "auto_accepted", "leaf": payload["leaf"]})
            else:
                self._move(item, "not_accepted")

    def _not_accepted(self, read: list) -> list[_Row]:
        """T2나 T3이 승인한 상품과 답을 내지 못한 상품을 옮기고, 나머지를 다음 티어의 이득이 큰 순서로 돌려줍니다."""
        rest = []
        for item, payload in read:
            if payload["accepted"]:
                self._move(item, "accepted", {"status": "auto_accepted", "leaf": payload["leaf"]})
            elif not payload["answered"]:
                self._move(item, "unanswerable")
            else:
                rest.append(item)
        return sorted(rest, key=lambda item: -item.rank)

    def _enter(self, *tiers: str) -> bool:
        """누적 진입 할당입니다(U04). T3를 건너뛴 상품은 T3와 T4의 할당을 하나씩 씁니다."""
        caps = self.test["entry_caps"]
        if any(math.floor(caps[tier] * self.passed_t2) <= self.entered[tier] for tier in tiers):
            return False
        for tier in tiers:
            self.entered[tier] += 1
        return True

    # ------------------------------------------------------------------------------------------
    # 워커
    # ------------------------------------------------------------------------------------------

    def _answer(self, item: _Row, tier: str, violation: float) -> dict | None:
        """판독 하나입니다. 형식을 어긴 답이면 None입니다."""
        if tier == "T0":
            return {"usable": not item.empty}
        if tier == "OCR":
            return {"text": "인식한 글"}
        if tier == "T1":
            top = self._result(item.group.representative, "T1") if item.group else None
            return {"leaf": top["leaf"] if top and self._chance(SAME_TOP1_RATE) else self._pick(10000)}
        if self._chance(violation):
            return None
        return {"accepted": self._chance(ACCEPT_RATES[tier]), "answered": True, "leaf": self._pick(10000)}

    def call(self, batch: _Row, items: list[_Row], violation: float) -> list:
        """상품을 하나씩 판독합니다. 유료 단계면 부르는 대로 청구되고, 독약 상품을 만나면 워커가 죽습니다."""
        answers = []
        for item in items:
            if batch.stage in self.call_price:
                self._bill(batch, item, batch.stage)
            if item.poison == batch.stage:
                raise _WorkerDied
            answers.append((item, self._answer(item, batch.tier, violation)))
        return answers

    def worker(self):
        while True:
            batch = self.claim()
            if batch is None:
                yield IDLE
                continue
            fence = batch.fence
            yield BUSY
            yield from self._work(batch, fence)

    def _work(self, batch: _Row, fence: int):
        size, retry = self.test["journal_items"], self.contract["providers"]["retry"]
        recalls = retry["format_recalls"] if batch.stage in ("T2", "T3") else 0
        for start in range(0, len(batch.items), size):
            todo = self.look(batch, batch.items[start:start + size])
            recalled = 0
            while todo:
                yield BUSY
                violation_rate = REPEAT_VIOLATION_RATE if recalled else self.rates["batch_violation"]
                answers = self.call(batch, todo, violation_rate)
                yield BUSY  # 과금 직후입니다.
                violated = [item for item, payload in answers if payload is None]
                if recalled == recalls:  # 더 부르지 않으므로 답을 내지 못한 것도 결과로 남깁니다.
                    no_answer = {"accepted": False, "answered": False, "leaf": None}
                    answers, violated = [(item, payload or no_answer) for item, payload in answers], []
                answered = [(item, payload) for item, payload in answers if payload is not None]
                if not self.commit(batch, fence, answered, len(todo), violated):
                    return
                yield BUSY  # 커밋 직후입니다.
                if violated:
                    granted = self.reserve_again(batch, fence, len(violated))
                    if granted is None:
                        return
                    if not granted:
                        break
                todo, recalled = violated, recalled + 1
        self.finish(batch, fence)
        yield BUSY

    # ------------------------------------------------------------------------------------------
    # T4 배치(U18)
    # ------------------------------------------------------------------------------------------

    def submitter(self):
        """배치 제출기입니다. advisory lock이 있어 제공자마다 하나만 돕니다."""
        while True:
            job = next((job for job in self.jobs.values() if job.state == "INTENT"), None)
            if job is not None:  # 앞 제출기가 남긴 의도입니다. 목록이 따라올 때까지 기다린 뒤 배치를 찾습니다.
                for _ in range(3):
                    yield BUSY
                if self.link(job):
                    yield BUSY
                    continue
            else:
                job = self.intend()
                if job is None:
                    yield IDLE
                    continue
                yield BUSY
            sent = self._submit(job)
            yield SUBMITTED
            self.record_batch(job, sent)
            yield BUSY

    def intend(self) -> _Row | None:
        """T4 파일 하나의 예약과 제출 의도를 함께 커밋합니다."""
        batch = next((b for b in self.open.values() if b.stage == "T4" and b.state == "READY"), None)
        if batch is None:
            return None
        items = self.look(batch, batch.items)
        if not items:
            self._close(batch)
            return None
        if not self._reserve(batch, len(items) * self.reserve_price["T4_BATCH"]):
            return None
        batch.state = "LEASED"
        job = _Row(batch=batch, items=items, state="INTENT", intent_at=self.tick, sent=None)
        self.jobs[batch.id] = job
        return job

    def _submit(self, job: _Row) -> _Row:
        """제공자가 배치를 받습니다. 제공자 목록에는 조금 늦게 나타납니다."""
        sent = _Row(
            job=job, items=job.items, answers=None, created_at=self.tick, listed_at=self.tick + 2,
            done_at=self.tick + 5 + self._pick(10),
        )
        self.sent.append(sent)
        return sent

    def link(self, job: _Row) -> bool:
        """의도를 적은 뒤에 만들어졌고 장부에 없는 배치를 찾아 연결합니다. 없으면 거짓입니다."""
        if "intent" in self.disable:
            return False
        recorded = [other.sent for other in self.jobs.values()]
        for sent in self.sent:
            if job.intent_at <= sent.created_at and sent.listed_at <= self.tick and sent not in recorded:
                self.record_batch(job, sent)
                return True
        return False

    def record_batch(self, job: _Row, sent: _Row) -> None:
        job.state, job.sent = "SUBMITTED", sent
        self.t4_calls += len(job.items)
        for item in job.items:
            if item.state == "T4":
                self._move(item, "submitted")

    def advance_provider(self) -> None:
        """제공자가 배치를 끝냅니다. 만료된 요청은 청구하지 않습니다."""
        for sent in self.sent:
            if sent.answers is None and sent.done_at <= self.tick:
                sent.answers = []
                for item in sent.items:
                    expired = self._chance(self.rates["batch_expired"])
                    if not expired:
                        self._bill(sent.job.batch, item, "T4_BATCH")
                    answer = None if expired else self._answer(item, "T4", self.rates["batch_violation"])
                    sent.answers.append((item, expired, answer))
                self.changed_at = self.tick

    def collector(self):
        """끝난 배치의 결과를 받아 커밋합니다. 결과 파일은 몇 번이고 다시 받을 수 있습니다."""
        while True:
            submitted = [job for job in self.jobs.values() if job.state == "SUBMITTED"]
            ready = [job for job in submitted if job.sent.answers is not None]
            if not ready:
                yield IDLE
                continue
            yield BUSY
            self.collect(ready[0])
            yield BUSY

    def collect(self, job: _Row) -> None:
        """결과, 정산, 예약 해제, 상품 상태, COLLECTED를 함께 커밋합니다. 다른 수집기가 먼저 했으면 0행입니다."""
        if job.state != "SUBMITTED":
            return
        job.state, answers = "COLLECTED", job.sent.answers
        for item, expired, payload in answers:
            if payload is not None:
                self._store(item, "T4", payload)
            elif not expired:
                self.recorded_violations[self._key(item, "T4")] += 1
        self.reserved -= job.batch.reserved
        billed_calls = sum(not expired for _, expired, _ in answers)
        self._settle(job.batch, billed_calls * self.call_price["T4_BATCH"])
        job.batch.reserved = 0
        self._audit()
        self._close(job.batch)
        waiting = [item for item in job.items if item.state == "T4_WAIT"]
        for item in waiting:
            if self._result(item, "T4") is None and not item.tries:  # 답을 못 냈으면 한 번만 되돌립니다.
                item.tries = 1
                self._move(item, "resubmit")
        unanswered = {"accepted": False}
        self._after_t4([(i, self._result(i, "T4") or unanswered) for i in waiting if i.state == "T4_WAIT"])

    # ------------------------------------------------------------------------------------------
    # 실행과 판정
    # ------------------------------------------------------------------------------------------

    def run(self) -> dict:
        starts = [self.worker] * self.test["workers"] + [self.submitter, self.collector, self.collector]
        processes = [_Row(start=start, steps=start(), wakes_at=0, state=IDLE) for start in starts]
        orchestrator = (
            self.arrive, self.admit, self.reclaim, self.follow_groups, self.resolve_dead_letters,
            self.sweep, self.plan, self.finalize, self.advance_provider,
        )
        while not self._finished(processes) and self.tick < MAX_TICKS:
            if self.tick - max(self.changed_at, self.last_event) > QUIET_TICKS:
                break
            self.tick += 1
            for transaction in orchestrator:
                transaction()
            for process in self._shuffled(processes):
                if process.wakes_at <= self.tick:
                    self._step(process)
        return {
            "violations": self._violations(),
            "stopped": self.stopped,
            "pending_at_stop": self.pending_at_stop,
            "used_transitions": sorted(self.used),
            "ticks": self.tick,
            "crashes": self.crashes,
            "lost_paid_leases": self.lost_paid_leases,
            "late_commits": self.late_commits,
            "duplicate_calls": self._duplicate_calls(),
            "billed_micros": self.billed,
            "ledger_micros": self.settled + self.suspect,
        }

    def _finished(self, processes: list[_Row]) -> bool:
        if not self.finalized or self.open or any(process.state != IDLE for process in processes):
            return False
        return all(sent.answers is not None for sent in self.sent)

    def _step(self, process: _Row) -> None:
        """프로세스를 다음 yield까지 돌린 뒤, 정한 비율로 죽이거나 lease보다 길게까지 멈춥니다."""
        try:
            process.state = next(process.steps)
            died = process.state == SUBMITTED and self._chance(self.rates["crash_after_submit"])
            died = died or (process.state != IDLE and self._chance(self.rates["crash"]))
        except _WorkerDied:
            died = True
        if died:
            self.crashes += 1
            process.steps, process.state = process.start(), IDLE
        elif process.state != IDLE and self._chance(self.rates["pause"]):
            process.wakes_at = self.tick + 2 + self._pick(2 * self.test["lease_ticks"])

    def _duplicate_calls(self) -> int:
        """같은 판독에 겹쳐 청구된 호출 수입니다. 앞 호출을 원장에 적고 일부러 다시 부른 것은 뺍니다."""
        return sum(max(0, count - 1 - self.recorded_violations[key]) for key, count in self.calls.items())

    def _violations(self) -> list[str]:
        """불변식 9개 가운데 어긴 것입니다."""
        found = []
        left = [state for state, items in self.by_state.items() if items and state not in self.terminal]
        if left:
            unfinished = {state: len(self.by_state[state]) for state in left}
            found.append(f"(1) 종결되지 않은 상품이 있습니다: {unfinished}")
        written = {product: revision for product, (revision, _) in self.outputs.items()}
        stale = sum(written.get(product) != item.revision for product, item in self.latest.items())
        repeated = sum(count > 1 for count in self.writes.values())
        if stale or repeated:
            found.append(f"(2) 가장 큰 revision의 출력이 없는 상품 {stale}건, 두 번 쓴 출력 {repeated}건이 있습니다")
        if len(self.results) != len(self.stored):
            found.append(f"(3) 결과 키가 {len(self.results) - len(self.stored)}번 겹칩니다")
        duplicates, bound = self._duplicate_calls(), self.lost_paid_leases * self.test["journal_items"]
        if duplicates > bound:
            found.append(f"(4) 중복 과금 {duplicates}건이 상한 {bound}건보다 많습니다")
        # 합계만 보면 SUSPECT를 넉넉히 잡은 묶음이 빠뜨린 과금을 가리므로, 묶음마다 견줍니다.
        short = sum(batch.recorded < batch.billed for batch in self.batches)
        if short or self.settled + self.suspect < self.billed:
            found.append(
                f"(5) 원장이 제공자 청구보다 작은 묶음이 {short}개 있습니다"
                f"(원장 합계 {self.settled + self.suspect}, 청구 합계 {self.billed})"
            )
        if self.reserved:
            found.append(f"(6) 끝난 뒤에 예약 {self.reserved}이 남았습니다")
        submissions = Counter(sent.job.batch.id for sent in self.sent)
        if len(submissions) != len(self.sent):
            found.append(f"(7) T4 묶음을 {len(self.sent) - len(submissions)}번 두 번 제출했습니다")
        found += [f"(8) {problem}" for problem in self.ledger_problems]
        changed = sum(
            item.state != source.state
            or self.records[item.product, item.revision] != self.records[source.product, source.revision]
            for item, source in self.copies
        )
        if changed:
            found.append(f"(9) 대표와 다르게 복사한 결과가 {changed}건 있습니다")
        return found


def simulate_pipeline(contract: dict, seed: int, limit: int | None = None, disable=()) -> dict:
    """failure_test의 상품을 넣고, 워커와 제출기를 죽이고 멈추며 모두 종결될 때까지 돌립니다.

    limit은 유료 예산(마이크로달러)이고 None이면 제한이 없습니다. disable에는 SIMULATION_RULES 가운데 끌 규칙을
    넣습니다. 돌려주는 값의 violations가 비어 있으면 불변식 9개를 모두 지킨 것입니다.
    """
    unknown = [rule for rule in disable if rule not in SIMULATION_RULES]
    if unknown:
        raise ValueError(f"끌 수 없는 규칙입니다: {', '.join(unknown)}")
    return _Simulation(contract, seed, limit, tuple(disable)).run()


# ----------------------------------------------------------------------------------------------
# 검사 K01부터 K16까지. 검사 함수는 어긴 내용을 목록으로 돌려주고, 비어 있으면 통과입니다.
# ----------------------------------------------------------------------------------------------


class Source:
    """검사 대상인 두 계약과 설계서입니다."""

    def __init__(self, contract: dict, cc1: dict, cc1_sha256: str, doc_text: str) -> None:
        self.contract = contract
        self.cc1 = cc1
        self.cc1_sha256 = cc1_sha256
        self.doc_text = doc_text

    @functools.cached_property
    def document(self):
        return CC1.parse_document(self.doc_text)

    @functools.cached_property
    def derived(self) -> dict[str, dict]:
        return {scenario: derive(self.cc1, self.contract, scenario) for scenario in SCENARIOS}

    def views(self, scenario: str) -> tuple[dict, dict]:
        """다시 계산한 파생값과 계약에 적힌 파생값입니다. 조건은 둘 다 지켜야 합니다."""
        return self.derived[scenario], self.contract["derived"][scenario]


def _is_finite_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _is_text(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _same_value(found, expected) -> bool:
    if not _is_finite_number(expected):
        return found == expected and type(found) is type(expected)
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


def _value_problems(label: str, found: dict, expected: dict) -> list[str]:
    """expected의 키마다 계약에 적힌 값이 다시 계산한 값과 같은지 봅니다."""
    problems = []
    for name, value in expected.items():
        if not _same_value(found.get(name), value):
            shown = round(value, VALUE_DIGITS) if isinstance(value, float) else value
            problems.append(f"{label} {name}: {found.get(name)!r}, 다시 계산한 값은 {shown!r}입니다")
    return problems


def _unique(problems: list[str]) -> list[str]:
    return list(dict.fromkeys(problems))


def check_schema(source: Source) -> list[str]:
    """K01"""
    contract = source.contract
    problems = _key_problems("최상위", contract, TOP_LEVEL_KEYS)
    if problems:
        return problems
    for path, (names, fields) in GROUPS.items():
        label, node = ".".join(path), contract
        for key in path:
            node = node.get(key) if isinstance(node, dict) else None
        problems += _key_problems(label, node, names)
        for name in names:
            if isinstance(node, dict) and name in node:
                problems += _key_problems(f"{label}.{name}", node[name], fields)

    providers = contract["providers"]
    plans = providers.get("t4_plans") if isinstance(providers, dict) else None
    if not isinstance(plans, list) or any(_key_problems("", plan, T4_PLAN_FIELDS) for plan in plans):
        problems.append(f"providers.t4_plans: {', '.join(T4_PLAN_FIELDS)}를 가진 객체의 목록이 아닙니다")
    elif [(plan["scenario"], plan["sol_queue_tokens"]) for plan in plans] != [
        (scenario, queue) for scenario in SCENARIOS for queue in T4_PLAN_QUEUES
    ]:
        problems.append("providers.t4_plans: 시나리오와 Sol 대기열의 조합 12개가 정한 순서와 다릅니다")

    parameters = contract["parameters"]
    problems += _key_problems("parameters", parameters, PARAMETER_UNITS)
    for name, unit in PARAMETER_UNITS.items():
        if not isinstance(parameters, dict) or name not in parameters:
            continue
        entry = parameters[name]
        field_problems = _key_problems(name, entry, PARAMETER_FIELDS)
        if field_problems:
            problems += field_problems
            continue
        if entry["unit"] != unit:
            problems.append(f"{name}: 단위가 다릅니다(계약 {entry['unit']!r}, 정한 단위 {unit})")
        for scenario in SCENARIOS:
            if not _is_finite_number(entry[scenario]):
                problems.append(f"{name}: {scenario} 값이 유한한 수가 아닙니다({entry[scenario]!r})")
    return problems


def check_cc1_link(source: Source) -> list[str]:
    """K02"""
    contract, cc1, problems = source.contract, source.cc1, []
    depends_on = contract["depends_on"]
    expected = {
        "contract_id": cc1["contract_id"],
        "schema_version": cc1["schema_version"],
        "sha256": source.cc1_sha256,
    }
    problems += _key_problems("depends_on", depends_on, ("path", *expected))
    for name, value in expected.items():
        if depends_on.get(name) != value:
            problems.append(f"depends_on.{name}: CC1 계약 파일의 값({value})과 다릅니다")
    budget = contract["budget"]
    for label, found, limit in (
        ("hard_limit_krw가 CC1의 총예산", budget["hard_limit_krw"], cc1["problem"]["budget_total_krw"]),
        ("cc2_limit_krw가 CC1이 남긴 CC2 몫", budget["cc2_limit_krw"], cc1["budget"]["cc2_reserved_krw"]),
    ):
        if found != limit:
            problems.append(f"budget.{label} {limit:,}원과 다릅니다")
    for label, ours, theirs in (
        (
            "파라미터와 파생값", [*contract["parameters"], *contract["derived"]["units"]],
            [*cc1["parameters"], *cc1["derived"]["units"]],
        ),
        ("근거", contract["evidence"], cc1["evidence"]),
    ):
        shared = [name for name in ours if name in theirs]
        if shared:
            problems.append(f"{label} ID가 CC1과 겹칩니다: {', '.join(shared)}")

    output_record = cc1["output_record"]
    if contract["queues"]["review_task"]["reason_codes"]["enum"] != output_record["reason_codes"]["enum"]:
        problems.append("검수 과제의 이유 코드가 CC1 output_record의 이유 코드와 다릅니다")
    states = contract["state_machine"]["states"]
    given = [status for state in states.values() if state["terminal"] for status in state["output_status"]]
    if sorted(given) != sorted(output_record["status"]["enum"]):
        problems.append("종결 상태가 내는 status가 CC1 output_record의 status와 다릅니다")
    early = [name for name, state in states.items() if not state["terminal"] and state["output_status"]]
    if early:
        problems.append(f"종결 상태가 아닌데 status를 냅니다: {', '.join(early)}")

    tiers = cc1["tiers"]
    for profile, models in contract["providers"]["profiles"].items():
        families = {"T1": tiers["T1"]["primary"]["family"]}
        for tier in ("T2", "T3", "T4"):
            allowed = [tiers[tier]["primary"], tiers[tier]["fallback"]]
            if profile == "P0":
                allowed = allowed[:1]
            family = [model["family"] for model in allowed if model["model"] == models[tier]]
            if family:
                families[tier] = family[0]
            else:
                role = "기본" if profile == "P0" else "기본이나 예비"
                problems.append(f"{profile}: {tier}에 CC1이 정한 {role} 모델이 아닌 {models[tier]!r}을 씁니다")
        if len(families) == 4:
            if len({families["T1"], families["T2"], families["T4"]}) != 3:
                problems.append(f"{profile}: T1, T2, T4의 모델 계열이 서로 다르지 않습니다")
            if families["T2"] != families["T3"]:
                problems.append(f"{profile}: T2와 T3의 모델 계열이 다릅니다")
    return problems


def check_evidence(source: Source) -> list[str]:
    """K03"""
    contract = source.contract
    evidence, known = contract["evidence"], {**source.cc1["evidence"], **contract["evidence"]}
    problems = _key_problems("evidence", evidence, EVIDENCE_IDS)
    for name, entry in evidence.items():
        problems += _evidence_problems(name, entry, contract["as_of"])
    users = {**contract["parameters"], **contract["providers"]["limits"]}
    for name, entry in users.items():
        references = entry.get("evidence")
        if not isinstance(references, list) or not references:
            problems.append(f"{name}: 근거가 없습니다")
            continue
        unknown = [str(reference) for reference in references if reference not in known]
        if unknown:
            problems.append(f"{name}: 두 계약의 evidence에 없는 근거입니다: {', '.join(unknown)}")
    return problems


def _evidence_problems(name: str, entry, as_of: str) -> list[str]:
    verified = name.startswith("V")
    fields = ("kind", "claim", "sources", "checked_on") if verified else ("kind", "claim", "basis")
    problems = _key_problems(f"evidence.{name}", entry, fields)
    if problems:
        return problems
    kind = "verified" if verified else "assumption"
    if entry["kind"] != kind:
        problems.append(f"evidence.{name}: kind가 정한 값({kind})과 다릅니다")
    for field in ("claim",) if verified else ("claim", "basis"):
        if not _is_text(entry[field]):
            problems.append(f"evidence.{name}: {field} 값이 비어 있습니다")
    if verified:
        sources = entry["sources"]
        if not isinstance(sources, list) or not sources or not all(_is_text(text) for text in sources):
            problems.append(f"evidence.{name}: sources가 비어 있거나 빈 글이 있습니다")
        if entry["checked_on"] != as_of:
            problems.append(f"evidence.{name}: checked_on이 확인일 {as_of}와 다릅니다")
    return problems


def check_derived(source: Source) -> list[str]:
    """K04"""
    derived = source.contract["derived"]
    problems = _key_problems("derived", derived, ("units", *SCENARIOS, "bottleneck", "breakeven"))
    if problems:
        return problems
    if derived["units"] != DERIVED_UNITS:
        problems.append("derived.units가 정한 ID와 단위와 다릅니다")
    for scenario, expected in source.derived.items():
        label = f"derived.{scenario}"
        problems += _key_problems(label, derived[scenario], DERIVED_UNITS)
        problems += _value_problems(label, derived[scenario], expected)
    bottleneck = {scenario: _bottleneck(expected) for scenario, expected in source.derived.items()}
    if derived["bottleneck"] != bottleneck:
        problems.append(f"derived.bottleneck이 다시 구한 값과 다릅니다({bottleneck})")
    return problems


def check_budget(source: Source) -> list[str]:
    """K05"""
    budget, problems = source.contract["budget"], []
    if budget["target_krw"] + budget["closeout_reserve_krw"] > budget["hard_limit_krw"]:
        problems.append("target_krw와 closeout_reserve_krw의 합이 hard_limit_krw를 넘습니다")
    if budget["warn_krw"] >= budget["target_krw"]:
        problems.append("warn_krw가 target_krw보다 작지 않습니다")
    for scenario, label in SCENARIOS.items():
        cc1_total = source.cc1["derived"][scenario]["cost.cc1_total_krw"]
        for d in source.views(scenario):
            for name, limit in (
                ("ledger.cc2_krw", "cc2_limit_krw"),
                ("ledger.total_krw", "target_krw"),
                ("ledger.closeout_krw", "closeout_reserve_krw"),
            ):
                if not d[name] <= budget[limit]:
                    problems.append(f"{label}: {name} {d[name]:,.0f}원이 {limit} {budget[limit]:,}원을 넘습니다")
            if not _same_value(d["ledger.cc1_krw"], cc1_total):
                problems.append(
                    f"{label}: ledger.cc1_krw가 CC1 계약의 cost.cc1_total_krw {cc1_total:,.0f}원과 다릅니다"
                )
            days = source.contract["parameters"]["campaign.days"][scenario]
            if not d["time.calendar_days"] <= days:
                problems.append(f"{label}: 일정 {d['time.calendar_days']:.2f}일이 campaign.days {days}일보다 깁니다")
    for views in zip(*(source.views(scenario) for scenario in SCENARIOS)):
        for name in ("ledger.cc2_krw", "ledger.total_krw", "time.makespan_hours"):
            optimistic, base, conservative = (d[name] for d in views)
            if not optimistic <= base <= conservative:
                problems.append(f"{name} 값이 낙관, 기본, 보수 순서에서 작아지는 곳이 있습니다")
    return _unique(problems)


def check_stress(source: Source) -> list[str]:
    """K06"""
    contract, problems = source.contract, []
    for name, item in contract["stress"].items():
        planned = plan_actions(source.cc1, contract, item["scenario"], item["cc1"], item["cc2"])
        if planned.pop("refused"):
            problems.append(f"{name}: 조치를 모두 넣어도 target_krw를 넘어 실행을 시작할 수 없습니다")
        problems += _value_problems(name, item, planned)
        if not item["after_krw"] <= contract["budget"]["target_krw"]:
            problems.append(f"{name}: 조치 뒤 {item['after_krw']:,.0f}원이 target_krw를 넘습니다")
    return problems


def check_breakeven(source: Source) -> list[str]:
    """K07"""
    contract, problems = source.contract, []
    recorded, limit = contract["derived"]["breakeven"], contract["budget"]["hard_limit_krw"]
    problems += _key_problems("derived.breakeven", recorded, SCENARIOS)
    for scenario in SCENARIOS:
        label = f"derived.breakeven.{scenario}"
        expected = breakeven(source.cc1, contract, scenario)
        problems += _key_problems(label, recorded.get(scenario), expected)
        problems += _value_problems(label, recorded.get(scenario) or {}, expected)
        for name, value in expected.items():
            total = _breakeven_total(source.cc1, contract, scenario, name, value)
            if not abs(total - limit) <= 1:
                problems.append(f"{label}.{name}: 그 값을 넣은 총합 {total:,.0f}원이 {limit:,}원과 다릅니다")
    return problems


def check_critical_path(source: Source) -> list[str]:
    """K08"""
    pipeline, problems = source.contract["pipeline"], []
    longest, slowest = pipeline["microbatch_max_seconds"], source.cc1["gates"]["G7"]["threshold"]
    millions = source.cc1["problem"]["products_total"] / 1e6
    if pipeline["lease_seconds"] < 3 * pipeline["heartbeat_seconds"]:
        problems.append("lease_seconds가 heartbeat_seconds의 세 배보다 짧습니다")
    for scenario, label in SCENARIOS.items():
        sequential = CC1.derive(source.cc1, scenario)["time.full_run_hours"]
        for d in source.views(scenario):
            busy = [d[name] for name in BUSY_HOURS.values()]
            stepped = simulate_stream(busy, d["time.waves"], pipeline["open_waves"])
            closed = critical_path(busy, d["time.waves"])
            if not abs(stepped - closed) <= 1e-6:
                problems.append(
                    f"{label}: 열린 wave {pipeline['open_waves']}개로 푼 점화식 {stepped:.4f}시간이"
                    f" 닫힌 식 {closed:.4f}시간과 다릅니다"
                )
            if not d["time.makespan_hours"] < sequential:
                problems.append(f"{label}: 본 실행이 차례로 돌릴 때의 {sequential:.2f}시간보다 짧지 않습니다")
            if not d["time.makespan_worst_hours"] / millions <= slowest:
                problems.append(f"{label}: 최악 본 실행이 CC1 G7의 100만 건당 {slowest}시간을 넘습니다")
            for name in DERIVED_UNITS:
                if name.startswith("microbatch.") and not d[name] <= longest:
                    problems.append(f"{label}: {name} {d[name]:.2f}초가 {longest}초를 넘습니다")
            if not d["rate.api_vcpus"] <= pipeline["api_pool_vcpus"]:
                problems.append(f"{label}: rate.api_vcpus {d['rate.api_vcpus']:.2f}가 api_pool_vcpus를 넘습니다")
    return _unique(problems)


def check_state_machine(source: Source) -> list[str]:
    """K09"""
    contract, problems = source.contract, []
    states = contract["state_machine"]["states"]
    transitions = contract["state_machine"]["transitions"]
    terminal = [name for name, state in states.items() if state["terminal"]]
    with_output = [name for name in terminal if states[name]["output_status"]]

    moves = []  # (지금 상태, 사건, 다음 상태). 되돌리는 전이는 갈 수 있는 상태마다 폅니다.
    seen: Counter = Counter()
    for name, transition in transitions.items():
        for state in transition["from"]:
            seen[state, transition["event"]] += 1
            targets = [transition["to"]] if transition["to"] != ORIGIN else _states_into(contract, state)
            moves += [(state, transition["event"], target) for target in targets]
            if state in terminal:
                problems.append(f"{name}: 종결 상태 {state}에서 나갑니다")
        unknown = [state for state in transition["from"] if state not in states]
        unknown += [transition["to"]] if transition["to"] not in [*states, ORIGIN] else []
        if unknown:
            problems.append(f"{name}: 정하지 않은 상태를 가리킵니다: {', '.join(unknown)}")
    problems += [
        f"{state}에서 {event} 사건의 전이가 {count}개입니다" for (state, event), count in seen.items() if count > 1
    ]

    def reachable(start: str, skipped: tuple[str, ...] = ()) -> list[str]:
        found = [start]
        for state in found:
            found += [
                target for source_state, event, target in moves
                if source_state == state and event not in skipped and target not in found
            ]
        return found

    unreachable = [state for state in states if state not in reachable("PENDING")]
    if unreachable:
        problems.append(f"PENDING에서 닿지 못하는 상태가 있습니다: {', '.join(unreachable)}")
    for state in states:
        if state in terminal:
            continue
        if not seen[state, "superseded"]:
            problems.append(f"{state}에 superseded 전이가 없습니다")
        if not any(target in with_output for target in reachable(state, ("budget_stopped", "superseded"))):
            problems.append(f"{state}에서 출력이 있는 종결 상태로 가는 길이 없습니다")
    for state in ("T2", "T3", "OCR", "T4"):
        if not seen[state, "budget_stopped"]:
            problems.append(f"{state}에 budget_stopped 전이가 없습니다")
    return problems


# 같은 입력의 시뮬레이션 결과는 프로세스 안에서 다시 씁니다. 키는 결과를 정하는 입력 전부를 적은 JSON입니다.


@functools.lru_cache(maxsize=None)
def _simulated_pipeline(contract_json: str, seed: int, limit: int | None) -> dict:
    return simulate_pipeline(json.loads(contract_json), seed, limit)


@functools.lru_cache(maxsize=None)
def _simulated_budget(contracts_json: str, cases_json: str) -> tuple[list[dict], float]:
    """차단기 항목마다의 결과와, 무작위 충격에서 가장 컸던 최종 금액입니다."""
    cc1, cc2 = json.loads(contracts_json)
    results = []
    for case in json.loads(cases_json):
        unguarded = simulate_budget(cc1, cc2, case, guarded=False)["final_krw"]
        results.append({"unguarded_krw": unguarded, **simulate_budget(cc1, cc2, case)})
    worst = max(simulate_budget(cc1, cc2, case)["final_krw"] for case in _random_shocks(cc1))
    return results, worst


def _random_shocks(cc1: dict, count: int = 200, seed: int = 36) -> list[dict]:
    """시드를 고정한 무작위 충격입니다. 판정 단가와 T4 단가를 저마다 1배에서 32배까지 올립니다."""
    rng, prices, shocks = random.Random(seed), cc1["parameters"], []
    for _ in range(count):
        scenario = ("base", "conservative")[rng.random() < 0.5]
        decision, arbiter = 32 ** rng.random(), 32 ** rng.random()
        factors = {
            "price.decision_input_per_mtok": decision,
            "price.arbiter_input_per_mtok": arbiter,
            "price.arbiter_output_per_mtok": arbiter,
        }
        shocks.append({
            "scenario": scenario,
            "shock_wave": 1 + int(115 * rng.random()),
            "cc1": {name: prices[name][scenario] * factor for name, factor in factors.items()},
            "cc2": {},
        })
    return shocks


def check_failures(source: Source) -> list[str]:
    """K10"""
    contract, problems = source.contract, []
    test = contract["state_machine"]["failure_test"]
    inputs = _canonical_json({
        "state_machine": contract["state_machine"],
        "pipeline": {"max_attempts": contract["pipeline"]["max_attempts"]},
        "providers": {"retry": contract["providers"]["retry"]},
    })
    runs = [(seed, None) for seed in test["seeds"]]
    runs += [(seed, test["budget_limited_micros"]) for seed in test["budget_limited_seeds"]]
    used: dict[str, None] = {}
    for seed, limit in runs:
        result = _simulated_pipeline(inputs, seed, limit)
        label = f"시드 {seed}" if limit is None else f"시드 {seed}(예산 {limit:,}마이크로달러)"
        problems += [f"{label}: {violation}" for violation in result["violations"]]
        used.update(dict.fromkeys(result["used_transitions"]))
        if limit is not None and not (result["stopped"] and result["pending_at_stop"]):
            problems.append(f"{label}: PENDING 상품이 남은 채로 예산이 멈추지 않았습니다")
    unused = [name for name in contract["state_machine"]["transitions"] if name not in used]
    if unused:
        problems.append(f"한 번도 쓰이지 않은 전이가 있습니다: {', '.join(unused)}")
    return problems


def check_breaker(source: Source) -> list[str]:
    """K11"""
    contract, problems = source.contract, []
    budget, cases = contract["budget"], contract["budget"]["breaker_cases"]
    inputs = {key: contract[key] for key in ("parameters", "pipeline", "providers", "online")}
    inputs["budget"] = {key: value for key, value in budget.items() if key != "breaker_cases"}
    shock_fields = ("scenario", "shock_wave", "cc1", "cc2")
    shocks = [{key: case[key] for key in shock_fields} for case in cases.values()]
    results, worst = _simulated_budget(_canonical_json([source.cc1, inputs]), _canonical_json(shocks))
    for (name, case), result in zip(cases.items(), results):
        problems += _value_problems(name, case, result)
        final = max(case["final_krw"], result["final_krw"])
        if not final <= budget["hard_limit_krw"]:
            problems.append(f"{name}: 최종 금액 {final:,.0f}원이 hard_limit_krw를 넘습니다")
    if not worst <= budget["hard_limit_krw"]:
        problems.append(f"무작위 충격 200개 가운데 최종 금액 {worst:,.0f}원이 hard_limit_krw를 넘습니다")
    return problems


def check_provider_limits(source: Source) -> list[str]:
    """K12"""
    contract, cc1, problems = source.contract, source.cc1, []
    providers, pipeline, capacity = contract["providers"], contract["pipeline"], cc1["capacity"]
    profiles, limits = providers["profiles"], providers["limits"]
    used = [models[tier] for models in profiles.values() for tier in ("T2", "T3", "T4")]
    for model in dict.fromkeys(used):
        for name in ("requests_per_minute", "tokens_per_minute"):
            if not _is_finite_number(limits.get(model, {}).get(name)):
                problems.append(f"{model}: {name} 한도가 없습니다")
    if problems:
        return problems

    decision, spare = limits[profiles["P0"]["T2"]], limits[profiles["P2"]["T2"]]
    if providers["pacing"]["planned_share"] != capacity["decision_planned_utilization"]:
        problems.append("pacing.planned_share가 CC1 capacity의 decision_planned_utilization과 다릅니다")
    if decision["tokens_per_minute"] != capacity["decision_tokens_per_minute"]:
        problems.append("P0 판정 모델의 분당 토큰이 CC1 capacity의 decision_tokens_per_minute와 다릅니다")
    if spare["tokens_per_minute"] < decision["tokens_per_minute"]:
        problems.append("P2 판정 모델의 분당 토큰이 P0보다 작습니다")

    arbiters = list(dict.fromkeys(models["T4"] for models in profiles.values()))
    per_file = pipeline["t4_requests_per_file"]
    window_hours, tier4 = capacity["t4_batch_window_hours"], cc1["tiers"]["T4"]
    planned_tpm = capacity["decision_tokens_per_minute"] * capacity["decision_planned_utilization"]
    url_hours = pipeline["image_delivery"]["signed_url_hours"]
    parameters = {**cc1["parameters"], **contract["parameters"]}
    calls = {}
    for scenario, label in SCENARIOS.items():
        p = {name: entry[scenario] for name, entry in parameters.items()}
        tokens = tier4["max_input_tokens"] * p["run.cap_fill_ratio"]
        planned = CC1.derive(cc1, scenario)["t4.calls"]
        calls[scenario] = math.floor(planned + 0.5), tokens
        for d in source.views(scenario):
            if not d["rate.t2_requests_per_minute"] <= decision["requests_per_minute"]:
                problems.append(f"{label}: T2 요청 수가 분당 한도 {decision['requests_per_minute']:,}건을 넘습니다")
            if not window_hours * (d["t4.windows_without_sol"] + 1) <= url_hours:
                problems.append(f"{label}: 서명 URL이 T4 배치 창보다 먼저 만료됩니다")
        spend = planned_tpm * 10 / 1e6 * p["price.decision_input_per_mtok"]
        if not spend <= decision["spend_usd_per_10_minutes"]:
            problems.append(f"{label}: 판정 API의 10분 지출 {spend:,.2f}달러가 한도를 넘습니다")
        megabytes = per_file * p["net.text_kb"] / 1000
        retried = math.floor(planned * p["retry.t4_sync_ratio"] + 0.5)
        for model in arbiters:
            limit = limits[model]
            if not (per_file <= limit["batch_file_requests"] and megabytes <= limit["batch_file_mb"]):
                problems.append(f"{label}: T4 파일({per_file:,}건, {megabytes:,.0f}MB)이 {model}의 한도를 넘습니다")
            minutes = sync_minutes(contract, model, retried, tokens, tier4["max_output_tokens"])
            if not minutes <= p["time.batch_tail_hours"] * 60:
                problems.append(f"{label}: 늦은 T4를 {model}로 다시 부르는 데 {minutes:.1f}분이 걸려 계획보다 깁니다")
    claude_queue = limits["claude-sonnet-5-6"]["batch_queue_requests"]
    for plan in providers["t4_plans"]:
        expected = plan_t4_windows(
            *calls[plan["scenario"]], plan["sol_queue_tokens"], claude_queue, providers["queue_fill"]
        )
        name = f"t4_plans({plan['scenario']}, {plan['sol_queue_tokens']:,}토큰)"
        problems += _value_problems(name, plan, expected)
    return _unique(problems)


def check_online(source: Source) -> list[str]:
    """K13"""
    online, problems = source.contract["online"], []
    stages, slo = online["latency_budget_ms"], online["slo_ms"]
    problems += _key_problems("online.latency_budget_ms", stages, LATENCY_STAGES)
    for budget, objective in (("p90", "p50"), ("p99", "p95"), ("deadline", "p99")):
        total = sum(stage[budget] for stage in stages.values())
        if not total <= slo[objective]:
            problems.append(f"단계의 {budget} 합 {total:,}ms가 목표 {objective} {slo[objective]:,}ms를 넘습니다")
    for name, stage in stages.items():
        if not stage["p90"] <= stage["p99"] <= stage["deadline"]:
            problems.append(f"{name}: p90, p99, 시한이 커지는 순서가 아닙니다")
    volumes = online["monthly_volumes"]
    ordered = sorted(volumes, key=volumes.get)
    for scenario, label in SCENARIOS.items():
        for d in source.views(scenario):
            costs = [d[f"{MONTHLY_COST}{name}"] for name in ordered]
            if not all(less < more for less, more in zip(costs, costs[1:])):
                problems.append(f"{label}: 월 비용이 물량 순서로 커지지 않습니다")
            parts = d["rerun.t2_usd_per_million"] + d["online.infra_usd_per_million"]
            if not abs(d["online.variable_usd_per_million"] - parts) <= 2 * VALUE_TOLERANCE:
                problems.append(f"{label}: 변동비가 모델 비용과 인프라 비용의 합과 다릅니다")
    return _unique(problems)


def check_interfaces(source: Source) -> list[str]:
    """K14"""
    contract, problems = source.contract, []
    for (group, name), shapes in FIELD_SHAPES.items():
        label, fields = f"{group}.{name}", contract[group][name]
        problems += _key_problems(label, fields, shapes)
        for field, shape in shapes.items():
            if isinstance(fields, dict) and field in fields and not _has_shape(fields[field], shape):
                problems.append(f"{label}.{field}: 형태가 정한 것({shape})과 다르거나 rule이 비어 있습니다")

    statuses = source.cc1["output_record"]["status"]["enum"]
    for name in ("active_status", "candidate_status"):
        if contract["hooks"]["comparison_record"][name].get("enum") != statuses:
            problems.append(f"hooks.comparison_record.{name}: 목록이 CC1 output_record의 status와 다릅니다")
    scopes = contract["hooks"]["change_scopes"]
    problems += _key_problems("hooks.change_scopes", scopes, CHANGE_SCOPES)
    for name, tier in CHANGE_SCOPES.items():
        cost_key = tier and f"rerun.{tier.lower()}_usd_per_million"
        scope = scopes.get(name, {})
        if (scope.get("from_tier"), scope.get("cost_key")) != (tier, cost_key):
            problems.append(f"hooks.change_scopes.{name}: 정한 티어와 단가({tier}, {cost_key})가 아닙니다")

    bundle = contract["bundle"]
    problems += _key_problems("bundle.state_moves", bundle["state_moves"], bundle["states"])
    for state, targets in bundle["state_moves"].items():
        unknown = [target for target in targets if target not in bundle["states"]]
        if unknown:
            problems.append(f"bundle.state_moves.{state}: 정하지 않은 상태로 갑니다: {', '.join(unknown)}")
    index = bundle["leaf_index"]
    size = index["vectors"] * index["dimensions"] * 4
    if index["bytes"] != size:
        problems.append(f"bundle.leaf_index.bytes가 벡터 수 × 차원 × 4({size:,})와 다릅니다")
    return problems


def _has_shape(field, shape: str) -> bool:
    """필드 정의가 `string?(a, b)` 같은 형태와 맞는지 봅니다."""
    kind, nullable, choices = re.fullmatch(r"(\w+)(\??)(?:\((.*)\))?", shape).groups()
    expected = {"type": kind, "nullable": bool(nullable)}
    if choices:
        expected["enum"] = choices.split(", ")
    if not isinstance(field, dict) or not _is_text(field.get("rule")):
        return False
    return {key: value for key, value in field.items() if key != "rule"} == expected


_NUMBER = re.compile(r"-?[0-9][0-9,]*(?:\.[0-9]+)?")


def _written(value, digits: int | None = None):
    """계약 값을 설계서에 적는 모양으로 바꿉니다. digits가 없으면 계약에 적힌 그대로입니다."""
    if value is None:
        return "없음"
    if isinstance(value, str):
        return value
    return Decimal(str(value) if digits is None else f"{value:.{digits}f}")


def _read_cell(table, row, column: str):
    """표의 칸을 수로 읽고, 수가 아니면 글자 그대로 돌려줍니다. 열이 없으면 None입니다."""
    cell = table.cell(row, column)
    if cell is None:
        return None
    text = CC1.plain(cell)
    return Decimal(text.replace(",", "")) if _NUMBER.fullmatch(text) else text


def check_document_numbers(source: Source) -> list[str]:
    """K15"""
    contract, problems = source.contract, []
    derived, stages, stress = contract["derived"], contract["pipeline"]["stages"], contract["stress"]
    cases = contract["budget"]["breaker_cases"]
    ledger: Counter = Counter()

    def by_scenario(name: str) -> dict:
        """세 시나리오의 값입니다."""
        if name in PARAMETER_UNITS:
            return {label: _written(contract["parameters"][name][s]) for s, label in SCENARIOS.items()}
        if name in BREAKEVEN_DIGITS:
            digits, values = BREAKEVEN_DIGITS[name], derived["breakeven"]
        else:
            digits, values = 0 if DERIVED_UNITS[name] in WHOLE_UNITS else 2, derived
        return {label: _written(values[s][name], digits) for s, label in SCENARIOS.items()}

    def stage_row(stage: dict) -> dict:
        return {
            "워커": _written(stage["workers"]),
            "워커당 동시": _written(stage["concurrency_per_worker"]),
            "마이크로배치(건)": _written(stage["microbatch_items"]),
            "저널 단위(건)": _written(stage["journal_items"]),
        }

    def breaker_row(case: dict) -> dict:
        return {
            "시나리오": SCENARIOS[case["scenario"]],
            "시작 wave": _written(case["shock_wave"]),
            "차단기 없음(원)": _written(case["unguarded_krw"], 0),
            "최종(원)": _written(case["final_krw"], 0),
            "단계": case["level"],
            "첫 조치 wave": _written(case["first_action_wave"]),
            "T3 진입": _written(case["t3_entry"], 2),
            "T4 진입": _written(case["t4_entry"], 2),
            "끝낸 wave": f"{case['waves_done']}/{derived[case['scenario']]['time.waves']}",
        }

    def stress_row(item: dict) -> dict:
        return {
            "시나리오": SCENARIOS[item["scenario"]],
            "CC2(원)": _written(item["cc2_krw"], 0),
            "총합(원)": _written(item["total_krw"], 0),
            "완화": ", ".join(item["mitigations"]) or "없음",
            "T3 상한": _written(item["t3_cap"], 2),
            "T4 상한": _written(item["t4_cap"], 2),
            "조치 뒤(원)": _written(item["after_krw"], 0),
            "정확도": _written(item["after_accuracy"], 4),
        }

    for table in source.document.tables:
        has_scenarios = all(label in table.header for label in SCENARIOS.values())
        for row in table.rows:
            name, expected = row.name, {}
            if name in CONTRACT_IDS:
                ledger[name] += table.section == LEDGER_SECTION
                if table.section == LEDGER_SECTION and not has_scenarios:
                    problems.append(f"{row.line}행 {name}: 표에 낙관, 기본, 보수 열이 없습니다")
            if has_scenarios and (name in CONTRACT_IDS or name in BREAKEVEN_DIGITS):
                expected = by_scenario(name)
            elif table.section == BACKFILL_SECTION and name in stages:
                expected = stage_row(stages[name])
            elif table.section == BUDGET_SECTION and name in cases:
                expected = breaker_row(cases[name])
            elif table.section == STRESS_SECTION and name in stress:
                expected = stress_row(stress[name])
            for column, value in expected.items():
                found = _read_cell(table, row, column)
                if found != value:
                    problems.append(f"{row.line}행 {name}의 {column}: 문서 {found}, 계약 {value}")
    for name in CONTRACT_IDS:
        if ledger[name] != 1:
            problems.append(f"'{LEDGER_SECTION}' 절에 {name} 행이 {ledger[name]}번 있습니다")
    return problems


_PLAIN_ENDING = re.compile(r"(?<!니)다\.(?=\s|$)")
_AMOUNT = re.compile(r"[0-9][0-9,.]*\s?(만 원|억 원|원|달러|%)")
# 한글 조사가 바로 붙을 수 있어 \b를 쓰지 않습니다. A100 같은 이름은 두 계약의 근거에 없어 걸러집니다.
_EVIDENCE_ID = re.compile(r"(?<![A-Za-z0-9_])[VA][0-9]{2,3}(?![A-Za-z0-9_])")
_CODE_SPAN = re.compile(r"`([^`]+)`")
_SECRETS = {
    "개인 홈 경로": re.compile(r"/(?:Users|home)/"),
    "비밀 키": re.compile(
        r"(?:AKIA|ASIA)[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{35}|(?<![A-Za-z0-9])sk-[A-Za-z0-9_-]{20,}"
        r"|gh[pousr]_[A-Za-z0-9]{36}|-----BEGIN [A-Z ]*PRIVATE KEY-----"
    ),
    "계정 ID": re.compile(r"(?<![0-9A-Za-z_,.])[0-9]{12}(?![0-9A-Za-z_,.])"),
}


def check_document_format(source: Source) -> list[str]:
    """K16"""
    return _structure_problems(source) + _text_problems(source) + _basis_problems(source)


def _structure_problems(source: Source) -> list[str]:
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


def _text_problems(source: Source) -> list[str]:
    """네 파일에 있으면 안 되는 글자와 비밀, 설계서에 있으면 안 되는 말입니다."""
    problems = []
    for label, text in _checked_files(source):
        for number, line in enumerate(text.split("\n"), start=1):
            for character, name in CC1.FORBIDDEN_CHARACTERS.items():
                if character in line:
                    problems.append(f"{label} {number}행에 {name} 글자가 있습니다")
            for name, pattern in _SECRETS.items():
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
    document, evidence, problems = source.document, source.contract["evidence"], []
    known = {**source.cc1["evidence"], **evidence}
    identifiers = {**CONTRACT_IDS, **source.cc1["parameters"], **source.cc1["derived"]["units"]}

    def has_basis(text: str) -> bool:
        return "계산" in text or "규칙" in text or any(name in known for name in _EVIDENCE_ID.findall(text))

    for number, text in document.blocks:
        if text.count("~") > 1:
            problems.append(f"{number}행 문단에 물결표가 두 개 이상 있습니다")
        if _AMOUNT.search(text) and not has_basis(text):
            if not any(span in identifiers for span in _CODE_SPAN.findall(text)):
                problems.append(f"{number}행 문단의 금액이나 백분율에 근거가 없습니다")
    for table in document.tables:
        if "근거" not in table.header:
            problems.append(f"{table.line}행 표에 근거 열이 없습니다")
        elif any(cell.count("~") > 1 for cell in table.header):
            problems.append(f"{table.line}행의 한 칸에 물결표가 두 개 이상 있습니다")
        for row in table.rows:
            basis = table.cell(row, "근거") or ""
            if table.section == EVIDENCE_SECTION and row.name in EVIDENCE_IDS:
                if basis != _evidence_mark(row.name, evidence.get(row.name)):
                    problems.append(f"{row.line}행 {row.name}: 근거 칸이 계약의 근거 표기와 다릅니다")
            elif "근거" in table.header and not has_basis(basis):
                problems.append(f"{row.line}행 {row.name}: 근거 칸에 근거 ID, 계산, 규칙이 모두 없습니다")
            if any(cell.count("~") > 1 for cell in row.cells):
                problems.append(f"{row.line}행의 한 칸에 물결표가 두 개 이상 있습니다")
    return problems


def _checked_files(source: Source) -> list[tuple[str, str]]:
    # 계약은 이스케이프로 적은 글자도 찾도록 풀어서 봅니다.
    files = [("계약", json.dumps(source.contract, ensure_ascii=False, indent=2)), ("설계서", source.doc_text)]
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
    ("K01", "계약 스키마", check_schema),
    ("K02", "CC1 연결", check_cc1_link),
    ("K03", "근거 참조", check_evidence),
    ("K04", "파생값 재계산", check_derived),
    ("K05", "1억 원 불변식", check_budget),
    ("K06", "스트레스와 조치", check_stress),
    ("K07", "손익분기", check_breakeven),
    ("K08", "Critical Path", check_critical_path),
    ("K09", "상태 머신", check_state_machine),
    ("K10", "장애 주입", check_failures),
    ("K11", "예산 서킷브레이커", check_breaker),
    ("K12", "제공자 한도", check_provider_limits),
    ("K13", "온라인 지연과 원가", check_online),
    ("K14", "인터페이스", check_interfaces),
    ("K15", "문서 수치 대조", check_document_numbers),
    ("K16", "문서 구조와 형식", check_document_format),
)


# ----------------------------------------------------------------------------------------------
# 실행과 출력
# ----------------------------------------------------------------------------------------------

BOTTLENECK_NAMES = {"t1": "T1 GPU", "decision": "판정 API", "ocr": "OCR GPU"}


class InputError(Exception):
    """검사를 시작할 수 없는 입력입니다."""


def read_file(path: Path) -> tuple[str, str]:
    """파일의 글과 sha256입니다."""
    try:
        data = path.read_bytes()
        return data.decode("utf-8"), _sha256(data)
    except (OSError, UnicodeDecodeError) as error:
        raise InputError(f"파일을 읽을 수 없습니다: {path}: {error}") from error


def read_contract(path: Path) -> tuple[dict, str]:
    text, digest = read_file(path)
    try:
        contract = json.loads(text)
    except (ValueError, RecursionError) as error:
        raise InputError(f"계약이 올바른 JSON이 아닙니다: {path}: {error}") from error
    if not isinstance(contract, dict):
        raise InputError(f"계약의 최상위 값이 JSON 객체가 아닙니다: {path}")
    return contract, digest


def load_source(contract_path: Path, cc1_path: Path, doc_path: Path) -> Source:
    contract, _ = read_contract(contract_path)
    cc1, cc1_sha256 = read_contract(cc1_path)
    doc_text, _ = read_file(doc_path)
    return Source(contract, cc1, cc1_sha256, doc_text)


def run_checks(source: Source) -> list[dict]:
    """검사를 차례로 돌립니다. 예외가 난 검사는 FAIL이고, K01이 실패하면 나머지는 SKIP입니다."""
    results = []
    for check_id, name, check in CHECKS:
        if results and results[0]["status"] == "FAIL":
            status, messages = "SKIP", ["K01이 실패해 건너뛰었습니다"]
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


def scenario_lines(source: Source) -> list[str]:
    lines = ["시나리오별 결과"]
    for scenario, label in SCENARIOS.items():
        d = source.derived[scenario]
        lines.append(
            f"  {label}: CC1 비용 {d['ledger.cc1_krw']:,.0f}원, CC2 비용 {d['ledger.cc2_krw']:,.0f}원,"
            f" 총합 {d['ledger.total_krw']:,.0f}원, 본 실행 {d['time.makespan_hours']:.2f}시간,"
            f" 병목 {BOTTLENECK_NAMES[_bottleneck(d)]}"
        )
    lines.append("스트레스와 조치")
    for name, item in source.contract["stress"].items():
        planned = plan_actions(source.cc1, source.contract, item["scenario"], item["cc1"], item["cc2"])
        actions = list(planned["mitigations"])
        for tier, cap in (("T3", planned["t3_cap"]), ("T4", planned["t4_cap"])):
            if cap is not None:
                actions.append(f"{tier} 상한 {cap:.2f}")
        result = f"조치 {', '.join(actions)} 뒤 {planned['after_krw']:,.0f}원" if actions else "조치 없음"
        if planned["refused"]:
            result += "(실행을 시작하지 않음)"
        label = f"{name} {SCENARIOS[item['scenario']]}, {item['change']}"
        lines.append(f"  {label}: 총합 {planned['total_krw']:,.0f}원, {result}")
    return lines


def report_lines(source: Source, results: list[dict]) -> list[str]:
    lines = [result_line(result) for result in results]
    if results[0]["status"] == "FAIL":
        lines.append("계약 스키마가 맞지 않아 시나리오별 결과를 계산하지 않았습니다.")
    else:
        try:
            lines += scenario_lines(source)
        except Exception as error:  # 결과를 못 구해도 검사 결과와 마지막 줄은 냅니다.
            lines.append(f"시나리오별 결과를 계산하지 못했습니다: {type(error).__name__}: {error}")
    passed = sum(result["status"] == "PASS" for result in results)
    lines.append(f"결과: {len(results)}개 중 {passed}개 통과")
    return lines


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):  # 터미널 설정과 관계없이 한글을 같은 바이트로 냅니다.
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(description="CC2 파이프라인 계약과 설계서를 CC1 계약과 함께 검증합니다.")
    parser.add_argument("--contract", type=Path, default=DEFAULT_CONTRACT, help="CC2 계약 JSON 경로")
    parser.add_argument("--cc1-contract", type=Path, default=DEFAULT_CC1_CONTRACT, help="CC1 계약 JSON 경로")
    parser.add_argument("--doc", type=Path, default=DEFAULT_DOC, help="설계서 Markdown 경로")
    parser.add_argument("--json", action="store_true", help="결과를 JSON 객체 하나로 냅니다")
    options = parser.parse_args(argv)
    try:
        source = load_source(options.contract, options.cc1_contract, options.doc)
    except InputError as error:
        print(f"오류: {error}", file=sys.stderr)
        return 2
    results = run_checks(source)
    passed = all(result["status"] == "PASS" for result in results)
    if options.json:
        print(json.dumps({"ok": passed, "checks": results}, ensure_ascii=False, indent=2))
    else:
        print("\n".join(report_lines(source, results)))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
