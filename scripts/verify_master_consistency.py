#!/usr/bin/env python3
"""마스터 설계서와 상세 설계서 셋이 계약 셋과 같은 값을 말하는지 감사합니다.

숫자의 원본은 계약 JSON 세 개(cc1, cc2, cc3)뿐입니다. 상세 설계서의 요약 표, 마스터 설계서의 정본 표와 글과
다이어그램에 적힌 숫자를 계약에서 만든 값과 견줍니다. 표준 라이브러리만 쓰고, 네트워크에 접속하지 않고, 파일을
쓰지 않습니다.

사용법:
    python3 scripts/verify_master_consistency.py [--json] [--doc PATH]
        [--cc1-contract PATH] [--cc2-contract PATH] [--cc3-contract PATH]
        [--cc1-doc PATH] [--cc2-doc PATH] [--cc3-doc PATH]

종료 코드:
    0  검사 18개를 모두 통과했습니다.
    1  실패했거나 건너뛴 검사가 있습니다.
    2  옵션이 틀렸거나, 받은 파일을 읽을 수 없거나, 계약이 JSON 객체가 아닙니다. 이유는 표준 오류에 씁니다.

기존 검증 스크립트는 확정 파일의 sha256을 확인(MA02)한 다음에 불러옵니다. 파일 맨 위에서 불러오면 확정 파일이
깨졌을 때 MA02의 결과를 내지 못합니다.
"""

from __future__ import annotations

import argparse
import functools
import hashlib
import importlib.util
import json
import re
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path
from typing import Callable, NamedTuple, Optional

sys.dont_write_bytecode = True  # 기존 스크립트를 불러올 때 __pycache__를 만들지 않습니다.

ROOT = Path(__file__).resolve().parents[1]
MASTER_DOC = "docs/category-classifier-master-design.md"
CONTRACT_FILES = {
    "cc1": "docs/contracts/cc1-model-contract.json",
    "cc2": "docs/contracts/cc2-pipeline-contract.json",
    "cc3": "docs/contracts/cc3-roadmap-contract.json",
}
DESIGN_DOCS = {
    "cc1": "docs/1-1-model-architecture.md",
    "cc2": "docs/1-1-production-pipeline-cost.md",
    "cc3": "docs/1-2-evolution-deployment-roadmap.md",
}
OWN_FILES = ("scripts/verify_master_consistency.py", "tests/test_master_consistency.py")

PINNED = {
    "docs/1-1-model-architecture.md": "b2800b9d7a686c41ef823aafafb8064ad2253e0a708cc8babeed8d3311c94830",
    "docs/contracts/cc1-model-contract.json": "a43e853da7fd5528a135bae7e99f6db9a1d16ce0e1c76fc7ea6a3eff4f66d0ca",
    "scripts/verify_model_architecture.py": "51e179509e48ffce04a777c745cf2c11feb85a684ae3f3c10c22fb53b5f1b73e",
    "tests/test_model_architecture.py": "b4aec89b635a7b3ad1e597e8d67b5beaf377c62df66a0b8372ff5ce233a9f5cc",
    "docs/1-1-production-pipeline-cost.md": "6b506104196dfaef3152e031fadd104139496c470388267076074fcd0349d910",
    "docs/contracts/cc2-pipeline-contract.json": "70e149223f24e0ac3a8b161dc53616a3489afd995698565b9999c1668a40b109",
    "scripts/verify_pipeline_budget.py": "542ae13b9edc8ba0fc8452d33c0dd689a27bdf3da6ac3585d8c7c9591c64535c",
    "tests/test_pipeline_budget.py": "66be287f7c368394ea06da1d33e4fd09c7c0470647ca8a9308bf00d2ec758c2f",
    "docs/1-2-evolution-deployment-roadmap.md": "cd2ffab8ab47d61482024b999ca8ff06c140f333d22adc50d4330acd34b47ea0",
    "docs/contracts/cc3-roadmap-contract.json": "ae7b85cabfe0f44a9336715f4431e147b8768054021f952391afd1105373dbb0",
    "scripts/verify_roadmap_flywheel.py": "af0b3a3cd4e6836db9da0dd456ce7ce6995a93a53c449f2e29210fcb71c7bf84",
    "tests/test_roadmap_flywheel.py": "96c4d26462f1dfc1612fe6042997b7e1036466d7f1ac5d0d4a5b2fe8766c7d71",
}
# CC3 계약의 frozen_files가 고정한 파일입니다. 나머지 네 개(CC3의 산출물)는 이 스크립트만 고정합니다.
FROZEN_BY_CC3 = tuple(PINNED)[:8]

SCENARIOS = {"optimistic": "낙관", "base": "기본", "conservative": "보수"}

TITLE = "카테고리 분류 시스템 최종 마스터 설계서"
OUTLINE = {
    "1. 결론": ("두 질문의 답", "한눈에 보는 수치", "승인이 필요한 결정"),
    "2. 문제와 전제": ("문제", "세 시나리오와 용어", "시간과 비용을 읽는 법"),
    "3. 왜 독립 이중 판독 캐스케이드인가": ("이유", "캐스케이드", "티어", "정확도의 구성"),
    "4. 왜 500만 건이 1억 원 안에서 안전하게 끝나는가": (
        "이유", "비용", "처리 시간", "예산 서킷브레이커", "비용 충격 대응",
    ),
    "5. 프로덕션은 어떻게 동작하는가": ("전체 구조", "전수 백필", "온라인 응답", "온라인 원가", "장애와 복구"),
    "6. 어떻게 무중단으로 배포하는가": ("단계", "일정", "승격 판정", "롤백"),
    "7. 어떻게 계속 발전시키는가": ("데이터 플라이휠", "사람 검수", "증류", "택소노미 변경", "드리프트"),
    "8. 상시 운영비는 얼마인가": ("월 비용", "비용을 줄이는 순서"),
    "9. 무엇을 먼저 확인하는가": ("모델 관문", "위험과 관문", "시작 순서"),
    "10. 문서 지도와 해석 기준": ("상세 설계서", "해석 기준", "검증"),
}


def _headings() -> list[str]:
    lines = [f"# {TITLE}"]
    for title, parts in OUTLINE.items():
        chapter = title.partition(".")[0]
        lines.append(f"## {title}")
        lines += [f"### {chapter}.{index} {part}" for index, part in enumerate(parts, start=1)]
    return lines


HEADINGS = _headings()
PREAMBLE = "머리말"
UNKNOWN = "?"
# 제목 줄에서 절 번호로 갑니다. 머리말은 H1 바로 아래의 글입니다.
SECTION_OF = {line: line.split(" ")[1].rstrip(".") if line.startswith("##") else PREAMBLE for line in HEADINGS}
SECTIONS = frozenset(SECTION_OF.values())
LENGTH_RANGE = (15_000, 45_000)


# ----------------------------------------------------------------------------------------------
# 숫자를 글자로 바꾸는 규칙. 저장된 값을 자릿수에 맞춰 반올림하고 천 단위 쉼표를 넣습니다.
# ----------------------------------------------------------------------------------------------


def number(value, digits: int = 0) -> str:
    return f"{Decimal(format(value, f'.{digits}f')):,f}"


def percent(ratio, digits: int = 1) -> str:
    return f"{number(ratio * 100, digits)}%"


def ten_thousands(value, digits: int = 0) -> str:
    return number(value / 10_000, digits)


def won(value) -> str:
    return f"{ten_thousands(value)}만 원"


def dollars(value) -> str:
    return f"{number(value)}달러"


def items(value) -> str:
    return f"{number(value)}건"


def hours(value) -> str:
    return f"{number(value, 1)}시간"


def day(value) -> str:
    return f"{number(value)}일째"


def months(value) -> str:
    return "회수 못 함" if value is None else f"{number(value)}개월"


def fixed(digits: int) -> Callable:
    return lambda value: number(value, digits)


def pair(show: Callable, joint: str = " / ") -> Callable:
    """값 두 개를 같은 모양으로 적어 잇습니다."""
    return lambda first, second: f"{show(first)}{joint}{show(second)}"


def styled(value, style: str) -> str:
    """숫자 대장의 표시 형식입니다. `단위`나 `단위.소수 자릿수`이고, 단위가 없으면 수만 적습니다."""
    if style == "날짜":
        return str(value)
    unit, _, digits = style.partition(".")
    digits = int(digits or 0)
    if unit == "%":
        return percent(value, digits)
    if unit == "bps%":
        return percent(value / 10_000, digits)
    scale = {"만 원": 10_000, "만 건": 10_000, "억 원": 100_000_000}.get(unit, 1)
    return number(value / scale, digits) + unit


def consecutive(ids) -> str:
    """이어진 번호가 셋 이상이면 "가부터 나까지"로 줄입니다."""
    runs: list[list[str]] = []
    for name in ids:
        if runs and _follows(runs[-1][-1], name):
            runs[-1].append(name)
        else:
            runs.append([name])
    return ", ".join(f"{run[0]}부터 {run[-1]}까지" if len(run) >= 3 else ", ".join(run) for run in runs)


def _follows(previous: str, name: str) -> bool:
    left, right = (re.fullmatch(r"([A-Z]+)(\d+)", text) for text in (previous, name))
    return bool(left and right and left[1] == right[1] and int(right[2]) == int(left[2]) + 1)


class Values:
    """계약 셋에서 값을 꺼냅니다. 시나리오마다 값이 있으면 낙관, 기본, 보수의 순서로 돌려줍니다."""

    def __init__(self, contracts: dict[str, dict]) -> None:
        self.contracts = contracts
        self.cc1, self.cc2, self.cc3 = (contracts[name] for name in ("cc1", "cc2", "cc3"))

    def derived(self, contract: str, key: str) -> list:
        return [self.contracts[contract]["derived"][scenario][key] for scenario in SCENARIOS]

    def parameter(self, contract: str, key: str) -> list:
        return [self.contracts[contract]["parameters"][key][scenario] for scenario in SCENARIOS]

    def entry_ratios(self) -> dict[str, list]:
        """티어마다 들어오는 상품의 비율입니다."""
        whole = [self.cc1["tiers"]["T1"]["max_entry_ratio"]] * len(SCENARIOS)
        return {
            "T0": whole, "T1": whole, "T2": whole,
            "T3": self.derived("cc1", "route.t3_entry"),
            "T4": self.derived("cc1", "route.t4_entry"),
            "T5": self.parameter("cc1", "route.t5_abstain"),
        }

    def payback(self) -> list[tuple]:
        """월 100만 건일 때 증류 한 번과 두 번의 회수 기간입니다."""
        cases = self.cc3["distill_cases"]["1m"]
        return [
            (cases[scenario]["one_cycle_payback_months"], cases[scenario]["default_payback_months"])
            for scenario in SCENARIOS
        ]

    def stress(self, first: int, last: int, key: str) -> tuple:
        found = [self.cc2["stress"][f"Z{index:02d}"][key] for index in range(first, last + 1)]
        return min(found), max(found)

    def reserve_limit(self) -> float:
        budget = self.cc2["budget"]
        return budget["hard_limit_krw"] - budget["closeout_reserve_krw"]

    def latency_total(self, key: str) -> float:
        return sum(stage[key] for stage in self.cc2["online"]["latency_budget_ms"].values())


BOTTLENECKS = {"t1": "T1 GPU", "decision": "판정 API", "ocr": "OCR GPU"}


# ----------------------------------------------------------------------------------------------
# 상세 설계서의 요약 표 36묶음. 행 이름은 문서에서 행을 찾는 열쇠이고, 칸의 값은 모두 계약에서 만듭니다.
# ----------------------------------------------------------------------------------------------


class Part(NamedTuple):
    """절 하나에 있는 표 하나와 거기에 있어야 하는 칸입니다."""

    index: int  # 그 절에서 몇 번째 표인지
    rows: dict  # 행의 열쇠 -> {열 이름: 있어야 하는 글}
    keys: tuple = ()  # 열쇠로 쓰는 열 이름. 비우면 첫 열, None이면 행의 순서


class Group(NamedTuple):
    doc: str
    section: str
    parts: list
    whole: bool = True  # 문서에 이 행들만 있어야 하는지
    reading: dict = {}  # 열 이름 -> 칸에서 비교할 부분만 꺼내는 함수
    sums: tuple = ()  # 계약 안에서 맞아야 하는 (이름, 값, 있어야 하는 값)

    @property
    def cells(self) -> int:
        return sum(len(row) for part in self.parts for row in part.rows.values()) + len(self.sums)


def _three(cells) -> dict[str, str]:
    return dict(zip(SCENARIOS.values(), cells))


def _table(rows: dict, index: int = 0) -> list[Part]:
    return [Part(index, rows)]


def _rows(shown: dict) -> dict:
    """{행 이름: (표시 함수, 시나리오마다 값, ...)}을 세 시나리오 열의 글로 바꿉니다."""
    return {name: _three(show(*values) for values in zip(*series)) for name, (show, *series) in shown.items()}


def _copied(entries: dict, columns: dict, plain: Callable) -> dict:
    """계약의 글을 그대로 옮긴 행입니다."""
    return {name: {column: plain(entry[key]) for column, key in columns.items()} for name, entry in entries.items()}


def _slashed(show: Callable, values) -> str:
    return " / ".join(show(value) for value in values)


def _short_ratio(value) -> str:
    return "%g" % round(value, 2)


def cc1_groups(values: Values, cc1_script) -> list[Group]:
    derived, parameter = functools.partial(values.derived, "cc1"), functools.partial(values.parameter, "cc1")
    tiers = values.cc1["tiers"]
    summary = _rows({
        "CC1 총비용": (won, derived("cost.cc1_total_krw")),
        "최종 leaf 정확도(계획값)": (fixed(4), derived("quality.final_leaf_accuracy")),
        "자동 승인 비율": (lambda abstain: number(1 - abstain, 2), parameter("route.t5_abstain")),
        "자동 승인 정밀도(계획값)": (fixed(4), derived("quality.auto_accept_precision")),
        "500만 건 전수 처리 시간": (hours, derived("time.full_run_hours")),
    })
    base = values.cc1["derived"]["base"]
    entry = {
        name: {"진입 비율": f"{percent(ratios[1], 0)}, 상한 {percent(tiers[name]['max_entry_ratio'], 0)}"}
        for name, ratios in values.entry_ratios().items() if name in ("T3", "T4")
    }
    token_rows = {
        f"{name} 입력": {
            "입력 토큰 상한과 구성": number(tiers[name]["max_input_tokens"]),
            "출력 토큰": number(tiers[name]["max_output_tokens"]),
            "후보": number(tiers[name]["max_candidates"]),
        }
        for name in ("T1", "T2", "T3", "T4")
    }
    token_sums = tuple(
        (f"{name} input_budget_tokens의 합", number(sum(tiers[name]["input_budget_tokens"].values())),
         number(tiers[name]["max_input_tokens"]))
        for name in ("T1", "T2", "T3", "T4")
    )
    rate, total = values.cc1["parameters"]["fx.usd_krw"]["base"], base["cost.cc1_total_krw"]
    costs = {"사람 정답과 검수": base["cost.human_krw"]}
    for name, key in {
        "T4 중재 API": "t4.api_cost_usd", "교사 라벨": "teacher.cost_usd", "T1 학습": "train.cost_usd",
        "T2 판정": "t2.cost_usd", "T3 판정": "t3.cost_usd", "T4 OCR": "t4.ocr_cost_usd",
        "T1 전 상품 처리 2회": "t1.cost_usd", "카테고리 정의": "definition.cost_usd",
    }.items():
        costs[name] = base[key] * rate
    cost_rows = {
        name: {"비용(만 원)": ten_thousands(cost), "총비용에서 차지하는 비율": percent(cost / total)}
        for name, cost in costs.items()
    }
    breakeven = [values.cc1["derived"]["breakeven"][scenario] for scenario in SCENARIOS]
    edges = _rows({
        name: (lambda value: "null" if value is None else number(value, 4), [found[name] for found in breakeven])
        for name in ("tiles_per_product", "t4_entry_ratio")
    })
    decision = cc1_script.derive(values.cc1, "base")["quality.decision_accuracy"]
    recall_columns = ("0.85", "0.90", "0.93", "0.97", "0.985")
    recalls = {"최종 leaf 정확도": {column: number(float(column) * decision, 4) for column in recall_columns}}
    return [
        Group("cc1", "1.2", _table(summary)),
        Group("cc1", "7.1", _table(entry), whole=False),
        Group("cc1", "7.2", _table(token_rows), whole=False, sums=token_sums, reading={
            "입력 토큰 상한과 구성": lambda cell: cell.split("=")[0].strip(),
            "후보": lambda cell: re.match(r"\d*", cell)[0],
        }),
        Group("cc1", "12.1", _table(cost_rows, index=1)),
        Group("cc1", "13.2", _table(edges)),
        Group("cc1", "13.4", _table(recalls)),
    ]


def cc2_groups(values: Values, plain: Callable) -> list[Group]:
    derived, parameter = functools.partial(values.derived, "cc2"), functools.partial(values.parameter, "cc2")
    contract, budget, online = values.cc2, values.cc2["budget"], values.cc2["online"]
    accuracy = values.derived("cc1", "quality.final_leaf_accuracy")
    summary = _rows({
        "CC1 비용(모델, 라벨, 학습)": (won, derived("ledger.cc1_krw")),
        "CC2 비용(이 설계, 예비비 포함)": (won, derived("ledger.cc2_krw")),
        "총합": (won, derived("ledger.total_krw")),
        "1억 원까지 남는 돈": (won, derived("ledger.headroom_krw")),
        "본 실행(T1 시작부터 마감까지)": (hours, derived("time.makespan_hours")),
        "원본 수집부터 마감까지": (hours, derived("time.end_to_end_hours")),
        "가장 느린 자원": (BOTTLENECKS.get, [contract["derived"]["bottleneck"][name] for name in SCENARIOS]),
        "최종 leaf 정확도(CC1 계획값)": (fixed(4), accuracy),
    })
    tiers = values.cc1["tiers"]
    entry = {}
    for name, ratios in values.entry_ratios().items():
        cap = f", 상한 {number(tiers[name]['max_entry_ratio'], 2)}" if name in ("T3", "T4") else ""
        entry[name] = {"진입 비율(낙관/기본/보수)": _slashed(_short_ratio, ratios) + cap}
    rate = values.parameter("cc1", "fx.usd_krw")
    in_ten_thousands = {
        name: (lambda usd, krw: ten_thousands(usd * krw, 1), derived(key), rate)
        for name, key in {
            "DB": "cost.database_usd", "GPU 추가분": "cost.gpu_extra_usd", "이미지 저장": "cost.storage_usd",
            "드라이런": "cost.rehearsal_usd", "인터넷 전송": "cost.egress_usd", "상시 노드": "cost.control_usd",
            "관측": "cost.observability_usd", "S3 요청": "cost.requests_usd", "재시도": "cost.retry_usd",
            "기타": "cost.misc_usd", "CPU": "cost.cpu_usd", "벡터 색인": "cost.vector_usd",
            "예비비": "cost.contingency_usd",
        }.items()
    }
    in_ten_thousands["합"] = (lambda krw: ten_thousands(krw, 1), derived("ledger.cc2_krw"))
    window = [values.cc1["capacity"]["t4_batch_window_hours"]] * len(SCENARIOS)
    timeline = _rows({
        name: (fixed(1), series)
        for name, series in {
            "원본 수집": derived("time.ingest_hours"),
            "T0": derived("time.t0_hours"),
            "전역 장벽": parameter("time.barrier_hours"),
            "준비 합": derived("time.prepare_hours"),
            "기동과 점검": parameter("time.warmup_hours"),
            "T1, 판정, OCR 겹쳐 돌리기": derived("time.stream_hours"),
            "T4 배치 창": window,
            "늦은 T4의 동기 호출": parameter("time.batch_tail_hours"),
            "마감": parameter("time.finalize_hours"),
            "본 실행 합": derived("time.makespan_hours"),
            "수집부터 마감까지": derived("time.end_to_end_hours"),
        }.items()
    })
    resources = {
        name: {
            "일하는 시간(낙관/기본/보수)": _slashed(fixed(1), derived(busy)),
            "만 상품/시간(낙관/기본/보수)": _slashed(lambda rate: ten_thousands(rate, 1), derived(speed)),
        }
        for name, (busy, speed) in {
            "원본 수집": ("time.ingest_hours", "rate.ingest_products_per_hour"),
            "T0 CPU": ("time.t0_hours", "rate.t0_products_per_hour"),
            "T1 GPU": ("time.t1_busy_hours", "rate.t1_products_per_hour"),
            "판정 API": ("time.decision_busy_hours", "rate.decision_products_per_hour"),
            "OCR GPU": ("time.ocr_busy_hours", "rate.ocr_products_per_hour"),
        }.items()
    }
    limits = {name: _limit_row(limit) for name, limit in contract["providers"]["limits"].items()}
    plans = {
        str(index): {
            "시나리오": SCENARIOS[plan["scenario"]],
            "Sol 대기열(토큰)": number(plan["sol_queue_tokens"]),
            "24시간 창": number(plan["windows"]),
            "Sol 호출": number(plan["sol_calls"]),
            "Claude 호출": number(plan["claude_calls"]),
        }
        for index, plan in enumerate(contract["providers"]["t4_plans"])
    }
    lines = {name: budget[name] for name in ("warn_krw", "target_krw", "hard_limit_krw", "cc2_limit_krw")}
    lines["예약 한도"] = values.reserve_limit()
    shocks = {
        name: {
            "조치 없는 총합, 최소 / 최대(만 원)": _between(ten_thousands, values.stress(first, last, "total_krw")),
            "조치 뒤, 최소 / 최대(만 원)": _between(ten_thousands, values.stress(first, last, "after_krw")),
            "정확도, 최소 / 최대": _between(fixed(4), values.stress(first, last, "after_accuracy")),
        }
        for name, first, last in (
            ("기본 Z01부터 Z10까지", 1, 10), ("보수 Z11부터 Z14까지", 11, 14),
            ("보수 Z15부터 Z19까지", 15, 19), ("보수 Z20(여섯 가지 동시)", 20, 20),
        )
    }
    columns = {"p90(ms)": "p90", "p99(ms)": "p99", "시한(ms)": "deadline"}
    latency = {
        name: {column: number(stage[key]) for column, key in columns.items()}
        for name, stage in online["latency_budget_ms"].items()
    }
    latency["합"] = {column: number(values.latency_total(key)) for column, key in columns.items()}
    prices = _rows({
        name: (number, derived(key))
        for name, key in {
            "100만 건 모델 비용(T2, T3, T4)": "rerun.t2_usd_per_million",
            "100만 건 인프라(전송, 저장, CPU, 로그)": "online.infra_usd_per_million",
            "100만 건 변동비": "online.variable_usd_per_million",
            "월 고정비": "online.fixed_usd_month",
            "월 30만 건의 월 비용": "online.monthly_usd_300k",
            "월 100만 건의 월 비용": "online.monthly_usd_1m",
            "월 300만 건의 월 비용": "online.monthly_usd_3m",
            "월 1,000만 건의 월 비용": "online.monthly_usd_10m",
        }.items()
    })
    reruns = {}
    for name, tier in {
        "T4 모델이나 프롬프트": "t4", "타일 규칙이나 T3 프롬프트": "t3", "판정 모델이나 T2 프롬프트": "t2",
        "T1 모델": "t1",
    }.items():
        key = f"rerun.{tier}_usd_per_million"
        price = contract["derived"]["base"][key]
        reruns[name] = {
            "단가": key,
            "100만 건(달러)": number(price),
            "Shadow 5만 건(달러)": number(price * 0.05),
            "Canary 50만 건(달러)": number(price * 0.5),
            "Full 500만 건(달러)": number(price * 5),
        }
    return [
        Group("cc2", "1.1", _table(summary)),
        Group("cc2", "2.2", _table(entry)),
        Group("cc2", "4.3", _table(_rows(in_ten_thousands))),
        Group("cc2", "6.2", _table(timeline)),
        Group("cc2", "6.3", _table(resources)),
        Group("cc2", "8.2", _table(limits)),
        Group("cc2", "8.3", [Part(0, plans, keys=None)]),
        Group("cc2", "11.2", _table({name: {"금액(원)": number(line)} for name, line in lines.items()}, index=1)),
        Group("cc2", "11.3", _table(_copied(budget["levels"], {"조건": "when", "조치": "action"}, plain))),
        Group("cc2", "13.3", _table(shocks, index=1)),
        Group("cc2", "14.2", _table(latency)),
        Group("cc2", "14.4", _table(prices)),
        Group("cc2", "20.2", _table(reruns)),
    ]


def _between(show: Callable, bounds: tuple) -> str:
    low, high = (show(bound) for bound in bounds)
    return low if low == high else f"{low} / {high}"


def _limit_row(limit: dict) -> dict[str, str]:
    if "batch_queue_requests" in limit:
        queue = items(limit["batch_queue_requests"])
    elif "batch_queue_tokens" not in limit:
        queue = "Batch 없음"
    elif limit["batch_queue_tokens"] is None:
        queue = "공개하지 않음"
    else:
        queue = f"{number(limit['batch_queue_tokens'])}토큰"
    output, files = limit.get("output_tokens_per_minute"), limit.get("batch_file_requests")
    return {
        "등급": limit["tier"],
        "세는 단위": {"project": "프로젝트", "organization": "조직"}[limit["counted_by"]],
        "분당 요청": number(limit["requests_per_minute"]),
        "분당 토큰": number(limit["tokens_per_minute"]),
        "분당 출력 토큰": "따로 없음" if output is None else number(output),
        "배치 대기열": queue,
        "배치 파일": "해당 없음" if files is None else f"{items(files)}, {number(limit['batch_file_mb'])}MB",
    }


def cc3_groups(values: Values, plain: Callable, cc1_gate_rows: dict) -> list[Group]:
    derived, parameter = functools.partial(values.derived, "cc3"), functools.partial(values.parameter, "cc3")
    cc1_derived, contract = functools.partial(values.derived, "cc1"), values.cc3
    accuracy = cc1_derived("quality.final_leaf_accuracy")
    arrow = " → "
    summary = _rows({
        "첫 배포(준비부터 전면 전환 뒤 28일 관찰까지)": (
            lambda days: f"{number(days)}일", derived("time.first_release_days")),
        "상시 운영비(월 100만 건, 12개월째)": (won, derived("ops.total_krw_month")),
        "추론(CC2 온라인 원가)": (won, derived("ops.inference_krw_month")),
        "사람 검수": (won, derived("hitl.cost_krw_month")),
        "택소노미 변경": (won, derived("ops.taxonomy_krw_month")),
        "증류(반기 1회)와 고정 문항": (
            lambda distill, probe: won(distill + probe),
            derived("ops.distill_krw_month"), derived("ops.probe_krw_month")),
        "증류로 줄어드는 추론비": (lambda saving: f"-{won(saving)}", derived("distill.saving_krw_month12")),
        "T3 / T4 진입 비율(처음 → 12개월)": (
            lambda *ratios: pair(percent, arrow)(*ratios[:2]) + " / " + pair(percent, arrow)(*ratios[2:]),
            cc1_derived("route.t3_entry"), derived("distill.t3_entry_month12"),
            cc1_derived("route.t4_entry"), derived("distill.t4_entry_month12")),
        "최종 leaf 정확도(처음 → 12개월)": (
            pair(fixed(4), arrow), accuracy, derived("distill.accuracy_month12")),
        "증류 한 번의 비용": (won, derived("distill.cycle_krw")),
        "증류 투자 회수(1회 / 반기 2회)": (pair(months), *zip(*values.payback())),
        "증류가 12개월 안에 본전을 찾는 월 물량": (
            lambda volume: f"{ten_thousands(volume)}만 건", derived("distill.breakeven_products_month")),
        "검수 부하(상한 0.85)": (fixed(2), derived("hitl.load")),
    })
    whole_percent = functools.partial(percent, digits=0)
    differences = _rows({
        "T2가 바로 승인하는 비율": (fixed(2), values.parameter("cc1", "route.t2_accept")),
        "T2 승인 정밀도": (fixed(2), values.parameter("cc1", "quality.t2_precision")),
        "최종 leaf 정확도(증류 전)": (fixed(4), accuracy),
        "검수 인원(근무일마다)": (
            lambda staff_hours: f"{number(staff_hours / 8)}명분", parameter("hitl.hours_per_day")),
        "셀러가 제안을 고치는 비율": (whole_percent, parameter("kpi.seller_edit_rate")),
        "증류 한 번이 줄이는 격차": (whole_percent, parameter("distill.gap_close_per_cycle")),
        "분기마다 바뀌는 leaf": (
            lambda leaves: f"{number(leaves)}개", parameter("taxonomy.changed_leaves_per_quarter")),
    })
    floors = values.cc1["acceptance"]["floors"]
    tiers = {
        name: {
            "진입 비율(낙관/기본/보수)": _slashed(_short_ratio, ratios),
            "승인 정밀도의 바닥": number(floors[name], 2) if name in floors else "해당 없음",
        }
        for name, ratios in values.entry_ratios().items()
    }
    slo = values.cc2["slo"]
    ramps = {"전체": contract["ramp"], "짧은 램프": contract["short_ramps"]["light"],
             "긴급": contract["short_ramps"]["emergency"]}
    ramp_steps = {
        name: {"단계(배정 bps, 기간)": ", ".join(
            f"{step}({number(rule['traffic_bps'])}, {number(rule['days'])}일)" for step, rule in ramp.items())}
        for name, ramp in ramps.items()
    }
    ramp = {
        name: {"모드": rule["mode"], "배정(bps)": number(rule["traffic_bps"]), "기간": f"{number(rule['days'])}일"}
        for name, rule in contract["ramp"].items()
    }
    flows = {
        name: {
            "월 상품 수(낙관/기본/보수)": _slashed(number, derived(f"hitl.{name}_month")),
            "review_task.source": source,
        }
        for name, source in contract["hitl"]["source_map"].items()
    }
    capacity = _rows({
        "근무일 인시": (number, parameter("hitl.hours_per_day")),
        "하루 용량(상품)": (number, derived("hitl.capacity_items_day")),
        "월 필수 / 선택(상품)": (pair(number), derived("hitl.mandatory_month"), derived("hitl.elastic_month")),
        "부하 / 필수만의 부하": (pair(fixed(2)), derived("hitl.load"), derived("hitl.mandatory_load")),
        "부하 0.85에 필요한 인시": (fixed(1), derived("hitl.required_hours_per_day")),
        "월 인건비": (won, derived("hitl.cost_krw_month")),
    })
    distill = _rows({
        "T1 학습(달러)": (number, derived("distill.train_usd")),
        "교사 라벨(달러)": (number, derived("distill.label_usd")),
        "오프라인 평가(달러)": (number, derived("distill.evaluate_usd")),
        "Shadow와 쌍비교(달러)": (number, derived("distill.compare_usd")),
        "임베딩과 재판정(달러)": (number, derived("distill.reprocess_usd")),
        "새 정답 1,000건(만 원)": (ten_thousands, derived("distill.gold_krw")),
        "합계, 예비비 포함(만 원)": (ten_thousands, derived("distill.cycle_krw")),
        "더 줄일 수 없을 때의 월 절감(만 원)": (ten_thousands, derived("distill.max_saving_krw_month")),
    })
    taxonomy = _rows({
        "바뀌는 leaf(분기)": (number, parameter("taxonomy.changed_leaves_per_quarter")),
        "영향받는 상품": (_affected, derived("taxonomy.affected_products"), derived("taxonomy.affected_ratio")),
        "부분 재판정(달러)": (number, derived("taxonomy.release_usd")),
        "전체 재판정(달러)": (number, derived("taxonomy.full_usd")),
        "비용 절감": (percent, derived("taxonomy.saving_ratio")),
        "걸리는 시간 / 전체(시간)": (
            pair(fixed(1)), derived("taxonomy.release_hours"), derived("taxonomy.full_hours")),
    })
    sizes = {
        (leaves, label): {
            "영향 비율": percent(case[scenario]["affected_ratio"], 2),
            "영향 상품": number(case[scenario]["affected_products"]),
            "비용(달러)": number(case[scenario]["release_usd"]),
            "비용 절감": percent(case[scenario]["saving_ratio"]),
            "시간": number(case[scenario]["release_hours"], 1),
        }
        for leaves, case in contract["taxonomy_cases"].items() for scenario, label in SCENARIOS.items()
    }
    detector = {"지표": "signal", "재는 방법": "measure", "주의": "warn", "조치 문턱": "act", "조치": "action"}
    objective = {"지표": "sli", "목표": "objective", "재는 기간": "window", "경보": "alert", "조치": "action"}
    preflight = {"점검": "check", "통과 조건": "pass", "실패하면": "fail"}
    rollback = {"신호": "signal", "문턱": "threshold", "조치": "action"}
    return [
        Group("cc3", "1.1", _table(summary)),
        Group("cc3", "2.2", _table(differences)),
        Group("cc3", "4.1", _table(tiers)),
        Group("cc3", "4.2", _table({name: cc1_gate_rows.get(name, {}) for name in values.cc1["gates"]})),
        Group("cc3", "4.3", _table(_copied(values.cc2["preflight"], preflight, plain))),
        Group("cc3", "4.4", _table(_copied(slo["rollback"], rollback, plain))),
        Group("cc3", "4.4", _table(_copied(slo["objectives"], objective, plain), index=1)),
        Group("cc3", "5.3", _table(ramp_steps), reading={
            "단계(배정 bps, 기간)": lambda cell: re.split(r"\.(?:\s|$)", cell)[0],
        }),
        Group("cc3", "6.3", _table(ramp)),
        Group("cc3", "6.4", _table(_schedule_rows(values))),
        Group("cc3", "7.4", _experiment_parts(contract["experiment_cases"])),
        Group("cc3", "9.1", _table(flows)),
        Group("cc3", "9.3", _table(capacity)),
        Group("cc3", "12.3", _table(distill)),
        Group("cc3", "13.4", _table(taxonomy)),
        Group("cc3", "13.4", [Part(1, sizes, keys=("leaf 수", "시나리오"))]),
        Group("cc3", "14.1", _table(_copied(contract["drift"]["detectors"], detector, plain))),
    ]


def _affected(products, ratio) -> str:
    return f"{ten_thousands(products)}만 건({percent(ratio)})"


def schedule(values: Values) -> list[tuple[str, list]]:
    """준비와 백필, 램프 단계, 관찰이 끝나는 날을 차례로 돌려줍니다."""
    calendar, elapsed = values.derived("cc2", "time.calendar_days"), 0
    ends = [("", list(calendar))]
    for step, rule in values.cc3["ramp"].items():
        elapsed += rule["days"]
        ends.append((step, [start + elapsed for start in calendar]))
    elapsed += values.cc3["observe_days_after_active"]
    ends.append(("ACTIVE", [start + elapsed for start in calendar]))
    return ends


def _schedule_rows(values: Values) -> dict:
    names = (
        "준비, 백필(PH0과 PH1의 앞부분)", "S0, Shadow(PH1)", "S1, 1%(PH2)", "S2, 5%(PH2)", "S3, 20%(PH3)",
        "S4, 50%(PH4)", "ACTIVE 뒤 관찰(PH4)",
    )
    rows = {}
    for name, (step, days) in zip(names, schedule(values)):
        rows[name] = _three(day(end) for end in days)
        if step in values.cc3["ramp"]:
            rows[name]["기간"] = f"{number(values.cc3['ramp'][step]['days'])}일"
    return rows


def _experiment_parts(cases: dict) -> list[Part]:
    metrics = {"셀러 수정률": "seller_edit", "CS 신고율": "cs_report", "CTR": "ctr", "CVR": "cvr"}
    parts = []
    for index, release in enumerate(("first", "later")):
        rows = {}
        for scenario, label in SCENARIOS.items():
            for metric, key in metrics.items():
                steps = {step: cases[release][scenario][step][key] for step in ("S1", "S2", "S3", "S4")}
                row = {
                    step: f"{'가능' if case['decidable'] else '부족'} ({number(case['have'])} / {number(case['need'])})"
                    for step, case in steps.items()
                }
                row["S4의 MDE"] = percent(steps["S4"]["detectable_relative"])
                rows[label, metric] = row
        parts.append(Part(index, rows, keys=("시나리오", "지표")))
    return parts


# ----------------------------------------------------------------------------------------------
# 마스터 설계서의 정본 표 19개. 글과 숫자를 계약에서 만들고, 계약 값을 이곳에 옮겨 적지 않습니다.
# ----------------------------------------------------------------------------------------------


class Canonical(NamedTuple):
    header: tuple
    rows: list


def _by_scenario(rows: dict, last: str = "상세", first: str = "항목") -> Canonical:
    """{행 이름: (표시 함수, 시나리오마다 값, ..., 마지막 칸)}으로 세 시나리오 표를 만듭니다."""
    body = [
        (name, *(show(*values) for values in zip(*series)), detail)
        for name, (show, *series, detail) in rows.items()
    ]
    return Canonical((first, *SCENARIOS.values(), last), body)


def canonical_tables(values: Values, plain: Callable) -> dict[str, Canonical]:
    return {
        **_overview_tables(values),
        **_tier_tables(values),
        **_cost_tables(values),
        **_online_tables(values),
        **_operation_tables(values),
        **_copied_tables(values, plain),
    }


def _month_of(key: str) -> str:
    """`accuracy_month12` 같은 계약 키에서 몇 개월째인지 읽습니다."""
    return f"{key.rpartition('month')[2]}개월째"


def _overview_tables(values: Values) -> dict[str, Canonical]:
    cc1, cc2, cc3 = (functools.partial(values.derived, name) for name in ("cc1", "cc2", "cc3"))
    problem, volumes = values.cc1["problem"], values.cc2["online"]["monthly_volumes"]
    products, budget = styled(problem["products_total"], "만 건"), styled(problem["budget_total_krw"], "억 원")
    slo = values.cc2["online"]["slo_ms"]
    target = [(slo["p95"], slo["p99"])] * len(SCENARIOS)
    last_month = _month_of("accuracy_month12")
    return {
        "1.2": _by_scenario({
            f"초기 구축 총비용({products} 1회)": (won, cc2("ledger.total_krw"), "4.2절"),
            f"{budget}까지 남는 돈": (won, cc2("ledger.headroom_krw"), "4.2절"),
            "본 실행 시간": (hours, cc2("time.makespan_hours"), "4.3절"),
            "최종 leaf 정확도(계획값)": (fixed(4), cc1("quality.final_leaf_accuracy"), "3.4절"),
            "자동 승인 비율 / 정밀도": (
                lambda abstain, precision: f"{number(1 - abstain, 2)} / {number(precision, 4)}",
                values.parameter("cc1", "route.t5_abstain"), cc1("quality.auto_accept_precision"), "3.4절"),
            "온라인 첫 응답 목표(p95 / p99)": (pair(lambda ms: f"{number(ms)}ms"), *zip(*target), "5.3절"),
            "첫 배포(준비부터 전환 뒤 관찰까지)": (
                lambda days: f"{number(days)}일", cc3("time.first_release_days"), "6.2절"),
            f"상시 운영비(월 {styled(volumes['1m'], '만 건')}, {last_month})": (
                won, cc3("ops.total_krw_month"), "8.1절"),
            f"사람 검수 부하(상한 {number(values.cc3['hitl']['plan_utilization_max'], 2)})": (
                fixed(2), cc3("hitl.load"), "7.2절"),
            "증류 투자 회수(한 번 / 여섯 달 뒤 한 번 더)": (pair(months), *zip(*values.payback()), "7.3절"),
            f"{last_month} 최종 leaf 정확도": (fixed(4), cc3("distill.accuracy_month12"), "7.3절"),
            "분기 택소노미 변경의 영향": (percent, cc3("taxonomy.affected_ratio"), "7.4절"),
        }),
        "2.3": _by_scenario({
            "단계를 차례로 돌린 시간": (
                hours, cc1("time.full_run_hours"), "T1, 판정, OCR, T4를 겹치지 않고 이어 붙인 시간(CC1)"),
            "본 실행 시간": (
                hours, cc2("time.makespan_hours"), "T1 시작부터 마감까지, wave를 겹쳐 돌린 계획(CC2)"),
            "수집부터 마감까지": (
                hours, cc2("time.end_to_end_hours"), "원본 이미지 수집, T0, 전역 장벽을 더한 시간(CC2)"),
            "전체 달력 일정": (
                lambda days: f"{number(days)}일", cc2("time.calendar_days"),
                "라벨 제작, 학습, 사람 검수까지 포함한 날짜(CC2)"),
        }, first="시간의 뜻", last="재는 구간"),
    }


def _tier_tables(values: Values) -> dict[str, Canonical]:
    tiers, floors = values.cc1["tiers"], values.cc1["acceptance"]["floors"]
    parameter = functools.partial(values.parameter, "cc1")
    rows = []
    for name, ratios in values.entry_ratios().items():
        tier = tiers[name]
        model = {"T0": "규칙", "T5": "규칙과 사람"}.get(name) or tier["primary"]["model"]
        shown = [percent(ratio, 0) for ratio in ratios]
        cap = percent(tier["max_entry_ratio"], 0) if tier["max_entry_ratio"] < 1 else "없음"
        floor = number(floors[name], 2) if name in floors else "해당 없음"
        rows.append((name, tier["name"], model, shown[0] if len(set(shown)) == 1 else " / ".join(shown), cap, floor))
    accepted = {
        f"{name} 승인 비율 / 정밀도": (
            pair(fixed(2)), parameter(f"route.{name.lower()}_accept"),
            parameter(f"quality.{name.lower()}_precision"), "CC1 14절")
        for name in ("T2", "T3", "T4")
    }
    return {
        "3.3": Canonical(
            ("티어", "하는 일", "주 모델", "진입 비율(낙관 / 기본 / 보수)", "진입 상한", "승인 정밀도의 바닥"), rows),
        "3.4": _by_scenario({
            f"후보 {number(tiers['T1']['max_candidates'])}개의 재현율": (
                fixed(3), parameter("quality.recall_at_k"), "CC1 14절"),
            **accepted,
            "T5 기권 비율": (fixed(2), parameter("route.t5_abstain"), "CC1 14절"),
            "자동 승인 정밀도": (fixed(4), values.derived("cc1", "quality.auto_accept_precision"), "CC1 14절"),
            "최종 leaf 정확도": (fixed(4), values.derived("cc1", "quality.final_leaf_accuracy"), "CC1 14절"),
        }),
    }


def _cost_tables(values: Values) -> dict[str, Canonical]:
    cc1, cc2 = functools.partial(values.derived, "cc1"), functools.partial(values.derived, "cc2")
    budget = styled(values.cc1["problem"]["budget_total_krw"], "억 원")
    bottlenecks = [values.cc2["derived"]["bottleneck"][scenario] for scenario in SCENARIOS]
    shocks = [
        (name, _span(won, values.stress(first, last, "total_krw")), _span(won, values.stress(first, last, "after_krw")),
         _span(fixed(4), values.stress(first, last, "after_accuracy")))
        for name, first, last in (
            ("기본에 충격 하나씩(Z01부터 Z10까지)", 1, 10),
            ("보수에 충격 하나씩(Z11부터 Z19까지)", 11, 19),
            ("보수에 여섯 충격 동시(Z20)", 20, 20),
        )
    ]
    return {
        "4.2": _by_scenario({
            "추론(T1부터 T4까지)": (won, cc1("cost.inference_krw"), "CC1 12절"),
            "라벨과 학습": (won, cc1("cost.training_krw"), "CC1 12절"),
            "사람 정답과 검수": (won, cc1("cost.human_krw"), "CC1 12절"),
            "모델 몫의 합(CC1)": (won, cc2("ledger.cc1_krw"), "CC1 12절"),
            "파이프라인과 예비비(CC2)": (won, cc2("ledger.cc2_krw"), "CC2 12절"),
            "총비용": (won, cc2("ledger.total_krw"), "CC2 12절"),
            f"{budget}까지 남는 돈": (won, cc2("ledger.headroom_krw"), "CC2 12절"),
        }),
        "4.3": _by_scenario({
            "T1 GPU가 일하는 시간": (hours, cc2("time.t1_busy_hours"), "CC2 6절"),
            "판정 API가 일하는 시간": (hours, cc2("time.decision_busy_hours"), "CC2 6절"),
            "OCR GPU가 일하는 시간": (hours, cc2("time.ocr_busy_hours"), "CC2 6절"),
            "본 실행 시간": (hours, cc2("time.makespan_hours"), "CC2 6절"),
            "T4 배치가 두 창 걸리는 최악의 본 실행": (hours, cc2("time.makespan_worst_hours"), "CC2 6절"),
            "가장 느린 자원": (BOTTLENECKS.get, bottlenecks, "CC2 6절"),
        }),
        "4.5": Canonical(("충격", "조치 없는 총비용", "조치 뒤 총비용", "조치 뒤 정확도"), shocks),
    }


def _span(show: Callable, bounds: tuple) -> str:
    low, high = (show(bound) for bound in bounds)
    return low if low == high else f"{low}부터 {high}까지"


def _online_tables(values: Values) -> dict[str, Canonical]:
    stages = values.cc2["online"]["latency_budget_ms"]
    keys = ("p90", "p99", "deadline")
    latency = [
        (name, *(number(stages[stage][key]) for key in keys))
        for name, stage in (
            ("요청 확인", "gateway"), ("T0 입력 정리", "t0"), ("T1 후보 생성", "t1"), ("T2 독립 판정", "t2"),
            ("저장과 응답", "commit"),
        )
    ]
    latency.append(("합", *(number(values.latency_total(key)) for key in keys)))
    volumes = values.cc2["online"]["monthly_volumes"]
    prices = {
        f"{styled(volumes['1m'], '만 건')} 변동비": "online.variable_usd_per_million",
        "월 고정비": "online.fixed_usd_month",
        **{
            f"월 {styled(volume, '만 건')}의 월 비용": f"online.monthly_usd_{name}"
            for name, volume in volumes.items()
        },
    }
    return {
        "5.3": Canonical(("단계", "p90(ms)", "p99(ms)", "시한(ms)"), latency),
        "5.4": _by_scenario({
            name: (dollars, values.derived("cc2", key), "CC2 14절") for name, key in prices.items()
        }),
    }


def _operation_tables(values: Values) -> dict[str, Canonical]:
    cc1, cc3 = functools.partial(values.derived, "cc1"), functools.partial(values.derived, "cc3")
    changed = values.parameter("cc3", "taxonomy.changed_leaves_per_quarter")
    last_month, arrow = _month_of("accuracy_month12"), " → "
    limit = months(values.cc3["distill"]["payback_max_months"])
    schedule_rows = [
        (_schedule_name(values, step), *(day(end) for end in days)) for step, days in schedule(values)
    ]
    return {
        "6.2": Canonical(("끝나는 때", *SCENARIOS.values()), schedule_rows),
        "7.2": _by_scenario({
            "하루 검수 용량": (items, cc3("hitl.capacity_items_day"), "CC3 9절"),
            "월 필수 / 선택 과제": (pair(items), cc3("hitl.mandatory_month"), cc3("hitl.elastic_month"), "CC3 9절"),
            "부하 / 필수 과제만의 부하": (
                pair(fixed(2)), cc3("hitl.load"), cc3("hitl.mandatory_load"), "CC3 9절"),
            "월 검수 비용": (won, cc3("hitl.cost_krw_month"), "CC3 9절"),
        }),
        "7.3": _by_scenario({
            "증류 한 번의 비용": (won, cc3("distill.cycle_krw"), "CC3 12절"),
            f"줄어드는 월 추론비({last_month})": (won, cc3("distill.saving_krw_month12"), "CC3 12절"),
            "투자 회수(한 번 / 여섯 달 뒤 한 번 더)": (pair(months), *zip(*values.payback()), "CC3 12절"),
            f"{limit} 안에 본전을 찾는 월 물량": (
                lambda volume: styled(volume, "만 건"), cc3("distill.breakeven_products_month"), "CC3 12절"),
            f"T3 진입 비율(처음 → {last_month})": (
                pair(percent, arrow), cc1("route.t3_entry"), cc3("distill.t3_entry_month12"), "CC3 12절"),
            f"T4 진입 비율(처음 → {last_month})": (
                pair(percent, arrow), cc1("route.t4_entry"), cc3("distill.t4_entry_month12"), "CC3 12절"),
            f"최종 leaf 정확도(처음 → {last_month})": (
                pair(fixed(4), arrow), cc1("quality.final_leaf_accuracy"), cc3("distill.accuracy_month12"),
                "CC3 12절"),
        }),
        "7.4": _by_scenario({
            "분기마다 바뀌는 leaf": (lambda leaves: f"{number(leaves)}개", changed, "CC3 13절"),
            "영향받는 상품": (
                _affected, cc3("taxonomy.affected_products"), cc3("taxonomy.affected_ratio"), "CC3 13절"),
            "부분 / 전체 재판정 비용": (
                pair(dollars), cc3("taxonomy.release_usd"), cc3("taxonomy.full_usd"), "CC3 13절"),
            "비용 절감": (percent, cc3("taxonomy.saving_ratio"), "CC3 13절"),
            "걸리는 시간": (hours, cc3("taxonomy.release_hours"), "CC3 13절"),
        }),
        "8.1": _by_scenario({
            "온라인 추론과 고정비": (won, cc3("ops.inference_krw_month"), "CC2 14절"),
            "사람 검수": (won, cc3("hitl.cost_krw_month"), "CC3 9절"),
            "증류(반기에 한 번)": (won, cc3("ops.distill_krw_month"), "CC3 12절"),
            "택소노미 변경": (won, cc3("ops.taxonomy_krw_month"), "CC3 13절"),
            "드리프트 고정 문항": (won, cc3("ops.probe_krw_month"), "CC3 14절"),
            "증류로 줄어드는 추론비": (
                lambda saving: f"-{won(saving)}", cc3("distill.saving_krw_month12"), "CC3 12절"),
            "합계": (won, cc3("ops.total_krw_month"), "CC3 1절"),
        }),
    }


def _schedule_name(values: Values, step: str) -> str:
    if not step:
        return "준비와 백필"
    if step not in values.cc3["ramp"]:
        return f"ACTIVE 뒤 관찰({number(values.cc3['observe_days_after_active'])}일)"
    rule = values.cc3["ramp"][step]
    share = styled(rule["traffic_bps"], "bps%") if rule["traffic_bps"] else "Shadow"
    return f"{step}, {share}({number(rule['days'])}일)"


GATE_METRICS = {
    "human_agreement": "사람 두 명의 일치 비율",
    "t2_accept_precision": "T2 승인 정밀도",
    "t2_accept_ece": "T2 승인분의 보정 오차",
    "final_leaf_accuracy": "최종 leaf 정확도",
}


def _copied_tables(values: Values, plain: Callable) -> dict[str, Canonical]:
    """계약의 글을 그대로 옮기는 표 다섯 개입니다."""
    ramp = values.cc3["ramp"]
    phases = [
        (
            name, phase["name"],
            ", ".join(
                f"{step} {styled(ramp[step]['traffic_bps'], 'bps%')}({number(ramp[step]['days'])}일)"
                for step in phase["ramp"]
            ) or "없음",
            "정하지 않음" if phase["min_days"] is None else f"{number(phase['min_days'])}일",
            consecutive(phase["exit"]) or "번들마다 램프와 관문",
            consecutive(phase["rollback"]) or "없음",
            phase["owner"],
        )
        for name, phase in values.cc3["phases"].items()
    ]
    triggers = [
        (name, f"{plain(entry['signal'])}, {plain(entry['threshold'])}", plain(entry["action"]))
        for name, entry in values.cc2["slo"]["rollback"].items()
    ] + [
        (name, plain(entry["signal"]), plain(entry["action"])) for name, entry in values.cc3["triggers"].items()
    ]
    return {
        "4.4": Canonical(("단계", "조건", "조치"), [
            (name, plain(level["when"]), plain(level["action"]))
            for name, level in values.cc2["budget"]["levels"].items()
        ]),
        "6.1": Canonical(
            ("단계", "이름", "램프와 배정", "최소 기간", "나가는 관문", "되돌리는 조건", "책임"), phases),
        "6.4": Canonical(("ID", "신호와 문턱", "조치"), triggers),
        "7.5": Canonical(("ID", "지표", "조치 문턱", "조치"), [
            (name, plain(entry["signal"]), plain(entry["act"]), plain(entry["action"]))
            for name, entry in values.cc3["drift"]["detectors"].items()
        ]),
        "9.1": Canonical(("ID", "지표", "기준", "재는 방법과 표본", "못 넘으면"), _gate_rows(values, plain)),
    }


def _gate_rows(values: Values, plain: Callable) -> list[tuple]:
    million = styled(values.cc2["online"]["monthly_volumes"]["1m"], "만 건")
    confidence = styled(values.cc1["acceptance"]["confidence_level"], "%")
    units = {
        "inference_usd_per_million_products": (f"{million}당 추론 비용(달러)", "달러"),
        "hours_per_million_products": (f"{million}당 처리 시간", "시간"),
    }
    statistics = {"point": "점추정", "lcb95": f"단측 {confidence} 하한"}
    rows = []
    for name, gate in values.cc1["gates"].items():
        metric, threshold = gate["metric"], gate["threshold"]
        if metric in units:
            label, unit = units[metric]
            criterion = f"{number(threshold)}{unit}"
        else:
            candidates = re.fullmatch(r"recall_at_(\d+)", metric)
            label = f"후보 {candidates[1]}개의 재현율" if candidates else GATE_METRICS[metric]
            criterion = number(threshold, 2)
        pilot = re.fullmatch(r"pilot_(\d+)k", gate["dataset"])
        sample = f"파일럿 {styled(int(pilot[1]) * 1000, '만 건')}" if pilot else gate["dataset"]
        side = {">=": "이상", "<=": "이하"}[gate["operator"]]
        rows.append(
            (name, label, f"{criterion} {side}", f"{statistics[gate['statistic']]}, {sample}", plain(gate["on_fail"])))
    return rows


# ----------------------------------------------------------------------------------------------
# 다이어그램 세 개의 노드와 화살표, 숫자 대장
# ----------------------------------------------------------------------------------------------


class Diagram(NamedTuple):
    nodes: tuple
    edges: tuple
    groups: tuple = ()


def _edges(text: str) -> tuple:
    return tuple(tuple(edge.split(">")) for edge in text.split())


DIAGRAMS = {
    "3.2": Diagram(
        nodes=("IN", "T0", "T1", "T2", "T3", "T4", "T5", "OK", "OUT"),
        edges=_edges("IN>T0 T0>T1 T1>T2 T2>OK T2>T3 T3>OK T3>T4 T4>OK T4>T5 OK>OUT T5>OUT"),
    ),
    "5.1": Diagram(
        nodes=(
            "PG", "OBJ", "PTR", "SRC", "BF0", "BAR", "BF1", "BF2", "BFO", "BF4", "FIN", "REQ", "ALB", "O1", "O2",
            "RES", "ASY", "GUARD",
        ),
        edges=_edges(
            "SRC>OBJ OBJ>BF0 BF0>BAR BAR>BF1 BF1>BF2 BF2>BFO BFO>BF4 BF4>FIN REQ>ALB ALB>O1 O1>O2 O2>RES RES>ASY"
            " PTR>BF1 PTR>O1 FIN>PG RES>PG ASY>PG PG>GUARD GUARD>BF2 GUARD>BF4"
        ),
        groups=("SHARED", "BACKFILL", "ONLINE"),
    ),
    "7.1": Diagram(
        nodes=(
            "LIVE", "AUD", "SEL", "ARB", "GATE", "HUM", "FIL", "SEC", "LAB", "EVAL", "DIS", "TAX", "DRI", "CAND",
            "SHA", "CAN", "BACK",
        ),
        edges=_edges(
            "LIVE>AUD LIVE>SEL LIVE>ARB LIVE>DRI AUD>GATE SEL>FIL FIL>GATE GATE>HUM ARB>SEC HUM>LAB HUM>EVAL"
            " SEC>LAB LAB>DIS DIS>CAND TAX>CAND DRI>CAND CAND>SHA EVAL>SHA SHA>CAN CAN>LIVE CAN>BACK BACK>LIVE"
        ),
    ),
}

# 정본 표 밖에 나오는 숫자를 절마다 문서에 나오는 순서로 적은 (계약 경로, 표시 형식)입니다. 경로는 `/`로 나눕니다.
# `calc/`는 계약 값끼리의 계산이고, `count/`는 이 스크립트가 직접 센 수입니다.
LEDGER = {
    PREAMBLE: (
        ("cc1/problem/products_total", "만 건"),
        ("cc1/problem/leaf_classes", "개"),
        ("cc1/problem/budget_total_krw", "억 원"),
        ("cc1/as_of", "날짜"),
    ),
    "1.1": (
        ("cc1/problem/budget_total_krw", "억 원"),
        ("cc1/problem/products_total", "만 건"),
        ("cc1/problem/leaf_classes", "개"),
        ("cc2/derived/base/ledger.total_krw", "만 원"),
        ("cc2/derived/base/time.makespan_hours", "시간.1"),
        ("cc1/derived/base/quality.final_leaf_accuracy", ".4"),
        ("cc2/derived/conservative/ledger.total_krw", "만 원"),
        ("cc3/derived/base/time.first_release_days", "일"),
        ("cc2/online/monthly_volumes/1m", "만 건"),
        ("cc3/derived/base/ops.total_krw_month", "만 원"),
        ("cc3/distill_cases/1m/base/one_cycle_payback_months", "개월"),
        ("cc3/derived/base/taxonomy.saving_ratio", "%.1"),
    ),
    "1.3": (
        ("cc1/problem/budget_total_krw", "억 원"),
        ("cc2/derived/base/ledger.total_krw", "만 원"),
        ("cc3/derived/base/ops.total_krw_month", "만 원"),
        ("cc3/derived/base/hitl.cost_krw_month", "만 원"),
    ),
    "2.1": (
        ("cc1/problem/products_total", "만 건"),
        ("cc1/problem/leaf_classes", "개"),
        ("cc1/problem/budget_total_krw", "억 원"),
        ("cc1/budget/cc1_cap_krw", "만 원"),
        ("cc1/budget/cc2_reserved_krw", "만 원"),
    ),
    "2.2": (
        ("cc1/acceptance/confidence_level", "%"),
    ),
    "2.3": (
        ("cc1/problem/budget_total_krw", "억 원"),
    ),
    "3.2": (
        ("cc1/problem/products_total", "만 건"),
        ("cc1/tiers/T1/max_candidates", "개"),
        ("cc1/derived/base/route.t3_entry", "%"),
        ("cc1/derived/base/route.t4_entry", "%"),
        ("cc1/parameters/route.t5_abstain/base", "%"),
        ("calc/auto_accept_ratio_base", "%"),
        ("cc1/parameters/route.t2_accept/base", "%"),
        ("cc1/parameters/route.t3_accept/base", "%"),
        ("cc1/parameters/route.t4_accept/base", "%"),
    ),
    "4.1": (
        ("cc2/pipeline/wave_products", "건"),
        ("cc2/pipeline/open_waves", "개"),
        ("cc1/derived/base/time.full_run_hours", "시간.1"),
        ("cc2/derived/base/time.makespan_hours", "시간.1"),
    ),
    "4.2": (
        ("cc2/parameters/contingency.ratio/base", "%"),
    ),
    "4.4": (
        ("cc2/budget/target_krw", "만 원"),
        ("calc/reserve_limit_krw", "만 원"),
        ("cc2/budget/hard_limit_krw", "억 원"),
    ),
    "4.5": (
        ("cc2/derived/conservative/ledger.headroom_krw", "만 원"),
        ("cc1/problem/budget_total_krw", "억 원"),
        ("cc2/budget/breaker_cases/BK08/final_krw", "만 원"),
    ),
    "5.1": (
        ("cc2/pipeline/open_waves", "개"),
        ("calc/online_deadline_ms", "ms"),
    ),
    "5.2": (
        ("cc2/pipeline/wave_products", "건"),
        ("cc2/pipeline/open_waves", "개"),
        ("cc2/pipeline/lease_seconds", "초"),
        ("cc2/pipeline/heartbeat_seconds", "초"),
        ("cc2/pipeline/max_attempts", "번"),
        ("cc2/budget/forecast_interval_minutes", "분"),
    ),
    "5.3": (
        ("cc2/online/slo_ms/p50", "ms"),
        ("cc2/online/slo_ms/p95", "ms"),
        ("cc2/online/slo_ms/p99", "ms"),
        ("calc/online_deadline_ms", "ms"),
        ("cc2/online/async/t3_p95_seconds", "초"),
        ("cc2/online/async/t4_max_hours", "시간"),
    ),
    "6.3": (
        ("cc3/experiment/precision/items_per_step", "건"),
        ("cc3/experiment/precision/floor", ".2"),
        ("cc3/experiment/precision/cumulative_floor", ".2"),
        ("cc3/experiment/paired/decided_items", "건"),
    ),
    "6.4": (
        ("cc2/bundle/activate/visible_within_seconds", "초"),
    ),
    "7.1": (
        ("cc3/ramp/S1/traffic_bps", "bps%"),
        ("cc3/ramp/S2/traffic_bps", "bps%"),
        ("cc3/ramp/S3/traffic_bps", "bps%"),
        ("cc3/ramp/S4/traffic_bps", "bps%"),
    ),
    "7.2": (
        ("cc3/queue_cases/QC10/growth_per_day", "건"),
        ("cc3/hitl/plan_utilization_max", ".2"),
        ("cc3/queue_cases/QC02/mandatory_wait_days", "근무일.2"),
        ("cc3/queue_cases/QC07/mandatory_wait_days", "근무일.2"),
        ("cc3/hitl/mandatory_wait_days_max", "근무일"),
    ),
    "7.3": (
        ("cc3/distill/payback_max_months", "개월"),
        ("cc2/online/monthly_volumes/1m", "만 건"),
        ("cc3/derived/conservative/distill.breakeven_products_month", "만 건"),
    ),
    "7.4": (
        ("cc3/taxonomy/max_affected_ratio_per_release", "%"),
        ("cc3/taxonomy/emergency_leaves_max", "개"),
    ),
    "8.1": (
        ("cc1/problem/budget_total_krw", "억 원"),
        ("cc2/online/monthly_volumes/1m", "만 건"),
    ),
    "8.2": (
        ("cc3/derived/conservative/ops.total_krw_month", "만 원"),
        ("cc3/derived/conservative/hitl.cost_krw_month", "만 원"),
    ),
    "10.2": (
        ("cc2/parameters/rehearsal.items/optimistic", "건"),
        ("cc2/parameters/rehearsal.items/base", "건"),
        ("cc1/parameters/human.review_queue_items/base", "건"),
        ("cc1/parameters/human.review_queue_items/optimistic", "건"),
        ("cc1/derived/base/time.ocr_hours", "시간.1"),
        ("cc2/derived/base/time.ocr_busy_hours", "시간.1"),
        ("cc1/gates/G3/threshold", ".2"),
        ("cc3/experiment/precision/items_per_step", "건"),
        ("cc3/experiment/precision/floor", ".2"),
        ("cc1/derived/base/quality.auto_accept_precision", ".4"),
        ("cc1/gates/G3/threshold", ".2"),
        ("cc1/parameters/quality.t2_precision/base", ".2"),
        ("cc2/online/monthly_volumes/1m", "만 건"),
        ("cc1/derived/base/cost.inference_usd_per_million_products", "달러"),
        ("cc2/derived/base/rerun.t2_usd_per_million", "달러"),
        ("cc1/problem/budget_total_krw", "억 원"),
        ("cc3/distill/default_cycles/0", "개월"),
        ("cc3/distill/default_cycles/1", "개월"),
    ),
    "10.3": (
        ("count/checks", "개"),
        ("count/cc1_checks", "개"),
        ("count/cc2_checks", "개"),
        ("count/cc3_checks", "개"),
        ("count/upstream_tables", "개"),
        ("count/upstream_cells", "칸"),
    ),
}


class Expected(NamedTuple):
    path: str
    text: str
    value: object


def ledger_values(values: Values, counts: dict[str, int]) -> dict[str, list[Expected]]:
    calculated = {
        "auto_accept_ratio_base": 1 - values.cc1["parameters"]["route.t5_abstain"]["base"],
        "online_deadline_ms": values.latency_total("deadline"),
        "reserve_limit_krw": values.reserve_limit(),
    }
    roots = {**values.contracts, "calc": calculated, "count": counts}

    def look_up(path: str):
        node = roots
        for key in path.split("/"):
            node = node[int(key)] if isinstance(node, list) else node[key]
        return node

    return {
        section: [Expected(path, styled(look_up(path), style), look_up(path)) for path, style in entries]
        for section, entries in LEDGER.items()
    }


# ----------------------------------------------------------------------------------------------
# 글을 읽는 규칙
# ----------------------------------------------------------------------------------------------

_UNITS = (
    "만 원", "억 원", "만 건", "근무일", "개월", "일째", "시간", "달러", "ms", "%p", "%", "원", "건", "칸", "개",
    "일", "분", "초", "번", "배", "장",
)
_NUMBER = re.compile(r"\d{4}-\d{2}-\d{2}|\d+(?:,\d{3})*(?:\.\d+)?(?:" + "|".join(_UNITS) + ")?")
_IDENTIFIER = re.compile(r"(?<![A-Za-z0-9])[A-Za-z][A-Za-z0-9_./-]*\d[A-Za-z0-9_./-]*")
_SECTION_REF = re.compile(r"(?:(CC[123]) )?(?<![\d.])(\d+(?:\.\d+)?)절")
_QUESTION = re.compile(r"(?<![\d-])1-[12](?![\d-])")
_PATH = re.compile(r"(?:docs|scripts|tests)/[A-Za-z0-9_./-]*[A-Za-z0-9_]")
_LINK = re.compile(r"\]\(([^)]*)\)")
_LIST_NUMBER = re.compile(r"^\s*\d+\. ")
_HEADING = re.compile(r"^ {0,3}(#{1,6})(?:\s|$)")
_FENCE = re.compile(r"^\s*(?:`{3,}|~{3,})(.*)$")
_LABEL = re.compile(r'"([^"]*)"')
_PROFILE = re.compile(r"(?<![A-Za-z0-9])P[012](?![A-Za-z0-9])")
_TABLE_RULE = re.compile(r"\|(?:\s*:?-+:?\s*\|)+")

HEAD, TABLE, FENCE, DIAGRAM, CODE, TEXT = "제목", "표", "코드 표시", "다이어그램", "코드", "글"
CODE_LANGUAGES = ("sh", "text")


class Line(NamedTuple):
    number: int
    section: str
    kind: str
    text: str


def read_lines(text: str) -> list[Line]:
    """줄마다 절과 종류를 붙입니다. 닫히지 않은 코드 블록은 다음 제목에서 끝난 것으로 봅니다.

    제목이 정한 것과 다르면 그 아래의 글은 모르는 절에 속합니다. 그런 절은 MA09가 보고합니다.
    """
    lines, section, language = [], UNKNOWN, None
    for index, line in enumerate(text.split("\n"), start=1):
        fence = _FENCE.match(line)
        if _HEADING.match(line) and (language is None or line in SECTION_OF):
            kind, language = HEAD, None
            section = SECTION_OF.get(line, UNKNOWN)
        elif fence:
            kind = FENCE
            language = fence[1].strip() if language is None else None
        elif language is not None:
            kind = CODE if language in CODE_LANGUAGES else DIAGRAM
        elif line.lstrip().startswith("|"):
            kind = TABLE
        else:
            kind = TEXT
        lines.append(Line(index, section, kind, line))
    return lines


def _blank(match) -> str:
    return " " * len(match[0])


def countable(line: str) -> str:
    """숫자 대장이 보지 않는 것(링크 주소, 순서 번호, 경로, 식별자, 절 참조, 질문 이름)을 빈칸으로 바꿉니다."""
    line = _LINK.sub(lambda match: "]" + " " * (len(match[0]) - 1), line)
    for pattern in (_LIST_NUMBER, _PATH, _IDENTIFIER, _SECTION_REF, _QUESTION):
        line = pattern.sub(_blank, line)
    return line


def identifiers(text: str) -> set[str]:
    return {match[0].rstrip("./-") for match in _IDENTIFIER.finditer(text)}


def _strings(node):
    """계약 안의 모든 키와 글입니다."""
    if isinstance(node, dict):
        for key, value in node.items():
            yield key
            yield from _strings(value)
    elif isinstance(node, list):
        for value in node:
            yield from _strings(value)
    elif isinstance(node, str):
        yield node


def _without_brackets(text: str) -> str:
    previous = None
    while text != previous:
        previous, text = text, re.sub(r"\([^()]*\)", "", text)
    return text


def long_sentences(line: str, plain: Callable) -> list[str]:
    """괄호 안을 뺀 30자 이상의 문장입니다."""
    text = _without_brackets(plain(re.sub(r"^\s*(?:[*-]|\d+\.) ", "", line)))
    pieces = (" ".join(piece.split()) for piece in re.split(r"(?<=[.!?])\s+|\|", text))
    return [piece for piece in pieces if len(piece) >= 30]


# ----------------------------------------------------------------------------------------------
# 감사의 기준(기존 스크립트, 계약, 상세 설계서)과 감사 대상(마스터 설계서)
# ----------------------------------------------------------------------------------------------


def load_scripts():
    """기존 검증 스크립트를 불러옵니다. CC3 스크립트가 CC2와 CC1을 함께 불러옵니다."""
    path = ROOT / "scripts" / "verify_roadmap_flywheel.py"
    spec = importlib.util.spec_from_file_location("verify_roadmap_flywheel", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Upstream:
    """상세 설계서 하나의 글과 표입니다."""

    def __init__(self, text: str, cc1_script) -> None:
        self.text = text
        document = cc1_script.parse_document(text)
        numbered = [re.match(r"(\d+(?:\.\d+)?)(?:\.|\s)", title) for _, title in document.headings]
        self.sections = {match[1] for match in numbered if match}
        self.tables: dict[str, list] = {}
        section, starts = "", {}
        for index, line in document.lines:
            heading = re.match(r"#{2,3} (\d+(?:\.\d+)?)", line)
            section = heading[1] if heading else section
            starts[index] = section
        for table in document.tables:
            self.tables.setdefault(starts[table.line], []).append(table)


class Reference:
    """마스터 설계서와 견줄 기준입니다. 계약에서 만든 값은 한 번만 계산합니다."""

    def __init__(self, scripts, contracts: dict, digests: dict, docs: dict, runs: dict, sources: dict) -> None:
        self.cc3_script = scripts
        self.cc2_script = scripts.CC2
        self.cc1_script = scripts.CC1
        self.contracts = contracts
        self.digests = digests
        self.docs = {name: Upstream(text, self.cc1_script) for name, text in docs.items()}
        self.runs = runs  # 검사 ID -> 기존 검증의 결과를 돌려주는 함수
        self.sources = sources  # 새 파이썬 파일의 글
        self.values = Values(contracts)
        self.plain = self.cc1_script.plain

    @functools.cached_property
    def groups(self) -> dict[str, list[Group]]:
        gates = self.docs["cc1"].tables.get("15.1", [])
        columns = ("지표", "기준", "표본", "못 넘으면")
        gate_rows = {
            self.plain(row.cells[0]): {column: self.plain(gates[0].cell(row, column) or "") for column in columns}
            for row in (gates[0].rows if gates else [])
        }
        missing = dict.fromkeys(columns, "CC1 15.1절에 없음")
        gate_rows = {name: gate_rows.get(name, missing) for name in self.contracts["cc1"]["gates"]}
        return {
            "cc1": cc1_groups(self.values, self.cc1_script),
            "cc2": cc2_groups(self.values, self.plain),
            "cc3": cc3_groups(self.values, self.plain, gate_rows),
        }

    @functools.cached_property
    def counts(self) -> dict[str, int]:
        groups = [group for found in self.groups.values() for group in found]
        return {
            "checks": len(CHECKS),
            "cc1_checks": len(self.cc1_script.CHECKS),
            "cc2_checks": len(self.cc2_script.CHECKS),
            "cc3_checks": len(self.cc3_script.CHECKS),
            "upstream_tables": len(groups),
            "upstream_cells": sum(group.cells for group in groups),
        }

    @functools.cached_property
    def canonical(self) -> dict[str, Canonical]:
        return canonical_tables(self.values, self.plain)

    @functools.cached_property
    def ledger(self) -> dict[str, list[Expected]]:
        return ledger_values(self.values, self.counts)

    @functools.cached_property
    def vocabulary(self) -> set[str]:
        """상세 설계서와 계약에 나온 적이 있는 식별자와 이 감사가 정한 식별자입니다."""
        found = {"CC4", "CKD-38", *(check_id for check_id, _, _ in CHECKS)}
        for doc in self.docs.values():
            found |= identifiers(doc.text)
        for text in _strings(self.contracts):
            found |= identifiers(text)
        return found

    @functools.cached_property
    def sentences(self) -> set[str]:
        return {
            sentence for doc in self.docs.values() for line in doc.text.split("\n")
            for sentence in long_sentences(line, self.plain)
        }


class Master:
    """감사 대상인 마스터 설계서입니다."""

    def __init__(self, text: str) -> None:
        self.text = text
        self.lines = read_lines(text)

    @functools.cached_property
    def sections(self) -> set[str]:
        """제목이 정한 것과 똑같은 절입니다."""
        return {line.section for line in self.lines} & SECTIONS

    @functools.cached_property
    def prose(self) -> list[Line]:
        """정본 표와 제목과 코드 표시를 뺀, 정한 절에 있는 줄입니다."""
        return [
            line for line in self.lines
            if line.section != UNKNOWN and line.kind not in (HEAD, FENCE)
            and not (line.kind == TABLE and line.section in CANONICAL_SECTIONS)
        ]

    @functools.cached_property
    def numbers(self) -> dict[str, list[tuple[int, str]]]:
        """절마다 정본 표 밖의 (줄 번호, 숫자)입니다."""
        found: dict[str, list] = {}
        for line in self.prose:
            for match in _NUMBER.finditer(countable(line.text)):
                found.setdefault(line.section, []).append((line.number, match[0]))
        return found

    def has_closed_diagram(self, section: str) -> bool:
        marks = [line.text for line in self.lines if line.section == section and line.kind == FENCE]
        return marks == ["```mermaid", "```"]


CANONICAL_SECTIONS = frozenset((
    "1.2", "2.3", "3.3", "3.4", "4.2", "4.3", "4.4", "4.5", "5.3", "5.4", "6.1", "6.2", "6.4", "7.2", "7.3", "7.4",
    "7.5", "8.1", "9.1",
))


# ----------------------------------------------------------------------------------------------
# 검사 MA01부터 MA18까지. 검사 함수는 어긴 내용을 목록으로 돌려주고, 비어 있으면 통과입니다.
# ----------------------------------------------------------------------------------------------


def check_chain(reference: Reference, master: Master) -> list[str]:
    """MA01"""
    problems = []
    contracts, digests = reference.contracts, reference.digests
    as_of = contracts["cc1"].get("as_of")
    for name, contract in contracts.items():
        expected = {"contract_id": Path(CONTRACT_FILES[name]).stem, "schema_version": "1.0.0", "as_of": as_of}
        for key, value in expected.items():
            if contract.get(key) != value or value is None:
                problems.append(f"{name} 계약의 {key}: {contract.get(key)!r}, 있어야 하는 값은 {value!r}")
    pinned_by = {"cc2": [contracts["cc2"].get("depends_on")], "cc3": contracts["cc3"].get("depends_on")}
    for name, links in pinned_by.items():
        targets = ("cc1", "cc2")[:1 if name == "cc2" else 2]
        links = links if isinstance(links, list) else []
        if len(links) != len(targets):
            problems.append(f"{name} 계약의 depends_on: {len(links)}개, 있어야 하는 수는 {len(targets)}개")
        for target, link in zip(targets, links):
            found = link.get("sha256") if isinstance(link, dict) else None
            if found != digests[target]:
                problems.append(f"{name} 계약의 depends_on({target}): {found}, 받은 파일은 {digests[target]}")
    frozen, expected = contracts["cc3"].get("frozen_files"), {path: PINNED[path] for path in FROZEN_BY_CC3}
    if not isinstance(frozen, dict):
        problems.append("cc3 계약의 frozen_files: 객체가 아닙니다")
    else:
        for path in sorted({*frozen, *expected}):
            if frozen.get(path) != expected.get(path):
                problems.append(f"cc3 계약의 frozen_files({path}): {frozen.get(path)}, 고정값은 {expected.get(path)}")
    if digests["cc3"] != PINNED[CONTRACT_FILES["cc3"]]:
        problems.append(f"cc3 계약의 sha256: {digests['cc3']}, 고정값은 {PINNED[CONTRACT_FILES['cc3']]}")
    return problems


def pinned_problems() -> list[str]:
    """MA02. 확정 파일을 원시 바이트로만 읽습니다."""
    problems = []
    for path, expected in PINNED.items():
        try:
            found = hashlib.sha256((ROOT / path).read_bytes()).hexdigest()
        except OSError:
            problems.append(f"{path}: 없거나 읽을 수 없습니다")
            continue
        if found != expected:
            problems.append(f"{path}: sha256 {found[:12]}…, 고정값은 {expected[:12]}…")
    return problems


EXPECTED_RUNS = {"MA03": 13, "MA04": 16, "MA05": 16}


def _run_problems(check_id: str, reference: Reference, master: Master) -> list[str]:
    results = reference.runs[check_id]()
    problems = []
    if len(results) != EXPECTED_RUNS[check_id]:
        problems.append(f"검사가 {len(results)}개입니다. {EXPECTED_RUNS[check_id]}개여야 합니다")
    for result in results:
        if result["status"] != "PASS":
            reasons = result.get("messages") or result.get("problems") or []
            problems.append(f"{result['status']} {result['id']} {result['name']}: {' / '.join(reasons[:2])}")
    return problems


def _group_problems(group: Group, doc: Upstream, plain: Callable) -> list[str]:
    where = f"{DESIGN_DOCS[group.doc]} {group.section}절"
    problems = [
        f"{where} 계약의 {name}: {found}, 있어야 하는 값은 {expected}"
        for name, found, expected in group.sums if found != expected
    ]
    tables = doc.tables.get(group.section, [])
    for part in group.parts:
        if part.index >= len(tables):
            problems.append(f"{where}: {part.index + 1}번째 표가 없습니다")
            continue
        problems += _part_problems(where, group, part, tables[part.index], plain)
    return problems


def _part_problems(where: str, group: Group, part: Part, table, plain: Callable) -> list[str]:
    header = [plain(name) for name in table.header]
    needed = {column for row in part.rows.values() for column in row} | set(part.keys or ())
    missing = sorted(needed - set(header))
    if missing:
        return [f"{where} {table.line}행의 표에 열이 없습니다: {', '.join(missing)}"]
    problems, seen = [], Counter()
    for order, row in enumerate(table.rows):
        cells = [plain(cell) for cell in row.cells] + [""] * len(header)
        if part.keys is None:
            key = str(order)
        elif part.keys:
            key = tuple(cells[header.index(column)] for column in part.keys)
        else:
            key = cells[0]
        name = key if isinstance(key, str) else ", ".join(key)
        if key not in part.rows:
            if group.whole:
                problems.append(f"{where} {row.line}행 '{name}': 계약에서 만든 행에 없습니다")
            continue
        seen[key] += 1
        for column, expected in part.rows[key].items():
            found = cells[header.index(column)]
            found = group.reading.get(column, str)(found)
            if found != expected:
                problems.append(f"{where} {row.line}행 '{name}' {column}: 문서 {found!r}, 계약 {expected!r}")
    for key in part.rows:
        if seen[key] != 1:
            name = key if isinstance(key, str) else ", ".join(key)
            problems.append(f"{where}: '{name}' 행이 {seen[key]}개입니다")
    return problems


def _upstream_problems(doc: str, reference: Reference, master: Master) -> list[str]:
    return [
        problem for group in reference.groups[doc]
        for problem in _group_problems(group, reference.docs[doc], reference.plain)
    ]


def check_outline(reference: Reference, master: Master) -> list[str]:
    """MA09"""
    problems = []
    found = [line for line in master.lines if line.kind == HEAD]
    if [line.text for line in found] != HEADINGS:
        for index, expected in enumerate(HEADINGS):
            if index >= len(found) or found[index].text != expected:
                there = f"{found[index].number}행 {found[index].text!r}" if index < len(found) else "없음"
                problems.append(f"{MASTER_DOC} 제목 {index + 1}번째: {there}, 있어야 하는 제목은 {expected!r}")
                break
        else:
            problems.append(f"{MASTER_DOC} {found[len(HEADINGS)].number}행: 정하지 않은 제목입니다")
    first = found[0].number if found else len(master.lines) + 1
    if any(line.text.strip() for line in master.lines[:first - 1]):
        problems.append(f"{MASTER_DOC}: 첫 제목 앞에 글이 있습니다")
    low, high = LENGTH_RANGE
    if not low <= len(master.text) <= high:
        problems.append(f"{MASTER_DOC}: 길이 {len(master.text):,}자가 {low:,}자에서 {high:,}자 사이가 아닙니다")
    return problems


def check_canonical(reference: Reference, master: Master) -> list[str]:
    """MA10"""
    problems = []
    for section, table in reference.canonical.items():
        if section in master.sections:
            found = [line for line in master.lines if line.section == section and line.kind == TABLE]
            problems += _canonical_problems(section, table, found, reference)
    return problems


def _canonical_problems(section: str, table: Canonical, found: list[Line], reference: Reference) -> list[str]:
    where = f"{MASTER_DOC} {section}절"
    if not found:
        return [f"{where}: 정본 표가 없습니다"]
    if [line.number for line in found] != list(range(found[0].number, found[0].number + len(found))):
        return [f"{where}: 정본 표가 하나로 이어져 있지 않습니다"]
    width = len(table.header)
    if len(found) < 2 or not _TABLE_RULE.fullmatch(found[1].text.strip()) or found[1].text.count("|") != width + 1:
        return [f"{where} {found[0].number}행: 머리글 아래의 구분선이 표의 모양과 다릅니다"]
    problems = []
    rows = [found[0], *found[2:]]
    expected_rows = [table.header, *table.rows]
    if len(rows) != len(expected_rows):
        problems.append(f"{where}: 정본 표의 행이 {len(rows) - 1}개입니다. {len(table.rows)}개여야 합니다")
    for line, expected in zip(rows, expected_rows):
        cells = [reference.plain(cell) for cell in reference.cc1_script._split_cells(line.text)]
        wanted = [reference.plain(cell) for cell in expected]
        if len(cells) != width:
            problems.append(f"{where} {line.number}행: 칸이 {len(cells)}개입니다. {width}개여야 합니다")
        for column, cell, want in zip(table.header, cells, wanted):
            if cell != want:
                problems.append(f"{where} {line.number}행 '{expected[0]}' {column}: 문서 {cell!r}, 계약 {want!r}")
    return problems


def check_ledger(reference: Reference, master: Master) -> list[str]:
    """MA11"""
    problems = []
    for section in sorted(master.sections):
        if section in DIAGRAMS and not master.has_closed_diagram(section):
            continue  # MA12가 보고합니다.
        found, expected = master.numbers.get(section, []), reference.ledger.get(section, [])
        if [text for _, text in found] == [entry.text for entry in expected]:
            continue
        where = f"{MASTER_DOC} {section}{'' if section == PREAMBLE else '절'}"
        for index in range(max(len(found), len(expected))):
            line, text = found[index] if index < len(found) else (None, "없음")
            entry = expected[index] if index < len(expected) else None
            if entry is None or text != entry.text:
                spot = f" {line}행" if line else ""
                want = f"{entry.text!r}({entry.path} = {entry.value})" if entry else "없음"
                problems.append(f"{where}{spot} {index + 1}번째 숫자: 문서 {text!r}, 계약 {want}")
                break
        if len(found) != len(expected):
            problems.append(f"{where}: 숫자가 {len(found)}개입니다. 대장에는 {len(expected)}개입니다")
    return problems


_NAME = r"[A-Za-z][A-Za-z0-9_]*"
_NODE = re.compile(rf'({_NAME})(?:\["[^"]+"\]|\{{"[^"]+"\}}|\[\("[^"]+"\)\])')
_EDGE = re.compile(rf'({_NAME}) -->(?:\|"[^"|]+"\|)? ({_NAME})')
_SUBGRAPH = re.compile(rf'subgraph ({_NAME})\["[^"]+"\]')
_FLOWCHART = re.compile(r"flowchart (?:TB|TD|LR|RL|BT)")


def check_diagrams(reference: Reference, master: Master) -> list[str]:
    """MA12"""
    problems, blocks = [], []
    current: Optional[tuple[Line, list[Line]]] = None
    for line in master.lines:
        if line.section == UNKNOWN or line.kind == HEAD:
            if current:
                problems.append(f"{MASTER_DOC} {current[0].number}행: 코드 블록이 닫히지 않았습니다")
            current = None
        elif line.kind == FENCE:
            if current is None:
                current = (line, [])
                continue
            if line.text != "```":
                problems.append(f"{MASTER_DOC} {line.number}행: 닫는 코드 표시가 {line.text!r}입니다")
            blocks.append(current)
            current = None
        elif current:
            current[1].append(line)
    if current:
        problems.append(f"{MASTER_DOC} {current[0].number}행: 코드 블록이 닫히지 않았습니다")

    allowed = {f"```{language}" for language in CODE_LANGUAGES}
    diagrams = Counter()
    for mark, body in blocks:
        if mark.text == "```mermaid":
            diagrams[mark.section] += 1
            if mark.section in DIAGRAMS:
                problems += _diagram_problems(mark, body, DIAGRAMS[mark.section])
            else:
                problems.append(f"{MASTER_DOC} {mark.number}행: 다이어그램을 두는 절이 아닙니다")
        elif mark.text not in allowed:
            problems.append(f"{MASTER_DOC} {mark.number}행: 허용하지 않은 코드 블록 {mark.text!r}입니다")
    for section in DIAGRAMS:
        if section in master.sections and diagrams[section] != 1:
            problems.append(f"{MASTER_DOC} {section}절: 닫힌 다이어그램이 {diagrams[section]}개입니다. 하나여야 합니다")
    return problems


class Graph(NamedTuple):
    nodes: list
    edges: list
    groups: list
    problems: list


def read_graph(lines: list[Line]) -> Graph:
    """정한 부분 문법으로 Mermaid 블록을 읽습니다."""
    graph = Graph([], [], [], [])
    body = [(line.number, line.text.strip()) for line in lines]
    body = [(index, text) for index, text in body if text and not text.startswith("%%")]
    if not body or not _FLOWCHART.fullmatch(body[0][1]):
        graph.problems.append("첫 줄이 `flowchart`와 방향이 아닙니다")
    depth = 0
    for index, text in body[1:]:
        node, edge, group = (pattern.fullmatch(text) for pattern in (_NODE, _EDGE, _SUBGRAPH))
        if group:
            graph.groups.append(group[1])
            depth += 1
        elif text == "end":
            depth -= 1
            if depth < 0:
                graph.problems.append(f"{index}행: 짝이 없는 `end`입니다")
                depth = 0
        elif node:
            graph.nodes.append(node[1])
        elif edge:
            graph.edges.append((edge[1], edge[2]))
        else:
            graph.problems.append(f"{index}행: 정한 문법에 없는 줄 {text!r}입니다")
    if depth:
        graph.problems.append("`subgraph`와 `end`의 수가 다릅니다")
    linked = {name for edge in graph.edges for name in edge}
    for name, count in Counter(graph.nodes).items():
        if count > 1:
            graph.problems.append(f"노드 {name}을 {count}번 정의했습니다")
    for name in sorted(linked - set(graph.nodes)):
        graph.problems.append(f"정의하지 않은 노드 {name}을 이었습니다")
    for name in sorted(set(graph.nodes) - linked):
        graph.problems.append(f"노드 {name}이 어디에도 이어지지 않았습니다")
    return graph


def _diagram_problems(mark: Line, body: list[Line], expected: Diagram) -> list[str]:
    graph = read_graph(body)
    problems = list(graph.problems)
    for label, found, wanted in (
        ("노드", graph.nodes, expected.nodes), ("화살표", graph.edges, expected.edges),
        ("subgraph", graph.groups, expected.groups),
    ):
        missing, extra = Counter(wanted) - Counter(found), Counter(found) - Counter(wanted)
        for side, names in (("빠진", missing), ("정하지 않은", extra)):
            if names:
                shown = ", ".join(name if isinstance(name, str) else " --> ".join(name) for name in names)
                problems.append(f"{side} {label}: {shown}")
    return [f"{MASTER_DOC} {mark.section}절 {mark.number}행의 다이어그램: {problem}" for problem in problems]


RISK_HEADER = ("위험", "먼저 보이는 신호", "막는 장치", "확인하는 관문", "책임", "원래 위험")
RISK_IDS = tuple(f"R{index:02d}" for index in range(1, 27))


def check_references(reference: Reference, master: Master) -> list[str]:
    """MA13"""
    problems = []
    for line in master.prose:
        text = " ".join(_LABEL.findall(line.text)) if line.kind == DIAGRAM else line.text
        problems += [f"{MASTER_DOC} {line.number}행: {problem}" for problem in _reference_problems(text, reference)]
    if "9.2" in master.sections:
        problems += _risk_problems([line for line in master.prose if (line.section, line.kind) == ("9.2", TABLE)],
                                   reference)
    return problems


def _reference_problems(text: str, reference: Reference) -> list[str]:
    problems = []
    for match in _LINK.finditer(text):
        if not match[1] or not ((ROOT / MASTER_DOC).parent / match[1]).is_file():
            problems.append(f"링크가 가리키는 파일 {match[1]!r}이 없습니다")
    text = _LINK.sub("]", text)
    for match in _PATH.finditer(text):
        if not (ROOT / match[0]).exists():
            problems.append(f"경로 {match[0]}가 없습니다")
    text = _PATH.sub(_blank, text)
    for match in _SECTION_REF.finditer(text):
        known = reference.docs[match[1].lower()].sections if match[1] else SECTIONS
        if match[2] not in known:
            problems.append(f"가리키는 절 '{match[0]}'이 없습니다")
    for name in sorted(identifiers(text) - reference.vocabulary):
        problems.append(f"모르는 식별자 {name}입니다")
    profile = _PROFILE.search(text)
    if profile and "프로필" not in text[:profile.start()]:
        problems.append(f"{profile[0]} 앞에 '프로필'이 없습니다")
    return problems


def _risk_problems(lines: list[Line], reference: Reference) -> list[str]:
    where = f"{MASTER_DOC} 9.2절"
    rows = [[reference.plain(cell) for cell in reference.cc1_script._split_cells(line.text)] for line in lines]
    if not rows or tuple(rows[0]) != RISK_HEADER:
        return [f"{where}: 위험 표의 머리글이 {', '.join(RISK_HEADER)}가 아닙니다"]
    listed = [name for row in rows[2:] for name in re.findall(r"R\d+", row[-1])]
    problems = []
    for name in sorted({*RISK_IDS, *listed}):
        count, expected = listed.count(name), int(name in RISK_IDS)
        if count != expected:
            problems.append(f"{where}: '원래 위험' 열에 {name}가 {count}번 있습니다. {expected}번이어야 합니다")
    return problems


def _own_texts(reference: Reference, master: Master):
    """마스터 설계서와 새 파이썬 파일의 (파일, 줄 번호, 줄)입니다."""
    for name, text in {MASTER_DOC: master.text, **reference.sources}.items():
        for index, line in enumerate(text.split("\n"), start=1):
            yield name, index, line


def check_characters(reference: Reference, master: Master) -> list[str]:
    """MA14"""
    return [
        f"{name} {index}행에 U+{ord(character):04X}가 있습니다"
        for name, index, line in _own_texts(reference, master)
        for character in reference.cc1_script.FORBIDDEN_CHARACTERS if character in line
    ]


_POLITE = re.compile(r"(?:니다|세요|니까|까요)$")
_PLAIN_CLOSE = re.compile(r"(?<!마)(?<!보)(?<!니)다$")


def check_politeness(reference: Reference, master: Master) -> list[str]:
    """MA15"""
    problems = []
    for line in master.lines:
        if line.kind not in (TEXT, TABLE):
            continue
        # `~한다(이유).`처럼 괄호가 끼어도 찾습니다. 계약의 글을 옮긴 정본 표에는 `미만(이유).`처럼 끊는 말이 있습니다.
        # 제목이 틀려 절을 모르는 표도 정본 표일 수 있습니다. 그 제목은 MA09가 보고합니다.
        copied = line.kind == TABLE and line.section in CANONICAL_SECTIONS | {UNKNOWN}
        cells = reference.cc1_script._split_cells(line.text) if line.kind == TABLE else [line.text]
        for cell in cells:
            text = reference.plain(cell)
            words = {}
            for shown in (text, text if copied else _without_brackets(text)):
                for match in re.finditer(r"([가-힣]+)[\"'”’]*[.!?]", shown):
                    if not _POLITE.search(match[1]):
                        words[match[1]] = "로 끝나는 문장"
                if _PLAIN_CLOSE.search(shown.rstrip()):
                    words[shown.split()[-1]] = "로 끝나는 줄이나 칸"
            problems += [f"{MASTER_DOC} {line.number}행: '{word}'{what}이 있습니다" for word, what in words.items()]
    return problems


def check_ai_marks(reference: Reference, master: Master) -> list[str]:
    """MA16"""
    marks = [mark.lower() for mark in reference.cc1_script.AI_MARKS]
    return [
        f"{name} {index}행에 AI 표기가 있습니다"
        for name, index, line in _own_texts(reference, master) if any(mark in line.lower() for mark in marks)
    ]


def check_secrets(reference: Reference, master: Master) -> list[str]:
    """MA17"""
    return [
        f"{name} {index}행에 {label}로 보이는 글이 있습니다"
        for name, index, line in _own_texts(reference, master)
        for label, pattern in reference.cc2_script._SECRETS.items() if pattern.search(line)
    ]


def check_copies(reference: Reference, master: Master) -> list[str]:
    """MA18"""
    problems, seen = [], {}
    for line in master.prose:
        if line.kind not in (TEXT, TABLE):
            continue
        for sentence in long_sentences(line.text, reference.plain):
            if sentence in reference.sentences:
                problems.append(f"{MASTER_DOC} {line.number}행: 상세 설계서와 같은 문장 '{sentence[:40]}'")
            if sentence in seen:
                problems.append(f"{MASTER_DOC} {line.number}행: {seen[sentence]}행과 같은 문장 '{sentence[:40]}'")
            seen.setdefault(sentence, line.number)
    return problems


CHECKS = (
    ("MA01", "계약의 의존 사슬", check_chain),
    ("MA02", "확정 파일 12개", lambda reference, master: pinned_problems()),
    ("MA03", "CC1 검증", functools.partial(_run_problems, "MA03")),
    ("MA04", "CC2 검증", functools.partial(_run_problems, "MA04")),
    ("MA05", "CC3 검증", functools.partial(_run_problems, "MA05")),
    ("MA06", "CC1 요약 표", functools.partial(_upstream_problems, "cc1")),
    ("MA07", "CC2 요약 표", functools.partial(_upstream_problems, "cc2")),
    ("MA08", "CC3 요약 표", functools.partial(_upstream_problems, "cc3")),
    ("MA09", "마스터 구성", check_outline),
    ("MA10", "마스터 정본 표", check_canonical),
    ("MA11", "마스터 숫자 대장", check_ledger),
    ("MA12", "다이어그램", check_diagrams),
    ("MA13", "참조", check_references),
    ("MA14", "금지 문자", check_characters),
    ("MA15", "존댓말", check_politeness),
    ("MA16", "AI 표기", check_ai_marks),
    ("MA17", "개인 경로와 비밀", check_secrets),
    ("MA18", "복사와 중복", check_copies),
)
# 계약 값을 쓰는 검사입니다. 계약의 사슬이 끊기면 결과를 믿을 수 없어 건너뜁니다.
NEEDS_CONTRACTS = frozenset(("MA03", "MA04", "MA05", "MA06", "MA07", "MA08", "MA10", "MA11"))


# ----------------------------------------------------------------------------------------------
# 실행
# ----------------------------------------------------------------------------------------------


class Audit(NamedTuple):
    results: list
    summary: dict


def _result(check_id: str, name: str, status: str, problems: list[str]) -> dict:
    return {"id": check_id, "name": name, "status": status, "problems": problems}


def run_checks(reference: Reference, master: Master, only=None) -> list[dict]:
    """MA01을 먼저 하고 나머지를 합니다. 확정 파일은 이미 확인했다고 봅니다.

    `only`에 검사 ID를 주면 그 검사만 합니다.
    """
    results = []
    broken = False
    for check_id, name, check in CHECKS:
        if only is not None and check_id not in only:
            continue
        if check_id == "MA02":
            results.append(_result(check_id, name, "PASS", []))
            continue
        if broken and check_id in NEEDS_CONTRACTS:
            results.append(_result(check_id, name, "SKIP", ["MA01이 실패해 계약 값을 믿을 수 없습니다"]))
            continue
        try:
            problems = check(reference, master)
        except Exception as error:  # 검사 하나의 예외로 나머지 검사를 잃지 않습니다.
            problems = [f"검사하다 예외가 났습니다: {type(error).__name__}: {error}"]
        broken = broken or (check_id == "MA01" and bool(problems))
        results.append(_result(check_id, name, "FAIL" if problems else "PASS", problems))
    return results


EMPTY_SUMMARY = dict.fromkeys(
    ("upstream_tables", "upstream_cells", "master_tables", "master_cells", "master_numbers", "diagrams")
)


def summarize(reference: Reference, master: Master, results: list[dict]) -> dict:
    """비교한 양입니다. 건너뛴 검사의 양은 None으로 둡니다."""
    ran = {result["id"] for result in results if result["status"] != "SKIP"}
    summary = dict(EMPTY_SUMMARY)
    try:
        if {"MA06", "MA07", "MA08"} <= ran:
            summary.update({key: reference.counts[key] for key in ("upstream_tables", "upstream_cells")})
        if "MA10" in ran:
            tables = [table for section, table in reference.canonical.items() if section in master.sections]
            summary["master_tables"] = len(tables)
            summary["master_cells"] = sum(len(row) for table in tables for row in table.rows)
        if "MA11" in ran:
            summary["master_numbers"] = sum(len(found) for found in master.numbers.values())
        if "MA12" in ran:
            summary["diagrams"] = sum(master.has_closed_diagram(section) for section in DIAGRAMS)
    except Exception:  # 값을 세지 못해도 검사 결과는 냅니다. 까닭은 해당 검사의 FAIL에 있습니다.
        pass
    return summary


def load(options) -> tuple[Reference, Master]:
    """기존 스크립트를 불러오고 받은 파일을 읽습니다. 읽을 수 없으면 ValueError를 냅니다."""
    try:
        scripts = load_scripts()
    except Exception as error:
        raise ValueError(f"기존 스크립트를 불러올 수 없습니다: {type(error).__name__}: {error}") from error
    cc1_script, cc2_script = scripts.CC1, scripts.CC2
    contract_paths = {name: getattr(options, f"{name}_contract") for name in CONTRACT_FILES}
    doc_paths = {name: getattr(options, f"{name}_doc") for name in DESIGN_DOCS}
    try:
        loaded = {name: cc2_script.read_contract(path) for name, path in contract_paths.items()}
        docs = {name: cc2_script.read_file(path)[0] for name, path in doc_paths.items()}
        text = cc2_script.read_file(options.doc)[0]
        sources = {path: cc2_script.read_file(ROOT / path)[0] for path in OWN_FILES if (ROOT / path).exists()}
    except cc2_script.InputError as error:
        raise ValueError(str(error)) from error
    cc1, cc2, cc3 = contract_paths.values()
    runs = {
        "MA03": lambda: cc1_script.run_checks(cc1_script.load_source(cc1, doc_paths["cc1"])),
        "MA04": lambda: cc2_script.run_checks(cc2_script.load_source(cc2, cc1, doc_paths["cc2"])),
        "MA05": lambda: scripts.run_checks(scripts.load_source(cc3, cc1, cc2, doc_paths["cc3"])),
    }
    contracts = {name: contract for name, (contract, _) in loaded.items()}
    digests = {name: digest for name, (_, digest) in loaded.items()}
    return Reference(scripts, contracts, digests, docs, runs, sources), Master(text)


def audit(options) -> Audit:
    """확정 파일(MA02)을 가장 먼저 확인하고, 그대로일 때만 나머지를 읽고 검사합니다."""
    problems = pinned_problems()
    if problems:
        reason = ["MA02가 실패해 확정 파일을 바탕으로 한 결과를 믿을 수 없습니다"]
        return Audit([
            _result(check_id, name, "FAIL", problems) if check_id == "MA02"
            else _result(check_id, name, "SKIP", reason)
            for check_id, name, _ in CHECKS
        ], dict(EMPTY_SUMMARY))
    reference, master = load(options)
    results = run_checks(reference, master)
    return Audit(results, summarize(reference, master, results))


def result_line(result: dict, limit: int = 3) -> str:
    line = f"{result['status']} {result['id']} {result['name']}"
    problems = result["problems"]
    if not problems:
        return line
    reason = " / ".join(problems[:limit])
    if len(problems) > limit:
        reason += f" / 그 밖에 {len(problems) - limit}건"
    return f"{line}: {' '.join(reason.split())}"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="마스터 설계서와 상세 설계서가 계약과 같은 값을 말하는지 감사합니다.", allow_abbrev=False
    )
    parser.add_argument("--json", action="store_true", help="결과를 JSON 객체 하나로 냅니다")
    parser.add_argument("--doc", type=Path, default=ROOT / MASTER_DOC, help="마스터 설계서 경로")
    for name, path in CONTRACT_FILES.items():
        parser.add_argument(f"--{name}-contract", type=Path, default=ROOT / path, help=f"{name.upper()} 계약 JSON 경로")
    for name, path in DESIGN_DOCS.items():
        parser.add_argument(f"--{name}-doc", type=Path, default=ROOT / path, help=f"{name.upper()} 상세 설계서 경로")
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):  # 터미널 설정과 관계없이 한글을 같은 바이트로 냅니다.
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = _parser()
    options = parser.parse_args(argv)
    overrides = [
        f"--{name.replace('_', '-')} {value}"
        for name, value in vars(options).items()
        if name != "json" and value.resolve() != parser.get_default(name).resolve()
    ]
    try:
        results, summary = audit(options)
    except ValueError as error:
        print(f"오류: {' '.join(str(error).split())}", file=sys.stderr)
        return 2
    passed = all(result["status"] == "PASS" for result in results)
    if options.json:
        summary["overrides"] = overrides
        print(json.dumps({"passed": passed, "checks": results, "summary": summary}, ensure_ascii=False, indent=2))
    else:
        lines = [result_line(result) for result in results]
        if overrides:
            lines.append(f"바꾼 입력: {', '.join(overrides)}")
        lines.append(f"결과: {len(results)}개 중 {sum(r['status'] == 'PASS' for r in results)}개 통과")
        print("\n".join(lines))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
