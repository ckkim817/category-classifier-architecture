// 고정 무대 두 곳의 칸 배치입니다. 지나온 단계가 아니라 지금 단계 번호만으로 정해집니다.

export const TOTAL = 500;
const COLUMNS = 25;

// ---------------------------------------------------------------- 4단계 선별

export const CASCADE = { width: 660, height: 706, pitch: 24, size: 21, steps: 7 };
const TOP = 40;
const LOW = 450;
const GAP = 14;

/** 비율을 500칸으로 나눕니다. 남는 칸은 나머지가 큰 것부터, 같으면 앞의 것부터 받습니다. */
export function apportion(shares, total = TOTAL) {
  const exact = shares.map((share) => Math.round(share * total * 1e6) / 1e6);
  const counts = exact.map(Math.floor);
  const order = exact.map((value, i) => [value - counts[i], i]).sort((a, b) => b[0] - a[0] || a[1] - b[1]);
  for (let left = total - counts.reduce((a, b) => a + b, 0), k = 0; k < left; k += 1) counts[order[k][1]] += 1;
  return counts;
}

/** 섞인 처음 자리. 예시 상품은 언제나 맨 아랫줄 왼쪽에서 출발합니다. */
function shuffled(example) {
  const seats = Array.from({ length: TOTAL }, (_, i) => i);
  let seed = 43;
  for (let i = TOTAL - 1; i > 0; i -= 1) {
    seed = (seed * 16807) % 2147483647;
    const j = seed % (i + 1);
    [seats[i], seats[j]] = [seats[j], seats[i]];
  }
  const home = 19 * COLUMNS + 1;
  const at = seats.indexOf(home);
  [seats[at], seats[example]] = [seats[example], seats[at]];
  return seats;
}

export function cascade(counts) {
  const { pitch } = CASCADE;
  const starts = counts.map((_, tier) => counts.slice(0, tier).reduce((a, b) => a + b, 0));
  const tierOf = (i) => counts.findIndex((n, tier) => i < starts[tier] + n);
  // 줄을 다섯으로 세우든 스물다섯으로 세우든 T4의 맨 아랫줄에 놓이는 칸
  const example = starts[2] + 24;
  const seats = shuffled(example);
  const lowColumns = counts.slice(1).map((n) => Math.ceil(n / 5));
  const tall = counts.map((n) => Math.ceil(n / 25));

  const at = (i, step) => {
    const tier = tierOf(i);
    const k = i - starts[tier];
    const decided = step >= tier + 3;
    const state = !decided ? 'pending' : ['t2', 't3', 't4', 't5'][tier];
    if (step <= 2) {
      const seat = seats[i];
      return { x: (seat % COLUMNS) * pitch, y: TOP + Math.floor(seat / COLUMNS) * pitch, state };
    }
    if (step === 7) {
      const before = tall.slice(0, tier).reduce((a, b) => a + b, 0);
      return { x: (before + Math.floor(k / 25)) * pitch + tier * 50, y: 74 + (k % 25) * pitch, state };
    }
    if (tier === 0) return { x: (k % 26) * pitch, y: TOP + Math.floor(k / 26) * pitch, state };
    const before = lowColumns.slice(0, tier - 1).reduce((a, b) => a + b, 0);
    const opened = Math.max(0, Math.min(tier - 1, step - 3));
    return { x: (before + Math.floor(k / 5)) * pitch + opened * GAP, y: LOW + (k % 5) * pitch, state };
  };
  const column = (tier) => tall.slice(0, tier).reduce((a, b) => a + b, 0) * pitch + tier * 50;
  const low = (tier) => lowColumns.slice(0, tier - 1).reduce((a, b) => a + b, 0) * pitch + (tier - 1) * GAP;
  return {
    example,
    tierOf,
    column,
    low,
    layout: (step) => Array.from({ length: TOTAL }, (_, i) => at(i, step)),
  };
}

// ---------------------------------------------------------------- 예산 틀

export const BUDGET = { width: 700, height: 672, pitch: 19, size: 16, steps: 6, frameTop: 236, left: 8 };

/** 아래에서 위로 차오릅니다. 500칸을 넘으면 틀 위에 쌓입니다. */
export function budgetTile(i) {
  const { pitch, frameTop, left } = BUDGET;
  const row = Math.floor(i / COLUMNS);
  const over = i >= TOTAL;
  const y = over ? frameTop - 12 - (row - 19) * pitch : frameTop + 4 + (19 - row) * pitch;
  return { x: left + (i % COLUMNS) * pitch, y, over };
}

/** 단계마다 차 있는 칸 수 */
export const budgetSteps = ({ base, cons, storm, after }) => [0, base, cons, storm, storm, after];

export const budgetHeight = (share) => BUDGET.frameTop + 2.5 + 20 * BUDGET.pitch * (1 - share);
