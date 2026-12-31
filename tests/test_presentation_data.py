"""발표 화면(presentation/index.html)의 수치, 도형, 문구, 색을 다시 확인합니다.

사용법(저장소 루트에서):
    python3 -m unittest tests.test_presentation_data -v

Node와 브라우저 없이 커밋한 파일만 읽습니다. 수치는 빌드나 브라우저 검증기의 코드를 쓰지 않고
계약과 설계서에서 따로 계산합니다. 실패 주입은 메모리의 글자만 고치고, 저장소의 파일은 바꾸지 않습니다.
"""

import json
import operator
import re
import unittest
from collections import Counter, defaultdict
from decimal import ROUND_HALF_UP, Decimal
from functools import lru_cache
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "presentation" / "index.html"
BINDINGS = ROOT / "presentation" / "data" / "bindings.json"
CONTRACTS = {
    "cc1": ROOT / "docs" / "contracts" / "cc1-model-contract.json",
    "cc2": ROOT / "docs" / "contracts" / "cc2-pipeline-contract.json",
    "cc3": ROOT / "docs" / "contracts" / "cc3-roadmap-contract.json",
}
DOCS = {
    "doc1": ROOT / "docs" / "1-1-model-architecture.md",
    "doc2": ROOT / "docs" / "1-1-production-pipeline-cost.md",
    "doc3": ROOT / "docs" / "1-2-evolution-deployment-roadmap.md",
}
# 누를 때만 여는 바깥 링크 둘: 표지의 저장소, 스크립트가 꺼졌을 때 안내하는 웹 버전
LINKS = {
    "https://github.com/ckkim817/category-classifier-architecture",
    "https://ckkim817.github.io/category-classifier-architecture/",
}

OPERATORS = {"+": operator.add, "-": operator.sub, "*": operator.mul, "/": operator.truediv, "^": operator.pow}
GRID = 500
SCENES = [f"S{number:02d}" for number in range(1, 28)]
CHAPTERS = {"harness": (3, 3), "problem": (4, 9), "solution": (10, 20), "rollout": (21, 25), "lessons": (26, 27)}
STEPS = [1, 1, 2, 3, 3, 3, 3, 2, 3, 3, 7, 2, 2, 2, 2, 4, 3, 3, 6, 3, 4, 3, 4, 3, 3, 3, 3]
STAGES = ["route.t2", "route.t3", "route.t4", "route.t5"]
RAMP = ["ramp.S1.share", "ramp.S2.share", "ramp.S3.share", "ramp.S4.share"]
BAR_CHARTS = {
    "tail-strips", "tall-page", "alternatives", "line-overview", "compare-encoder", "compare-judge", "compare-arbiter", "compare-ocr", "ledger-lines",
    "wave-gantt", "cost-stack",
}
# 역할별 모델 배치 표
ROLES = [
    ("오케스트레이터(총괄)", "Gemini Neon"),
    ("브레인스토밍 / 스펙 / 리서치", "Claude Opus 5.6"),
    ("구현 / 산출물 작성", "Claude Opus 5.6"),
    ("피드백 / 블라인드 리뷰", "Gemini Carbon"),
    ("최종 의사결정", "사람(발표자)"),
]
# 5단계 워크플로우: 화면에 놓인 차례. 미달이면 돌아가는 곳까지 함께 봅니다.
FLOW = [
    ("issue", "과제 이해 및 이슈 분해", "Gemini Neon"),
    ("spec", "브레인스토밍, 리서치 및 스펙", "Claude Opus 5.6"),
    ("spec-review", "독립 블라인드 스펙 리뷰", "Gemini Carbon"),
    ("fail:spec", "미달 시 수정 루프", ""),
    ("pass", "통과", ""),
    ("build", "구현 및 자동 정량 검증", "Claude Opus 5.6"),
    ("final-review", "독립 블라인드 최종 리뷰 및 확정", "Gemini Carbon"),
    ("fail:build", "미달 시 수정 루프", ""),
    ("record", "Linear", "단일 기록"),
]
# 신규 상품의 경로(S27): 이름, 시간의 수치 ID, 셀러가 기다리지 않는 구간인지
TRIP = [
    ("셀러 등록", None, False),
    ("T0~T2 1차 결과", "online.first", False),
    ("T3 상세 이미지 분석", "online.t3", True),
    ("T4 최종 판정", "online.wait", True),
]

# 화면에 두지 않는 글자는 이 파일에도 그대로 적지 않습니다.
MIDDLE_DOT = "\u00b7"
# 제목과 이름표는 명사형 결론으로 끝냅니다.
ENDING = r"(?:다|요|니까|는가|은가)[.!?]?$|[다요]\. "
HEAD_CLASSES = {"sub-title", "chart-name", "name", "flow-name", "task-name"}
# 두지 않기로 한 자리: 근거 줄과, 눌러야 보이는 내용
BANNED_PLACES = ("data-source", 'class="source"', "근거 보기", "더 보기", "<dialog", "<details", " popover", "showModal", 'class="drawer')
COPY_RULES = {
    # 비유나 문학체, 어색한 번역어 대신 실무에서 쓰는 말로 적습니다.
    "실무에서 쓰지 않는 표현": r"난제|되돌[리림아]|원복|판독|무너[지진졌]|착각|되풀이|실력|첫날|똑똑|열린다|숨는다|버틴다|막아선|살아난|악재|차단기|그림자 운행|글자 추출|전 상품|모델 사용료|억지|통째|묶음 처리",
    "평서체": r"다[.!?]?$|(?:어|아|해|세|예|에)요[.!?]?$|[다요]\. ",
    "내부 문서 표기": r"\d+(?:\.\d+)*\s?절(?!감|반|차)|근거\s*[:：]|(?:설계서|로드맵|계약)\s+\d+\.\d|\b(?:cc|doc)[123]\b|\b[VAD]\d{2,3}\b",
    "상투 표현": r"(?:보여|알려|전해|도와) ?(?:줍|드립)니다|살펴보겠습니다|소개합니다|라고 할 수 있습니다",
    "긴 줄표나 가운뎃점": "[\u2014\u00b7]",
    "내부 번호": r"(?i:CKD-\d|\bCC[123]\b|\b(?:PG|RB|RT|MT|BK)\d|\bRACI\b|\bZ\d\d\b|\b[VA]\d{2,3}\b|\bleaf\b|\bwave\b|\bbps\b)",
    "생성 도구 표기": "|".join(["Co-Authored" + "-By", "Generated" + " with", "AI" + " 생성", "AI" + "-generated", "\U0001f916"]),
    "과장": "혁신적|완벽|최고의|놀라운|획기적",
    "삭제한 챕터": "컨펌",
    "검증 횟수": "반려|왕복|랠리|합격률",
}
TOKENS = {
    "#191a1d", "#ffffff", "#f6f6f7", "#e3e7ef", "#545a63", "#8a909b", "#dce6f8", "#608bda", "#3565c4", "#17336f",
    "#ea3f49", "#b9bec8", "#3a3d45", "#5c8ae6", "#f0525c", "#8fa3c8", "#c9d3e6", "#5e6f92", "#eef0f5",
}
COLOR = re.compile(
    r"#[0-9a-f]{3,8}\b|(?:rgb|hsl)a?\([^)]*\)"
    r"|(?<=[:\s,(])(?:light)?(?:yellow|gold|goldenrod|khaki|purple|violet|magenta|fuchsia|indigo|orchid|plum)\b",
    re.I,
)
HOMES = {"p", "li", "h1", "h2", "h3", "dt", "dd", "th", "td", "text", "a", "button", "summary", "div", "title"}
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}


# ----------------------------------------------------------------------------------------------
# 수치를 따로 계산하기
# ----------------------------------------------------------------------------------------------


def number(text):
    return Decimal(str(text).replace(",", ""))


def rounded(value, places=0):
    return value.quantize(Decimal(1).scaleb(-places), ROUND_HALF_UP)


def won(value):
    eok, man = divmod(int(rounded(value / 10_000)), 10_000)
    if eok:
        return f"{eok}억 {man:,}만 원" if man else f"{eok}억 원"
    return f"{man:,}만 원"


def shown(value, form):
    kind, _, unit = form.partition(" ")
    unit = unit.replace("_", " ")
    if kind == "name":
        return value.rpartition("/")[2]
    if kind == "months":
        return "회수 불가" if value is None else f"{value}개월"
    if kind.startswith("krw"):
        return won(value)
    if kind == "man_count":
        return f"{rounded(value / 10_000):,}만 {unit}".strip()
    if kind == "int":
        return f"{rounded(value):,}{unit}"
    if kind.startswith("dec"):
        return f"{rounded(value, int(kind[3:])):,}{unit}"
    if kind.startswith("pct"):
        return f"{rounded(value * 100, int(kind[3:]))}%"
    raise ValueError(f"모르는 형식: {form}")


def section(text, heading):
    """제목 바로 아래부터 같은 급의 다음 제목까지"""
    lines = text.split("\n")
    start = lines.index(heading) + 1
    level = len(heading) - len(heading.lstrip("#"))
    for end in range(start, len(lines)):
        if re.match(r"#{1,%d} " % level, lines[end]):
            return "\n".join(lines[start:end])
    return "\n".join(lines[start:])


def table_cell(text, heading, first, column):
    rows = [[cell.strip() for cell in line.strip().strip("|").split("|")] for line in section(text, heading).split("\n") if line.startswith("|")]
    (row,) = [row for row in rows if row[0].startswith(first)]
    return row[int(column) - 1 if column.isdigit() else rows[0].index(column)]


class Figures:
    """bindings.json의 수치마다 값(value)과 화면 글자(text)를 계산합니다."""

    def __init__(self):
        bindings = json.loads(BINDINGS.read_text(encoding="utf-8"))
        self.figures = bindings["figures"]
        self.literals = [item["text"] for item in bindings["literals"]]
        self.contracts = {name: json.loads(path.read_text(encoding="utf-8"), parse_float=Decimal, parse_int=Decimal) for name, path in CONTRACTS.items()}
        self.docs = {name: path.read_text(encoding="utf-8") for name, path in DOCS.items()}
        self.value = {}
        for name in self.figures:
            self.resolve(name)
        self.text = {name: shown(self.value[name], form) for name, (_, form) in self.figures.items()}

    def pointer(self, reference):
        name, _, path = reference.partition("#/")
        node = self.contracts[name]
        for key in path.split("/"):
            node = node[key]
        return node

    def resolve(self, name):
        if name not in self.value:
            self.value[name] = self.compute(*self.figures[name])
        return self.value[name]

    def term(self, word):
        if "#/" in word:
            return self.pointer(word)
        return number(word) if word[0].isdigit() else self.resolve(word)

    def expression(self, words):
        value, signs = self.term(words[0]), words[1::2]
        if len({sign in "+-" for sign in signs}) > 1:
            raise ValueError(f"덧셈과 곱셈이 섞인 식: {' '.join(words)}")
        for sign, word in zip(signs, words[2::2]):
            value = OPERATORS[sign](value, self.term(word))
        return value

    def compute(self, source, form):
        if source.startswith("= "):
            return self.expression(source[2:].split(" "))
        if source.startswith("doc"):
            name, _, rest = source.partition(":")
            heading, _, pattern = rest.partition(" ~ ")
            if pattern:
                value = re.search(pattern, section(self.docs[name], heading))[1]
                value = value if form == "name" else number(value)
            else:
                cell = table_cell(self.docs[name], *rest.split(" | "))
                if form == "krw_text":
                    eok, man = re.search(r"(?:(\d+)억 )?([\d,]+)만 원", cell).groups("0")
                    return number(eok) * 100_000_000 + number(man) * 10_000
                value = number(cell)
        elif " ~ " in source:
            reference, pattern = source.split(" ~ ")
            value = re.search(pattern, self.pointer(reference))[1]
            value = value if form == "name" else number(value)
            if form.startswith("pct"):
                value /= 100
        else:
            value = self.pointer(source)
        return value * 10_000 if form == "krw_from_man" else value


@lru_cache(maxsize=None)
def figures():
    return Figures()


@lru_cache(maxsize=None)
def committed():
    return PAGE.read_text(encoding="utf-8")


def tiles_of(name):
    return int(rounded(figures().value[name] * GRID))


def cascade_tiles():
    """나머지가 큰 단계부터 한 칸씩 더해 500칸을 맞춥니다."""
    exact = [figures().value[name] * GRID for name in STAGES]
    counts = [int(value) for value in exact]
    order = sorted(range(4), key=lambda index: (counts[index] - exact[index], index))
    for index in order[: GRID - sum(counts)]:
        counts[index] += 1
    return counts


def budget_tiles():
    base, conservative, storm, after = (int(rounded(figures().value[f"tiles.{name}"])) for name in ("base", "cons", "storm", "after"))
    return [0, base, conservative, storm, storm, after]


# ----------------------------------------------------------------------------------------------
# 화면 읽기
# ----------------------------------------------------------------------------------------------


class Node:
    def __init__(self, tag, attrs, parent):
        self.tag, self.attrs, self.parent, self.children = tag, attrs, parent, []

    def up(self):
        node = self
        while node:
            yield node
            node = node.parent

    def near(self, name, default=None):
        """자신이나 가장 가까운 조상의 속성"""
        return next((node.attrs[name] for node in self.up() if name in node.attrs), default)

    def walk(self):
        for child in self.children:
            if isinstance(child, Node):
                yield child
                yield from child.walk()

    def strings(self):
        for child in self.children:
            if isinstance(child, Node):
                yield from child.strings()
            else:
                yield child

    def text(self):
        return tidy("".join(self.strings()))


def tidy(text):
    return " ".join(text.split())


class Tree(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.root = self.here = Node("", {}, None)
        self.feed(html)
        self.close()
        if self.here is not self.root:
            raise ValueError(f"닫지 않은 태그: {self.here.tag}")

    def handle_starttag(self, tag, attrs):
        node = Node(tag, {name: value or "" for name, value in attrs}, self.here)
        self.here.children.append(node)
        if tag not in VOID:
            self.here = node

    def handle_endtag(self, tag):
        if self.here.tag != tag:
            raise ValueError(f"짝이 맞지 않는 태그: {self.here.tag}, {tag}")
        self.here = self.here.parent

    def handle_data(self, data):
        self.here.children.append(data)


class Page:
    def __init__(self, html):
        self.html = html
        self.nodes = list(Tree(html).root.walk())
        # 글 묶음: [장면, 전체 글, 수치를 뺀 글]
        self.units = self.read_units()
        self.attributes = [
            (scene_of(node), tidy(node.attrs[name]))
            for node in self.nodes
            for name in ("aria-label", "alt", "title", "content")
            if name in node.attrs and node.attrs.get("name") not in ("viewport", "theme-color")
        ]
        self.styles = re.sub(r"url\(\s*[\"']?data:[^)]*\)", "url(data)", "\n".join("".join(node.strings()) for node in self.nodes if node.tag == "style"))

    def having(self, name):
        return [node for node in self.nodes if name in node.attrs]

    def read_units(self):
        units = {}
        for node in self.nodes:
            words = [child for child in node.children if isinstance(child, str)]
            if not any(word.strip() for word in words) or any(up.tag in ("script", "style") for up in node.up()) or node.near("data-pager") is not None:
                continue
            home = next((up for up in node.up() if up.tag in HOMES), node)
            units.setdefault(id(home), (scene_of(node), home))
        return [(scene, home.text(), tidy("".join(loose_words(home)))) for scene, home in units.values()]


def scene_of(node):
    return node.near("data-scene") or "frame"


def loose_words(node):
    """data-fig를 뺀 글"""
    for child in node.children:
        if isinstance(child, str):
            yield child
        elif "data-fig" in child.attrs:
            yield "\u25a2"
        else:
            yield from loose_words(child)


def chart_of(node):
    """그림의 이름. 그림 밖의 막대는 장면으로 묶습니다."""
    return node.near("data-viz") or scene_of(node)


# ----------------------------------------------------------------------------------------------
# 확인하는 일. 저마다 어긋난 곳의 목록을 돌려줍니다.
# ----------------------------------------------------------------------------------------------


def wrong_figures(page):
    bad = []
    pairs = defaultdict(lambda: defaultdict(set))
    used = set()
    for node in page.having("data-fig"):
        name = node.attrs["data-fig"]
        used.add(name)
        want = figures().text.get(name)
        if node.text() != want:
            bad.append(f"{scene_of(node)} {name}: {node.text()!r}, 계산은 {want!r}")
        if node.near("data-only"):
            pairs[chart_of(node)][node.near("data-only")].add(name)
    bad += [f"쓰이지 않음: {name}" for name in figures().figures if name not in used]
    bad += [f"{chart}의 두 벌이 다름" for chart, both in pairs.items() if len(both) == 2 and both["wide"] != both["narrow"]]
    return bad


def stray_numbers(page):
    literals = sorted(figures().literals, key=len, reverse=True)
    inside = defaultdict(set)
    for node in page.having("data-fig"):
        inside[scene_of(node)].add(figures().text.get(node.attrs["data-fig"], ""))
    used, bad = set(), []

    def check(scene, text, extra=()):
        left = text
        for word in [*sorted(extra, key=len, reverse=True), *literals]:
            if word and word in left:
                used.add(word)
                left = left.replace(word, " ")
        if re.search(r"\d", left):
            bad.append(f"{scene}: {text[:40]!r}")

    for scene, _, bare in page.units:
        check(scene, bare)
    for scene, text in page.attributes:
        check(scene, text, inside[scene])
    return bad + [f"쓰이지 않은 허용 항목: {word}" for word in literals if word not in used]


def wrong_shapes(page):
    counts, bad = Counter(), []
    for node in page.having("data-tile"):
        path = node.attrs.get("d", "")
        amount = len(re.findall(r"h0(?![.\d])", path)) or len(re.findall("M", path)) or 1
        if int(node.attrs.get("data-count", 1)) != amount:
            bad.append(f"{chart_of(node)}의 data-count가 다름")
        lane = node.near("data-only", "both")
        group = node.near("data-ramp") or node.near("data-door") or ""
        counts[chart_of(node), lane, group, node.attrs["data-state"]] += amount

    def expect(want, chart, state, lane="both", group=""):
        got = counts[chart, lane, group, state]
        if got != want:
            bad.append(f"{chart} {lane} {group} {state}: {got}칸, 계산은 {want}칸")

    cascade, budget = cascade_tiles(), budget_tiles()
    for state, want in zip(("t2", "t3", "t4", "t5"), cascade):
        expect(want, "cascade", state)
    spent = sum(amount for (chart, _, _, state), amount in counts.items() if chart == "budget-frame" and state in ("spent", "over"))
    total = sum(amount for (chart, *_), amount in counts.items() if chart == "budget-frame")
    if (spent, total) != (budget[-1], max(budget)):
        bad.append(f"budget-frame: {spent}/{total}칸, 계산은 {budget[-1]}/{max(budget)}칸")
    for name, attribute, want in (("cascade", "data-counts", cascade), ("budget", "data-fills", budget)):
        (stage,) = [node for node in page.having("data-stage") if node.attrs["data-stage"] == name]
        if stage.attrs[attribute] != ",".join(map(str, want)):
            bad.append(f"{name}의 단계별 칸 수: {stage.attrs[attribute]}")
    for group, want in [*((name, tiles_of(name)) for name in RAMP), ("all", GRID)]:
        expect(want, "release-calendar", "open", group=group)
        expect(GRID - want, "release-calendar", "pending", group=group)
    for lane in ("wide", "narrow"):
        days = [(len(re.findall("M", node.attrs["d"])), int(node.attrs["data-days"])) for node in page.having("data-days") if node.near("data-only") == lane]
        if any(drawn != said for drawn, said in days) or sum(drawn for drawn, _ in days) != rounded(figures().value["days.b"]):
            bad.append(f"{lane} 달력의 날 수가 다름")
    expect(tiles_of("tax.affected"), "tree-changes", "open")
    expect(GRID - tiles_of("tax.affected"), "tree-changes", "pending")
    expect(1, "inputs-to-grid", "open")
    expect(int(figures().value["p.leaves"]) - 1, "inputs-to-grid", "pending")
    step = figures().value["alt.topdown_step"]
    for door, share in enumerate([step, step**2, step**3, step**4, figures().value["alt.topdown_accuracy"]], 1):
        expect(int(rounded(share * 100)), "error-chain", "open", group=str(door))
    pieces = int(figures().value["p.tiles"])
    if (len(page.having("data-piece")), len(page.having("data-cut"))) != (pieces, pieces - 1):
        bad.append("상세 이미지의 조각 수가 다름")
    limit, kinds = figures().value["roi.max_months"], []
    for node in page.having("data-cell"):
        (name,) = [child.attrs["data-fig"] for child in node.walk() if "data-fig" in child.attrs]
        months = figures().value[name]
        kinds.append(name)
        if node.attrs["data-cell"] != ("never" if months is None else "soon" if months <= limit else "late"):
            bad.append(f"{name}의 칸 표시: {node.attrs['data-cell']}")
    if len(set(kinds)) != 12:
        bad.append(f"회수 기간 칸 {len(set(kinds))}개")
    return bad + wrong_bars(page)


def wrong_bars(page):
    """같은 그림 안에서 막대의 길이는 값에 비례해야 합니다."""
    scales, bad = defaultdict(list), []
    for node in page.having("data-bar"):
        value = figures().value[node.attrs["data-bar"]]
        if "data-bar-of" in node.attrs:
            value /= figures().value[node.attrs["data-bar-of"]]
        size = Decimal(node.attrs["height" if node.attrs.get("data-axis") == "y" else "width"])
        scales[chart_of(node), node.near("data-only", "both")].append((size / value, node.attrs["data-bar"]))
    for (chart, lane), bars in scales.items():
        middle = sorted(bars)[len(bars) // 2][0]
        bad += [f"{chart} {lane} 막대 {name}: {scale / middle:.3f}배" for scale, name in bars if abs(scale / middle - 1) > Decimal("0.01")]
    return bad + [f"{chart}에 막대가 없음" for chart in BAR_CHARTS - {chart for chart, _ in scales}]


def wrong_flow(page):
    bad = []
    rows = [node for node in page.nodes if node.tag == "tr" and "data-role" in node.attrs]
    table = [tuple(cell.text() for cell in row.children if isinstance(cell, Node))[:2] for row in rows]
    if len(table) != len(ROLES):
        bad.append(f"역할 {len(table)}개")
    bad += [f"역할 {role}: {model!r}" for (role, model), (want, who) in zip(table, ROLES) if role != want or not model.startswith(who)]
    steps = []
    for node in page.nodes:
        if "data-node" in node.attrs:
            steps.append((node.attrs["data-node"], node.text()))
        elif "data-branch" in node.attrs:
            to = node.attrs.get("data-to")
            steps.append((node.attrs["data-branch"] + (f":{to}" if to else ""), node.text()))
    if [name for name, _ in steps] != [name for name, _, _ in FLOW]:
        bad.append(f"차례: {[name for name, _ in steps]}")
    for name, title, who in FLOW:
        text = dict(steps).get(name, "")
        if not text.startswith(title) or who not in text:
            bad.append(f"{name}: {text!r}")
    return bad


def classes(node):
    return set(node.attrs.get("class", "").split())


def wrong_trip(page):
    """신규 상품의 경로. 응답 안에서 끝나는 앞의 두 칸은 실선, 뒤에서 처리하는 두 칸은 점선입니다."""
    stops = [node for node in page.nodes if node.tag == "li" and "trip" in classes(node.parent.parent) and "link" not in classes(node)]
    found = [
        (
            next(child for child in stop.children if isinstance(child, Node)).text(),
            next((node.attrs["data-fig"] for node in stop.walk() if "data-fig" in node.attrs and node.parent.tag == "b"), None),
            "behind" in classes(stop),
        )
        for stop in stops
    ]
    return [] if found == TRIP else [f"신규 상품의 경로: {found}"]


def is_head(node):
    """제목, 소제목, 이름표"""
    if node.tag in ("h1", "h2", "h3", "th", "b") or HEAD_CLASSES & classes(node):
        return True
    inside = set().union(*(classes(up) for up in node.up()))
    return (node.tag == "i" and "case" in inside) or (node.tag == "dt" and "models" in inside) or (node.tag == "a" and any(up.tag == "nav" for up in node.up()))


def wrong_copy(page):
    parts = [(scene_of(node), node.text()) for node in page.having("data-desc")]
    parts += [(scene_of(node), node.text()) for node in page.nodes if node.tag in ("b", "span") and node.parent.tag == "li"]
    texts = [(scene, text) for scene, text, _ in page.units] + parts + page.attributes
    bad = [f"{scene} {name}: {text[:40]!r}" for scene, text in texts for name, rule in COPY_RULES.items() if re.search(rule, text)]
    heads = [node for node in page.nodes if is_head(node)]
    bad += [f"{scene_of(node)} 제목의 서술형 종결: {node.text()[:40]!r}" for node in heads if re.search(ENDING, node.text())]
    return bad + [f"{scene} 끝 마침표: {text[-30:]!r}" for scene, text in parts + page.attributes if text.endswith(".")]


def wrong_particles(page):
    """수치 바로 뒤의 조사가 받침과 맞는지 봅니다. 계약의 값이나 단위가 바뀌면 조사도 바뀝니다."""
    bad = []
    for figure, particle in re.findall(r'data-fig="[^"]*">([^<]*)</span>(으로|로|은|는|이|가|을|를|과|와)(?![가-힣])', page.html):
        last = figure[-1]
        # 한글은 받침으로, 숫자는 읽는 소리로 가릅니다. %와 영문 단위는 받침이 없습니다.
        tail = (ord(last) - 0xAC00) % 28 if "가" <= last <= "힣" else {"1": 8, "7": 8, "8": 8, "0": 21, "3": 16, "6": 1}.get(last, 0)
        closed = tail > 0 and not (tail == 8 and particle in ("으로", "로"))
        if closed != (particle in ("으로", "은", "이", "을", "과")):
            bad.append(figure + particle)
    return bad


def closed(text):
    """'함', '됨', '남음'처럼 ㅁ 받침으로 줄인 문장에는 마침표를 찍고, 명사로 맺으면 찍지 않습니다."""

    def shortened(word):
        return (ord(word[-1]) - 0xAC00) % 28 == 16

    *parts, last = text.split(". ")
    if not all(map(shortened, parts)):
        return False
    return shortened(last[:-1]) if last.endswith(".") else bool(re.search("[가-힣]$", last)) and last[-1] not in "함됨임음"


def broken_story(page):
    """제목은 장마다 하나이고 부제목이 없습니다. 문장은 맨 아래 자리에만, 스텝마다 하나씩 둡니다."""
    bad = []
    for scene in page.having("data-scene"):
        name, steps = scene.attrs["data-scene"], int(scene.attrs["data-steps"])
        inside = list(scene.walk())
        titles = [node for node in inside if node.tag in ("h1", "h2")]
        if len(titles) != 1 or titles[0].text().endswith("."):
            bad.append(f"{name} 제목 {len(titles)}개")
        for node in inside:
            place = set().union(*(classes(up) for up in node.up()))
            first = node.parent.children and node.parent.children[0] is node
            if ("top" in classes(node.parent) and node not in titles) or (node.tag == "p" and first and "body" in classes(node.parent)):
                bad.append(f"{name} 부제목: {node.text()[:30]!r}")
            elif node.tag in ("p", "li", "span") and "body" in place and re.search(r"[가-힣]\.$", node.text()):
                bad.append(f"{name} 내용 자리의 문장: {node.text()[:30]!r}")
        lessons = [node for node in inside if "data-so" in node.attrs]
        says = [node for node in inside if "data-say" in node.attrs]
        if len(lessons) != (0 if name in ("S01", "S02") else 1):
            bad.append(f"{name} 시사점 {len(lessons)}개")
        opened = [int(step) for node in says for step in node.attrs["data-on"].split()] + [int(node.attrs["data-in"]) for node in lessons]
        if len(set(opened)) != len(opened) or (opened and max(opened) != steps):
            bad.append(f"{name} 맨 아래 문장의 스텝: {opened}")
        bad += [f"{name} 맨 아래 문장의 맺음: {node.text()[-20:]!r}" for node in says + lessons if not closed(node.text())]
        bad += [f"{name} 맨 아래 자리가 아님: {node.text()[:30]!r}" for node in says + lessons if "close" not in classes(node.parent)]
    return bad


def internal_marks(page):
    """내부 설계서의 이름과 절 번호는 화면에 적지 않습니다. 수치가 계약, 설계서와 같은지는 wrong_figures가 봅니다."""
    rule = COPY_RULES["내부 문서 표기"]
    texts = [(scene, text) for scene, text, _ in page.units] + page.attributes
    bad = [f"{scene} 내부 문서 표기: {text[:40]!r}" for scene, text in texts if re.search(rule, text)]
    return bad + [f"두지 않기로 한 자리: {word}" for word in BANNED_PLACES if word in page.html]


def banned(color):
    red, green, blue = (Decimal(int(color[at : at + 2], 16)) / 255 for at in (1, 3, 5))
    top, low = max(red, green, blue), min(red, green, blue)
    gap, light = top - low, (top + low) / 2
    if not gap:
        return None
    depth = gap / (1 - abs(2 * light - 1))
    turn = (green - blue) / gap % 6 if top == red else (blue - red) / gap + 2 if top == green else (red - green) / gap + 4
    hue = (turn + 6) % 6 * 60
    if 40 <= hue <= 70 and depth >= Decimal("0.35") and light >= Decimal("0.4"):
        return "노란색"
    return "보라색" if 255 <= hue <= 320 and depth >= Decimal("0.25") else None


def wrong_colors(page):
    paint = ("style", "fill", "stroke", "stop-color", "color", "content")
    source = ";".join([page.styles, *(node.attrs[name] for node in page.nodes for name in paint if name in node.attrs)])
    bad = []
    for value in COLOR.findall(source):
        digits = value[1:].lower()
        if value.lower().startswith("rgb"):
            parts = [Decimal(part) for part in re.findall(r"[\d.]+", value)]
            color = "#" + "".join(f"{int(part):02x}" for part in parts[:3])
        elif value.startswith("#"):
            digits = "".join(digit * 2 for digit in digits) if len(digits) < 6 else digits
            if digits[6:] == "00":
                continue
            color = f"#{digits[:6]}"
        else:
            bad.append(f"쓰지 않는 색 표기 {value}")
            continue
        if banned(color):
            bad.append(f"{banned(color)} {value}")
        elif color not in TOKENS:
            bad.append(f"토큰 밖의 색 {value}")
    return bad


def outside_reads(page):
    bad = []
    for node in page.nodes:
        if node.tag == "a" and node.attrs.get("href") in LINKS and node.attrs.get("target") == "_blank" and node.attrs.get("rel") == "noopener noreferrer":
            continue
        for name in ("src", "href", "srcset", "poster", "data", "action"):
            if name in node.attrs and not re.match("#|data:", node.attrs[name]):
                bad.append(f'{name}="{node.attrs[name][:60]}"')
        if node.tag == "script":
            code = "".join(node.strings())
            calls = ("fetch(", "import(", "XMLHttpRequest", "WebSocket", "EventSource", "sendBeacon", "importScripts")
            bad += [f"스크립트의 {call}" for call in calls if call in code]
    bad += [f"url({value})" for value in re.findall(r"url\(\s*[\"']?([^\"')]{0,60})", page.styles) if not re.match("data|#", value)]
    return bad + (["@import"] if "@import" in page.styles else [])


# ----------------------------------------------------------------------------------------------
# 테스트
# ----------------------------------------------------------------------------------------------


class CommittedPageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.page = Page(committed())

    def test_every_figure_matches_contracts(self):
        self.assertEqual(len(figures().figures), 234)
        self.assertEqual(wrong_figures(self.page), [])

    def test_scenes_are_complete_and_in_order(self):
        scenes = self.page.having("data-scene")
        self.assertEqual([node.attrs["data-scene"] for node in scenes], SCENES)
        self.assertEqual([int(node.attrs["data-steps"]) for node in scenes], STEPS)
        chapters = {node.attrs["data-chapter"]: [child.attrs["data-scene"] for child in node.walk() if "data-scene" in child.attrs] for node in self.page.having("data-chapter")}
        self.assertEqual(chapters, {name: SCENES[first - 1 : last] for name, (first, last) in CHAPTERS.items()})

    def test_every_step_opens_something(self):
        for scene, steps in zip(self.page.having("data-scene"), STEPS):
            opened = {1}
            for node in scene.walk():
                for name in ("data-in", "data-on", "data-step"):
                    opened.update(int(step) for step in node.attrs.get(name, "").split())
            # 새 글 없이 강조만 옮기는 스텝은 모양 규칙에 적혀 있습니다.
            opened.update(int(step) for step in re.findall(rf'data-scene="?{scene.attrs["data-scene"]}"?\]\[data-now="?([1-9])', self.page.styles))
            self.assertEqual(opened, set(range(1, steps + 1)), scene.attrs["data-scene"])

    def test_scenario_table_has_all_fifteen_amounts(self):
        on_page = {node.attrs["data-fig"] for node in self.page.having("data-fig") if scene_of(node) == "S20"}
        parts = {f"part.{row}.{column}" for row in ("infer", "train", "human", "infra", "left") for column in "obc"}
        self.assertLessEqual(parts, on_page)

    def test_no_internal_document_marks(self):
        self.assertEqual(internal_marks(self.page), [])

    def test_no_stray_numbers_or_idle_literals(self):
        self.assertEqual(stray_numbers(self.page), [])

    def test_tiles_and_bars_match_figures(self):
        self.assertEqual(cascade_tiles(), [370, 70, 35, 25])
        self.assertEqual(budget_tiles(), [0, 272, 470, 750, 750, 479])
        self.assertEqual([tiles_of(name) for name in RAMP], [5, 25, 100, 250])
        self.assertEqual(wrong_shapes(self.page), [])

    def test_harness_flow(self):
        self.assertEqual(wrong_flow(self.page), [])

    def test_new_product_trip(self):
        self.assertEqual(wrong_trip(self.page), [])

    def test_copy_rules(self):
        self.assertEqual(wrong_copy(self.page), [])

    def test_particles_after_figures(self):
        self.assertEqual(wrong_particles(self.page), [])

    def test_titles_without_subtitles_and_one_lesson_a_page(self):
        self.assertEqual(broken_story(self.page), [])

    def test_colors(self):
        self.assertEqual(wrong_colors(self.page), [])
        self.assertRegex(self.page.styles, r"(?i)--key:\s*#191a1d")

    def test_reads_nothing_from_outside(self):
        self.assertEqual(outside_reads(self.page), [])
        self.assertLessEqual(len(committed().encode("utf-8")), 1_500_000)

    def test_has_no_personal_paths(self):
        self.assertNotRegex(committed(), r"/(?:Users|home)/")


class FaultInjectionTest(unittest.TestCase):
    """고친 화면을 메모리에서 만들고, 맡은 확인이 잡는지 봅니다."""

    def caught(self, check, pattern, replacement, scene=None, count=1):
        html = committed()
        start = html.index(f'data-scene="{scene}"') if scene else 0
        changed, times = re.subn(pattern, lambda hit: hit.expand(replacement), html[start:], count=count, flags=re.S)
        self.assertEqual(times, count, "바꿀 곳을 찾지 못함")
        return check(Page(html[:start] + changed))

    def test_j01_total_raised_by_ten_thousand_won(self):
        found = self.caught(wrong_figures, r'(data-fig="total\.b">)5,440만 원', r"\g<1>5,441만 원")
        self.assertTrue(any("total.b" in text for text in found), found)

    def test_j02_unbound_percentage(self):
        found = self.caught(stray_numbers, r"(<span data-desc>)", r"\g<1>87% ", scene="S05")
        self.assertEqual([text[:3] for text in found], ["S05"])

    def test_j03_missing_tile(self):
        found = self.caught(wrong_shapes, r'<rect data-tile="" data-state="t2"[^>]*></rect>', "")
        self.assertEqual(found, ["cascade both  t2: 369칸, 계산은 370칸"])

    def test_j05_final_review_removed(self):
        found = self.caught(wrong_flow, r'<div class="flow-box" data-node="final-review".*?</div>', "")
        self.assertTrue(any(text.startswith("차례") for text in found), found)

    def test_j13_sentence_ending_in_titles(self):
        for ending in ("1억 원 안에서 끝냅니다", "1억 원 초과를 막는다"):
            found = self.caught(wrong_copy, r"(<h2[^>]*>).*?</h2>", rf"\g<1>{ending}</h2>", scene="S27")
            self.assertTrue(any("제목의 서술형 종결" in text for text in found), found)

    def test_j14_middle_dot(self):
        found = self.caught(wrong_copy, r"(<span data-desc>[^<]*)", r"\g<1>" + MIDDLE_DOT, scene="S05")
        self.assertTrue(any("가운뎃점" in text for text in found), found)

    def test_j15_yellow_cover(self):
        found = self.caught(wrong_colors, r'(data-scene="S01")', r'\g<1> style="background:#FFD23F"')
        self.assertEqual(found, ["노란색 #FFD23F"])

    def test_j16_yellow_tile(self):
        found = self.caught(wrong_colors, r'<rect (data-tile="" data-state="t2")', r'<rect style="fill:#FFE066" \g<1>')
        self.assertEqual(found, ["노란색 #FFE066"])

    def test_j19_review_given_to_the_builder(self):
        found = self.caught(wrong_flow, r"<b>Gemini Carbon</b>", "<b>Claude Opus 5.6</b>")
        self.assertTrue(any(text.startswith("역할 피드백") for text in found), found)

    def test_j22_record_removed(self):
        found = self.caught(wrong_flow, r'<p class="flow-record".*?</p>', "")
        self.assertTrue(any(text.startswith("차례") for text in found), found)

    def test_waiting_stop_drawn_as_immediate(self):
        found = self.caught(wrong_trip, r'<li class="behind">', "<li>")
        self.assertEqual(len(found), 1, found)

    def test_j25_deleted_chapter_comes_back(self):
        found = self.caught(wrong_copy, r"(<nav[^>]*>)", r'\g<1><a href="#confirm">컨펌</a>')
        self.assertTrue(any("삭제한 챕터" in text for text in found), found)

    def test_j26_source_line_comes_back(self):
        line = '<p class="source" data-source>근거: 모델 아키텍처 설계서 6.2절</p><button>근거 보기</button></section>'
        found = self.caught(internal_marks, "</section>", line, scene="S13")
        self.assertIn("S13 내부 문서 표기: '근거: 모델 아키텍처 설계서 6.2절'", found)
        self.assertIn("두지 않기로 한 자리: 근거 보기", found)

    def test_j28_lesson_removed(self):
        found = self.caught(broken_story, r'<p class="so".*?</p>', "", scene="S12")
        self.assertIn("S12 시사점 0개", found)

    def test_particle_that_does_not_fit(self):
        found = self.caught(wrong_particles, r"(48\.4시간</span>)으로", r"\g<1>로", scene="S18")
        self.assertEqual(found, ["48.4시간로"])

    def test_j31_subtitle_under_the_title(self):
        found = self.caught(broken_story, r"</h2>", "</h2><p>상세 이미지 전수 분석 비용</p>", scene="S07")
        self.assertEqual(found, ["S07 부제목: '상세 이미지 전수 분석 비용'"])

    def test_j32_section_number_in_the_body(self):
        found = self.caught(internal_marks, "(<span data-desc>)", r"\g<1>설계서 5.1절, ", scene="S07")
        self.assertEqual([text[:12] for text in found], ["S07 내부 문서 표기"])

    def test_plain_or_literary_sentence(self):
        for line in ("모델의 실력은 아직 첫날 그대로다.", "비싼 단계부터 줄인다."):
            found = self.caught(wrong_copy, r'(<p class="so"[^>]*>.*?<span>).*?</span></p>', rf"\g<1>{line}</span></p>", scene="S22")
            self.assertTrue(any("평서체" in text for text in found), found)

    def test_sentence_without_its_period(self):
        found = self.caught(broken_story, r"함\.</span></p>", "함</span></p>", scene="S22")
        self.assertEqual([text[:15] for text in found], ["S22 맨 아래 문장의 맺음"])


if __name__ == "__main__":
    unittest.main()
