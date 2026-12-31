import { tailStrips } from '../media/charts.js';
import { figure } from '../media/svg.js';
import { dfn, facts, from, scene } from './parts.js';

const row = (ctx, cls, step, items) =>
  `<ul class="strip-labels ${cls}"${from(step)}>${items.map(([name, body]) => `<li><b>${name}</b> ${ctx.t(body)}</li>`).join('')}</ul>`;

export default (ctx) =>
  scene(ctx, {
    id: 'S06',
    tone: 'soft',
    steps: 3,
    title: '이슈 1. 카테고리 절반의 상품 비중이 {tail.few_products}에 불과',
    body: `${figure(
      'tail-strips',
      ctx.a('카테고리의 {tail.few_leaf_share}가 전체 상품의 {tail.few_products}만 차지하는 분포 비교'),
      `<p class="strip-name one"${from(1)}>${ctx.t('카테고리 {p.leaves}')}</p>
      ${row(ctx, 'up', 1, [['인기', '{tail.head_leaves}({tail.head_leaf_share})'], ['중간', '{tail.mid_leaves}'], ['희소', '{tail.few_leaves}({tail.few_leaf_share})']])}
      ${tailStrips(ctx)}
      ${row(ctx, 'down', 2, [['인기', '{tail.head_products}'], ['중간', '{tail.mid_products}'], ['희소', '{tail.few_products}']])}
      <p class="strip-name two"${from(2)}>${ctx.t('상품 {p.products}')}</p>`,
    )}
    ${facts(
      ctx,
      [
        [dfn('롱테일'), '소수의 인기 카테고리에 상품이 집중되고 나머지는 데이터가 부족한 분포', 3],
        ['영향', '희소 카테고리는 학습 데이터가 부족해 분류기 성능이 먼저 저하', 3],
        ['전제', '상품 수가 순위에 반비례한다고 가정(Zipf 분포), 실제 분포는 데이터 확보 후 확인', 3],
      ],
      'three',
    )}`,
    so: '희소 카테고리를 전부 틀려도 전체 정확도는 {tail.blind_accuracy}로 높게 측정됨. 희소 카테고리 성능은 별도 지표로 관리하고, 학습 데이터가 적어도 동작하는 검색 방식을 함께 적용해야 함.',
  });
