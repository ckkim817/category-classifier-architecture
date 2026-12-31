// SVG 글자열을 만드는 작은 도구입니다. 빌드와 브라우저가 함께 씁니다.

const round = (n) => (typeof n === 'number' ? Math.round(n * 100) / 100 : n);

export function el(name, attrs = {}, ...children) {
  const list = Object.entries(attrs)
    .filter(([, value]) => value !== undefined && value !== null && value !== false)
    .map(([key, value]) => ` ${key}="${value === true ? '' : round(value)}"`)
    .join('');
  return `<${name}${list}>${children.flat(9).join('')}</${name}>`;
}

/** 이름과 값이 든 그림 하나. label은 그림을 보지 못하는 사람에게 읽어 줄 글입니다. */
export const figure = (name, label, body, attrs = {}) =>
  el('div', { 'data-viz': name, role: 'img', 'aria-label': label, ...attrs }, body);

export const art = (width, height, body, attrs = {}) =>
  el('svg', { viewBox: `0 0 ${width} ${height}`, 'aria-hidden': 'true', focusable: 'false', ...attrs }, body);

/** 같은 상태의 칸을 path 하나로 그립니다. 하위 경로 하나가 칸 하나입니다. */
export const tiles = (points, size, state, attrs = {}) =>
  el('path', {
    'data-tile': true,
    'data-state': state,
    'data-count': points.length,
    d: points.map(([x, y]) => `M${round(x)} ${round(y)}h${size}v${size}h-${size}z`).join(''),
    ...attrs,
  });

/** 왼쪽 아래부터 가로로 채우는 격자의 좌표입니다. */
export function fillFromBottom(count, columns, rows, pitch, from = 0) {
  const points = [];
  for (let i = from; i < count; i += 1) points.push([(i % columns) * pitch, (rows - 1 - Math.floor(i / columns)) * pitch]);
  return points;
}

/** 빗금 무늬. 넘친 칸과 회수하지 못하는 칸에만 씁니다. */
export const hatch = (id, back) =>
  el(
    'pattern',
    { id, width: 6, height: 6, patternUnits: 'userSpaceOnUse', patternTransform: 'rotate(45)' },
    el('rect', { width: 6, height: 6, class: back }),
    el('rect', { width: 3.2, height: 6, class: 'f-stop' }),
  );
