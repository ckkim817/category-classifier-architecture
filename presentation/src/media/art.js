// 상품과 설비 그림입니다. 실제 상표나 사진 없이 선과 면으로만 그립니다.
import { art, el, hatch } from './svg.js';

const p = (d, cls, attrs = {}) => el('path', { d, class: cls, ...attrs });

/** 본품: 충전함과 이어폰 한 쌍 */
export const earbuds = (attrs = {}) =>
  art(
    200,
    160,
    [
      p('M46 92h108a16 16 0 0 1 16 16v14a30 30 0 0 1-30 30H60a30 30 0 0 1-30-30v-14a16 16 0 0 1 16-16z', 'a-4 s-key'),
      p('M30 114h140', 's-key'),
      el('circle', { cx: 100, cy: 130, r: 3.5, class: 'f-key' }),
      p('M66 26a21 21 0 1 1 13 38v26a7 7 0 0 1-14 0V62a21 21 0 0 1 1-36z', 'a-1 s-key'),
      p('M134 26a21 21 0 1 0-13 38v26a7 7 0 0 0 14 0V62a21 21 0 0 0-1-36z', 'a-1 s-key'),
      el('ellipse', { cx: 84, cy: 42, rx: 6, ry: 10, class: 'a-3' }),
      el('ellipse', { cx: 116, cy: 42, rx: 6, ry: 10, class: 'a-3' }),
    ],
    attrs,
  );

/** 액세서리: 고리가 달린 말랑한 덮개 */
export const pouch = (attrs = {}) =>
  art(
    200,
    160,
    [
      p('M160 46c22-26 40 6 18 22', 's-key'),
      el('circle', { cx: 157, cy: 55, r: 9, class: 'a-4 s-key' }),
      p('M58 44h72a28 28 0 0 1 28 28v36a36 36 0 0 1-36 36H66a36 36 0 0 1-36-36V72a28 28 0 0 1 28-28z', 'a-1 s-key'),
      p('M31 82c40 9 86 9 126 0', 's-key'),
      p('M48 60c6-6 14-7 24-7', 's-paper'),
      el('circle', { cx: 94, cy: 108, r: 9, class: 'a-2 s-key' }),
    ],
    attrs,
  );

const PIECE = { width: 320, height: 112 };

/** 세로로 긴 상세페이지 한 장의 그림 */
function tallContent() {
  const { width, height: part } = PIECE;
  const at = (i) => i * part;
  const words = (y, text, size = 15, cls = 'f-key', attrs = {}) =>
    el('text', { x: 160, y, 'text-anchor': 'middle', 'font-size': size, class: cls, 'data-decor': true, ...attrs }, text);
  const nest = (body, x, y, w, h) => el('g', { transform: `translate(${x} ${y})` }, el('svg', { viewBox: '0 0 200 160', width: w, height: h }, body));
  const pouchBody = pouch().replace(/^<svg[^>]*>|<\/svg>$/g, '');
  const budsBody = earbuds().replace(/^<svg[^>]*>|<\/svg>$/g, '');
  const bars = (y, list) => list.map((w, i) => el('rect', { x: 160 - w / 2, y: y + i * 13, width: w, height: 5, class: 'a-2' }));
  const content = [
    el('rect', { width, height: part * 2, class: 'a-4' }),
    words(44, '포근 실리콘', 27, 'f-key w8'),
    words(74, '이어폰 케이스', 27, 'f-key w8'),
    nest(pouchBody, 84, 92, 152, 122),
    words(at(2) + 42, '말랑한 촉감, 가벼운 두께', 17, 'f-key w7'),
    bars(at(2) + 62, [210, 180, 120]),
    el('rect', { x: 24, y: at(3), width: 272, height: part - 14, class: 'a-1' }),
    el('circle', { cx: 88, cy: at(3) + 49, r: 30, class: 'a-2' }),
    el('circle', { cx: 160, cy: at(3) + 49, r: 30, class: 'a-4' }),
    el('circle', { cx: 232, cy: at(3) + 49, r: 30, class: 'a-3' }),
    words(at(4) + 34, '생활 방수, 충격 흡수', 17, 'f-key w7'),
    bars(at(4) + 54, [230, 200, 214, 130]),
    el('rect', { x: 24, y: at(5) + 4, width: 130, height: part - 18, class: 'a-4' }),
    el('rect', { x: 166, y: at(5) + 4, width: 130, height: part - 18, class: 'a-2' }),
    nest(pouchBody, 40, at(5) + 14, 98, 78),
    nest(budsBody, 182, at(5) + 14, 98, 78),
    el('rect', { x: 14, y: at(6) + 12, width: 292, height: part - 24, class: 'f-paper s-key', 'stroke-width': 2 }),
    words(at(6) + 50, '구성품: 케이스 단품', 21, 'f-key w8'),
    words(at(6) + 78, '(이어폰 본체 미포함)', 17, 'f-key w7'),
    bars(at(7) + 24, [240, 214, 226, 190, 150]),
    el('rect', { y: at(8), width, height: part, class: 'a-3' }),
    words(at(8) + 50, '색상 안내', 17, 'f-paper w7'),
    [70, 115, 160, 205, 250].map((cx) => el('circle', { cx, cy: at(8) + 78, r: 13, class: 'a-2' })),
    words(at(9) + 36, '세탁 방법', 17, 'f-key w7'),
    bars(at(9) + 56, [200, 226, 170]),
    el('rect', { x: 24, y: at(10) + 8, width: 272, height: part - 20, class: 'a-2' }),
    nest(pouchBody, 106, at(10) + 12, 108, 86),
    words(at(11) + 36, '배송과 교환 안내', 17, 'f-key w7'),
    bars(at(11) + 54, [240, 220, 230]),
  ];
  return [el('rect', { width, height: part * 12, class: 'f-paper' }), content];
}

export const tallPage = (pieces) =>
  art(PIECE.width, PIECE.height * pieces, [
    tallContent(),
    el('rect', { x: 0.75, y: 0.75, width: PIECE.width - 1.5, height: PIECE.height * pieces - 1.5, class: 'f-none s-key', 'stroke-width': 1.5 }),
  ]);

/** 같은 그림을 조각으로 잘라, 세로 한 줄과 두 줄 격자를 오갈 수 있게 합니다. */
export function tallPieces(pieces) {
  const { width, height } = PIECE;
  const rows = Math.ceil(pieces / 2);
  const shape = el('symbol', { id: 'tall-page', viewBox: `0 0 ${width} ${height * pieces}` }, tallContent());
  const parts = Array.from({ length: pieces }, (_, i) =>
    el(
      'svg',
      { 'data-piece': true, class: 'piece', viewBox: `0 0 ${width} ${height}`, style: `--col:${Math.floor(i / rows)};--row:${i % rows};--n:${i}`, 'aria-hidden': 'true', focusable: 'false' },
      el('svg', { x: 0, y: 0, width, height, viewBox: `0 ${i * height} ${width} ${height}` }, el('use', { href: '#tall-page', width, height: height * pieces })),
      el('rect', { x: 1, y: 1, width: width - 2, height: height - 2, class: 'f-none s-key', 'stroke-width': 2 }),
      i ? p(`M0 1H${width}`, 's-stop cut', { 'data-cut': true, 'stroke-width': 4, 'stroke-dasharray': '12 9' }) : '',
    ),
  );
  return `${el('svg', { class: 'defs', 'aria-hidden': 'true', focusable: 'false', width: 0, height: 0 }, shape)}<div class="pieces" style="--rows:${rows}">${parts.join('')}</div>`;
}

/** 서버 두 대와 오가는 화살표. 지워지는 그림입니다. */
export const servers = () => {
  const box = (x, y) => [
    el('rect', { x, y, width: 150, height: 92, class: 'f-paper s-key', 'stroke-width': 2.5 }),
    [18, 42, 66].map((dy) => [
      el('path', { d: `M${x + 16} ${y + dy + 5}h84`, class: 's-line', 'stroke-width': 6 }),
      el('circle', { cx: x + 130, cy: y + dy + 5, r: 4.5, class: 'f-key' }),
    ]),
  ];
  return art(
    520,
    270,
    [
      el('rect', { x: 14, y: 84, width: 128, height: 102, class: 'f-soft s-key', 'stroke-width': 2.5 }),
      p('M36 112h84M36 135h84M36 158h52', 's-key', { 'stroke-width': 3 }),
      p('M154 108C214 60 262 58 326 66', 's-key', { 'stroke-width': 2.5 }),
      p('M316 56l12 10-14 8', 's-key', { 'stroke-width': 2.5 }),
      p('M326 208C262 218 214 212 154 164', 's-key', { 'stroke-width': 2.5 }),
      p('M168 164l-15-1 1 15', 's-key', { 'stroke-width': 2.5 }),
      box(340, 22),
      box(340, 156),
      p('M10 252L510 18', 's-paper', { 'stroke-width': 15 }),
      p('M10 252L510 18', 's-key', { 'stroke-width': 6, 'data-strike': true }),
    ],
    { class: 'sketch' },
  );
};

/** 워커 메모리에 올린 인덱스: 카테고리마다 벡터 한 줄이고, 가장 가까운 줄 하나를 고릅니다. */
export const memoryIndex = () =>
  art(
    520,
    270,
    [
      el('rect', { x: 60, y: 22, width: 400, height: 226, class: 'f-soft s-key', 'stroke-width': 3 }),
      p('M60 58h400', 's-key', { 'stroke-width': 3 }),
      [80, 98, 116].map((cx) => el('circle', { cx, cy: 40, r: 5, class: 'f-key' })),
      [0, 1, 2, 3, 4].map((row) => {
        const y = 74 + row * 33;
        const on = row === 2;
        return [
          el('rect', { x: 84, y, width: 24, height: 24, class: on ? 'f-t3' : 'f-key' }),
          Array.from({ length: 11 }, (_, k) => el('rect', { x: 124 + k * 29, y, width: 24, height: 24, class: on ? 'f-t3' : k * 7 % 5 < 2 + (row % 2) ? 'f-line' : 'f-rule' })),
        ];
      }),
      el('rect', { x: 76, y: 132, width: 378, height: 40, class: 'f-none s-t3', 'stroke-width': 3.5 }),
    ],
    { class: 'sketch' },
  );

/** 이전 버전에서 새 버전으로 한 번에 바꾸는 화살표 */
export const bundleSwap = () =>
  art(
    520,
    270,
    [
      el('rect', { x: 14, y: 96, width: 200, height: 146, class: 'f-soft s-line', 'stroke-width': 2.5, 'stroke-dasharray': '8 7' }),
      el('rect', { x: 306, y: 96, width: 200, height: 146, class: 'f-paper s-key', 'stroke-width': 4 }),
      [44, 336].map((x, i) => [0, 1, 2, 3].map((k) => p(`M${x} ${128 + k * 27}h${[140, 104, 126, 84][k]}`, i ? 's-key' : 's-line', { 'stroke-width': 7 }))),
      p('M114 82C176 8 344 8 398 74', 's-key', { 'stroke-width': 4 }),
      p('M402 52l-2 25-25-4', 's-key', { 'stroke-width': 4 }),
    ],
    { class: 'sketch' },
  );

/** 배포 기준 하나: 통과하면 다음으로, 미달이면 앞 단계로 */
export const gate = () =>
  art(
    300,
    230,
    [
      p('M0 176H300', 's-off', { 'stroke-width': 3 }),
      p('M92 176V24H208V176', 's-paper', { 'stroke-width': 5 }),
      p('M92 24l44 20v152l-44-20z', 'f-off s-paper', { 'stroke-width': 3 }),
      el('circle', { cx: 126, cy: 116, r: 4.5, class: 'f-paper' }),
      p('M0 112H78', 's-paper', { 'stroke-width': 3 }),
      p('M222 112H290', 's-paper', { 'stroke-width': 3 }),
      p('M280 102l11 10-11 10', 's-paper', { 'stroke-width': 3 }),
      p('M236 128C250 226 60 238 26 142', 's-on-stop draw', { 'data-in': 2, 'stroke-width': 3.5, pathLength: 1 }),
      p('M18 158l7-18 16 11', 's-on-stop tip', { 'data-in': 2, 'stroke-width': 3.5 }),
    ],
    { class: 'sketch' },
  );

/** 카테고리 나무의 변화 한 쌍. kind에 따라 바뀐 칸만 다르게 그립니다. */
export function treePair(kind) {
  const node = (x, y, cls) => el('rect', { x: x - 13, y: y - 13, width: 26, height: 26, class: cls, 'stroke-width': 2.5 });
  const edge = (x1, y1, x2, y2, cls = 's-key') => p(`M${x1} ${y1}V${(y1 + y2) / 2}H${x2}V${y2}`, cls, { 'stroke-width': 2.5 });
  const gone = { 'stroke-width': 2.5, 'stroke-dasharray': '5 5' };
  const plain = 'f-paper s-key';
  const fresh = 'f-t3 s-t3';
  const tree = (dx, leaves) => [
    leaves.map(([x, cls, ghost]) => (ghost ? p(`M${dx + 100} 30V62H${dx + x}V94`, 's-line', gone) : edge(dx + 100, 30, dx + x, 94, cls === fresh ? 's-t3' : 's-key'))),
    node(dx + 100, 30, 'f-key s-key'),
    leaves.map(([x, cls, ghost]) => (ghost ? el('rect', { x: dx + x - 13, y: 81, width: 26, height: 26, class: 'f-paper s-line', ...gone }) : node(dx + x, 94, cls))),
  ];
  const [before, after] = {
    add: [[[60, plain], [140, plain]], [[40, plain], [100, plain], [160, fresh]]],
    split: [[[60, plain], [140, 'f-key s-key']], [[40, plain], [120, fresh], [170, fresh]]],
    merge: [[[40, plain], [110, 'f-key s-key'], [165, 'f-key s-key']], [[60, plain], [140, fresh]]],
    drop: [[[40, plain], [100, plain], [160, 'f-key s-key']], [[40, plain], [100, plain], [160, plain, true]]],
  }[kind];
  return art(
    460,
    124,
    [tree(0, before), p('M212 62h34M236 52l11 10-11 10', 's-key', { 'stroke-width': 2.5 }), tree(258, after)],
    { class: 'sketch' },
  );
}

/** 회수하지 못하는 칸의 빗금 바탕 */
export const hatchBlock = (id) =>
  el(
    'svg',
    { class: 'hatched', 'aria-hidden': 'true', focusable: 'false', width: '100%', height: '100%' },
    el('defs', {}, hatch(id, 'f-paper')),
    el('rect', { width: '100%', height: '100%', fill: `url(#${id})` }),
  );

const thick = { 'stroke-width': 3 };

/** T1이 하는 일: 임베딩 공간에서 상품과 가까운 카테고리를 찾습니다. */
export const mapSketch = () => {
  const far = [[34, 40], [70, 150], [118, 28], [52, 96], [262, 34], [290, 92], [276, 160], [228, 176], [122, 172], [196, 18]];
  const near = [[150, 70], [188, 62], [206, 98], [142, 112], [178, 132]];
  return art(
    320,
    200,
    [
      el('rect', { x: 2, y: 2, width: 316, height: 196, class: 'f-soft s-key', ...thick }),
      far.map(([cx, cy]) => el('circle', { cx, cy, r: 7, class: 'f-line' })),
      el('circle', { cx: 174, cy: 96, r: 60, class: 'f-none s-t3', ...thick, 'stroke-dasharray': '9 7' }),
      near.map(([cx, cy]) => p(`M174 96L${cx} ${cy}`, 's-t3', { 'stroke-width': 2.5 })),
      near.map(([cx, cy]) => el('circle', { cx, cy, r: 8, class: 'f-t3' })),
      el('circle', { cx: 174, cy: 96, r: 11, class: 'f-key' }),
    ],
    { class: 'sketch' },
  );
};

/** T2와 T3이 하는 일: 텍스트를 생성하지 않고 후보 하나를 고릅니다. */
export const pickSketch = () =>
  art(
    320,
    200,
    [0, 1, 2, 3].map((i) => {
      const y = 6 + i * 49;
      const on = i === 2;
      return [
        el('rect', { x: 2, y, width: 316, height: 40, class: on ? 'f-paper s-t3' : 'f-soft s-line', 'stroke-width': on ? 4 : 2.5 }),
        el('circle', { cx: 28, cy: y + 20, r: 10, class: on ? 'f-t3' : 'f-paper s-line', 'stroke-width': 2.5 }),
        on ? p(`M22 ${y + 20}l5 5 8-10`, 's-paper', thick) : '',
        p(`M56 ${y + 20}h${[180, 132, 210, 158][i]}`, on ? 's-key' : 's-line', { 'stroke-width': 7 }),
      ];
    }),
    { class: 'sketch' },
  );

/** T4가 하는 일: 이미지에서 추출한 텍스트에서 근거 문장을 찾습니다. */
export const quoteSketch = () =>
  art(
    320,
    200,
    [
      el('rect', { x: 34, y: 2, width: 200, height: 196, class: 'f-paper s-key', ...thick }),
      [32, 58, 136, 162].map((y, i) => p(`M58 ${y}h${[150, 120, 138, 96][i]}`, 's-line', { 'stroke-width': 7 })),
      el('rect', { x: 50, y: 82, width: 168, height: 32, class: 'f-tint' }),
      p('M58 98h138', 's-key', { 'stroke-width': 8 }),
      el('circle', { cx: 230, cy: 110, r: 42, class: 'f-none s-t3', 'stroke-width': 6 }),
      p('M260 142l38 42', 's-t3', { 'stroke-width': 10 }),
    ],
    { class: 'sketch' },
  );

/** OCR이 하는 일: 분할한 이미지에서 텍스트를 추출합니다. */
export const readSketch = () =>
  art(
    320,
    200,
    [
      el('rect', { x: 2, y: 20, width: 122, height: 160, class: 'a-2 s-key', ...thick }),
      el('circle', { cx: 63, cy: 74, r: 28, class: 'a-4 s-key', ...thick }),
      [124, 144, 164].map((y, i) => p(`M24 ${y}h${[78, 62, 70][i]}`, 's-key', { 'stroke-width': 6 })),
      p('M140 100h34M163 88l13 12-13 12', 's-key', { 'stroke-width': 4 }),
      el('rect', { x: 194, y: 20, width: 124, height: 160, class: 'f-paper s-t3', 'stroke-width': 4 }),
      [52, 80, 108, 136].map((y, i) => p(`M212 ${y}h${[88, 66, 80, 52][i]}`, 's-key', { 'stroke-width': 7 })),
    ],
    { class: 'sketch' },
  );
