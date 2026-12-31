import { costColumn } from '../media/charts.js';
import { figure } from '../media/svg.js';
import { scene } from './parts.js';

const columns = [
  ['o', '낙관'],
  ['b', '기본'],
  ['c', '보수'],
];
const items = [
  ['infer', '모델 호출', '모델'],
  ['train', '학습'],
  ['human', '사람 라벨링', '라벨링'],
  ['infra', '인프라 운영(예비비 포함)', '인프라'],
  ['left', '잔여 예산', '잔여'],
];

export default (ctx) => {
  // 이름표는 구간이 가장 넓은 보수 막대 옆에 한 번만 붙입니다.
  let from = 100;
  const names = items.map(([part, full, short]) => {
    const share = (ctx.value(`part.${part}.c`) / ctx.value('p.budget')) * 100;
    from -= share;
    return `<li style="top:${(from + share / 2).toFixed(3)}%">${short ?? full}</li>`;
  });
  return scene(ctx, {
    id: 'S20',
    tone: 'paper',
    steps: 3,
    title: '1회 전수 처리 총비용, 세 시나리오 모두 {p.budget} 이내',
    body: `<div class="cost">
      ${figure(
        'cost-stack',
        ctx.a('세 시나리오의 누적 비용 막대. 낙관 {total.o}, 기본 {total.b}, 보수 {total.c}, 예산 선 {p.budget}'),
        `<p class="limit"><span>${ctx.t('예산 {p.budget}')}</span></p>
        ${columns.map(([id]) => `<div class="column" data-col="${id}">${costColumn(ctx, id)}${id === 'c' ? `<ul class="names">${names.join('')}</ul>` : ''}</div>`).join('')}
        ${columns.map(([id, name]) => `<p class="total" data-col="${id}"><span>${name}</span> <b>${ctx.t(`{total.${id}}`)}</b></p>`).join('')}`,
      )}
      <table>
        <thead><tr><th scope="col">항목</th>${columns.map(([id, name]) => `<th scope="col" data-col="${id}">${name}</th>`).join('')}</tr></thead>
        <tbody>${items
          .map(
            ([part, name]) => `<tr><th scope="row">${name}</th>${columns.map(([id]) => `<td data-col="${id}">${ctx.t(`{part.${part}.${id}}`)}</td>`).join('')}</tr>`,
          )
          .join('')}</tbody>
      </table>
    </div>`,
    says: [['1', '모델 호출 비용뿐 아니라 학습, 라벨링, 인프라 운영 비용까지 모두 포함한 결과임.']],
    so: '보수 시나리오에서도 예산이 {part.left.c} 남음. 이어서 이 구조를 프로덕션에 안전하게 배포하는 방법을 설명함.',
  });
};
