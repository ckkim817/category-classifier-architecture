import { lineOverview, parcels } from '../media/charts.js';
import { figure } from '../media/svg.js';
import { dfn, facts, from, scene } from './parts.js';

const exits = [
  ['즉시 확정', '{route.t2}', '두 모델의 결과 일치'],
  ['추가 분석 후 확정', '{route.t3}', '상세 이미지까지 분석'],
  ['최종 판정 후 확정', '{route.t4}', '이미지 속 텍스트를 근거로 판정'],
  ['보류', '{route.t5}', '확정하지 않고 사람이 검수'],
];

export default (ctx) => {
  const [, number] = ctx.text('total.b').match(/^([\d,]+)만 원$/) ?? [];
  const total = number ? `<span data-fig="total.b"><b data-count-up>${number}</b>만 원</span>` : ctx.t('{total.b}');
  return scene(ctx, {
    id: 'S10',
    tone: 'key-tone',
    steps: 3,
    title: '해결 방안: 쉬운 상품은 먼저 확정, 어려운 상품만 추가 분석',
    body: `<div class="verdict-row">
      <p class="verdict"${from(1)}><span>기본 시나리오</span> <strong>${total}</strong> <span class="rest">${ctx.t('처리 시간 {hours.b}, 예상 정확도 {acc.b}')}</span></p>
      ${facts(ctx, [
        ['보수 시나리오', '{total.c}, 예상 정확도 {acc.c}', 3],
        ['낙관 시나리오', '{total.o}, 예상 정확도 {acc.o}', 3],
        [dfn('정밀도'), '모델이 확정한 결과 중 실제 정답 비율, 자동 확정 구간 예상치 {precision.b}', 3],
        ['전제', '실제 상품 데이터를 확보하기 전이라 정확도는 모두 예상치', 3],
      ])}
    </div>
    ${figure(
      'line-overview',
      ctx.a('상품이 네 구간에서 {route.t2}, {route.t3}, {route.t4}, {route.t5}로 나뉘어 처리되는 캐스케이드 그림'),
      `<div class="line"${from(2)}>${lineOverview(ctx)}${parcels()}</div><ol class="exits">${exits
        .map(([name, share, what], i) => `<li${from(2)} style="--i:${i * 3 + 4}"><b>${ctx.t(share)}</b> <span>${name}</span> <small>${what}</small></li>`)
        .join('')}</ol>`,
    )}`,
    says: [['2', '확신도가 높은 상품은 앞 단계에서 확정하고, 남은 상품만 더 비싼 모델로 넘기는 캐스케이드 구조로 설계함.']],
    so: '{total.b}으로 모든 상품을 분류할 수 있는 구조이며, 단계별 역할, 모델 선정 근거, 비용 순으로 이어서 설명',
  });
};
