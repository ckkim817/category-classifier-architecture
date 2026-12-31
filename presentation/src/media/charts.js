// 장면마다 하나씩 쓰는 그림입니다. 길이와 칸 수는 모두 수치 ID에서 계산합니다.
import { BUDGET, CASCADE, TOTAL, budgetHeight, budgetSteps, budgetTile, cascade } from './layout.js';
import { el, fillFromBottom, hatch, tiles } from './svg.js';

const text = (x, y, body, cls = '', attrs = {}) => el('text', { x, y, class: `tx ${cls}`, ...attrs }, body);
const line = (d, cls = 's-key', width = 2, attrs = {}) => el('path', { d, class: cls, 'stroke-width': width, ...attrs });
const svg = (width, height, body, attrs = {}) =>
  el('svg', { viewBox: `0 0 ${width} ${height}`, 'aria-hidden': 'true', focusable: 'false', ...attrs }, body);
const at = (steps) => ({ 'data-at': steps });

const LEAF_GRID = { side: 100, pitch: 6.4, pick: [62, 41] };

export function leafGrid() {
  const { side, pitch, pick } = LEAF_GRID;
  const size = side * pitch;
  let d = '';
  for (let row = 0; row < side; row += 1) {
    let skip = 0;
    d += `M${pitch / 2} ${Math.round((row + 0.5) * pitch * 10) / 10}`;
    let first = true;
    for (let col = 0; col < side; col += 1) {
      if (row === pick[1] && col === pick[0]) skip = 1;
      else {
        d += first ? 'h0' : `m${pitch * (1 + skip)} 0h0`;
        skip = 0;
        first = false;
      }
    }
  }
  const [cx, cy] = [(pick[0] + 0.5) * pitch, (pick[1] + 0.5) * pitch];
  return svg(
    size,
    size,
    [
      el('path', { d, class: 's-line', 'stroke-width': 3.4, 'stroke-linecap': 'square', 'data-tile': true, 'data-state': 'pending', 'data-count': side * side - 1 }),
      el('circle', { cx, cy, r: 27, class: 'f-soft' }),
      el('circle', { cx, cy, r: 24, class: 'f-none s-key', 'stroke-width': 3 }),
      el('rect', { x: cx - 8, y: cy - 8, width: 16, height: 16, class: 'f-key', 'data-tile': true, 'data-state': 'open', 'data-count': 1 }),
      line(`M-70 ${cy}H${cx - 24}`, 's-key on-deck', 2.5),
      line(`M${cx} -40V${cy - 24}`, 's-key on-flow', 5),
    ],
    { overflow: 'visible' },
  );
}

export function tailStrips(ctx) {
  const leaves = ['tail.head_leaves', 'tail.mid_leaves', 'tail.few_leaves'].map((id) => ctx.value(id) / ctx.value('p.leaves'));
  const products = ['tail.head_products', 'tail.mid_products', 'tail.few_products'].map(ctx.value);
  const shade = ['f-line', 'f-rule', 'f-key'];
  const names = ['head', 'mid', 'few'];
  const bars = (shares, y, kind) =>
    shares.map((share, i) =>
      el('rect', {
        x: shares.slice(0, i).reduce((a, b) => a + b, 0) * 1000,
        y,
        width: share * 1000,
        height: 64,
        class: shade[i],
        'data-bar': `tail.${names[i]}_${kind}`,
        'data-bar-of': kind === 'leaves' ? 'p.leaves' : undefined,
      }),
    );
  const sum = (list, n) => list.slice(0, n).reduce((a, b) => a + b, 0) * 1000;
  const gaps = (list, from) => [1, 2].map((i) => line(`M${sum(list, i)} ${from}`, 's-soft', 3, { 'vector-effect': 'non-scaling-stroke' }));
  const link = (i) => `M${sum(leaves, i)} 68L${sum(products, i)} 172H${sum(products, i + 1)}L${sum(leaves, i + 1)} 68z`;
  return svg(
    1000,
    240,
    [
      el('g', { 'data-in': 1 }, el('g', { class: 'grow-x' }, bars(leaves, 0, 'leaves'), gaps(leaves, '0V64'))),
      el(
        'g',
        { 'data-in': 2, style: '--i:2' },
        el('path', { d: link(2), class: 'f-tint' }),
        [1, 2].map((i) => line(`M${sum(leaves, i)} 68L${sum(products, i)} 172`, 's-line', 1.5, { 'vector-effect': 'non-scaling-stroke' })),
      ),
      el('g', { 'data-in': 2 }, el('g', { class: 'grow-x' }, bars(products, 176, 'products'), gaps(products, '176V240'))),
    ],
    { preserveAspectRatio: 'none', class: 'stretch' },
  );
}

/** 예산 선과 견주는 세로 막대. 선을 넘은 부분은 빗금입니다. */
export function detailBars(ctx) {
  const [height, top] = [760, 30];
  const max = ctx.value('detail.vlm');
  const scale = (height - top) / max;
  const limit = ctx.value('p.budget');
  const y = (value) => height - value * scale;
  const column = (id, x) => {
    const value = ctx.value(id);
    return [
      el('rect', { x, y: y(value), width: 280, height: value * scale, class: 'f-line', 'data-bar': id, 'data-axis': 'y' }),
      value > limit ? el('rect', { x: x - 2, y: y(value) - 1, width: 284, height: (value - limit) * scale + 1, class: 'f-soft' }) : '',
    ];
  };
  return {
    limit: 1 - (limit * scale) / height,
    heights: Object.fromEntries(['detail.vlm', 'detail.gvision'].map((id) => [id, 1 - (ctx.value(id) * scale) / height])),
    body: svg(
      1000,
      height,
      [
        el('g', { class: 'grow-y' }, column('detail.vlm', 40)),
        el('g', { class: 'grow-y' }, column('detail.gvision', 520)),
        line(`M0 ${y(limit)}H1000`, 's-key', 3.5, { 'vector-effect': 'non-scaling-stroke' }),
        line(`M0 ${height - 1}H1000`, 's-key', 2, { 'vector-effect': 'non-scaling-stroke' }),
      ],
      { preserveAspectRatio: 'none' },
    ),
  };
}

export function lineOverview(ctx) {
  const shares = ['route.t2', 'route.t3', 'route.t4', 'route.t5'].map(ctx.value);
  const [top, trunk, drop, unit] = [20, 150, 420, 196];
  const forks = [210, 460, 710, 960];
  const halves = shares.map((share) => (share * unit) / 2);
  // 갈림길에 닿기 전 줄기의 아래쪽 높이. 줄기는 위쪽에 붙어 있고 아래쪽부터 빠져나갑니다.
  const floors = shares.map((_, i) => top + trunk * shares.slice(i).reduce((a, b) => a + b, 0));
  let d = `M0 ${top}H${forks[3] - halves[3]}`;
  for (let i = 3; i >= 0; i -= 1) {
    const [x, h] = [forks[i], halves[i]];
    const inner = floors[i + 1] ?? top;
    d += `${i < 3 ? `H${x - h * 0.4}` : ''}C${x + h * 0.5} ${inner} ${x + h} ${inner + 30} ${x + h} ${floors[i] + 90}V${drop}H${x - h}V${floors[i] + 18}Q${x - h} ${floors[i]} ${x - h - 10} ${floors[i]}`;
  }
  return svg(
    1000,
    drop,
    [
      el('path', { d: `${d}H0z`, class: 'f-on-key' }),
      shares.map((share, i) =>
        el('rect', { x: forks[i] - halves[i], y: drop - 60, width: share * unit, height: 60, class: i < 3 ? 'f-on-t' : 'f-paper', 'data-bar': `route.t${i + 2}` }),
      ),
    ],
    { preserveAspectRatio: 'none', class: 'stretch draw-x' },
  );
}

/** 왼쪽에서 들어오는 상품 상자 */
export const parcels = () =>
  svg(
    220,
    150,
    [
      [14, 84, 62, 52],
      [16, 18, 48, 50],
      [92, 50, 78, 70],
    ].map(([x, y, w, h]) => [
      el('rect', { x, y, width: w, height: h, class: 'f-paper s-key', 'stroke-width': 3 }),
      line(`M${x} ${y + h * 0.3}h${w}M${x + w * 0.42} ${y}v${h * 0.3}M${x + w * 0.58} ${y}v${h * 0.3}`, 's-key', 3),
    ]),
    { class: 'parcels' },
  );

export function cascadeStage(ctx, counts) {
  const { width, height, size, pitch, steps } = CASCADE;
  const plan = cascade(counts);
  const seats = plan.layout(steps);
  const label = (x, y, body, cls, attrs) => text(x, y, body, `label ${cls}`, attrs);
  const name = (tier, y, body, step) => label(plan.low(tier), y, body, 'w8', at(step));
  const ring = seats[plan.example];
  const spot = (step) => plan.layout(step)[plan.example].x;
  const chip = (x, w, body, on) =>
    el(
      'g',
      {},
      el('rect', { x, y: 606, width: w, height: 50, class: on ? 'f-key' : 'f-paper s-key', 'stroke-width': 2 }),
      text(x + w / 2, 640, body, `label w7 ${on ? 'f-paper' : ''}`, { 'text-anchor': 'middle' }),
    );
  const strips = Array.from({ length: 8 }, (_, i) => {
    const x = 284 + i * 46;
    return el(
      'g',
      {},
      el('rect', { x, y: 606, width: 38, height: 84, class: i === 5 ? 'f-paper s-key' : 'a-4 s-line', 'stroke-width': i === 5 ? 3 : 1.5 }),
      [622, 636, 650].map((y, k) => line(`M${x + 7} ${y}h${[24, 18, 24][k]}`, i === 5 ? 's-key' : 's-line', 4)),
    );
  });
  const tail = plan.column;
  return svg(
    width,
    height,
    [
      el(
        'g',
        { class: 'tiles' },
        seats.map(({ x, y, state }) =>
          el('rect', { 'data-tile': true, 'data-state': state, width: size, height: size, rx: 2, transform: `translate(${x} ${y})` }),
        ),
      ),
      el(
        'g',
        { class: 'ring', transform: `translate(${ring.x} ${ring.y})` },
        el('rect', { class: 'pulse', x: -5, y: -5, width: size + 10, height: size + 10, rx: 3 }),
        el('rect', { class: 'f-none s-key', x: -5, y: -5, width: size + 10, height: size + 10, rx: 3, 'stroke-width': 3.5 }),
        line(`M${size / 2} ${size + 5}v14`, 's-key', 2.5),
      ),
      label(0, 24, ctx.x('전체 {tile.count}, 모두 미분류'), 'w8', at('1 2')),
      label(0, 570, '예시 상품: 포근 실리콘 이어폰 케이스', 'w7', at('1 2')),
      el('g', at('2'), chip(0, 130, '이어폰'), chip(144, 206, '이어폰 케이스'), chip(364, 130, '충전기'), label(510, 640, '후보', '')),
      label(0, 24, ctx.x('T2 확정 {route.t2}'), 'w8', at('3 4 5 6')),
      name(1, 434, ctx.x('판정 불일치 {entry.t3}'), '3'),
      name(1, 434, ctx.x('T3 확정 {route.t3}'), '4 5 6'),
      name(2, 434, '판정 대기', '4'),
      name(2, 434, ctx.x('T4 {route.t4}'), '5 6'),
      name(3, 434, '미확정', '5'),
      name(3, 434, ctx.x('보류 {route.t5}'), '6'),
      label(spot(3) + 30, 616, '예시 상품: 판정 불일치', 'w7', { ...at('3'), 'text-anchor': 'end' }),
      el('g', at('4'), label(262, 640, '예시 상품의', 'w7', { 'text-anchor': 'end' }), label(262, 674, '상세 이미지', 'w7', { 'text-anchor': 'end' }), strips),
      el(
        'g',
        at('5'),
        el('rect', { x: 268, y: 594, width: 388, height: 100, class: 'f-paper s-key', 'stroke-width': 2.5 }),
        label(288, 634, '“구성품: 케이스 단품”', 'w7'),
        label(288, 674, '→ 이어폰 케이스 확정', 'w8'),
        label(250, 634, '예시 상품의', 'w7', { 'text-anchor': 'end' }),
        label(250, 670, '근거 문장', 'w7', { 'text-anchor': 'end' }),
      ),
      label(spot(6) + 30, 616, '예시 상품: 이어폰 케이스', 'w7', { ...at('6'), 'text-anchor': 'end' }),
      ['T2', 'T3', 'T4', 'T5'].map((tier, i) =>
        el('g', at('7'), label(tail(i), 28, tier, 'w8'), label(tail(i), 58, ctx.x(`{route.t${i + 2}}`), 'w8')),
      ),
      label(spot(7) - 5, 714, '예시 상품', 'w7', at('7')),
    ],
    { class: 'stage-svg', 'data-stage': 'cascade', 'data-now': steps, 'data-counts': counts.join(), 'data-pitch': pitch },
  );
}

/** 가로 막대 하나. 같은 그림 안의 막대는 모두 같은 눈금을 씁니다. */
export function costBar(ctx, id, max, { cls = 'f-line', height = 44, limit: marked = true } = {}) {
  const value = ctx.value(id);
  const limit = ctx.value('p.budget');
  const px = (won) => (won / max) * 1000;
  const over = marked && value > limit;
  return svg(
    1000,
    height,
    [
      el(
        'g',
        { class: 'grow-x' },
        el('rect', { width: px(value), height, class: cls, 'data-bar': id }),
        over ? el('rect', { x: px(limit), width: px(value - limit), height, class: 'f-back' }) : '',
      ),
    ],
    { preserveAspectRatio: 'none', class: 'stretch' },
  );
}

/** 점수나 비율의 가로 막대. full이 막대의 끝입니다. */
export const scoreBar = (ctx, id, full, cls) =>
  svg(1000, 44, el('g', { class: 'grow-x' }, el('rect', { width: (ctx.value(id) / full) * 1000, height: 44, class: cls, 'data-bar': id })), { preserveAspectRatio: 'none', class: 'stretch' });

/** 막대에서 예산을 넘은 구간에 겹쳐 놓는 빗금. 늘어나지 않게 따로 그립니다. */
export const overlay = (id, from, to, back = 'f-paper') =>
  el(
    'svg',
    { class: 'over', 'aria-hidden': 'true', focusable: 'false', style: `left:${from.toFixed(3)}%;width:${(to - from).toFixed(3)}%` },
    el('defs', {}, hatch(id, back)),
    el('rect', { width: '100%', height: '100%', fill: `url(#${id})`, class: 's-stop', 'stroke-width': 3, 'data-over': true }),
  );

export function errorChain(ctx) {
  const [step, depth] = [ctx.value('alt.topdown_step'), 5];
  const pitch = 11;
  const counts = Array.from({ length: depth }, (_, k) =>
    k === depth - 1 ? Math.round(ctx.value('alt.topdown_accuracy') * 100) : Math.round(100 * step ** (k + 1)),
  );
  const part = 142;
  const groups = counts.map((count, k) => {
    const kept = fillFromBottom(count, 10, 10, pitch).map(([x, y]) => [x + k * part + 16, y + 12]);
    const lost = fillFromBottom(100, 10, 10, pitch, count).map(([x, y]) => [x + k * part + 16, y + 12]);
    return el(
      'g',
      { 'data-door': k + 1 },
      line(`M${k * part + 5} 128V3H${k * part + 135}V128`, 's-key', 2.5),
      tiles(kept, 9, 'open', { class: 'f-key' }),
      tiles(lost, 9, 'lost', { class: 'f-none s-line', 'stroke-width': 1 }),
    );
  });
  return svg(part * depth, 130, groups);
}

const GANTT = [
  ['후보 검색', 'time.t1_pass_hours', 'f-t2'],
  ['판정', 'time.decision_api_hours', 'f-t3'],
  ['OCR', 'time.ocr_hours', 'f-t4'],
  ['Batch 응답 대기', 'window', 'f-line'],
];

function ganttParts(ctx) {
  const [total, short] = [ctx.value('hours.sequential'), ctx.value('hours.b')];
  const shares = GANTT.map(([, key]) => ctx.stage[key] / total);
  const count = ctx.value('wave.open');
  const wait = ctx.stage.window;
  const work = short - wait;
  // 묶음마다 앞의 세 단계를 나눠 갖고, 마지막 묶음이 끝나는 시각을 계획값에 맞춥니다.
  const lag = work / (count + 0.6);
  const own = work - lag * (count - 1);
  const front = ctx.stage['time.t1_pass_hours'] + ctx.stage['time.decision_api_hours'] + ctx.stage['time.ocr_hours'];
  const waves = Array.from({ length: count }, (_, i) => {
    let from = i * lag;
    return GANTT.map(([, key]) => {
      const size = key === 'window' ? wait : (ctx.stage[key] / front) * own;
      const piece = [from, size];
      from += size;
      return piece;
    });
  });
  return { total, short, shares, waves };
}

export function ganttWide(ctx) {
  const { total, short, shares, waves } = ganttParts(ctx);
  const [left, scale] = [170, 980 / total];
  let x = left;
  const top = shares.map((share, i) => {
    const w = share * total * scale;
    const part = [
      el('rect', { x, y: 30, width: w, height: 40, class: GANTT[i][2] }),
      i ? line(`M${x} 30v40`, 's-paper', 2) : '',
      text(x + 2, 20, GANTT[i][0], 'w6'),
    ];
    x += w;
    return part;
  });
  const [low, row] = [112, 29];
  const rows = waves.map((parts, r) =>
    el(
      'g',
      { class: 'grow-x', style: `--i:${r + 1}` },
      parts.map(([from, size], i) => [
        el('rect', { x: left + from * scale, y: low + r * row, width: size * scale, height: 23, class: GANTT[i][2] }),
        i ? line(`M${left + from * scale} ${low + r * row}v23`, 's-paper', 2) : '',
      ]),
    ),
  );
  const foot = low + waves.length * row;
  const [endA, endB] = [left + total * scale, left + short * scale];
  return svg(
    1240,
    foot + 46,
    [
      el(
        'g',
        { 'data-in': 1 },
        text(0, 57, '순차 처리', 'w8 big'),
        el('g', { class: 'grow-x' }, top),
        el('rect', { x: left, y: 73, width: total * scale, height: 5, class: 'f-key', 'data-bar': 'hours.sequential' }),
        line(`M${endA} 24V${foot + 14}`, 's-key', 2, { 'stroke-dasharray': '4 5' }),
        text(endA, foot + 38, ctx.x('{hours.sequential}'), 'w8 big', { 'text-anchor': 'middle' }),
        text(left, foot + 38, '시작', 'w6'),
      ),
      el(
        'g',
        { 'data-in': 2 },
        text(0, low + 66, ctx.x('{wave.open} 병렬'), 'w8 big'),
        rows,
        el('rect', { x: left, y: foot + 1, width: short * scale, height: 5, class: 'f-key', 'data-bar': 'hours.b' }),
        line(`M${endB} ${low - 8}V${foot + 14}`, 's-key', 2, { 'stroke-dasharray': '4 5' }),
        text(endB, foot + 38, ctx.x('{hours.b}'), 'w8 big', { 'text-anchor': 'middle' }),
      ),
    ],
    { 'data-only': 'wide' },
  );
}

export function ganttNarrow(ctx) {
  const { total, short, shares, waves } = ganttParts(ctx);
  const [top, scale] = [40, 470 / total];
  let y = top;
  const left = shares.map((share, i) => {
    const h = share * total * scale;
    const part = [
      el('rect', { x: 0, y, width: 44, height: h, class: GANTT[i][2] }),
      i ? line(`M0 ${y}h44`, 's-paper', 2) : '',
      text(58, y + h / 2 + 5, GANTT[i][0], 'w6'),
    ];
    y += h;
    return part;
  });
  const columns = waves.map((parts, r) =>
    el(
      'g',
      { class: 'grow-y down', style: `--i:${r + 1}` },
      parts.map(([from, size], i) => [
        el('rect', { x: 190 + r * 34, y: top + from * scale, width: 26, height: size * scale, class: GANTT[i][2] }),
        i ? line(`M${190 + r * 34} ${top + from * scale}h26`, 's-paper', 2) : '',
      ]),
    ),
  );
  const [endA, endB] = [top + total * scale, top + short * scale];
  return svg(
    350,
    552,
    [
      text(0, 18, '순차 처리', 'w8 big'),
      text(184, 18, ctx.x('{wave.open} 병렬'), 'w8 big'),
      el('g', { class: 'grow-y down' }, left),
      columns,
      el('rect', { x: 47, y: top, width: 4, height: total * scale, class: 'f-key', 'data-bar': 'hours.sequential', 'data-axis': 'y' }),
      el('rect', { x: 181, y: top, width: 4, height: short * scale, class: 'f-key', 'data-bar': 'hours.b', 'data-axis': 'y' }),
      line(`M0 ${endA}H350`, 's-key', 2, { 'stroke-dasharray': '4 5' }),
      line(`M176 ${endB}H350`, 's-key', 2, { 'stroke-dasharray': '4 5' }),
      text(0, endA + 28, ctx.x('{hours.sequential}'), 'w8 big'),
      text(184, endB + 28, ctx.x('{hours.b}'), 'w8 big'),
    ],
    { 'data-only': 'narrow' },
  );
}

export function budgetStage(ctx) {
  const { width, height, size, pitch, frameTop, left, steps } = BUDGET;
  const counts = { base: ctx.value('tiles.base'), cons: ctx.value('tiles.cons'), storm: ctx.value('tiles.storm'), after: ctx.value('tiles.after') };
  const fills = budgetSteps(Object.fromEntries(Object.entries(counts).map(([k, v]) => [k, Math.round(v)])));
  const most = Math.max(...fills);
  const now = fills[steps - 1];
  const wide = 25 * pitch;
  const side = left + wide + 22;
  const label = (x, y, body, cls, attrs) => text(x, y, body, `label ${cls}`, attrs);
  const amount = (step, y, tileId, moneyId) =>
    el('g', at(step), label(side, y, ctx.x(`{${tileId}}`), 'huge w8'), label(side, y + 34, ctx.x(`{${moneyId}}`), 'w7'));
  const cut = (id, name, y) => {
    const from = budgetHeight(ctx.value(id) / ctx.value('p.budget'));
    const d = `M${left - 8} ${from}H${left + wide + 6}L${side - 4} ${y - 7}`;
    return el('g', {}, line(`M${left - 3} ${from}H${left + wide}`, 's-soft', 8), line(d, 's-key', 3.5), label(side, y, `${name} ${ctx.x(`{${id}}`)}`, 'w7'));
  };
  return svg(
    width,
    height,
    [
      el('defs', {}, hatch('h-over', 'f-soft')),
      el(
        'g',
        { class: 'tiles' },
        Array.from({ length: most }, (_, i) => {
          const { x, y, over } = budgetTile(i);
          const state = i < now ? (over ? 'over' : 'spent') : 'pending';
          return el('rect', { 'data-tile': true, 'data-state': state, 'data-over': over ? 'true' : undefined, x, y, width: size, height: size, rx: 1.5, fill: over ? 'url(#h-over)' : undefined });
        }),
      ),
      label(left - 8, frameTop + 20 * pitch + 42, ctx.x('검은 테두리 = 예산 {p.budget}, {tile.count}'), 'w7'),
      amount('2', 420, 'tiles.base', 'total.b'),
      amount('3', 300, 'tiles.cons', 'total.c'),
      amount('4 5', 60, 'tiles.storm', 'storm.before'),
      label(side, 132, '빗금 = 초과분', '', at('4')),
      el('g', at('5'), cut('level.reserve', '차단', 212), cut('level.target', '축소', 256), cut('level.warn', '경보', 312)),
      el('rect', { x: left - 6, y: frameTop - 3, width: wide + 9, height: 20 * pitch + 11, class: 'f-none s-key', 'stroke-width': 5, 'data-frame': true }),
      amount('6', 300, 'tiles.after', 'storm.after'),
      label(side, 372, '예산 이내', '', at('6')),
    ],
    { class: 'stage-svg', 'data-stage': 'budget', 'data-now': steps, 'data-fills': fills.join() },
  );
}

export function costColumn(ctx, scenario) {
  const limit = ctx.value('p.budget');
  let from = 1000;
  const parts = [
    ['infer', 'seg-1'],
    ['train', 'seg-2'],
    ['human', 'seg-3'],
    ['infra', 'seg-4'],
    ['left', 'seg-5'],
  ].map(([part, cls]) => {
    const id = `part.${part}.${scenario}`;
    const h = (ctx.value(id) / limit) * 1000;
    from -= h;
    return el('rect', { x: 0, y: from, width: 100, height: h, class: cls, 'data-bar': id, 'data-axis': 'y', 'vector-effect': 'non-scaling-stroke' });
  });
  return svg(100, 1000, el('g', { class: 'grow-y' }, parts), { preserveAspectRatio: 'none', class: 'stretch' });
}

const RAMPS = [
  ['ramp.S1.share', '{ramp.S1.days}'],
  ['ramp.S2.share', '{ramp.S2.days}'],
  ['ramp.S3.share', '{ramp.S3.days}'],
  ['ramp.S4.share', '{ramp.S4.days}'],
  [null, '이후 {ramp.observe} 모니터링'],
];

/** 배포를 넓혀 가는 격자 다섯 개. 한 칸이 전체의 500분의 1입니다. */
export const rampGrids = (ctx) => {
  const pitch = 9;
  return `<ol class="ramps">${RAMPS.map(([id, days], i) => {
    const open = Math.round((id ? ctx.value(id) : 1) * TOTAL);
    const grid = svg(
      25 * pitch - 1.4,
      20 * pitch - 1.4,
      [
        open < TOTAL ? tiles(fillFromBottom(TOTAL, 25, 20, pitch, open), 7.6, 'pending', { class: 'f-off' }) : '',
        el('g', { class: 'grow-y' }, tiles(fillFromBottom(open, 25, 20, pitch), 7.6, 'open', { class: 'f-paper' })),
      ],
      { 'data-ramp': id ?? 'all' },
    );
    return `<li data-in="${id ? 3 : 4}" style="--i:${id ? i * 2 : 0}"><b>${id ? ctx.t(`{${id}}`) : '100%'}</b>${grid}<span>${ctx.t(days)}</span></li>`;
  }).join('')}</ol>`;
};

/** 단계마다의 날 수. 전수 처리 이틀은 PH1에 들어갑니다. */
function phases(ctx) {
  const run = Math.round(ctx.value('hours.b') / 24);
  const day = ctx.value;
  return [
    ['PH0', ['기존 정확도 측정,', '사전 점검'], day('days.prepare.b') - run],
    ['PH1', ['전체 분류,', '섀도 배포'], run + day('ramp.S0.days')],
    ['PH2', ['셀러 추천,', '{ramp.S1.share}, {ramp.S2.share} 적용'], day('ramp.S1.days') + day('ramp.S2.days')],
    ['PH3', ['{ramp.S3.share} 제한', '자동 적용'], day('ramp.S3.days')],
    ['PH4', ['{ramp.S4.share} 검증 후', '전면 전환'], day('ramp.S4.days') + day('ramp.observe')],
  ].map(([name, words, days]) => ({ name, words, days: Math.round(days) }));
}

export const calendarStrip = (ctx) => stripWide(ctx) + stripNarrow(ctx);

function stripWide(ctx) {
  const list = phases(ctx);
  const total = list.reduce((sum, p) => sum + p.days, 0);
  const pitch = 1090 / total;
  let day = 0;
  // 표시자가 스텝마다 멈추는 자리: 처음, 섀도 배포의 끝, 부분 개방의 끝, 전체의 끝
  const ends = list.map(({ days }, i) => list.slice(0, i).reduce((sum, p) => sum + p.days, 0) + days);
  const stops = [0, ends[1], ends[3], ends[4]].map((days) => (days * pitch).toFixed(2));
  const strip = list.map(({ name, words, days }, i) => {
    const x = day * pitch;
    const cells = Array.from({ length: days }, (_, d) => x + d * pitch);
    day += days;
    return el(
      'g',
      { class: 'phase', 'data-phase': i },
      el('path', { d: cells.map((cx) => `M${Math.round(cx * 100) / 100} 84h${(pitch - 2).toFixed(2)}v40h-${(pitch - 2).toFixed(2)}z`).join(''), class: i % 2 ? 'f-paper' : 'f-on-line', 'data-days': days }),
      line(`M${x} 72V6`, 's-off', 2),
      text(x + 10, 18, name, 'w8'),
      words.map((word, k) => text(x + 10, 41 + k * 21, ctx.x(word), '')),
    );
  });
  const end = day * pitch;
  return svg(
    1240,
    152,
    [
      el('g', { class: 'wipe-x' }, strip),
      line(`M${end + 6} 104H1228M1216 92l13 12-13 12`, 's-paper', 3),
      line(`M${end + 4} 72V6`, 's-off', 2),
      text(end + 16, 18, 'PH5', 'w8'),
      text(end + 16, 41, '상시', ''),
      text(end + 16, 62, '고도화', ''),
      el(
        'g',
        { class: 'today', style: stops.map((x, i) => `--p${i + 1}:${x}px`).join(';'), transform: `translate(${end.toFixed(2)} 0)` },
        el('circle', { class: 'pulse', cx: 0, cy: 138, r: 9 }),
        line('M0 78V138', 's-on-stop', 3),
        el('circle', { cx: 0, cy: 138, r: 8, class: 'f-on-stop' }),
      ),
    ],
    { 'data-only': 'wide', overflow: 'visible' },
  );
}

function stripNarrow(ctx) {
  const list = phases(ctx);
  const total = list.reduce((sum, p) => sum + p.days, 0);
  const pitch = 520 / total;
  let day = 0;
  const strip = list.map(({ name, words, days }, i) => {
    const y = day * pitch;
    const cells = Array.from({ length: days }, (_, d) => y + d * pitch);
    day += days;
    return el(
      'g',
      { class: 'phase', 'data-phase': i },
      el('path', { d: cells.map((cy) => `M0 ${Math.round(cy * 100) / 100}h54v${(pitch - 1.2).toFixed(2)}h-54z`).join(''), class: i % 2 ? 'f-paper' : 'f-on-line', 'data-days': days }),
      line(`M66 ${y + 0.5}H350`, 's-off', 1.5),
      text(70, y + 22, name, 'w8'),
      words.map((word, k) => text(116, y + 22 + k * 19, ctx.x(word), '')),
    );
  });
  const end = day * pitch;
  return svg(
    350,
    end + 50,
    [
      strip,
      line(`M27 ${end + 4}V${end + 44}M16 ${end + 32}l11 13 11-13`, 's-paper', 3),
      line(`M66 ${end + 0.5}H350`, 's-off', 1.5),
      text(70, end + 24, 'PH5', 'w8'),
      text(116, end + 24, '상시 고도화', ''),
    ],
    { 'data-only': 'narrow' },
  );
}

const STATIONS = ['운영 데이터', '정답 정제', '재학습', '개선 모델 배포'];
const STREAMS = ['섀도 불일치', '셀러 수정', '사람 검수'];
const mesh = (x, y, w, h) => [
  el('rect', { x, y, width: w, height: h, class: 'f-paper s-key', 'stroke-width': 2.5 }),
  line(
    w < h
      ? Array.from({ length: 5 }, (_, i) => `M${x} ${y + ((i + 1) * h) / 6}h${w}`).join('')
      : Array.from({ length: 5 }, (_, i) => `M${x + ((i + 1) * w) / 6} ${y}v${h}`).join(''),
    's-key',
    2,
  ),
];

export function flywheelWide(ctx) {
  const [cx, cy, r] = [372, 236, 142];
  const spots = [
    [cx - r, cy],
    [cx, cy - r],
    [cx + r, cy],
    [cx, cy + r],
  ];
  const anchors = [
    [cx - r + 26, cy + 34, 'start'],
    [cx, cy - r - 28, 'middle'],
    [cx + r - 26, cy + 34, 'end'],
    [cx, cy + r + 42, 'middle'],
  ];
  const ys = [76, 236, 396];
  return svg(
    540,
    472,
    [
      el(
        'g',
        { 'data-in': 1 },
        ys.map((y, i) => [
          line(`M0 ${y}H110C170 ${y} 176 ${cy + (y - cy) * 0.12} ${cx - r - 24} ${cy + (y - cy) * 0.06}`, 's-key', 3),
          mesh(64, y - 28, 20, 56),
          text(0, y - 40, STREAMS[i], 'w7'),
        ]),
        line(`M${cx - r - 36} ${cy - 10}l12 10-12 10`, 's-key', 3),
      ),
      el('circle', { cx, cy, r, class: 'f-none s-key', 'stroke-width': 3 }),
      el(
        'g',
        { class: 'wheel', style: `transform-origin:${cx}px ${cy}px` },
        [45, 135, 225, 315].map((deg) => el('path', { d: `M${cx - 9} ${cy - r - 11}l15 11-15 11z`, class: 'f-key', transform: `rotate(${deg} ${cx} ${cy})` })),
      ),
      spots.map(([x, y], i) => [
        el('circle', { cx: x, cy: y, r: 16, class: 'f-paper s-key', 'stroke-width': 3 }),
        el('circle', { cx: x, cy: y, r: 8, class: 'f-stop station', 'data-station': i + 1 }),
      ]),
      STATIONS.map((name, i) => text(anchors[i][0], anchors[i][1], name, 'w8 big', { 'text-anchor': anchors[i][2] })),
      text(cx, cy - 52, '예상 정확도', 'w6', { 'text-anchor': 'middle' }),
      text(cx, cy - 16, ctx.x('{acc.b} → {fly.acc_after}'), 'w8 hub', { 'text-anchor': 'middle' }),
    ],
    { 'data-only': 'wide' },
  );
}

export function flywheelNarrow(ctx) {
  const [x, top, gap] = [96, 190, 92];
  const bottom = top + gap * 3;
  return svg(
    350,
    530,
    [
      STREAMS.map((name, i) => {
        const sx = [56, 175, 294][i];
        return el(
          'g',
          {},
          text(sx, 16, name, 'w7', { 'text-anchor': 'middle' }),
          line(`M${sx} 28V104C${sx} 140 ${x} 128 ${x} ${top - 26}`, 's-key', 3),
          mesh(sx - 28, 52, 56, 20),
        );
      }),
      line(`M${x - 10} ${top - 38}l10 12 10-12`, 's-key', 3),
      line(`M${x} ${top}V${bottom}C${x} ${bottom + 60} 20 ${bottom + 60} 20 ${bottom}V${top}C20 ${top - 54} ${x - 30} ${top - 46} ${x - 16} ${top - 14}`, 's-key', 3),
      [0.5, 1.5, 2.5].map((k) => el('path', { d: `M${x - 11} ${top + gap * k - 8}h22l-11 15z`, class: 'f-key' })),
      el('path', { d: `M9 ${top + gap * 1.5 + 8}h22l-11-15z`, class: 'f-key' }),
      STATIONS.map((name, i) => [
        el('circle', { cx: x, cy: top + gap * i, r: 15, class: 'f-paper s-key', 'stroke-width': 3 }),
        text(x + 32, top + gap * i + 7, name, 'w8 big'),
      ]),
      text(x + 32, bottom + 34, ctx.x('예상 정확도 {acc.b} → {fly.acc_after}'), 'w6'),
    ],
    { 'data-only': 'narrow' },
  );
}

export function affectedGrid(ctx) {
  const pitch = 16;
  const count = Math.round(ctx.value('tax.affected') * TOTAL);
  return svg(25 * pitch - 2, 20 * pitch - 2, [
    tiles(fillFromBottom(TOTAL, 25, 20, pitch, count), 13.5, 'pending', { class: 'f-rule s-line', 'stroke-width': 0.75 }),
    tiles(fillFromBottom(count, 25, 20, pitch), 13.5, 'open', { class: 'f-t3' }),
  ]);
}
