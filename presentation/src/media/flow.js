// 하네스 흐름의 화살표입니다. 상자와 글은 장면이 그리고, 여기에는 선만 둡니다.
import { el } from './svg.js';

const line = (d, cls, attrs = {}) => el('path', { d, class: cls, 'stroke-width': 3, 'stroke-linejoin': 'round', ...attrs });
const draw = (name, width, height, body) => el('svg', { class: name, viewBox: `0 0 ${width} ${height}`, 'aria-hidden': 'true', focusable: 'false' }, body);

/** 다음 단계로 가는 화살표 */
export const arrow = () => draw('arrow', 40, 20, [line('M1 10H36', 's-key draw', { pathLength: 1 }), line('M27 2l10 8-10 8', 's-key tip')]);

/** 미달일 때 앞 단계로 되돌아가는 화살표. 상자 두 개의 가운데를 잇습니다. */
export const loop = () => draw('loop', 276, 52, [line('M262 2V36H14V8', 's-stop draw', { pathLength: 1 }), line('M4 17L14 5l10 12', 's-stop tip')]);
