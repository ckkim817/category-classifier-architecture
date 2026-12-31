import { hatchBlock } from '../media/art.js';
import { figure } from '../media/svg.js';
import { facts, from, scene } from './parts.js';

const columns = [
  ['o', '낙관'],
  ['b', '기본'],
  ['c', '보수'],
];
const rows = ['300k', '1m', '3m', '10m'];

export default (ctx) => {
  const cell = (row, col) => {
    const id = `roi.payback.${row}.${col}`;
    const months = ctx.value(id);
    const kind = months === null ? 'never' : months <= ctx.value('roi.max_months') ? 'soon' : 'late';
    return `<td class="${kind}" data-cell="${kind}">${kind === 'never' ? hatchBlock(`h-pay-${row}`) : ''}<b>${ctx.t(`{${id}}`)}</b></td>`;
  };
  return scene(ctx, {
    id: 'S25',
    tone: 'paper',
    steps: 3,
    title: '재학습은 성능 개선 효과와 비용 회수 기간을 함께 고려해 실행',
    body: `<div class="invest">
      ${figure(
        'payback',
        ctx.a('월 신규 상품 수와 시나리오별 회수 기간 표. {vol.1m}에서 낙관 {roi.payback.1m.o}, 기본 {roi.payback.1m.b}, 보수 {roi.payback.1m.c}'),
        `<table>
          <thead><tr><th scope="col">월 신규 상품</th>${columns.map(([, name]) => `<th scope="col">${name}</th>`).join('')}</tr></thead>
          <tbody>${rows.map((row, i) => `<tr${from(1)} style="--i:${i}"><th scope="row">${ctx.t(`{vol.${row}}`)}</th>${columns.map(([col]) => cell(row, col)).join('')}</tr>`).join('')}</tbody>
        </table><p class="note">${ctx.t('검은 칸 = 비용이 {roi.max_months} 안에 회수되는 재학습 실행 구간')}</p>`,
      )}
      <div class="invest-side">
        <div${from(2)}><p class="sub-title">회수 조건</p>${facts(ctx, [
          ['학습 1회 비용', '기본 {roi.cycle.b}, 낙관 {roi.cycle.o}, 보수 {roi.cycle.c}'],
          ['필요한 월 신규 상품', '낙관 {roi.breakeven.o}, 보수 {roi.breakeven.c}'],
        ])}</div>
        <div${from(3)}><p class="sub-title">${ctx.t('초기 예산 {p.budget}과 별도인 월 운영비')}</p>
          <p class="ops-main"><b>${ctx.t('{roi.ops.b}')}</b> <span>${ctx.t('월 신규 {vol.1m} 기준, 기본')}</span></p>
          ${facts(ctx, [
            ['범위', '낙관 {roi.ops.o}, 보수 {roi.ops.c}'],
            ['기본 시나리오 구성', '사람 검수 {ops.human.b}, 모델 추론 {ops.infer.b}'],
          ])}</div>
      </div>
    </div>`,
    says: [['1 2', '증류 학습에도 비용이 발생함. 신규 상품이 적으면 손해이므로 {roi.max_months} 안에 회수되는 물량인지 먼저 확인함.']],
    so: '기본 시나리오에서는 월 신규 상품 {roi.breakeven.b}부터 재학습을 실행하고, 그보다 적으면 품질 이슈가 있을 때만 실행하는 방식으로 운영',
  });
};
