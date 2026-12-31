#!/usr/bin/env node
// presentation/index.html을 실제 브라우저로 열어 30가지를 확인합니다. 빌드의 코드는 가져다 쓰지 않습니다.
//
//   node scripts/verify_presentation.mjs [--file <경로>] [--only C03,C05] [--shots <폴더>] [--json] [--self-test]
//
// 종료 코드: 모두 통과 0, 하나라도 실패 1, 실행할 수 없음 2
import { execFile } from 'node:child_process';
import fs from 'node:fs';
import { createRequire } from 'node:module';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { promisify } from 'node:util';

const ROOT = fileURLToPath(new URL('..', import.meta.url));
const APP = path.join(ROOT, 'presentation');
const MAX_BYTES = 1_500_000;
/** 넘겨 보는 화면 넷과 세로로 읽는 휴대폰 하나 */
const SIZES = { '1440x780': [1440, 780], '1440x900': [1440, 900], '1280x720': [1280, 720], '1920x1080': [1920, 1080], '390x844': [390, 844] };
const [DESK, , SMALL, LARGE, PHONE] = Object.keys(SIZES);
/** 누를 때만 여는 바깥 링크 둘: 표지의 저장소, 스크립트가 꺼졌을 때 안내하는 웹 버전 */
const REPO = 'https://github.com/ckkim817/category-classifier-architecture';
const WEB = 'https://ckkim817.github.io/category-classifier-architecture/';
const run = promisify(execFile);
const read = (file) => fs.readFileSync(path.join(ROOT, file), 'utf8');

class CannotRun extends Error {}

// ---------------------------------------------------------------- 스펙이 정한 것

/** 장, 스텝 수, 결론인 제목, 그 장에 있어야 하는 핵심 수치 */
const SCENES = [
  ['S01', 1, '대규모 카테고리 분류 모델 설계 과제', ''],
  ['S02', 1, '목차', 'p.budget'],
  ['S03', 2, '구현 모델과 검증 모델 분리, 최종 결정은 사람', ''],
  ['S04', 3, '두 과제의 핵심: {p.budget} 예산 배분과 단계적 배포', 'p.products p.leaves p.budget'],
  ['S05', 3, '상품 {p.products}를 {p.leaves} 카테고리 중 하나로 분류', 'p.per_item p.budget'],
  ['S06', 3, '이슈 1. 카테고리 절반의 상품 비중이 {tail.few_products}에 불과', 'tail.blind_accuracy tail.few_leaves tail.few_leaf_share tail.head_leaves tail.head_products'],
  ['S07', 3, '이슈 2. 상세 이미지 전수 분석 비용만으로 예산 초과', 'detail.vlm detail.gvision p.tiles p.budget'],
  ['S08', 2, '이슈 3. 상품명이 비슷한 본품과 액세서리의 오분류', 'swap.errors swap.leaf_share bench.total'],
  ['S09', 3, '먼저 검토한 방식 5가지와 탈락 사유', 'alt.big_vlm alt.full_list detail.gvision alt.classifier alt.topdown alt.topdown_accuracy alt.flat_recall'],
  ['S10', 3, '해결 방안: 쉬운 상품은 먼저 확정, 어려운 상품만 추가 분석', 'total.b hours.b acc.b total.c acc.c total.o acc.o precision.b route.t2 route.t3 route.t4 route.t5'],
  ['S11', 7, 'T0~T5: {route.t2}는 저비용으로 확정, {entry.t3}만 추가 분석', 'm.t1 m.t1_spare t1.candidates t1.dim t1.few r10.ovis r24.ovis ko.ovis m.t2 m.t2_spare price.t2 floor.t2 count.t2 m.t3 t3.max_tiles t3.banner floor.t3 count.t3 m.ocr m.t4 m.t4_spare t4.candidates t4.quote floor.t4 count.t4 t5.ancestor t5.review count.t5 part.infer.b'],
  ['S12', 2, 'T1 인코더 선정: 공개 벤치마크 1위, 직접 실측에서도 우위', 'm.t1 m.t1_spare mmeb.ovis mmeb.wemm mmeb.openembed mmeb.qwen mmeb.gemma top1.ovis top1.qwen top1.p ko.ovis ko.qwen bench.items bench.leaves pilot.cost'],
  ['S13', 2, 'T2, T3 판정 모델 선정: 다른 단계와 계열이 겹치지 않는 저비용 모델', 'm.t2 m.t2_spare price.t2 price.luna save.t2 cost.clef cost.rerank cost.clef_gap wrong.same'],
  ['S14', 2, 'T4 최종 판정 모델 선정: 24시간 Batch 적용으로 비용 절반', 'm.t4 m.t4_spare save.t4_batch save.t4_sync cost.opus cost.opus_gap price.t4_in price.t4_out price.sonnet_in price.opus_in t4.share'],
  ['S15', 2, 'OCR 모델 선정: 오픈소스 자체 호스팅으로 비용을 6분의 1로 절감', 'm.ocr m.ocr_spare save.ocr_self save.ocr_vendor cost.upstage price.upstage gvision.rate gvision.hours ocr.hours ocr.tiles entry.t4'],
  ['S16', 4, '정확도를 유지하면서 비용을 줄인 결정 4가지', 'detail.vlm detail.chosen save.t4_sync save.t4_batch save.ocr_vendor save.ocr_self save.t2'],
  ['S17', 3, '별도 검색 서버 없이 인메모리 인덱스로 후보 검색', 'vec.mb vec.count vec.p99 vec.server vec.exact bundle.seconds bundle.keep_days'],
  ['S18', 3, '중단돼도 결과 유실 없이 이어서 처리하는 {hours.b} 파이프라인', 'hours.sequential hours.o hours.b hours.c wave.open wave.products wave.count pg.kill_products pg.rate'],
  ['S19', 6, '비용이 급증해도 {p.budget}을 넘지 않는 5단계 서킷 브레이커', 'total.b total.c storm.before storm.after level.warn level.target level.reserve storm.accuracy storm.t4_cap acc.c'],
  ['S20', 3, '1회 전수 처리 총비용, 세 시나리오 모두 {p.budget} 이내', 'total.o total.b total.c part.left.c'],
  ['S21', 4, '{days.b}에 걸쳐 {ramp.S1.share}부터 단계적으로 확대 배포', 'days.prepare.b days.ramp ramp.observe ramp.S0.days ramp.shadow_items ramp.S2.share ramp.S3.share ramp.S4.share'],
  ['S22', 3, '단계별 배포 기준 4가지, 이슈 발생 시 {bundle.seconds} 안에 롤백', 'gate.items gate.floor gate.edit gate.ctr gate.cvr bundle.keep_days'],
  ['S23', 4, '운영 데이터로 모델 성능을 지속적으로 개선하는 방법 3가지', 'acc.b fly.acc_after fly.unanimous fly.majority fly.majority_min fly.burst fly.t3_after fly.t4_after'],
  ['S24', 3, '카테고리 개편 시 영향받은 상품만 재분류', 'tax.leaves tax.products tax.saving tax.affected tax.cap'],
  ['S25', 3, '재학습은 성능 개선 효과와 비용 회수 기간을 함께 고려해 실행', 'roi.max_months roi.breakeven.o roi.breakeven.b roi.breakeven.c roi.cycle.b roi.payback.1m.o roi.payback.1m.b roi.payback.1m.c roi.ops.o roi.ops.b roi.ops.c'],
  ['S26', 3, '1-1 주요 이슈와 해결: 비용, 희소 카테고리, 동시 처리', 'detail.vlm detail.chosen m.ocr keys.same_name keys.same_path t1.few vec.mb storm.before storm.after'],
  ['S27', 3, '1-2 주요 이슈와 해결: 재학습, 카테고리 개편, 등록 지연', 'roi.payback.1m.c roi.max_months roi.breakeven.b tax.leaves tax.saving online.wait online.first online.t3'],
];
/** 스텝 하나가 화면 하나입니다. 처음부터 끝까지의 차례 */
const ROUTE = SCENES.flatMap(([id, steps]) => Array.from({ length: steps }, (_, i) => `${id}/${i + 1}`));
const CHAPTERS = [
  ['harness', '하네스', 'S03'],
  ['problem', '문제 정의', 'S04'],
  ['solution', '해결 아키텍처', 'S10'],
  ['rollout', '배포 로드맵', 'S21'],
  ['lessons', '문제와 해결', 'S26'],
];
const VIZ = [
  'harness-roles', 'harness-flow', 'task-map', 'inputs-to-grid', 'tail-strips', 'tall-page', 'twin-words', 'alternatives', 'error-chain', 'line-overview', 'cascade',
  'compare-encoder', 'compare-judge', 'compare-arbiter', 'compare-ocr', 'ledger-lines', 'server-to-memory', 'wave-gantt', 'budget-frame', 'cost-stack',
  'release-calendar', 'gates', 'flywheel', 'tree-changes', 'payback', 'solved-model', 'solved-roadmap',
];
const ROLES = [
  ['오케스트레이터(총괄)', 'Gemini Neon'],
  ['브레인스토밍 / 스펙 / 리서치', 'Claude Opus 5.6'],
  ['구현 / 산출물 작성', 'Claude Opus 5.6'],
  ['피드백 / 블라인드 리뷰', 'Gemini Carbon'],
  ['최종 의사결정', '사람(발표자)'],
];
/** 워크플로우의 상자와 갈림길. 화면에 놓인 차례이고, fail은 돌아가는 곳까지 봅니다. */
const FLOW = [
  ['issue', '과제 이해 및 이슈 분해', 'Gemini Neon'],
  ['spec', '브레인스토밍, 리서치 및 스펙', 'Claude Opus 5.6'],
  ['spec-review', '독립 블라인드 스펙 리뷰', 'Gemini Carbon'],
  ['fail:spec', '미달 시 수정 루프', ''],
  ['pass', '통과', ''],
  ['build', '구현 및 자동 정량 검증', 'Claude Opus 5.6'],
  ['final-review', '독립 블라인드 최종 리뷰 및 확정', 'Gemini Carbon'],
  ['fail:build', '미달 시 수정 루프', ''],
  ['record', 'Linear', '단일 기록'],
];
/** 한 화면에 보이는 글자의 상한. 공백은 세지 않습니다. */
const MOST_LETTERS = 400;
/** 용어와, 처음 나오는 곳을 찾을 식. 목차는 미리보기라서 세지 않습니다. */
const TERMS = {
  '블라인드 리뷰': /블라인드 리뷰/, 롱테일: /롱테일/, 정밀도: /정밀도/, OCR: /OCR/, Batch: /Batch/, '벡터 DB': /벡터 DB/, 인메모리: /인메모리/, 트랜잭션: /트랜잭션/,
  Shadow: /섀도|Shadow/, Canary: /카나리|Canary/, 플라이휠: /플라이휠/, 증류: /증류/, 택소노미: /택소노미/,
  T0: /T0/, T1: /T1/, T2: /T2/, T3: /T3/, T4: /T4/, T5: /T5/,
};
const TOKENS = {
  key: '#191a1d', paper: '#ffffff', soft: '#f6f6f7', rule: '#e3e7ef', sub: '#545a63', line: '#8a909b', tint: '#dce6f8', t2: '#608bda', t3: '#3565c4', t4: '#17336f',
  stop: '#ea3f49', 'on-key-sub': '#b9bec8', 'on-key-off': '#3a3d45', 'on-key-t': '#5c8ae6', 'on-key-stop': '#f0525c', 'art-1': '#8fa3c8', 'art-2': '#c9d3e6', 'art-3': '#5e6f92', 'art-4': '#eef0f5',
};
const ACCENTS = ['t2', 't3', 't4', 'stop', 'on-key-t', 'on-key-stop'].map((name) => TOKENS[name]);

// 화면에 두지 않는 글자는 이 파일에도 그대로 적지 않습니다.
const LONG_DASH = '\u2014';
const MIDDLE_DOT = '\u00b7';
/** 제목과 이름표의 서술형 종결. 결론은 명사형으로 끝냅니다. */
const ENDING = /(다|요|니까|는가|은가)[.!?]?$|[다요]\. /;
/** 맨 아래 문장의 맺음. '함', '됨', '남음'처럼 ㅁ 받침으로 줄인 문장에는 마침표를 찍고, 명사로 맺으면 찍지 않습니다. */
const closed = (text) => {
  const noun = (word) => (word.charCodeAt(word.length - 1) - 0xac00) % 28 === 16;
  const parts = text.split('. ');
  const last = parts.pop();
  return parts.every(noun) && (last.endsWith('.') ? noun(last.slice(0, -1)) : /[가-힣]$/.test(last) && !/[함됨임음]$/.test(last));
};
const COPY_RULES = [
  // 비유나 문학체, 어색한 번역어 대신 실무에서 쓰는 말로 적습니다.
  ['실무에서 쓰지 않는 표현', /난제|되돌[리림아]|원복|판독|무너[지진졌]|착각|되풀이|실력|첫날|똑똑|[가-힣]*(?:열린다|숨는다|버틴다|막아선|살아난)|악재|차단기|그림자 운행|글자 추출|전 상품|모델 사용료|억지|통째|묶음 처리/],
  ['평서체', /다[.!?]?$|(?:어|아|해|세|예|에)요[.!?]?$|[다요]\. /],
  ['내부 문서 표기', /\d+(?:\.\d+)*\s?절(?!감|반|차)|근거\s*[:：]|(?:설계서|로드맵|계약)\s+\d+\.\d|\b(?:cc|doc)[123]\b|\b[VAD]\d{2,3}\b/],
  ['상투 표현', /(보여|알려|전해|도와)[ ]?(줍|드립)니다|살펴보겠습니다|소개합니다|라고 할 수 있습니다/],
  ['긴 줄표', new RegExp(LONG_DASH)],
  ['가운뎃점', new RegExp(MIDDLE_DOT)],
  ['생성 도구 표기', new RegExp(['Co-Authored' + '-By', 'Generated' + ' with', 'AI' + ' 생성', 'AI' + '-generated', '\u{1f916}'].join('|'), 'iu')],
  ['내부 번호', /CKD-\d|\bCC[123]\b|\b(PG|RB|RT|MT|BK)\d|\bRACI\b|\bZ\d\d\b|\b[VA]\d{2,3}\b|\bleaf\b|\bwave\b|\bbps\b/i],
  ['과장', /혁신적|완벽|최고의|놀라운|획기적/],
  ['설계서와 다른 표현', /1초 롤백|122 ?MB|이중 과금/],
  ['검증 횟수', /반려|왕복|랠리|합격률/],
];

// ---------------------------------------------------------------- 수치를 따로 계산하기

/** 십진 글자를 분수로 다룹니다. */
const frac = (text) => {
  const [, sign, whole, tail = '', power = '0'] = String(text).replaceAll(',', '').trim().match(/^(-?)(\d+)(?:\.(\d+))?(?:e([+-]?\d+))?$/i) ?? raise(`숫자가 아님: ${text}`);
  const shift = Number(power) - tail.length;
  const top = BigInt(`${sign}${whole}${tail}`);
  return shift < 0 ? [top, 10n ** BigInt(-shift)] : [top * 10n ** BigInt(shift), 1n];
};
const raise = (message) => {
  throw new Error(message);
};
const plus = ([a, b], [c, d]) => [a * d + c * b, b * d];
const times = ([a, b], [c, d]) => [a * c, b * d];
const flip = ([a, b]) => (a < 0n ? [-b, -a] : [b, a]);
const near = ([a, b]) => Number((a * 10n ** 15n) / b) / 1e15;
/** 0.5를 올려 자릿수에 맞춘 글자 */
const cut = ([a, b], places) => {
  const n = ((2n * a * 10n ** BigInt(places)) / b + 1n) / 2n;
  const digits = String(n).padStart(places + 1, '0');
  const head = digits.slice(0, digits.length - places).replace(/\B(?=(\d{3})+$)/g, ',');
  return places ? `${head}.${digits.slice(-places)}` : head;
};
const MAN = [10000n, 1n];
const money = (value) => {
  const man = BigInt(cut(times(value, flip(MAN)), 0).replaceAll(',', ''));
  const rest = man % 10000n ? `${cut([man % 10000n, 1n], 0)}만 원` : '';
  if (man < 10000n) return rest || '0만 원';
  return `${man / 10000n}억 ${rest || '원'}`;
};
const show = (value, form) => {
  const [kind, tail = ''] = form.split(/ (.*)/s);
  const unit = tail.replaceAll('_', ' ');
  if (kind === 'name') return value.slice(value.lastIndexOf('/') + 1);
  if (kind === 'months') return value === null ? '회수 불가' : `${cut(value, 0)}개월`;
  if (kind.startsWith('krw')) return money(value);
  if (kind === 'man_count') return `${cut(times(value, flip(MAN)), 0)}만${unit ? ` ${unit}` : ''}`;
  if (kind === 'int') return cut(value, 0) + unit;
  if (kind.startsWith('dec')) return cut(value, Number(kind.slice(3))) + unit;
  if (kind.startsWith('pct')) return `${cut(times(value, [100n, 1n]), Number(kind.slice(3)))}%`;
  return raise(`모르는 형식: ${form}`);
};

function expected() {
  const { figures, literals } = JSON.parse(read('presentation/data/bindings.json'));
  const book = {};
  for (const [name, file] of [['cc1', 'cc1-model-contract'], ['cc2', 'cc2-pipeline-contract'], ['cc3', 'cc3-roadmap-contract']])
    book[name] = JSON.parse(read(`docs/contracts/${file}.json`), (_key, value, { source } = {}) => (typeof value === 'number' ? frac(source) : value));
  const docs = { doc1: read('docs/1-1-model-architecture.md'), doc2: read('docs/1-1-production-pipeline-cost.md'), doc3: read('docs/1-2-evolution-deployment-roadmap.md') };
  const pick = (ref) => {
    const at = ref.indexOf('#/');
    return ref
      .slice(at + 2)
      .split('/')
      .reduce((node, key) => (node && Object.hasOwn(node, key) ? node[key] : raise(`경로가 없음: ${ref}`)), book[ref.slice(0, at)]);
  };
  const part = (doc, title) => {
    const lines = docs[doc].split('\n');
    const from = lines.indexOf(title);
    if (from < 0) raise(`제목이 없음: ${title}`);
    const depth = title.indexOf(' ');
    const size = lines.slice(from + 1).findIndex((line) => new RegExp(`^#{1,${depth}} `).test(line));
    return lines.slice(from + 1, size < 0 ? undefined : from + 1 + size);
  };
  /** 글에서 꺼낸 조각. 이름은 글자 그대로, 나머지는 수로 읽습니다. */
  const extract = (text, pattern, form) => {
    const [, hit] = text.match(new RegExp(pattern)) ?? raise(`맞는 글이 없음: ${pattern}`);
    return form === 'name' ? hit : frac(hit);
  };
  const known = {};
  const valueOf = (id) => {
    if (id in known) return known[id];
    const [source, form] = figures[id] ?? raise(`모르는 수치: ${id}`);
    let value;
    if (source.startsWith('= ')) {
      const words = source.slice(2).split(' ');
      const term = (word) => (/^[\d.]+$/.test(word) ? frac(word) : word.includes('#/') ? pick(word) : valueOf(word));
      const two = { '+': plus, '-': (a, [c, d]) => plus(a, [-c, d]), '*': times, '/': (a, b) => times(a, flip(b)), '^': (a, b) => frac((near(a) ** near(b)).toFixed(15)) };
      const signs = words.filter((_word, i) => i % 2);
      // 곱셈과 덧셈이 섞인 식은 앞에서부터 차례로 셈하면 틀리므로 받지 않습니다.
      if (signs.some((sign) => '+-'.includes(sign)) && signs.some((sign) => '*/^'.includes(sign))) raise(`식이 섞임: ${source}`);
      value = signs.reduce((left, sign, i) => two[sign](left, term(words[i * 2 + 2])), term(words[0]));
    } else if (source.startsWith('doc')) {
      const doc = source.slice(0, 4);
      const [title, pattern] = source.slice(5).split(' ~ ');
      if (pattern) value = extract(part(doc, title).join('\n'), pattern, form);
      else {
        const [heading, first, column] = title.split(' | ');
        const rows = part(doc, heading).filter((line) => line.startsWith('|')).map((line) => line.split('|').slice(1, -1).map((cell) => cell.trim()));
        const hit = rows.filter((row) => row[0].startsWith(first));
        if (hit.length !== 1) raise(`행이 ${hit.length}개: ${source}`);
        const cell = hit[0][/^\d+$/.test(column) ? column - 1 : rows[0].indexOf(column)];
        if (form === 'krw_text') {
          const [, eok = '0', man] = cell.match(/(?:(\d+)억 )?([\d,]+)만 원/);
          value = plus(times(frac(eok), [100000000n, 1n]), times(frac(man), MAN));
        } else value = frac(cell);
      }
    } else if (source.includes(' ~ ')) {
      const [ref, pattern] = source.split(' ~ ');
      value = extract(pick(ref), pattern, form);
      if (form.startsWith('pct')) value = times(value, [1n, 100n]);
    } else value = pick(source);
    if (form === 'krw_from_man') value = times(value, MAN);
    return (known[id] = value);
  };
  const text = Object.fromEntries(Object.entries(figures).map(([id, [, form]]) => [id, show(valueOf(id), form)]));
  const value = Object.fromEntries(Object.keys(figures).map((id) => [id, Array.isArray(known[id]) ? near(known[id]) : known[id]]));
  return { figures, literals, text, value };
}
const fill = (template, text) => template.replace(/\{([\w.]+)\}/g, (_all, id) => text[id] ?? raise(`모르는 수치: ${id}`));
const half = (n) => Math.floor(n + 0.5 + 1e-9);

/** 부록이 정한 칸 수 */
function counts({ value }) {
  const exact = ['route.t2', 'route.t3', 'route.t4', 'route.t5'].map((id) => half(value[id] * 500 * 1e6) / 1e6);
  const cascade = exact.map(Math.floor);
  const spare = 500 - cascade.reduce((a, b) => a + b, 0);
  exact.map((n, i) => [i, n - Math.floor(n)]).sort((a, b) => b[1] - a[1] || a[0] - b[0]).slice(0, spare).forEach(([i]) => (cascade[i] += 1));
  const [base, cons, storm, after] = ['tiles.base', 'tiles.cons', 'tiles.storm', 'tiles.after'].map((id) => half(value[id]));
  return {
    cascade,
    budget: [0, base, cons, storm, storm, after],
    ramp: ['ramp.S1.share', 'ramp.S2.share', 'ramp.S3.share', 'ramp.S4.share'].map((id) => half(value[id] * 500)).concat(500),
    affected: half(value['tax.affected'] * 500),
    chain: [1, 2, 3, 4].map((k) => half(100 * value['alt.topdown_step'] ** k)).concat(half(100 * value['alt.topdown_accuracy'])),
    pieces: half(value['p.tiles']),
  };
}

// ---------------------------------------------------------------- 브라우저 안에서 쓰는 도구

/** 문서가 만들어지기 전에 넣습니다. 움직임이 시작될 때마다 적어 둡니다. */
const RECORD = () => {
  const log = (window.__log = { moves: {}, counts: {} });
  const nameOf = (node) => (node.hasAttribute('data-tile') ? 'data-tile' : (node.getAttribute('class') || node.localName));
  document.addEventListener(
    'transitionrun',
    (event) => {
      const key = `${event.target.closest('[data-scene]')?.dataset.scene ?? ''}|${nameOf(event.target)}|${event.propertyName}`;
      // 칸 수백 개가 한꺼번에 움직이므로 같은 종류는 한 번만 잽니다.
      if (key in log.moves) return;
      log.moves[key] = 0;
      log.moves[key] = event.target.getAnimations().find((move) => move.transitionProperty === event.propertyName)?.effect.getTiming().duration;
    },
    true,
  );
  new MutationObserver((list) => {
    for (const { target } of list) {
      const node = (target.nodeType === 1 ? target : target.parentElement)?.closest('[data-count-up]');
      if (node) (log.counts[node.closest('[data-fig]').dataset.fig] ??= []).push(node.textContent);
    }
  }).observe(document, { subtree: true, childList: true, characterData: true });
};

/** 열린 문서에 넣는 도구 모음 */
const TOOLS = () => {
  const all = (selector, from = document) => [...from.querySelectorAll(selector)];
  const style = (node) => getComputedStyle(node);
  const deck = () => document.documentElement.classList.contains('deck');
  const top = () => document.querySelector('.bar').getBoundingClientRect().bottom;
  const floor = () => {
    const foot = document.querySelector('.foot').getBoundingClientRect();
    return foot.height ? foot.top : innerHeight;
  };
  const here = () => document.querySelector('.scene.here');
  /** 이 화면 폭에서 쓰지 않는 벌인지 */
  const spare = (node) => {
    const pair = node.closest('[data-only], .on-deck, .on-flow, .stage-note, .roles thead');
    return Boolean(pair) && style(pair).display === 'none';
  };
  const words = (from) => {
    const walker = document.createTreeWalker(from, NodeFilter.SHOW_TEXT);
    const list = [];
    while (walker.nextNode()) if (walker.currentNode.data.trim() && !walker.currentNode.parentElement.closest('script, style, symbol')) list.push(walker.currentNode);
    return list;
  };
  const lines = (node) => {
    const range = document.createRange();
    range.selectNodeContents(node);
    return [...range.getClientRects()].filter((box) => box.width > 0.5 && box.height > 0.5);
  };
  const opacity = (node) => {
    let value = 1;
    for (let at = node; at instanceof Element; at = at.parentElement) value *= Number(style(at).opacity);
    return value;
  };
  const seen = (node) => style(node).visibility === 'visible' && opacity(node) > 0.999 && node.getClientRects().length > 0;
  const rgba = (text) => {
    const [r, g, b, a = 1] = (text.match(/[\d.]+/g) ?? [0, 0, 0, 0]).map(Number);
    return { r, g, b, a };
  };
  const solid = (node) => {
    const look = style(node);
    if (look.visibility === 'hidden' || opacity(node) < 0.999) return null;
    if (node instanceof SVGElement) return node instanceof SVGGeometryElement && look.fill !== 'none' && !look.fill.startsWith('url') && rgba(look.fill).a === 1 ? look.fill : null;
    return rgba(look.backgroundColor).a === 1 ? look.backgroundColor : null;
  };
  /** 점 (x, y)에서 글이 맨 위에 보이는지 */
  const clear = (own, x, y) => {
    for (const node of document.elementsFromPoint(x, y)) {
      if (node === own || own.contains(node)) return true;
      if (solid(node)) return false;
    }
    return false;
  };
  const free = document.createElement('style');
  free.textContent = '*{pointer-events:auto!important}';
  document.head.append(free);

  const short = (node, size = 24) => node.data.trim().replace(/\s+/g, ' ').slice(0, size);
  const frame = () => new Promise((done) => requestAnimationFrame(done));
  const sizeOf = (own) => {
    const size = parseFloat(style(own).fontSize);
    if (!(own instanceof SVGElement)) return size;
    const m = own.getScreenCTM();
    return size * Math.sqrt(Math.abs(m.a * m.d - m.b * m.c));
  };

  /** 지금 화면에 다 보이는 글인지. 글마다 다섯 곳을 찍어 다른 것이 덮지 않았는지 봅니다. */
  const readable = (node, [low, high]) => {
    const own = node.parentElement;
    const boxes = lines(node);
    if (!boxes.length || !seen(own)) return false;
    if (boxes.some((box) => box.bottom > high + 1 || box.top < low - 1 || box.left < -1 || box.right > innerWidth + 1)) return false;
    return boxes.every((box) => {
      const [x1, x2, y1, y2] = [box.left + Math.min(2, box.width / 4), box.right - Math.min(2, box.width / 4), box.top + box.height * 0.22, box.bottom - box.height * 0.22];
      const spots = [[(x1 + x2) / 2, (y1 + y2) / 2], [x1, y1], [x2, y1], [x1, y2], [x2, y2]];
      return spots.filter(([x, y]) => clear(own, x, y)).length >= 3;
    });
  };
  const contrast = (nodes, [low, high]) => {
    const light = ({ r, g, b }) => {
      const [x, y, z] = [r, g, b].map((v) => (v / 255 <= 0.04045 ? v / 255 / 12.92 : ((v / 255 + 0.055) / 1.055) ** 2.4));
      return 0.2126 * x + 0.7152 * y + 0.0722 * z;
    };
    const ratio = (a, b) => {
      const [x, y] = [light(rgba(a)), light(rgba(b))].sort((p, q) => q - p);
      return (x + 0.05) / (y + 0.05);
    };
    const bad = [];
    for (const node of nodes) {
      const own = node.parentElement;
      const box = lines(node)[0];
      if (!box || own.closest('[data-decor]') || !seen(own) || box.top < low || box.bottom > high) continue;
      const [x, y] = [box.left + box.width / 2, box.top + box.height / 2];
      if (!clear(own, x, y)) continue;
      const under = document.elementsFromPoint(x, y).filter((item) => !(item instanceof SVGTextContentElement)).map(solid).find(Boolean);
      if (!under) continue;
      const value = ratio(own instanceof SVGElement ? style(own).fill : style(own).color, under);
      if (value < (sizeOf(own) >= 24 ? 3 : 4.5) - 0.005) bad.push(`${own.closest('[data-scene]')?.dataset.scene} "${short(node, 20)}" ${value.toFixed(2)}:1`);
    }
    return bad;
  };
  /** 서로 다른 글이 겹쳐 찍혔는지 */
  const collisions = (nodes) => {
    const boxes = nodes.filter((node) => seen(node.parentElement) && !node.parentElement.closest('[data-decor]')).flatMap((node) => lines(node).map((box) => ({ node, box, trim: box.height * 0.2 })));
    const bad = [];
    boxes.forEach((a, i) =>
      boxes.slice(i + 1).forEach((b) => {
        if (a.node === b.node) return;
        const wide = Math.min(a.box.right, b.box.right) - Math.max(a.box.left, b.box.left);
        const high = Math.min(a.box.bottom - a.trim, b.box.bottom - b.trim) - Math.max(a.box.top + a.trim, b.box.top + b.trim);
        if (wide > 2 && high > 2) bad.push(`"${short(a.node, 14)}"와 "${short(b.node, 14)}"가 겹침`);
      }),
    );
    return bad;
  };
  const loops = () =>
    document.getAnimations().filter((move) => {
      if (move.playState !== 'running' || move.effect.getTiming().iterations !== Infinity) return false;
      const { target } = move.effect;
      const box = target.getBoundingClientRect();
      return style(target).visibility === 'visible' && opacity(target.parentElement) > 0 && box.bottom > 0 && box.top < innerHeight && box.width > 0;
    }).length;
  /** 화면 안의 모든 요소가 멈춰 선 모양. 움직인 뒤와 움직임 없이 바꾼 뒤를 견줄 때 씁니다. */
  const pose = (scene) => {
    const flat = (text) => (text.match(/^(matrix|inset|translate|rotate)/) ? text.match(/-?[\d.e-]+/g).map((n) => Math.round(n * 100) / 100).join() : text);
    const names = ['visibility', 'opacity', 'transform', 'translate', 'clipPath', 'strokeDashoffset', 'fill', 'stroke', 'color', 'backgroundColor', 'backgroundSize'];
    return all('.wrap, .wrap *', scene)
      .filter((node) => !node.matches('.pulse, defs, defs *, symbol, symbol *'))
      .map((node) => {
        const look = style(node);
        return names.map((name) => flat(look[name])).join('/');
      });
  };
  const digest = (rows) => {
    let hash = 7;
    for (const text of rows) for (let i = 0; i < text.length; i += 1) hash = (hash * 31 + text.charCodeAt(i)) | 0;
    return hash;
  };

  /** 그림이 차지하는 자리. 틀 없이 놓은 그림은 안에 든 것의 넓이를 합칩니다. */
  const area = (node) => {
    const boxes = (node.getClientRects().length ? [node] : [...node.children]).filter((item) => item.getClientRects().length && seen(item)).map((item) => item.getBoundingClientRect());
    if (!boxes.length) return null;
    const [left, up, right, down] = [Math.min(...boxes.map((box) => box.left)), Math.min(...boxes.map((box) => box.top)), Math.max(...boxes.map((box) => box.right)), Math.max(...boxes.map((box) => box.bottom))];
    return { name: node.dataset.viz, width: right - left, height: down - up };
  };

  let targets = [];
  let wide = 0;

  window.__v = {
    /** 읽어야 할 글을 모두 모읍니다. */
    arm(scope) {
      const scenes = all('[data-scene]').filter((scene) => !scope || scope.includes(scene.dataset.scene));
      /** 스크립트가 없으면 무대는 마지막 모습 하나뿐입니다. 앞 단계의 설명은 옆의 글에 모두 있습니다. */
      const still = (node) => !document.documentElement.classList.contains('js') && node.closest('[data-at]') && !node.closest('[data-at]').dataset.at.split(' ').includes(node.closest('[data-stage]').dataset.now);
      targets = scenes.flatMap((scene) => words(scene).filter((node) => !spare(node.parentElement) && !still(node.parentElement)).map((node) => ({ node, scene: scene.dataset.scene, seen: false })));
      return targets.length;
    },
    unseen: () => targets.filter((target) => !target.seen).map((target) => `${target.scene} "${short(target.node, 30)}"`),
    where: () => `${here().dataset.scene}/${here().dataset.now}`,
    pose: () => pose(here()),
    /** 넘겨 보는 화면 한 장의 모든 것 */
    async stop({ deep = true } = {}) {
      await frame();
      await frame();
      const scene = here();
      const now = Number(scene.dataset.now);
      const wrap = scene.querySelector('.wrap');
      const room = [top(), floor()];
      const texts = words(scene).filter((node) => !spare(node.parentElement));
      const base = { at: `${scene.dataset.scene}/${now}`, hash: location.hash, pose: digest(pose(scene)), loops: loops(), moving: document.getAnimations().length };
      if (!deep) return base;
      for (const target of targets) if (!target.seen && scene.contains(target.node)) target.seen = readable(target.node, room);

      // 한 화면 수납: 머리글과 아래 막대 사이, 좌우 창 안
      const out = [];
      const skip = 'defs, defs *, symbol, symbol *, .piece *, .peek *, .pulse';
      const shown = all('*', wrap).filter((node) => !node.matches(skip) && node.getClientRects().length && style(node).visibility === 'visible' && opacity(node) > 0);
      const nameOf = (node) => `${node.localName}${node.getAttribute('class') ? `.${node.getAttribute('class').split(' ')[0]}` : ''} "${node.textContent.trim().slice(0, 16)}"`;
      for (const node of shown) {
        const box = node.getBoundingClientRect();
        if (!box.width && !box.height) continue;
        const over = Math.max(room[0] - box.top, box.bottom - room[1], -box.left, box.right - innerWidth);
        if (over > 0.5) out.push(`${nameOf(node)} ${Math.round(over)}px 넘침`);
      }
      const [head, body, close] = ['.top', '.body', '.close'].map((name) => wrap.querySelector(`:scope > ${name}`));
      if (body.scrollHeight > body.clientHeight + 1) out.push(`내용이 자리보다 ${body.scrollHeight - body.clientHeight}px 김`);
      const [low, high] = [head?.getBoundingClientRect().bottom ?? room[0], close?.getBoundingClientRect().top ?? room[1]];
      for (const node of shown.filter((item) => body.contains(item) && item !== body)) {
        const box = node.getBoundingClientRect();
        if (box.height && Math.max(low - box.top, box.bottom - high) > 1) out.push(`${nameOf(node)}이 제목이나 맨 아래 문장 자리로 넘어감`);
      }
      const page = document.documentElement;
      if (page.scrollHeight > innerHeight || page.scrollWidth > innerWidth) out.push('문서가 스크롤됨');
      if (document.querySelector('.bar nav').getBoundingClientRect().right > innerWidth) out.push('챕터 이름이 창을 넘음');

      // 스텝이 여는 것과 닫는 것
      const wrong = [];
      for (const node of all('[data-in], [data-on]', scene)) {
        if (spare(node) || (node.parentElement.closest('[data-off]') ?? null)) continue;
        const want = node.dataset.in ? Number(node.dataset.in) <= now : node.dataset.on.split(' ').includes(String(now));
        const got = style(node).visibility === 'visible' && opacity(node) > 0;
        if (want !== got) wrong.push(`${nameOf(node)} ${want ? '안 보임' : '먼저 보임'}`);
      }
      all('.step', scene).forEach((step, i) => {
        if ((i + 1 === now) !== (style(step).visibility === 'visible')) wrong.push(`${i + 1}번째 설명의 보임이 다름`);
      });
      const marks = all('.marks i').map((node) => node.className === 'on');
      const links = all('.bar nav a[aria-current="true"]').map((node) => node.hash.slice(1));
      const chapter = scene.closest('[data-chapter]')?.id;
      if (links.join() !== (chapter ?? '')) wrong.push(`챕터 표시 ${links.join() || '없음'}`);
      if (Number(scene.dataset.steps) > 1 ? marks.length !== Number(scene.dataset.steps) || marks.indexOf(true) !== now - 1 : marks.length) wrong.push('스텝 점이 다름');
      const number = all('.scene').indexOf(scene) + 1;
      if (document.querySelector('.pager').textContent.trim() !== `${String(number).padStart(2, '0')} / ${all('.scene').length}`) wrong.push('쪽 번호가 다름');

      return {
        ...base,
        out,
        wrong,
        collide: collisions(texts),
        contrast: contrast(texts, room),
        type: texts.filter((node) => seen(node.parentElement)).map((node) => ({ text: short(node), size: Math.round(sizeOf(node.parentElement) * 100) / 100, desc: Boolean(node.parentElement.closest('[data-desc]:not(.note)')), decor: Boolean(node.parentElement.closest('[data-decor]')) })),
        viz: all('[data-viz]', scene).map(area).filter(Boolean),
        letters: texts.filter((node) => seen(node.parentElement) && !node.parentElement.closest('[data-decor]')).reduce((sum, node) => sum + node.data.replace(/\s+/g, '').length, 0),
        stage: scene.querySelector('[data-stage]') ? __v.stage(scene.dataset.scene, now) : null,
      };
    },
    /** 세로로 읽는 화면의 멈춤 자리: 반 화면마다 한 번, 고정 무대의 단계마다 한 번 */
    plan(scope) {
      __v.arm(scope);
      const scenes = all('[data-scene]').filter((scene) => !scope || scope.includes(scene.dataset.scene));
      const start = scenes[0].getBoundingClientRect().top + scrollY - top();
      const end = scenes.at(-1).getBoundingClientRect().bottom + scrollY - floor();
      const stops = [];
      for (let y = Math.max(0, start); y < end; y += (floor() - top()) / 2) stops.push(y);
      stops.push(Math.max(0, end));
      for (const scene of scenes) {
        if (!scene.querySelector('.stage')) continue;
        all('.step', scene).forEach((step) => stops.push(__v.seat(step)));
        // 무대가 화면의 절반을 가리는 동안에는 더 잘게 멈춥니다.
        const box = scene.getBoundingClientRect();
        for (let y = box.top; y < box.bottom; y += 150) stops.push(Math.min(end, y + scrollY));
      }
      return stops.map(Math.round).sort((a, b) => a - b);
    },
    /** 단계 글과 무대가 함께 보이는 자리 */
    seat(step) {
      const stage = step.closest('.sticky').querySelector('.stage').getBoundingClientRect();
      return step.getBoundingClientRect().top + scrollY - top() - stage.height;
    },
    go(y) {
      scrollTo({ top: y, behavior: 'instant' });
    },
    /** 움직임이 모두 끝날 때까지 기다립니다. */
    settle(limit = 5000) {
      const start = performance.now();
      const state = () => {
        const busy = document.getAnimations().filter((move) => ['running', 'pending'].includes(move.playState) && move.effect.getTiming().iterations !== Infinity).length;
        return `${busy}|${all('[data-count-up]').map((node) => node.textContent)}|${scrollY}`;
      };
      return new Promise((done) => {
        let [last, same] = ['', 0];
        const tick = () => {
          const now = state();
          same = now === last && now.startsWith('0|') ? same + 1 : 0;
          last = now;
          if (same >= 5 || performance.now() - start > limit) done(performance.now() - start <= limit);
          else requestAnimationFrame(tick);
        };
        tick();
      });
    },
    /** 지금 온전히 보이는 글에 표시를 합니다. */
    look() {
      wide = Math.max(wide, document.documentElement.scrollWidth - document.documentElement.clientWidth);
      const room = [top(), floor()];
      const cut = [];
      for (const target of targets) {
        if (target.seen) continue;
        const boxes = lines(target.node);
        if (boxes.some((box) => box.left < -1 || box.right > innerWidth + 1)) cut.push(`${target.scene} ${short(target.node)}`);
        else target.seen = readable(target.node, room);
      }
      return { wide, cut, loops: loops(), contrast: contrast(targets.map((target) => target.node), room) };
    },
    /** 세로로 읽는 화면 전체의 글자 크기, 겹침, 그림 */
    sheet() {
      const texts = all('[data-scene]').flatMap(words).filter((node) => !spare(node.parentElement));
      return {
        collide: all('[data-scene]').flatMap((scene) => collisions(words(scene).filter((node) => !spare(node.parentElement))).map((text) => `${scene.dataset.scene} ${text}`)),
        type: texts.map((node) => ({ text: `${node.parentElement.closest('[data-scene]').dataset.scene} ${short(node)}`, size: Math.round(sizeOf(node.parentElement) * 100) / 100, desc: Boolean(node.parentElement.closest('[data-desc]:not(.note)')), decor: Boolean(node.parentElement.closest('[data-decor]')) })),
        viz: all('[data-viz]').map(area).filter(Boolean),
      };
    },
    /** 고정 무대의 지금 모양 */
    stage(id, n) {
      const scene = document.querySelector(`[data-scene="${id}"]`);
      const svg = scene.querySelector('[data-stage]');
      const step = scene.querySelector(`.step[data-step="${n}"]`);
      const stage = scene.querySelector('.stage').getBoundingClientRect();
      const range = document.createRange();
      range.selectNodeContents(step);
      const text = range.getBoundingClientRect();
      const tiles = all('[data-tile]', svg);
      const states = {};
      for (const tile of tiles) states[tile.dataset.state] = (states[tile.dataset.state] ?? 0) + 1;
      const boxes = tiles.map((tile) => tile.getBoundingClientRect());
      const spots = new Set(boxes.map((box) => `${Math.round(box.x * 2)},${Math.round(box.y * 2)}`));
      return {
        now: Number(svg.dataset.now),
        inside: stage.top >= top() - 1 && stage.bottom <= floor() + 1 && boxes.every((box) => box.top >= top() - 1 && box.bottom <= stage.bottom + 1),
        overlap: Math.max(0, Math.min(stage.right, text.right) - Math.max(stage.left, text.left)) * Math.max(0, Math.min(stage.bottom, text.bottom) - Math.max(stage.top, text.top)),
        states,
        spots: spots.size,
        labels: all('[data-at]', svg).every((label) => (Number(style(label).opacity) === 1) === label.dataset.at.split(' ').includes(String(n))),
        current: all('.step.now', scene).map((item) => Number(item.dataset.step)),
      };
    },
    /** 화면에 칠해진 색. 어디에 쓰였는지도 함께 적습니다. */
    paints() {
      const found = {};
      const note = (value, where) => (found[value] ??= new Set()).add(where);
      for (const node of all('body, body *')) {
        if (['SCRIPT', 'STYLE'].includes(node.tagName)) continue;
        const look = style(node);
        const [scene, tag] = [node.closest('[data-scene]')?.dataset.scene ?? '바깥', node.localName];
        if (node instanceof SVGElement) {
          if (node.closest('text') || node instanceof SVGGeometryElement) {
            note(look.fill, `${node.closest('text') ? 'text' : 'shape'} ${scene}`);
            if (look.stroke !== 'none') note(look.stroke, `shape ${scene}`);
          }
          continue;
        }
        if ([...node.childNodes].some((child) => child.nodeType === 3 && child.data.trim())) note(look.color, `text ${scene} ${tag}`);
        note(look.backgroundColor, `box ${scene} ${tag}`);
        for (const side of ['Top', 'Right', 'Bottom', 'Left']) if (parseFloat(look[`border${side}Width`])) note(look[`border${side}Color`], `edge ${scene} ${tag}`);
        for (const pseudo of ['::before', '::after']) {
          const extra = getComputedStyle(node, pseudo);
          if (extra.content !== 'none' && rgba(extra.backgroundColor).a) note(extra.backgroundColor, `box ${scene} ${tag}${pseudo}`);
        }
      }
      return Object.fromEntries(Object.entries(found).map(([value, where]) => [value, [...where].slice(0, 3)]));
    },
    deck,
  };
};

/** 파일에 든 글과 도형을 읽습니다. 화면 폭과 상관없이 두 벌을 모두 봅니다. */
const CONTENT = () => {
  const all = (selector, from = document) => [...from.querySelectorAll(selector)];
  const tidy = (text) => text.replace(/\s+/g, ' ').trim();
  const homes = 'p, li, h1, h2, h3, dt, dd, th, td, text, a, button, summary, div, title';
  const sceneOf = (node) => node.closest('[data-scene]')?.dataset.scene ?? 'frame';
  const units = new Map();
  const walker = document.createTreeWalker(document.documentElement, NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) {
    const node = walker.currentNode;
    const own = node.parentElement;
    if (!node.data.trim() || own.closest('script, style, [data-pager]')) continue;
    const home = own.closest(homes) ?? own;
    const unit = units.get(home) ?? { scene: sceneOf(own), tag: home.localName, text: '', bare: '' };
    unit.text += node.data;
    unit.bare += own.closest('[data-fig]') ? '\u25a2' : node.data;
    units.set(home, unit);
  }
  // 같은 글 묶음 안에서도 요소가 다르면 사이를 띄웁니다.
  const loose = all('[data-desc], li > b, li > span').map((node) => ({ scene: sceneOf(node), tag: 'part', text: tidy(node.textContent), bare: '' }));
  const attrs = all('*').flatMap((node) => ['aria-label', 'alt', 'title', 'content'].filter((name) => node.hasAttribute(name) && !['viewport', 'theme-color'].includes(node.getAttribute('name'))).map((name) => ({ scene: sceneOf(node), name, text: tidy(node.getAttribute(name)) })));
  const lane = (node) => node.closest('[data-only]')?.dataset.only ?? 'both';
  const subpaths = (node) => (node.getAttribute('d')?.match(/M/g) ?? []).length;
  const size = (node, name) => Number(node.getAttribute(name));
  const kinds = [['.bar nav a[href^="#"]', 'chapter'], ['.agenda a[href^="#"]', 'agenda'], ['.menu', 'menu'], ['.turn .prev, .turn .next', 'turn'], ['[data-scene="S01"] .repo', 'repo'], ['noscript .preview a', 'web']];
  return {
    units: [...units.values()].map((unit) => ({ ...unit, text: tidy(unit.text), bare: tidy(unit.bare) })),
    loose,
    heads: all('h1, h2, h3, th, b, .sub-title, .chart-name, .name, .flow-name, .task-name, .case i, .models dt, nav a').map((node) => ({ scene: sceneOf(node), text: tidy(node.textContent) })),
    attrs,
    title: document.title,
    figs: all('[data-fig]').map((node) => ({ id: node.dataset.fig, text: tidy(node.textContent), scene: sceneOf(node), viz: node.closest('[data-viz]')?.dataset.viz, only: lane(node) })),
    scenes: all('[data-scene]').map((scene) => ({
      id: scene.dataset.scene,
      layout: scene.dataset.layout,
      steps: Number(scene.dataset.steps),
      chapter: scene.closest('[data-chapter]')?.id ?? '',
      title: tidy(scene.querySelector('h1, h2').textContent),
      heads: all('h1, h2', scene).length,
      // 제목 옆에 붙은 글과, 내용의 첫머리나 가운데에 놓인 문장. 둘 다 없어야 합니다.
      under: [...all('.top > :not(h1, h2)', scene), ...all('.body > p, .body > .lead', scene).filter((node) => node === node.parentElement.firstElementChild)].map((node) => tidy(node.textContent)),
      inside: all('.body p, .body li, .body span', scene).filter((node) => /[가-힣]\.$/.test(tidy(node.textContent))).map((node) => tidy(node.textContent)),
      says: all('[data-say]', scene).map((node) => [tidy(node.textContent), node.dataset.on.split(' ').map(Number), Boolean(node.closest('.body + .close'))]),
      lessons: all('[data-so]', scene).map((node) => [tidy(node.textContent), Number(node.dataset.in)]),
      opens: [...new Set(all('[data-in], [data-on], .step', scene).flatMap((node) => (node.dataset.in ?? node.dataset.on ?? node.dataset.step).split(' ').map(Number)))],
      text: tidy(words(scene)),
      hidden: all('details, [hidden], dialog, [role="tabpanel"], [role="dialog"]', scene).length,
    })),
    nav: all('.bar nav a').map((node) => [node.hash.slice(1), tidy(node.textContent)]),
    agenda: all('.agenda a').map((node) => node.hash.slice(1)),
    terms: all('dfn').map((node) => ({ term: node.dataset.term, scene: sceneOf(node) })),
    descs: all('[data-scene] [data-desc]').map((node) => tidy(node.textContent)),
    viz: all('[data-viz]').map((node) => ({ name: node.dataset.viz, role: node.getAttribute('role'), label: node.getAttribute('aria-label') ?? '' })),
    roles: all('tr[data-role]').map((row) => [...row.children].map((cell) => tidy(cell.textContent))),
    flow: all('[data-node], [data-branch]').map((node) => [node.dataset.node ?? (node.dataset.to ? `${node.dataset.branch}:${node.dataset.to}` : node.dataset.branch), tidy(node.textContent), all('path', node).some((path) => path.classList.contains('s-stop'))]),
    tiles: all('[data-tile]').map((node) => ({
      viz: node.closest('[data-viz]').dataset.viz,
      group: node.closest('[data-ramp]')?.dataset.ramp ?? node.closest('[data-door]')?.dataset.door ?? '',
      state: node.dataset.state,
      count: node.localName === 'path' ? (node.getAttribute('d').match(/h0(?![.\d])/g) ?? node.getAttribute('d').match(/M/g)).length : 1,
      said: node.dataset.count ? Number(node.dataset.count) : 1,
    })),
    stages: all('[data-stage]').map((node) => ({ name: node.dataset.stage, fills: node.dataset.fills, counts: node.dataset.counts })),
    cells: all('[data-cell]').map((node) => [node.querySelector('[data-fig]').dataset.fig, node.dataset.cell]),
    pieces: all('[data-piece]').length,
    cuts: all('[data-cut]').length,
    days: all('[data-days]').map((node) => ({ only: lane(node), said: Number(node.dataset.days), count: subpaths(node) })),
    bars: all('[data-bar]').map((node) => ({ id: node.dataset.bar, of: node.dataset.barOf, viz: node.closest('[data-viz]')?.dataset.viz ?? sceneOf(node), only: lane(node), size: size(node, node.dataset.axis === 'y' ? 'height' : 'width') })),
    clicks: all('a[href], button, summary, input, select, textarea, [onclick], [role="button"], [role="tab"], [role="radio"], [role="link"], [contenteditable], [tabindex]').map((node) => kinds.find(([selector]) => node.matches(selector))?.[1] ?? `그 밖: ${node.localName} ${tidy(node.textContent).slice(0, 20)}`),
    cards: all('[data-scene] *').filter((node) => node.children.length === 3 && [...node.children].every((child) => child.querySelector(':scope > svg')?.getBoundingClientRect().width < 120 && child.textContent.trim())).map((node) => node.className),
    gradients: all('linearGradient, radialGradient').length,
  };
  function words(scene) {
    const list = document.createTreeWalker(scene, NodeFilter.SHOW_TEXT);
    let text = '';
    while (list.nextNode()) if (list.currentNode.parentElement.closest('[data-only]')?.dataset.only !== 'narrow') text += list.currentNode.data;
    return text;
  }
};

// ---------------------------------------------------------------- 실행 환경

function playwright() {
  const need = createRequire(path.join(APP, 'package.json'));
  try {
    const { chromium } = need('playwright');
    const { AxeBuilder } = need('@axe-core/playwright');
    return { chromium, AxeBuilder };
  } catch {
    throw new CannotRun('Playwright가 없습니다. 먼저 실행하세요: cd presentation && npm ci && npx playwright install chromium');
  }
}

/** 화면은 한 번에 몇 개만 엽니다. 기기가 밀리면 움직임의 시간을 잴 수 없기 때문입니다. */
const gate = { free: Math.min(10, Math.max(4, os.availableParallelism() - 2)), line: [] };
const enter = () => (gate.free > 0 ? void (gate.free -= 1) : new Promise((go) => gate.line.push(go)));
const leave = () => (gate.line.length ? gate.line.shift()() : void (gate.free += 1));

/** 나눠서 동시에 도는 구간. 이어서 넘기는 일은 tour가 한 번에 확인합니다. */
const PARTS = [['S01', 'S10'], ['S11', 'S15'], ['S16', 'S20'], ['S21', 'S27']].map(([from, to]) => SCENES.map(([id]) => id).filter((id) => id >= from && id <= to));

/** 파일 하나를 여러 화면으로 열고, 같은 값을 두 번 재지 않게 담아 둡니다. */
class Env {
  constructor({ file, browser, AxeBuilder, sizes = Object.keys(SIZES), scope = null, committed = false }) {
    Object.assign(this, { file, browser, AxeBuilder, sizes, scope, committed });
    this.kept = new Map();
    this.html = fs.readFileSync(file, 'utf8');
    this.folder = fs.mkdtempSync(path.join(os.tmpdir(), 'presentation-alone-'));
    this.url = pathToFileURL(path.join(this.folder, 'index.html')).href;
    fs.writeFileSync(path.join(this.folder, 'index.html'), this.html);
    this.answer = expected();
    this.decks = sizes.filter((size) => size !== PHONE);
    this.route = scope ? ROUTE.filter((at) => scope.includes(at.slice(0, 3))) : ROUTE;
  }
  once(key, make) {
    if (!this.kept.has(key)) this.kept.set(key, make());
    return this.kept.get(key);
  }
  /** 모드: move(보통), calm(움직임 줄임), bare(스크립트 끔) */
  async open(size, mode, { hash = '', slow = false, fast = false } = {}) {
    const [width, height] = SIZES[size];
    const context = await this.browser.newContext({ viewport: { width, height }, reducedMotion: mode === 'calm' ? 'reduce' : 'no-preference', javaScriptEnabled: mode !== 'bare' });
    const log = { errors: [], outside: [] };
    // 바깥 주소는 부르지 못하게 막고 적어 둡니다.
    await context.route(/^(?!file:|data:|blob:|about:)/, (route) => {
      log.outside.push(route.request().url());
      return route.abort();
    });
    const page = await context.newPage();
    page.on('console', (message) => message.type() === 'error' && log.errors.push(message.text()));
    page.on('pageerror', (error) => log.errors.push(String(error)));
    if (mode === 'move' && !slow) await page.addInitScript(RECORD);
    const cdp = await context.newCDPSession(page);
    if (slow) await cdp.send('Emulation.setCPUThrottlingRate', { rate: 4 });
    if (fast) {
      await cdp.send('Animation.enable');
      await cdp.send('Animation.setPlaybackRate', { playbackRate: 3 });
    }
    await page.goto(this.url + hash);
    await page.evaluate(() => document.fonts.ready.then(() => true));
    await page.evaluate(TOOLS);
    return { page, log, cdp, close: () => context.close() };
  }
  async with(size, mode, work, options) {
    await enter();
    let tab;
    try {
      tab = await this.open(size, mode, options);
      return await work(tab.page, tab);
    } finally {
      await tab?.close();
      leave();
    }
  }
  content() {
    return this.once('content', () => this.with(DESK, 'bare', (page) => page.evaluate(CONTENT)));
  }
  /** 오른쪽 화살표만으로 처음부터 끝까지. 멈출 때마다 화면에 보이는 것을 모두 잽니다. */
  tour(size) {
    return this.once(`tour ${size}`, () =>
      this.with(
        size,
        'calm',
        async (page, { log }) => {
          const total = await page.evaluate((scope) => __v.arm(scope), this.scope);
          const stops = [];
          while (stops.length < this.route.length + 6) {
            const stop = await page.evaluate(() => __v.stop());
            if (stop.at === stops.at(-1)?.at || (this.scope && !this.scope.includes(stop.at.slice(0, 3)))) break;
            stops.push(stop);
            await page.keyboard.press('ArrowRight');
          }
          return { total, stops, unseen: await page.evaluate(() => __v.unseen()), log };
        },
        { hash: this.scope ? `#${this.scope[0].toLowerCase()}` : '' },
      ),
    );
  }
  /** 보통 화면을 구간마다 나눠 넘기며, 움직임이 끝난 모습과 돌았던 움직임을 적습니다. */
  parade() {
    return this.once('parade', async () => {
      const parts = PARTS.map((part) => part.filter((id) => !this.scope || this.scope.includes(id))).filter((part) => part.length);
      const runs = await Promise.all(
        parts.map((part) =>
          this.with(
            DESK,
            'move',
            async (page) => {
              const stops = [];
              const stuck = [];
              const route = ROUTE.filter((at) => part.includes(at.slice(0, 3)));
              for (let i = 0; i < route.length; i += 1) {
                if (i) await page.keyboard.press('ArrowRight');
                if (!(await page.evaluate(() => __v.settle()))) stuck.push(route[i]);
                stops.push(await page.evaluate(() => __v.stop({ deep: false })));
              }
              return { stops, stuck, log: await page.evaluate(() => window.__log), lag: await page.evaluate(() => Math.max(...[...document.querySelectorAll('[data-stage] [data-tile]')].map((tile) => parseFloat(getComputedStyle(tile).transitionDelay)))) };
            },
            { hash: `#${part[0].toLowerCase()}`, fast: true },
          ),
        ),
      );
      return {
        stops: runs.flatMap((one) => one.stops),
        stuck: runs.flatMap((one) => one.stuck),
        lag: Math.max(...runs.map((one) => one.lag)),
        moves: Object.assign({}, ...runs.map((one) => one.log.moves)),
        counts: Object.fromEntries(['total.b'].map((id) => [id, runs.flatMap((one) => one.log.counts[id] ?? [])])),
      };
    });
  }
  /** 세로로 읽는 화면을 한 번도 누르지 않고 끝까지 내립니다. */
  walk(size, mode) {
    return this.once(`walk ${size} ${mode}`, async () => {
      const parts = PARTS.map((part) => part.filter((id) => !this.scope || this.scope.includes(id))).filter((part) => part.length);
      const runs = await Promise.all(
        parts.map((part) =>
          this.with(
            size,
            mode,
            async (page) => {
              const result = { wide: 0, cut: [], loops: 0, stuck: [], contrast: [] };
              if (mode !== 'bare') await page.evaluate(() => __v.settle());
              for (const y of await page.evaluate((scope) => __v.plan(scope), part)) {
                await page.evaluate((to) => __v.go(to), y);
                if (mode === 'bare') await page.waitForTimeout(30);
                else if (!(await page.evaluate(() => __v.settle()))) result.stuck.push(y);
                const now = await page.evaluate(() => __v.look());
                result.wide = Math.max(result.wide, now.wide);
                result.loops = Math.max(result.loops, now.loops);
                result.cut.push(...now.cut);
                result.contrast.push(...now.contrast);
              }
              return { ...result, unseen: await page.evaluate(() => __v.unseen()) };
            },
            { fast: mode === 'move' },
          ),
        ),
      );
      const join = (name) => [...new Set(runs.flatMap((one) => one[name]))];
      return { wide: Math.max(...runs.map((one) => one.wide)), loops: Math.max(...runs.map((one) => one.loops)), cut: join('cut'), stuck: join('stuck'), contrast: join('contrast'), unseen: join('unseen') };
    });
  }
  dispose() {
    fs.rmSync(this.folder, { recursive: true, force: true });
  }
}

/**
 * 총비용이 오르는 800ms 안에 S10을 떠났다가 돌아오기를 되풀이합니다. 어느 길로 돌아와도 총비용이 그대로여야 합니다.
 * 오르는 도중의 글자를 본 바로 그 순간에 움직이므로, 기기가 느려도 같은 자리를 시험합니다.
 */
const reenter = (env, way) =>
  env.with(
    DESK,
    'move',
    async (page) => {
      const { early, left, ends } = await page.evaluate(async (by) => {
        const number = document.querySelector('[data-scene="S10"] [data-count-up]');
        const goal = number.textContent;
        const frame = () => new Promise(requestAnimationFrame);
        const rest = (ms) => new Promise((done) => setTimeout(done, ms));
        const key = (name) => document.body.dispatchEvent(new KeyboardEvent('keydown', { key: name, bubbles: true, cancelable: true }));
        const tab = (id) => document.querySelector(`.bar nav a[href="#${id}"]`).click();
        const enter = by === '방향키로' ? () => key('ArrowRight') : () => (tab('solution'), tab('solution'));
        const leave = by === '방향키로' ? () => key('ArrowLeft') : () => tab('problem');
        const read = () => [...document.querySelectorAll('[data-scene="S10"] [data-fig="total.b"]')].map((node) => node.textContent);
        const out = { early: 0, left: [], ends: [] };
        while (by === '방향키로' && __v.where() !== 'S09/3') key('ArrowRight');
        enter();
        for (let round = 0; round < 5; round += 1) {
          for (let i = 0; i < 60 && number.textContent === goal; i += 1) await frame();
          for (const since = performance.now(); performance.now() - since < round * 60; ) await frame();
          if (number.textContent === goal) out.early += 1;
          leave();
          out.left.push(...read());
          await frame();
          enter();
        }
        for (let i = 0; i < 300 && number.hasAttribute('style'); i += 1) await frame();
        await rest(300);
        out.ends.push(...read());
        key('ArrowRight');
        key('ArrowRight');
        await rest(100);
        out.ends.push(...read());
        return out;
      }, way);
      const goal = env.answer.text['total.b'];
      const bad = [];
      if (early) bad.push(`S10 ${way} ${early}번은 숫자가 오르는 도중에 떠나지 못함`);
      for (const [when, texts] of [['떠난 뒤', left], ['다시 들어온 뒤', ends]]) {
        const wrong = [...new Set(texts.filter((text) => text !== goal))];
        if (wrong.length || !texts.length) bad.push(`S10 ${way} ${when} 총비용이 ${list(wrong) || '없음'}, 계산은 ${goal}`);
      }
      return bad;
    },
    { hash: way === '방향키로' ? '#s09' : '' },
  );

const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const list = (items, most = 4) => items.slice(0, most).join(', ') + (items.length > most ? ` 외 ${items.length - most}건` : '');
const each = async (sizes, work) => (await Promise.all(sizes.map(async (size) => (await work(size)).map((text) => `${size} ${text}`)))).flat();
const styles = (html) => [...html.matchAll(/<style[^>]*>([\s\S]*?)<\/style>/g)].map((hit) => hit[1].replace(/url\(\s*["']?data:[^)]*\)/g, 'url(data)')).join('\n');
/** 넘겨 보는 화면의 멈춤마다 같은 이름의 문제를 모읍니다. */
const gather = (env, name) => each(env.decks, async (size) => (await env.tour(size)).stops.flatMap((stop) => stop[name].map((text) => `${stop.at} ${text}`)));

/** 글에서 수치와 허용한 글자를 지우고 남는 숫자를 찾습니다. */
function strays(answer, content) {
  const used = new Set();
  const allowed = answer.literals.map(({ text }) => text).sort((a, b) => b.length - a.length);
  const inScene = {};
  for (const { id, scene } of content.figs) (inScene[scene] ??= new Set()).add(answer.text[id]);
  const wash = (text, extra = []) => {
    let left = text;
    for (const word of [...extra, ...allowed]) {
      if (!left.includes(word)) continue;
      if (allowed.includes(word)) used.add(word);
      left = left.replaceAll(word, ' ');
    }
    return left;
  };
  const found = [];
  for (const { scene, text, bare } of content.units) if (/\d/.test(wash(bare))) found.push(`${scene} "${text.slice(0, 40)}"`);
  for (const { scene, name, text } of content.attrs) {
    const extra = [...(inScene[scene] ?? [])].sort((a, b) => b.length - a.length);
    if (/\d/.test(wash(text, extra))) found.push(`${scene} ${name}="${text.slice(0, 40)}"`);
  }
  return { found, idle: allowed.filter((word) => !used.has(word)) };
}

/** 색 글자를 #rrggbb로 맞춥니다. 비쳐 보이는 색은 바탕색만 봅니다. */
const hex = (text) => {
  if (text.startsWith('#')) {
    const short = text.slice(1).toLowerCase();
    const digits = short.length < 6 ? [...short].map((d) => d + d).join('') : short;
    return digits.slice(6) === '00' ? null : `#${digits.slice(0, 6)}`;
  }
  const numbers = text.match(/[\d.]+/g).map(Number);
  if (numbers.length > 3 && numbers[3] === 0) return null;
  return `#${numbers.slice(0, 3).map((n) => Math.round(n).toString(16).padStart(2, '0')).join('')}`;
};
const hue = (color) => {
  const [r, g, b] = [1, 3, 5].map((at) => parseInt(color.slice(at, at + 2), 16) / 255);
  const [top, low] = [Math.max(r, g, b), Math.min(r, g, b)];
  const light = (top + low) / 2;
  const gap = top - low;
  const depth = gap ? gap / (1 - Math.abs(2 * light - 1)) : 0;
  const turn = !gap ? 0 : top === r ? ((g - b) / gap + 6) % 6 : top === g ? (b - r) / gap + 2 : (r - g) / gap + 4;
  return { h: turn * 60, s: depth, l: light };
};
const banned = (color) => {
  const { h, s, l } = hue(color);
  if (h >= 40 && h <= 70 && s >= 0.35 && l >= 0.4) return '노란색';
  if (h >= 255 && h <= 320 && s >= 0.25) return '보라색';
  return null;
};

// ---------------------------------------------------------------- 검사 30개

const CHECKS = {
  C01: ['단일 파일', async (env) => {
    const bad = [];
    const bytes = Buffer.byteLength(env.html);
    if (bytes > MAX_BYTES) bad.push(`${bytes}바이트로 상한을 넘음`);
    const code = [...env.html.matchAll(/<script[^>]*>([\s\S]*?)<\/script>/g)].map((hit) => hit[1]).join('\n');
    const markup = env.html.replace(/(<script[^>]*>)[\s\S]*?(<\/script>)/g, '$1$2').replace(/(<style[^>]*>)[\s\S]*?(<\/style>)/g, '$1$2')
      .replace(/<a\b[^>]*>/g, (tag) => [REPO, WEB].reduce((left, url) => left.replace(` href="${url}" target="_blank" rel="noopener noreferrer"`, ''), tag));
    for (const [, name, value] of markup.matchAll(/\s(src|href|srcset|poster|data|action)="([^"]*)"/g)) if (!/^(#|data:)/.test(value)) bad.push(`${name}="${value}"`);
    const css = env.html.match(/<style[^>]*>[\s\S]*?<\/style>/g)?.join('\n') ?? '';
    for (const [, value] of css.matchAll(/url\(\s*["']?([^"')]{0,60})/g)) if (!/^(data:|#)/.test(value)) bad.push(`url(${value})`);
    if (/@import/.test(css)) bad.push('@import');
    for (const call of ['fetch(', 'import(', 'XMLHttpRequest', 'WebSocket', 'EventSource', 'sendBeacon', 'importScripts']) if (code.includes(call)) bad.push(`스크립트의 ${call}`);
    return bad;
  }],

  C02: ['재현 빌드', async (env) => {
    if (!env.committed) return null;
    const out = fs.mkdtempSync(path.join(os.tmpdir(), 'presentation-again-'));
    try {
      await run(process.execPath, [path.join(APP, 'scripts/build.mjs'), '--out', out]);
      return fs.readFileSync(path.join(out, 'index.html')).equals(fs.readFileSync(env.file)) ? [] : ['다시 빌드한 파일과 바이트가 다름'];
    } catch (error) {
      return [`빌드 실패: ${error.stderr ?? error.message}`];
    } finally {
      fs.rmSync(out, { recursive: true, force: true });
    }
  }],

  C03: ['수치', async (env) => {
    const { answer } = env;
    const content = await env.content();
    const bad = [];
    for (const { id, text, scene } of content.figs) if (answer.text[id] !== text) bad.push(`${scene} ${id}: "${text}", 계산은 "${answer.text[id] ?? '없음'}"`);
    const used = new Set(content.figs.map(({ id }) => id));
    for (const id of Object.keys(answer.figures)) if (!used.has(id)) bad.push(`쓰이지 않음: ${id}`);
    if (!same(content.scenes.map(({ id, steps }) => [id, steps]), SCENES.map(([id, steps]) => [id, steps]))) bad.push('장의 차례나 스텝 수가 다름');
    for (const [id, , title, ids] of SCENES) {
      const scene = content.scenes.find((item) => item.id === id);
      if (!scene) continue;
      if (scene.title !== fill(title, answer.text)) bad.push(`${id} 제목: ${scene.title}`);
      const inside = new Set(content.figs.filter((fig) => fig.scene === id).map((fig) => fig.id));
      for (const need of ids.split(' ').filter(Boolean)) if (!inside.has(need)) bad.push(`${id}에 없음: ${need}`);
    }
    const money = content.figs.filter((fig) => fig.scene === 'S20' && fig.id.startsWith('part.')).map((fig) => fig.id);
    if (new Set(money).size !== 15) bad.push(`비용 표의 금액이 ${new Set(money).size}개`);
    const pairs = {};
    for (const { id, viz, only } of content.figs) if (viz && only !== 'both') ((pairs[viz] ??= { wide: new Set(), narrow: new Set() })[only]).add(id);
    for (const [viz, { wide, narrow }] of Object.entries(pairs)) if (!same([...wide].sort(), [...narrow].sort())) bad.push(`${viz}의 두 벌이 다름`);
    return bad;
  }],

  C04: ['떠도는 숫자', async (env) => {
    const { found, idle } = strays(env.answer, await env.content());
    return [...found, ...idle.map((word) => `쓰이지 않은 허용 항목: ${word}`)];
  }],

  C05: ['도형', async (env) => {
    const content = await env.content();
    const need = counts(env.answer);
    const bad = [];
    const sum = (viz, state, group) => content.tiles.filter((tile) => tile.viz === viz && tile.state === state && (group === undefined || tile.group === group)).reduce((total, tile) => total + tile.count, 0);
    const expect = (what, got, want) => got !== want && bad.push(`${what} ${got}칸, 계산은 ${want}칸`);
    for (const tile of content.tiles) if (tile.count !== tile.said) bad.push(`${tile.viz}의 data-count가 다름: ${tile.said}, ${tile.count}`);
    ['t2', 't3', 't4', 't5'].forEach((state, i) => expect(`cascade ${state}`, sum('cascade', state), need.cascade[i]));
    expect('budget-frame 채운 칸', sum('budget-frame', 'spent') + sum('budget-frame', 'over'), need.budget.at(-1));
    expect('budget-frame 전체', content.tiles.filter((tile) => tile.viz === 'budget-frame').length, Math.max(...need.budget));
    if (content.stages.find((stage) => stage.name === 'budget')?.fills !== need.budget.join()) bad.push('budget-frame의 단계별 칸 수가 다름');
    if (content.stages.find((stage) => stage.name === 'cascade')?.counts !== need.cascade.join()) bad.push('cascade의 단계별 칸 수가 다름');
    ['ramp.S1.share', 'ramp.S2.share', 'ramp.S3.share', 'ramp.S4.share', 'all'].forEach((group, i) => {
      expect(group, sum('release-calendar', 'open', group), need.ramp[i]);
      expect(`${group} 빈 칸`, sum('release-calendar', 'pending', group), 500 - need.ramp[i]);
    });
    for (const only of ['wide', 'narrow']) {
      const days = content.days.filter((item) => item.only === only);
      if (days.some((item) => item.count !== item.said) || days.reduce((total, item) => total + item.count, 0) !== half(env.answer.value['days.b'])) bad.push(`${only} 달력의 날 수가 다름`);
    }
    expect('tree-changes 색이 든 칸', sum('tree-changes', 'open'), need.affected);
    expect('tree-changes 나머지', sum('tree-changes', 'pending'), 500 - need.affected);
    expect('inputs-to-grid', sum('inputs-to-grid', 'open') + sum('inputs-to-grid', 'pending'), half(env.answer.value['p.leaves']));
    expect('inputs-to-grid 강조', sum('inputs-to-grid', 'open'), 1);
    need.chain.forEach((want, i) => expect(`error-chain ${i + 1}`, sum('error-chain', 'open', String(i + 1)), want));
    expect('tall-page 조각', content.pieces, need.pieces);
    expect('tall-page 자르는 선', content.cuts, need.pieces - 1);
    for (const [id, kind] of content.cells) {
      const months = env.answer.value[id];
      const want = months === null ? 'never' : months <= env.answer.value['roi.max_months'] ? 'soon' : 'late';
      if (kind !== want) bad.push(`${id}의 칸 표시 ${kind}, 계산은 ${want}`);
    }
    if (content.cells.length !== 12) bad.push(`회수 기간 칸 ${content.cells.length}개`);
    const groups = {};
    for (const one of content.bars) {
      const value = env.answer.value[one.id] / (one.of ? env.answer.value[one.of] : 1);
      (groups[`${one.viz} ${one.only}`] ??= []).push([one.id, one.size / value]);
    }
    for (const [name, bars] of Object.entries(groups)) {
      const middle = bars.map(([, scale]) => scale).sort((a, b) => a - b)[Math.floor(bars.length / 2)];
      for (const [id, scale] of bars) if (Math.abs(scale / middle - 1) > 0.01) bad.push(`${name} 막대 ${id}의 길이가 ${((scale / middle) * 100).toFixed(1)}%`);
    }
    for (const viz of ['tail-strips', 'tall-page', 'alternatives', 'line-overview', 'compare-encoder', 'compare-judge', 'compare-arbiter', 'compare-ocr', 'ledger-lines', 'wave-gantt', 'cost-stack']) if (!content.bars.some((one) => one.viz === viz)) bad.push(`${viz}에 막대가 없음`);
    return bad;
  }],

  C06: ['하네스 구조', async (env) => {
    const { roles, flow } = await env.content();
    const bad = [];
    if (roles.length !== ROLES.length) bad.push(`역할 ${roles.length}개`);
    ROLES.forEach(([role, model], i) => {
      const [name = '없음', who = '없음', work = ''] = roles[i] ?? [];
      if (name !== role || !who.startsWith(model) || !work) bad.push(`역할 ${name}: ${who}`);
    });
    if (!same(flow.map(([id]) => id), FLOW.map(([id]) => id))) bad.push(`차례: ${flow.map(([id]) => id).join(' → ') || '없음'}`);
    for (const [id, name, role] of FLOW) {
      const [, text = '', red = false] = flow.find(([node]) => node === id) ?? [];
      if (!text.startsWith(name) || !text.includes(role)) bad.push(`${id}: "${text}"`);
      if (red !== id.startsWith('fail')) bad.push(`${id}의 선 색이 다름`);
    }
    return bad;
  }],

  C07: ['단독 열기', async (env) =>
    each(env.sizes, (size) =>
      env.with(size, 'move', async (page, { log }) => {
        await page.evaluate(() => __v.settle());
        const bad = [...log.errors, ...log.outside.map((url) => `바깥 요청 ${url}`)];
        if (!(await page.evaluate(() => 'ready' in document.documentElement.dataset))) bad.push('스크립트가 끝까지 실행되지 않음');
        if ((await page.evaluate(() => __v.deck())) !== (size !== PHONE)) bad.push('화면 크기에 맞는 방식으로 열리지 않음');
        return bad;
      }),
    ),
  ],

  C08: ['가로 넘침', async (env) =>
    each(env.sizes, async (size) => {
      if (size !== PHONE) return (await env.tour(size)).stops.flatMap((stop) => stop.out.filter((text) => /스크롤|창을 넘음/.test(text)).map((text) => `${stop.at} ${text}`));
      const { wide, cut } = await env.walk(size, 'move');
      return [...(wide > 0 ? [`${wide}px 넘침`] : []), ...cut.map((text) => `잘린 글: ${text}`)];
    }),
  ],

  C09: ['그림', async (env) =>
    each(env.sizes, async (size) => {
      const viz = size === PHONE ? (await env.with(size, 'calm', (page) => page.evaluate(() => __v.sheet()))).viz : (await env.tour(size)).stops.flatMap((stop) => stop.viz);
      const names = new Set(viz.map(({ name }) => name));
      const bad = env.scope ? [] : VIZ.filter((name) => !names.has(name)).map((name) => `그림이 보이지 않음: ${name}`);
      for (const name of names) if (!VIZ.includes(name)) bad.push(`모르는 그림: ${name}`);
      const [w, h] = size === PHONE ? [300, 60] : [SIZES[size][0] * 0.27, SIZES[size][1] * 0.1];
      for (const { name, width, height } of viz) if (width < w || height < h) bad.push(`${name} ${Math.round(width)}×${Math.round(height)}`);
      return [...new Set(bad)];
    }),
  ],

  C10: ['빠짐없이 보임', async (env) => {
    const content = await env.content();
    const bad = content.scenes.filter((scene) => scene.hidden).map((scene) => `${scene.id}에 감춘 글이 있음`);
    return bad.concat(
      await each(env.sizes, async (size) => {
        const { unseen, stuck = [] } = size === PHONE ? await env.walk(size, 'move') : await env.tour(size);
        return [...(stuck.length ? [`움직임이 끝나지 않은 자리: ${list(stuck)}`] : []), ...(unseen.length ? [`끝까지 보이지 않은 글 ${unseen.length}개: ${list(unseen)}`] : [])];
      }),
    );
  }],

  C11: ['고정 무대', async (env) => {
    const need = counts(env.answer);
    const [a, b, c, d] = need.cascade;
    const most = Math.max(...need.budget);
    const states = {
      S11: [{ pending: 500 }, { pending: 500 }, { t2: a, pending: 500 - a }, { t2: a, t3: b, pending: c + d }, { t2: a, t3: b, t4: c, pending: d }, { t2: a, t3: b, t4: c, t5: d }, { t2: a, t3: b, t4: c, t5: d }],
      S19: need.budget.map((n) => Object.fromEntries(Object.entries({ spent: Math.min(n, 500), over: Math.max(0, n - 500), pending: most - n }).filter(([, value]) => value))),
    };
    const total = { S11: 500, S19: most };
    const order = (o) => JSON.stringify(Object.entries(o).sort());
    const judge = (id, n, now, how = '') => {
      const where = `${id}/${n}${how}`;
      const bad = [];
      if (now.now !== n || !same(now.current, [n])) bad.push(`${where} 지금 단계가 ${now.now}`);
      if (!now.inside) bad.push(`${where} 무대가 화면 밖`);
      if (now.overlap > 1) bad.push(`${where} 무대와 글이 겹친 넓이 ${Math.round(now.overlap)}`);
      if (order(now.states) !== order(states[id][n - 1])) bad.push(`${where} 칸 ${JSON.stringify(now.states)}`);
      if (now.spots !== total[id]) bad.push(`${where} 겹친 칸 ${total[id] - now.spots}개`);
      if (!now.labels) bad.push(`${where} 다른 단계의 이름표가 보임`);
      return bad;
    };
    const ids = Object.keys(states).filter((id) => !env.scope || env.scope.includes(id));
    return each(env.sizes, async (size) => {
      if (size !== PHONE) {
        const stops = (await env.tour(size)).stops.filter((stop) => stop.stage);
        const bad = stops.flatMap((stop) => judge(stop.at.slice(0, 3), Number(stop.at.slice(4)), stop.stage));
        for (const id of ids) if (stops.filter((stop) => stop.at.startsWith(id)).length !== states[id].length) bad.push(`${id}의 스텝 수가 다름`);
        return bad;
      }
      const one = (id) =>
        env.with(
          size,
          'move',
          async (page) => {
            const bad = [];
            const count = states[id].length;
            const visit = async (n, how) => {
              await page.evaluate(([scene, step]) => __v.go(__v.seat(document.querySelector(`[data-scene="${scene}"] .step[data-step="${step}"]`))), [id, n]);
              await page.evaluate(() => __v.settle());
              bad.push(...judge(id, n, await page.evaluate(([scene, step]) => __v.stage(scene, step), [id, n]), how));
            };
            for (let n = 1; n <= count; n += 1) await visit(n);
            await visit(1, '(마지막에서 건너뜀)');
            await visit(count, '(처음에서 건너뜀)');
            return bad;
          },
          { fast: true },
        );
      return (await Promise.all(ids.map(one))).flat();
    });
  }],

  C12: ['글자 크기', async (env) =>
    each(env.sizes, async (size) => {
      const [desc, small] = { [SMALL]: [15, 13.3], [LARGE]: [22, 20], [PHONE]: [17, 13] }[size] ?? [17, 15];
      const type = size === PHONE ? (await env.with(size, 'calm', (page) => page.evaluate(() => __v.sheet()))).type : (await env.tour(size)).stops.flatMap((stop) => stop.type.map((item) => ({ ...item, text: `${stop.at} ${item.text}` })));
      return [...new Set(type.filter((item) => !item.decor && item.size < (item.desc ? desc : small) - 0.05).map((item) => `"${item.text}" ${item.size}px`))];
    }),
  ],

  C13: ['대비', async (env) => {
    const axe = (await axeRun(env)).filter((one) => one.id === 'color-contrast').flatMap((one) => one.nodes.map((node) => `${one.at} ${node.target.join(' ')} ${node.any[0]?.data?.contrastRatio ?? ''}:1`));
    const deck = await gather(env, 'contrast');
    const phone = env.sizes.includes(PHONE) ? (await env.walk(PHONE, 'move')).contrast.map((text) => `${PHONE} ${text}`) : [];
    return [...axe, ...new Set(deck), ...phone];
  }],

  C14: ['접근성', async (env) => {
    const content = await env.content();
    const bad = [];
    for (const { name, role, label } of content.viz) if (!['img', 'group'].includes(role) || label.length < 10) bad.push(`${name}에 role이나 aria-label이 없음`);
    return bad.concat((await axeRun(env)).filter((one) => ['serious', 'critical'].includes(one.impact)).map((one) => `${one.at} ${one.id} ${one.nodes.length}곳`));
  }],

  C15: ['줄임 모드', async (env) => {
    const bad = await each(env.decks, async (size) => (await env.tour(size)).stops.filter((stop) => stop.moving).map((stop) => `${stop.at} 움직이는 요소 ${stop.moving}개`));
    if (!env.sizes.includes(PHONE)) return bad;
    return bad.concat(
      await env.with(PHONE, 'calm', (page) =>
        page.evaluate(async () => {
          const found = [];
          const waiting = [...document.querySelectorAll('[data-scene] *')].filter((node) => !node.closest('[data-at], [data-only], [data-tile], .pulse, .on-deck, defs, symbol') && (Number(getComputedStyle(node).opacity) < 1 || getComputedStyle(node).visibility !== 'visible'));
          if (waiting.length) found.push(`휴대폰에서 기다리는 요소 ${waiting.length}개`);
          for (const step of document.querySelectorAll('[data-scene="S11"] .step')) {
            __v.go(__v.seat(step));
            // 스크롤 신호가 닿은 뒤 몇 프레임 안에 배치가 끝나야 합니다.
            for (let i = 0; i < 4; i += 1) await new Promise((done) => requestAnimationFrame(done));
            const n = Number(step.dataset.step);
            const now = __v.stage('S11', n);
            if (now.now !== n || !now.labels || document.getAnimations().length) found.push(`휴대폰 S11/${n}: 지금 ${now.now}, 움직임 ${document.getAnimations().length}개`);
          }
          return found;
        }),
      ),
    );
  }],

  C16: ['모션', async (env) => {
    const [{ stops, stuck, moves, counts: rolled, lag }, calm] = await Promise.all([env.parade(), env.tour(DESK)]);
    const bad = stuck.map((at) => `${at} 움직임이 끝나지 않음`);
    // 움직이며 닿은 모습과 움직임 없이 바꾼 모습이 같아야 합니다.
    stops.forEach((stop, i) => {
      const twin = calm.stops[i];
      if (stop.at !== twin?.at || stop.pose !== twin.pose) bad.push(`${stop.at} 움직임이 끝난 모습이 줄임 모드와 다름`);
      if (stop.loops > 1) bad.push(`${stop.at} 되풀이하는 움직임 ${stop.loops}개`);
    });
    /** 적어 둔 움직임 가운데 장, 이름, 속성, 시간이 맞는 것 */
    const ran = (scene, name, property, duration) => {
      const hit = Object.entries(moves).some(([key, move]) => {
        const [at, own, prop] = key.split('|');
        return at === scene && (!name || own.split(' ').includes(name)) && prop === property && move === duration;
      });
      if (!hit) bad.push(`${scene} ${name || '스텝'}의 ${property} ${duration}ms가 돌지 않음`);
    };
    const wanted = [
      ['S03', 'draw', 'stroke-dashoffset', 460], ['S04', '', 'opacity', 420], ['S04', '', 'translate', 420], ['S04', 'scene', 'opacity', 280], ['S06', 'grow-x', 'transform', 700], ['S07', 'grow-y', 'transform', 700],
      ['S07', 'piece', 'transform', 800], ['S08', '', 'background-size', 600], ['S09', 'over', 'opacity', 240], ['S10', 'draw-x', 'clip-path', 1200], ['S11', 'data-tile', 'transform', 800], ['S11', 'ring', 'transform', 800],
      ['S19', 'data-tile', 'fill', 800], ['S21', 'wipe-x', 'clip-path', 1100], ['S21', 'today', 'transform', 900], ['S23', 'wheel', 'transform', 900],
    ];
    for (const one of wanted) if (!env.scope || env.scope.includes(one[0])) ran(...one);
    if (!env.scope)
      for (const id of ['total.b']) {
        const numbers = (rolled[id] ?? []).map((text) => Number(text.replaceAll(',', '')));
        const last = numbers.at(-1);
        if (new Set(numbers).size < 3 || Math.min(...numbers) < last * 0.59 || Math.max(...numbers) > last) bad.push(`숫자가 오르지 않음 ${id}: ${list([...new Set(numbers)])}`);
      }
    if (lag > 0.32) bad.push(`칸의 시차 합이 ${lag}초`);
    if (!env.scope || env.scope.includes('S10')) bad.push(...(await Promise.all(['방향키로', '챕터 이름으로'].map((way) => reenter(env, way)))).flat());
    if (env.sizes.includes(PHONE) && !env.scope) {
      const sheet = await env.with(PHONE, 'move', async (page) => {
        const at = () => page.evaluate(() => getComputedStyle(document.querySelector('.bar nav')).transform);
        const shut = await at();
        await page.locator('.menu').click();
        await page.evaluate(() => __v.settle());
        return [shut, await at()];
      });
      if (sheet[0] === sheet[1]) bad.push('휴대폰 메뉴가 움직이지 않음');
      const { loops } = await env.walk(PHONE, 'move');
      if (loops > 1) bad.push(`휴대폰 한 화면에 되풀이하는 움직임 ${loops}개`);
    }
    return bad;
  }],

  C17: ['스크립트 없이', async (env) =>
    each(env.sizes, async (size) => {
      const { unseen, wide } = await env.walk(size, 'bare');
      const last = await env.with(size, 'bare', (page) => page.evaluate(() => [...document.querySelectorAll('[data-stage]')].map((svg) => [Number(svg.dataset.now), svg.closest('.sticky').querySelectorAll('.step').length])));
      const guide = await env.with(size, 'bare', (page) => page.locator(`.preview a[href="${WEB}"]`).isVisible());
      return [...(guide ? [] : ['웹 버전 안내가 보이지 않음']), ...(wide ? [`${wide}px 넘침`] : []), ...(unseen.length ? [`보이지 않은 글 ${unseen.length}개: ${list(unseen)}`] : []), ...last.filter(([now, steps]) => now !== steps).map(() => '고정 무대가 마지막 단계가 아님')];
    }),
  ],

  C18: ['키보드', async (env) =>
    each(env.sizes, async (size) => {
      const phone = size === PHONE;
      const covered = (page, id) =>
        page.evaluate((chapter) => {
          const title = document.querySelector(`#${chapter} [data-scene]`).querySelector('h1, h2').getBoundingClientRect();
          return title.top < document.querySelector('.bar').getBoundingClientRect().bottom || title.bottom > innerHeight;
        }, id);
      const where = (page) => page.evaluate(() => __v.where());
      const before = Object.fromEntries(CHAPTERS.map(([id, , first]) => [id, ROUTE[ROUTE.indexOf(`${first}/1`) - 1]]));
      const jumps = env.with(size, 'calm', async (page) => {
        const bad = [];
        for (const [id, , first] of CHAPTERS) {
          if (phone) await page.locator('.menu').click();
          await page.locator(`.bar nav a[href="#${id}"]`).click();
          await page.evaluate(() => __v.settle());
          if (await covered(page, id)) bad.push(`#${id}로 이동한 뒤 제목이 가림`);
          // 세로로 읽는 화면에서는 지금 보는 장의 주소로 바뀝니다.
          if (![`#${id}`, phone && `#${first.toLowerCase()}`].includes(new URL(page.url()).hash)) bad.push(`주소에 #${id}가 남지 않음`);
          if (phone) continue;
          if ((await where(page)) !== `${first}/1`) bad.push(`#${id}가 ${await where(page)}로 감`);
          await page.keyboard.press('ArrowLeft');
          if ((await where(page)) !== before[id]) bad.push(`${first}에서 되돌아가면 ${await where(page)}`);
        }
        return bad;
      });
      const direct = Promise.all(
        CHAPTERS.map(([id, , first]) =>
          env.with(
            size,
            'move',
            async (page) => {
              await page.waitForFunction(() => document.readyState === 'complete');
              await page.evaluate(() => __v.settle());
              const bad = (await covered(page, id)) ? [`#${id} 주소로 바로 열면 제목이 가림`] : [];
              if (!phone && (await where(page)) !== `${first}/1`) bad.push(`#${id} 주소가 ${await where(page)}로 열림`);
              return bad;
            },
            { hash: `#${id}` },
          ),
        ),
      );
      const keys = env.with(
        size,
        'calm',
        async (page) => {
          const bad = [];
          const kinds = {};
          // 목차의 링크까지 닿는지 보려고 둘째 장에서 셉니다.
          if (!phone) await page.keyboard.press('ArrowRight');
          for (let i = 0; i < 30; i += 1) {
            await page.keyboard.press('Tab');
            const now = await page.evaluate(() => {
              const node = document.activeElement;
              if (node === document.body) return null;
              const look = getComputedStyle(node);
              const kind = [['.bar nav a', 'chapter'], ['.agenda a', 'agenda'], ['.menu', 'menu'], ['.turn button', 'turn'], ['.repo', 'repo']].find(([selector]) => node.matches(selector))?.[1];
              return { kind: kind ?? node.localName, ring: look.outlineStyle !== 'none' && parseFloat(look.outlineWidth) >= 2 };
            });
            if (!now) break;
            kinds[now.kind] = (kinds[now.kind] ?? 0) + 1;
            if (!now.ring) bad.push(`${now.kind}에 초점 테두리가 없음`);
          }
          const want = phone ? { menu: 1, repo: 1, agenda: 5 } : { chapter: 5, agenda: 5, turn: 2 };
          if (Object.keys({ ...kinds, ...want }).some((kind) => kinds[kind] !== want[kind])) bad.push(`Tab으로 닿는 곳: ${JSON.stringify(kinds)}`);
          await page.evaluate(() => document.activeElement.blur());
          if (phone) {
            await page.locator('.menu').click();
            const open = await page.evaluate(() => [document.querySelector('.menu').getAttribute('aria-expanded'), document.activeElement.closest('nav') !== null, getComputedStyle(document.querySelector('.bar nav')).visibility]);
            await page.keyboard.press('Escape');
            const shut = await page.evaluate(() => [document.querySelector('.menu').getAttribute('aria-expanded'), document.activeElement.className, getComputedStyle(document.querySelector('.bar nav')).visibility]);
            if (!same(open, ['true', true, 'visible']) || !same(shut, ['false', 'menu', 'hidden'])) bad.push(`메뉴: ${open} / ${shut}`);
            await page.locator('.menu').click();
            await page.mouse.click(195, 200);
            if ((await page.evaluate(() => document.querySelector('.menu').getAttribute('aria-expanded'))) !== 'false') bad.push('바깥을 눌러도 메뉴가 닫히지 않음');
            return bad;
          }
          // S02에서 시작합니다. 앞으로 가는 키와 뒤로 가는 키가 모두 한 스텝씩 움직여야 합니다.
          const script = [
            ['ArrowDown', 'S03/1'], ['Space', 'S03/2'], ['PageDown', 'S04/1'], ['ArrowRight', 'S04/2'], ['ArrowUp', 'S04/1'], ['PageUp', 'S03/2'], ['Shift+Space', 'S03/1'], ['ArrowLeft', 'S02/1'],
            ['End', ROUTE.at(-1)], ['ArrowRight', ROUTE.at(-1)], ['Home', 'S01/1'], ['ArrowLeft', 'S01/1'],
          ];
          for (const [key, at] of script) {
            await page.keyboard.press(key);
            if ((await where(page)) !== at) bad.push(`${key}: ${await where(page)}, 정한 곳은 ${at}`);
          }
          await page.locator('.next').click();
          await page.keyboard.press('Space');
          if ((await where(page)) !== 'S03/1') bad.push(`단추를 누른 뒤 스페이스: ${await where(page)}`);
          await page.locator('.prev').click();
          await page.locator('.agenda a[href="#rollout"]').click();
          if ((await where(page)) !== 'S21/1') bad.push(`목차의 링크: ${await where(page)}`);
          return bad;
        },
      );
      return [...(await jumps), ...(await direct).flat(), ...(await keys)];
    }),
  ],

  C19: ['조작 수', async (env) => {
    const { clicks, scenes } = await env.content();
    const tally = {};
    for (const kind of clicks) tally[kind] = (tally[kind] ?? 0) + 1;
    const want = { menu: 1, chapter: 5, agenda: 5, turn: 2, repo: 1, web: 1 };
    const bad = Object.keys({ ...want, ...tally }).filter((kind) => tally[kind] !== want[kind]).map((kind) => `${kind} ${tally[kind] ?? 0}개`);
    if (scenes.some((scene) => scene.hidden)) bad.push('장 안에 접힌 패널이 있음');
    const pointer = await env.with(DESK, 'move', (page) => page.evaluate(() => [...document.querySelectorAll('body *')].filter((node) => getComputedStyle(node).cursor === 'pointer' && !node.closest('a, button')).length));
    if (pointer) bad.push(`누를 수 있어 보이는 요소 ${pointer}개`);
    return bad;
  }],

  C20: ['문구', async (env) => {
    const content = await env.content();
    const bad = [];
    const texts = [...content.units, ...content.loose, ...content.attrs, { scene: 'title', text: content.title }];
    for (const { scene, text } of texts) for (const [name, rule] of COPY_RULES) if (rule.test(text)) bad.push(`${scene} ${name}: "${text.slice(0, 40)}"`);
    for (const { scene, text } of content.heads) if (ENDING.test(text)) bad.push(`${scene} 제목의 서술형 종결: "${text.slice(0, 40)}"`);
    // 이름표와 목록은 개조식이고, 문장은 맨 아래의 말과 시사점에만 둡니다.
    for (const { scene, text } of [...content.loose, ...content.attrs]) if (text.endsWith('.')) bad.push(`${scene} 끝 마침표: "${text.slice(-30)}"`);
    for (const [term, rule] of Object.entries(TERMS)) {
      const at = content.terms.filter((item) => item.term === term);
      const first = content.scenes.find((scene) => scene.id !== 'S02' && rule.test(scene.text))?.id;
      if (at.length !== 1 || at[0].scene !== first) bad.push(`용어 ${term}: 처음 나온 곳 ${first}, 풀이 ${at.map((item) => item.scene).join() || '없음'}`);
    }
    for (const { term } of content.terms) if (!(term in TERMS)) bad.push(`모르는 용어 ${term}`);
    return bad;
  }],

  C21: ['색', async (env) => {
    const bad = [];
    const known = new Set(Object.values(TOKENS));
    const css = styles(env.html);
    const markup = env.html.replace(/<(script|style)[^>]*>[\s\S]*?<\/\1>/g, '');
    const inline = [...markup.matchAll(/\s(?:style|fill|stroke|stop-color|color|content)="([^"]*)"/g)].map((hit) => hit[1]).join(';');
    for (const [value] of `${css};${inline}`.matchAll(/#[0-9a-f]{3,8}\b|(?:rgb|hsl)a?\([^)]*\)|(?<=[:\s,(])(?:light)?(?:yellow|gold|goldenrod|khaki|purple|violet|magenta|fuchsia|indigo|orchid|plum)\b/gi)) {
      if (/^(hsl|[a-z]+$)/i.test(value)) bad.push(`쓰지 않는 색 표기 ${value}`);
      else {
        const color = hex(value);
        if (color && banned(color)) bad.push(`${banned(color)} ${value}`);
        else if (color && !known.has(color)) bad.push(`토큰 밖의 색 ${value}`);
      }
    }
    if (hex(css.match(/--key:\s*([^;}]+)/)?.[1] ?? '#000') !== TOKENS.key) bad.push('--key가 #191A1D가 아님');
    bad.push(
      ...(await each(env.sizes, (size) =>
        env.with(size, 'calm', async (page) => {
          const found = [];
          for (const [value, where] of Object.entries(await page.evaluate(() => __v.paints()))) {
            if (!/^rgb/.test(value)) {
              if (!['none', 'context-fill', 'context-stroke'].includes(value) && !value.startsWith('url(')) found.push(`읽지 못한 색 ${value} (${where[0]})`);
              continue;
            }
            const color = hex(value);
            if (!color) continue;
            if (banned(color)) found.push(`${banned(color)} ${color} (${where[0]})`);
            else if (!known.has(color)) found.push(`토큰 밖의 색 ${color} (${where[0]})`);
            const loud = where.find((place) => /^(text|box|edge) /.test(place));
            if (ACCENTS.includes(color) && loud) found.push(`파랑이나 빨강이 글자나 바탕에 쓰임: ${loud}`);
          }
          const look = await page.evaluate(() => {
            const color = (selector, name) => getComputedStyle(document.querySelector(selector))[name];
            return {
              scenes: [...document.querySelectorAll('[data-scene]')].map((scene) => [scene.dataset.scene, getComputedStyle(scene).backgroundColor, getComputedStyle(scene.querySelector('h1, h2')).color, getComputedStyle(scene).backgroundImage]),
              frame: color('[data-frame]', 'stroke'),
            };
          });
          for (const [id, back, title, image] of look.scenes) {
            if (![TOKENS.paper, TOKENS.soft, TOKENS.key].includes(hex(back)) || image !== 'none') found.push(`${id}의 바탕 ${back}`);
            if (hex(title) !== (hex(back) === TOKENS.key ? TOKENS.paper : TOKENS.key)) found.push(`${id}의 제목 색 ${title}`);
          }
          if (hex(look.frame) !== TOKENS.key) found.push(`예산 틀의 색 ${look.frame}`);
          return found;
        }),
      )),
    );
    return [...new Set(bad)];
  }],

  C22: ['템플릿 티', async (env) => {
    const content = await env.content();
    const bad = [];
    const css = styles(env.html);
    const markup = env.html.replace(/<(script|style)[^>]*>[\s\S]*?<\/\1>/g, '');
    for (const [, rule] of css.matchAll(/([^{}]+)\{[^{}]*gradient\(/g)) if (!/(^|[\s,])mark$/.test(rule.trim())) bad.push(`그라디언트 ${rule.trim().slice(-40)}`);
    if (/style="[^"]*gradient\(/.test(markup) || content.gradients) bad.push('장면 안의 그라디언트');
    if (/backdrop-filter/.test(css + markup)) bad.push('backdrop-filter');
    for (const { scene, text } of [...content.units, ...content.attrs]) if (/\p{Extended_Pictographic}/u.test(text)) bad.push(`${scene} 이모지: ${text.slice(0, 20)}`);
    if (content.cards.length) bad.push(`아이콘만 다른 3열 카드 ${content.cards.length}개`);
    content.scenes.forEach((scene, i) => {
      if (scene.layout === content.scenes[i - 1]?.layout) bad.push(`${scene.id}의 배치가 앞 장면과 같음`);
      if (scene.layout !== scene.id.replace('S', 'L')) bad.push(`${scene.id}의 data-layout이 ${scene.layout}`);
    });
    const wide = await env.with(DESK, 'calm', (page) =>
      page.evaluate(() =>
        [...document.querySelectorAll('body *')].filter((node) => {
          const look = getComputedStyle(node);
          const text = [...node.childNodes].filter((child) => child.nodeType === 3).map((child) => child.data.trim()).join('');
          return /^[A-Z][A-Z\s&]{3,}$/.test(look.textTransform === 'uppercase' ? text.toUpperCase() : text) && parseFloat(look.letterSpacing) > parseFloat(look.fontSize) * 0.04;
        }).length,
      ),
    );
    if (wide) bad.push(`자간을 넓힌 영문 머리말 ${wide}개`);
    return bad;
  }],

  C23: ['성능', async (env) =>
    env.with(
      DESK,
      'move',
      async (page) => {
        await page.waitForTimeout(700);
        await page.evaluate(() => {
          const log = (window.__pace = { gaps: [], long: [], on: true });
          new PerformanceObserver((entries) => log.long.push(...entries.getEntries().map((entry) => Math.round(entry.duration)))).observe({ type: 'longtask' });
          let last = performance.now();
          const tick = (now) => {
            log.gaps.push(now - last);
            last = now;
            if (log.on) requestAnimationFrame(tick);
          };
          requestAnimationFrame(tick);
        });
        // 칸이 가장 많이 움직이는 열한 장을 느린 기기의 속도로 넘깁니다.
        const from = ROUTE.indexOf('S11/1');
        const to = ROUTE.indexOf('S21/4');
        for (let i = from; i < to; i += 1) {
          await page.keyboard.press('ArrowRight');
          await page.waitForTimeout(420);
        }
        const { gaps, long, at } = await page.evaluate(() => ((window.__pace.on = false), { ...window.__pace, at: __v.where() }));
        gaps.sort((a, b) => a - b);
        const p95 = gaps[Math.floor(gaps.length * 0.95)];
        env.pace = `p95 ${p95.toFixed(1)}ms, 가장 긴 작업 ${Math.max(0, ...long)}ms, 프레임 ${gaps.length}개`;
        const bad = [];
        if (at !== 'S21/4') bad.push(`끝까지 넘기지 못함: ${at}`);
        if (p95 > 34) bad.push(env.pace);
        if (long.some((time) => time > 200)) bad.push(`200ms를 넘는 작업 ${list(long.filter((time) => time > 200))}`);
        return bad;
      },
      { slow: true, hash: '#s11' },
    ),
  ],

  C24: ['분량', async (env) => {
    const content = await env.content();
    const bad = [];
    const letters = content.scenes.reduce((sum, scene) => sum + scene.text.length, 0);
    if (letters < 9_000 || letters > 18_000) bad.push(`글 ${letters}자`);
    // 한 화면이 빽빽하면 내용을 줄이지 말고 스텝이나 장을 나눕니다.
    const screens = (await env.tour(DESK)).stops.map((stop) => [stop.at, stop.letters]);
    for (const [at, count] of screens) if (count > MOST_LETTERS) bad.push(`${at} 한 화면에 ${count}자`);
    const mean = Math.round(screens.reduce((sum, [, count]) => sum + count, 0) / screens.length);
    if (mean > 290) bad.push(`한 화면 평균 ${mean}자`);
    for (const line of content.descs) if (line.length > 70) bad.push(`${line.length}자 설명: "${line.slice(0, 30)}"`);
    for (const { id, title, says, lessons } of content.scenes) {
      if (title.length > 45) bad.push(`${id} 제목 ${title.length}자`);
      for (const text of [...says, ...lessons].map(([line]) => line)) if (text.length > 120 || text.split(/(?<=[가-힣])\. /).length > 2) bad.push(`${id} 두 문장이나 120자를 넘음: "${text.slice(0, 30)}"`);
    }
    env.volume = `글 ${letters}자, ${content.scenes.length}장 ${ROUTE.length}스텝, 한 화면 평균 ${mean}자, 최대 ${Math.max(...screens.map(([, count]) => count))}자`;
    return bad;
  }],

  C25: ['한 화면 수납', async (env) => {
    const phone = env.sizes.includes(PHONE) ? (await env.with(PHONE, 'calm', (page) => page.evaluate(() => __v.sheet()))).collide.map((text) => `${PHONE} ${text}`) : [];
    const [out, collide] = await Promise.all([gather(env, 'out'), gather(env, 'collide')]);
    return [...out, ...collide, ...phone];
  }],

  C26: ['스텝 차례', async (env) => {
    const bad = await gather(env, 'wrong');
    bad.push(
      ...(await each(env.decks, async (size) => {
        const at = (await env.tour(size)).stops.map((stop) => stop.at);
        const miss = env.route.findIndex((want, i) => want !== at[i]);
        return at.length === env.route.length && miss < 0 ? [] : [`${at.length}번 멈춤, 어긋난 곳은 ${at[Math.max(miss, 0)]}, 정한 차례는 ${env.route[Math.max(miss, 0)]}`];
      })),
    );
    const { scenes } = await env.content();
    for (const { id, steps, opens } of scenes) for (const n of opens) if (n > steps) bad.push(`${id}에 열리지 않는 ${n}번째 스텝이 있음`);
    if (env.scope) return bad;
    // 되돌아가도 같은 차례, 같은 모습이어야 합니다.
    const back = await env.with(DESK, 'calm', async (page) => {
      await page.keyboard.press('End');
      const stops = [];
      while (stops.length < ROUTE.length + 5) {
        const stop = await page.evaluate(() => __v.stop({ deep: false }));
        if (stop.at === stops.at(-1)?.at) break;
        stops.push(stop);
        await page.keyboard.press('ArrowLeft');
      }
      return stops.reverse();
    });
    if (!same(back.map((stop) => stop.at), ROUTE)) bad.push('왼쪽 화살표가 같은 차례로 돌아오지 않음');
    const { stops } = await env.tour(DESK);
    for (const [i, stop] of back.entries()) if (stop.pose !== stops[i]?.pose) bad.push(`${stop.at} 되돌아온 모습이 다름`);
    return bad;
  }],

  C27: ['휠', async (env) =>
    env.with(DESK, 'move', async (page) => {
      const bad = [];
      const spin = (kind) =>
        page.evaluate(async (how) => {
          const rest = (ms) => new Promise((done) => setTimeout(done, ms));
          const send = (deltaY) => document.body.dispatchEvent(new WheelEvent('wheel', { deltaY, bubbles: true, cancelable: true }));
          const from = __v.where();
          if (how === 'notch') send(120);
          else {
            // 트랙패드: 세게 굴린 뒤 손을 떼면 점점 약해지는 신호가 1초 가까이 이어집니다.
            const way = how === 'back' ? -1 : 1;
            for (const force of [4, 18, 46, 80, 92]) await new Promise((done) => (send(force * way), requestAnimationFrame(done)));
            for (let force = 84; force > 1; force *= 0.92) await new Promise((done) => (send(force * way), requestAnimationFrame(done)));
          }
          await rest(260);
          return [from, __v.where()];
        }, kind);
      await page.evaluate(() => __v.settle());
      for (const [i, kind] of ['notch', 'notch', 'notch', 'flick', 'flick', 'notch', 'back', 'flick'].entries()) {
        const [from, to] = await spin(kind);
        const moved = ROUTE.indexOf(to) - ROUTE.indexOf(from);
        if (moved !== (kind === 'back' ? -1 : 1)) bad.push(`${i + 1}번째 ${kind}: ${from} → ${to}`);
      }
      return bad;
    }),
  ],

  C28: ['내부 문서 표기 없음', async (env) => {
    const { units, loose, attrs } = await env.content();
    const [, rule] = COPY_RULES.find(([name]) => name === '내부 문서 표기');
    const bad = [...units, ...loose, ...attrs].filter(({ text }) => rule.test(text)).map(({ scene, text }) => `${scene} 내부 문서 표기: "${text.slice(0, 40)}"`);
    // 근거 줄과, 눌러야 보이는 자리를 만들지 않습니다.
    for (const word of ['data-source', 'class="source"', '근거 보기', '더 보기', '<dialog', '<details', ' popover', 'showModal', 'class="drawer']) if (env.html.includes(word)) bad.push(`두지 않기로 한 자리: ${word}`);
    return bad;
  }],

  C29: ['챕터 구성', async (env) => {
    const content = await env.content();
    const bad = [];
    if (!same(content.nav, CHAPTERS.map(([id, name]) => [id, name]))) bad.push(`머리글의 챕터: ${content.nav.map(([, name]) => name).join(', ')}`);
    if (!same(content.agenda, CHAPTERS.map(([id]) => id))) bad.push(`목차의 차례: ${content.agenda.join(', ')}`);
    const starts = CHAPTERS.map(([id]) => content.scenes.find((scene) => scene.chapter === id)?.id);
    if (!same(starts, CHAPTERS.map(([, , first]) => first))) bad.push(`챕터의 첫 장: ${starts.join(', ')}`);
    if (!same(content.scenes.filter((scene) => !scene.chapter).map((scene) => scene.id), ['S01', 'S02'])) bad.push('표지와 목차 말고도 챕터 밖의 장이 있음');
    for (const word of ['컨펌', '"#confirm"', 'id="confirm"']) if (env.html.includes(word)) bad.push(`삭제한 장이 남음: ${word}`);
    return bad;
  }],

  C30: ['이야기 구성', async (env) => {
    const bad = [];
    for (const { id, heads, title, under, inside, says, lessons, steps } of (await env.content()).scenes) {
      if (heads !== 1 || title.endsWith('.')) bad.push(`${id} 제목 ${heads}개: ${title}`);
      for (const text of under) bad.push(`${id} 제목에 붙은 부제목: "${text.slice(0, 30)}"`);
      for (const text of inside) bad.push(`${id} 내용 자리의 문장: "${text.slice(0, 30)}"`);
      if (lessons.length !== (['S01', 'S02'].includes(id) ? 0 : 1)) bad.push(`${id} 시사점 ${lessons.length}개`);
      if (lessons.some(([, step]) => step !== steps)) bad.push(`${id} 시사점이 마지막 스텝에 열리지 않음`);
      const at = says.flatMap(([, on]) => on);
      if (new Set(at).size !== at.length || at.some((step) => step >= steps)) bad.push(`${id} 맨 아래 문장의 스텝이 겹침: ${at.join()}`);
      if (says.some(([, , below]) => !below)) bad.push(`${id} 문장이 맨 아래 자리에 있지 않음`);
      for (const [text] of [...says, ...lessons]) if (!closed(text)) bad.push(`${id} 맨 아래 문장의 맺음: "${text.slice(-20)}"`);
    }
    return bad;
  }],
};

/** 장마다 마지막 스텝, 판을 바꿔 끼우는 장은 스텝마다. 크기만 다른 화면은 같은 비율이라 한 번만 봅니다. */
const axeRun = (env) =>
  env.once('axe', async () => {
    const look = async (page, at) => (await new env.AxeBuilder({ page }).setLegacyMode(true).analyze()).violations.map((one) => ({ ...one, at }));
    const ids = SCENES.filter(([id]) => !env.scope || env.scope.includes(id));
    const deck = ids.map(([id, steps]) =>
      env.with(
        DESK,
        'calm',
        async (page) => {
          const found = [];
          for (let n = 1; n <= steps; n += 1) {
            if (n > 1) await page.keyboard.press('ArrowRight');
            if (n === steps || ['S03', 'S09', 'S12', 'S13', 'S23', 'S26'].includes(id)) found.push(...(await look(page, `${id}/${n}`)));
          }
          return found;
        },
        { hash: `#${id.toLowerCase()}` },
      ),
    );
    const phone = env.sizes.includes(PHONE)
      ? [
          env.with(PHONE, 'calm', (page) => look(page, PHONE)),
          env.with(PHONE, 'calm', async (page) => {
            await page.locator('.menu').click();
            return look(page, `${PHONE} 메뉴`);
          }),
        ]
      : [];
    return (await Promise.all([...deck, ...phone])).flat();
  });

// ---------------------------------------------------------------- 실패 주입

/** 바꿀 곳이 꼭 하나 이상 있어야 합니다. 없으면 주입 자체가 잘못된 것입니다. */
const swap = (html, from, to) => {
  const next = html.replace(from, to);
  return next === html ? raise(`바꿀 곳을 찾지 못함: ${from}`) : next;
};
const addCss = (html, css) => swap(html, '</head>', `<style>${css}</style></head>`);
const addJs = (html, js) => swap(html, '</head>', `<script>${js}</script></head>`);
const inScene = (html, id, from, to) => {
  const at = html.indexOf(`data-scene="${id}"`);
  return html.slice(0, at) + swap(html.slice(at), from, to);
};
const FAULTS = [
  ['J01', '총비용을 1만 원 올림', ['C03'], (html) => swap(html, /(data-fig="total\.b"><b[^>]*>)5,440/, '$15,441')],
  ['J02', '바인딩 없는 87%', ['C04'], (html) => inScene(html, 'S05', /(<span data-desc>)/, '$187% ')],
  ['J03', 'T2 칸 하나를 지움', ['C05'], (html) => swap(html, /<rect data-tile="" data-state="t2"[^>]*><\/rect>/, '')],
  ['J04', '막대 하나를 1.2배로 늘림', ['C05'], (html) => swap(html, /width="([\d.]+)"([^>]*data-bar="alt\.full_list")/, (_all, size, rest) => `width="${size * 1.2}"${rest}`)],
  ['J05', '워크플로우에서 최종 리뷰를 지움', ['C06'], (html) => swap(html, /<div class="flow-box" data-node="final-review".*?<\/div>/s, '')],
  ['J06', '바깥 스크립트를 넣음', ['C01', 'C07'], (html) => swap(html, '</body>', '<script src="https://example.com/x.js"></script></body>')],
  ['J07', '휴대폰에서 폭 500px 고정 요소', ['C08'], (html) => inScene(html, 'S05', /<p class="sub-title"/, '<div style="width:500px;height:8px"></div>$&'), { sizes: [PHONE], scope: ['S05'] }],
  ['J08', '글 한 줄을 투명하게 함', ['C10'], (html) => inScene(html, 'S05', /<p class="sub-title"/, '<p style="opacity:0" class="sub-title"'), { scope: ['S05'] }],
  ['J09', '휴대폰에서 S11의 무대를 붙들지 않음', ['C11'], (html) => addCss(html, '[data-scene="S11"] .stage{position:static!important}'), { sizes: [PHONE], scope: ['S11'] }],
  ['J10', '그림의 이름표 하나를 8px로 줄임', ['C12'], (html) => inScene(html, 'S18', /<text /, '<text style="font-size:8px" '), { scope: ['S18'] }],
  ['J11', '설명 글을 흐리게 함', ['C13'], (html) => addCss(html, '[data-scene="S05"] [data-desc]{color:#B9BEC8!important}'), { scope: ['S05'] }],
  ['J12', '줄임 모드에서도 펄스 링이 돎', ['C15'], (html) => addCss(html, '.ring .pulse{animation:pulse 1800ms infinite!important}'), { scope: ['S11'] }],
  ['J13', '제목을 서술형으로 바꿈', ['C20'], (html) => inScene(html, 'S27', /(<h2[^>]*>).*?<\/h2>/s, '$11억 원 안에서 끝냅니다</h2>')],
  ['J14', '설명 끝에 가운뎃점', ['C20'], (html) => inScene(html, 'S05', /(<span data-desc>[^<]*)/, `$1${MIDDLE_DOT}`)],
  ['J15', '표지의 바탕을 노란색으로 바꿈', ['C21'], (html) => swap(html, 'data-scene="S01"', 'data-scene="S01" style="background:#FFD23F"')],
  ['J16', '칸 하나를 노란색으로 칠함', ['C21'], (html) => swap(html, /<rect data-tile="" data-state="t2"/, '<rect style="fill:#FFE066" data-tile="" data-state="t2"')],
  ['J17', '제목에 보라 그라디언트', ['C21', 'C22'], (html) => swap(html, '<h2 id="s04-title"', '<h2 style="background:linear-gradient(90deg,#7C3AED,#C026D3)" id="s04-title"')],
  ['J18', '장 안에 다음 단계 단추', ['C19'], (html) => inScene(html, 'S11', /<ol class="steps">/, '<button type="button">다음</button>$&')],
  ['J19', '리뷰를 구현한 쪽에 맡김', ['C06'], (html) => swap(html, '<b>Gemini Carbon</b>', '<b>Claude Opus 5.6</b>')],
  ['J20', '비용 표의 보수 열을 숨김', ['C10'], (html) => addCss(html, '[data-scene="S20"] td[data-col="c"]{display:none!important}'), { scope: ['S20'] }],
  ['J21', '제목이 머리글 밑으로 들어감', ['C18', 'C25'], (html) => addCss(html, '.deck .wrap{padding-top:0!important;margin-top:-40px}'), { scope: ['S04'] }],
  ['J22', '워크플로우에서 기록을 지움', ['C06'], (html) => swap(html, /<p class="flow-record".*?<\/p>/s, '')],
  ['J23', '한 장이 화면보다 길어짐', ['C25'], (html) => inScene(html, 'S04', '<div class="body">', '<div class="body"><div style="height:300px"></div>'), { scope: ['S04'] }],
  ['J24', '마지막 스텝을 건너뜀', ['C26', 'C10'], (html) => inScene(html, 'S05', 'data-steps="3"', 'data-steps="2"'), { scope: ['S05'] }],
  ['J25', '삭제한 컨펌 챕터가 돌아옴', ['C29'], (html) => swap(html, /(<nav[^>]*>)/, '$1<a href="#confirm">컨펌</a>')],
  ['J26', '근거 줄과 근거 보기 단추가 돌아옴', ['C19', 'C28'], (html) => inScene(html, 'S13', '</section>', '<p class="source" data-source>근거: 모델 아키텍처 설계서 6.2절</p><button type="button">근거 보기</button></section>')],
  ['J27', '휠 한 번에 두 스텝이 넘어감', ['C27'], (html) => addJs(html, "addEventListener('wheel',()=>dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowRight'})))")],
  ['J28', '시사점을 지움', ['C30'], (html) => inScene(html, 'S12', /<p class="so".*?<\/p>/s, '')],
  ['J29', '두 글이 겹침', ['C25'], (html) => addCss(html, '[data-scene="S16"] .ledger-row .name{margin-bottom:-24px}'), { scope: ['S16'] }],
  ['J30', '움직임이 끝나도 막대가 덜 자람', ['C16'], (html) => addCss(html, '@media (prefers-reduced-motion:no-preference){.grow-x{transform:scaleX(.9)}}'), { scope: ['S06'] }],
  ['J31', '제목 아래에 부제목을 붙임', ['C30'], (html) => inScene(html, 'S07', '</h2>', '</h2><p>상세 이미지 전수 분석 비용</p>')],
  ['J32', '본문에 내부 문서의 절 번호를 적음', ['C28'], (html) => inScene(html, 'S07', /(<span data-desc>)/, '$1설계서 5.1절, ')],
  ['J33', '숨겨 둔 설명을 한 화면에 모두 폄', ['C24'], (html) => addCss(html, '.deck [data-scene="S11"] .step{opacity:1!important;visibility:visible!important}')],
  ['J34', '오르는 도중에 떠나면 중간 숫자가 총비용으로 남음', ['C16'], (html) => addJs(html, "addEventListener('keydown',()=>{const node=document.querySelector('[data-count-up]'),half=node.textContent;if(node.style.length)setTimeout(()=>node.firstChild.data=half,900)},true)"), { scope: ['S10'] }],
];

async function selfTest(options) {
  const { browser, AxeBuilder, file } = options;
  const html = fs.readFileSync(file, 'utf8');
  const folder = fs.mkdtempSync(path.join(os.tmpdir(), 'presentation-faults-'));
  const keyOf = (checks, { sizes = [DESK], scope = null } = {}) => checks.map((id) => JSON.stringify([id, sizes, scope]));
  const judge = async (target, id, sizes, scope) => {
    const env = new Env({ file: target, browser, AxeBuilder, sizes, scope });
    try {
      return await CHECKS[id][1](env);
    } finally {
      env.dispose();
    }
  };
  try {
    // 고치지 않은 파일은 같은 조건에서 통과해야 합니다. 그래야 실패가 주입 때문이라고 말할 수 있습니다.
    const plain = [...new Set(FAULTS.flatMap(([, , checks, , more]) => keyOf(checks, more)))].map((key) => JSON.parse(key));
    const [clean, faults] = await Promise.all([
      Promise.all(plain.map(async ([id, sizes, scope]) => [id, await judge(file, id, sizes, scope)])),
      Promise.all(
        FAULTS.map(async ([id, name, checks, change, { sizes = [DESK], scope = null } = {}]) => {
          const target = path.join(folder, `${id}.html`);
          fs.writeFileSync(target, change(html));
          const results = await Promise.all(checks.map((check) => judge(target, check, sizes, scope)));
          return { id, name, checks, missed: checks.filter((_check, i) => !results[i]?.length), found: results.map((problems) => problems?.[0] ?? '') };
        }),
      ),
    ]);
    let ok = true;
    for (const [id, problems] of clean) {
      if (!problems.length) continue;
      ok = false;
      console.log(`FAIL 원본이 ${id}를 통과하지 못함: ${list(problems)}`);
    }
    for (const { id, name, checks, missed, found } of faults) {
      if (missed.length) ok = false;
      console.log(missed.length ? `FAIL ${id} ${name}: ${missed.join()}가 잡지 못함` : `PASS ${id} ${name}: ${checks.map((check, i) => `${check} ${found[i]}`).join(' / ').slice(0, 160)}`);
    }
    console.log(`결과: 실패 주입 ${faults.length}개 중 ${faults.filter((one) => !one.missed.length).length}개를 잡음`);
    return ok ? 0 : 1;
  } finally {
    fs.rmSync(folder, { recursive: true, force: true });
  }
}

// ---------------------------------------------------------------- 그림으로 남기기

/** 넘겨 보는 화면은 스텝마다, 휴대폰은 장마다 한 장씩 남깁니다. */
async function shoot(env, folder) {
  fs.mkdirSync(folder, { recursive: true });
  const jobs = env.decks.flatMap((size) =>
    SCENES.map(([id, steps]) =>
      env.with(
        size,
        'calm',
        async (page) => {
          for (let n = 1; n <= steps; n += 1) {
            if (n > 1) await page.keyboard.press('ArrowRight');
            await page.evaluate(() => __v.stop({ deep: false }));
            await page.screenshot({ path: path.join(folder, `${size}-${id}-${n}.png`) });
          }
        },
        { hash: `#${id.toLowerCase()}` },
      ),
    ),
  );
  if (env.sizes.includes(PHONE))
    jobs.push(
      env.with(PHONE, 'calm', async (page) => {
        // 긴 장을 찍는 동안 화면을 따라 내려오는 무대가 글을 덮지 않게 제자리에 둡니다.
        await page.addStyleTag({ content: '.bar,.foot{display:none!important}.stage{position:static!important}' });
        for (const [id] of SCENES) await page.locator(`[data-scene="${id}"]`).screenshot({ path: path.join(folder, `${PHONE}-${id}.png`) });
      }),
    );
  await Promise.all(jobs);
  console.error(`그림을 남김: ${folder}`);
}

// ---------------------------------------------------------------- 실행

function parse(argv) {
  const options = { file: path.join(APP, 'index.html'), only: Object.keys(CHECKS), shots: null, json: false, self: false };
  for (let i = 0; i < argv.length; i += 1) {
    const word = argv[i];
    const next = () => argv[(i += 1)] ?? raise(new CannotRun(`${word} 뒤에 값이 필요합니다.`));
    if (word === '--file') options.file = path.resolve(next());
    else if (word === '--shots') options.shots = path.resolve(next());
    else if (word === '--only') options.only = next().split(',');
    else if (word === '--json') options.json = true;
    else if (word === '--self-test') options.self = true;
    else throw new CannotRun(`모르는 옵션입니다: ${word}`);
  }
  for (const id of options.only) if (!CHECKS[id]) throw new CannotRun(`모르는 검사입니다: ${id}`);
  if (!fs.existsSync(options.file)) throw new CannotRun(`파일이 없습니다: ${options.file}. 먼저 presentation 폴더에서 npm run build를 실행하세요.`);
  return options;
}

async function main() {
  const options = parse(process.argv.slice(2));
  const { chromium, AxeBuilder } = playwright();
  const browser = await chromium.launch().catch((error) => {
    throw new CannotRun(`브라우저를 열지 못했습니다. 먼저 실행하세요: cd presentation && npx playwright install chromium\n${error.message.split('\n')[0]}`);
  });
  try {
    if (options.self) return await selfTest({ ...options, browser, AxeBuilder });
    const env = new Env({ file: options.file, browser, AxeBuilder, committed: options.file === path.join(APP, 'index.html') });
    try {
      const results = {};
      const one = async (id) => {
        const start = performance.now();
        let problems;
        try {
          problems = await CHECKS[id][1](env);
        } catch (error) {
          problems = [`검사가 멈춤: ${error.message.split('\n')[0]}`];
        }
        results[id] = { id, name: CHECKS[id][0], status: problems === null ? 'SKIP' : problems.length ? 'FAIL' : 'PASS', problems: problems ?? [], seconds: Math.round((performance.now() - start) / 100) / 10 };
      };
      // 프레임과 휠의 시간을 재는 동안에는 다른 화면을 열지 않습니다.
      for (const id of ['C23', 'C27']) if (options.only.includes(id)) await one(id);
      await Promise.all(options.only.filter((id) => !['C23', 'C27'].includes(id)).map(one));
      if (options.shots) await shoot(env, options.shots);
      const ordered = options.only.map((id) => results[id]);
      const passed = ordered.filter((one) => one.status === 'PASS').length;
      const failed = ordered.some((one) => one.status === 'FAIL');
      if (options.json) console.log(JSON.stringify({ checks: ordered, passed, total: ordered.length, pace: env.pace, volume: env.volume }, null, 2));
      else {
        for (const { id, name, status, problems, seconds } of ordered) {
          const extra = status === 'SKIP' ? ' (커밋한 파일에서만 확인)' : { C23: ` (${env.pace})`, C24: ` (${env.volume})` }[id] ?? '';
          console.log(`${status} ${id} ${name}${extra} ${seconds}초`);
          for (const problem of problems.slice(0, 12)) console.log(`     ${problem}`);
          if (problems.length > 12) console.log(`     외 ${problems.length - 12}건`);
        }
        console.log(`결과: ${ordered.length}개 중 ${passed}개 통과`);
      }
      return failed ? 1 : 0;
    } finally {
      env.dispose();
    }
  } finally {
    await browser.close();
  }
}

main().then(
  (code) => (process.exitCode = code),
  (error) => {
    console.error(error instanceof CannotRun ? error.message : error.stack);
    process.exitCode = error instanceof CannotRun ? 2 : 1;
  },
);
