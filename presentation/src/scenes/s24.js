import { treePair } from '../media/art.js';
import { affectedGrid } from '../media/charts.js';
import { figure } from '../media/svg.js';
import { dfn, facts, from, scene } from './parts.js';

const changes = [
  ['add', '신설', '새 카테고리가 후보에 포함된 상품만 재분류'],
  ['split', '분할', '기존 카테고리의 상품을 재분류, 완료 전까지 상위 카테고리로 노출'],
  ['merge', '병합', '새 카테고리로 즉시 이관, 후보에 포함된 상품만 재분류'],
  ['drop', '폐기', '이관할 카테고리가 정해질 때까지 상위 카테고리로 노출'],
];

export default (ctx) =>
  scene(ctx, {
    id: 'S24',
    tone: 'soft',
    steps: 3,
    title: '카테고리 개편 시 영향받은 상품만 재분류',
    body: `${figure(
      'tree-changes',
      ctx.a('신설, 분할, 병합, 폐기의 전후 카테고리 트리와 전체의 {tax.affected}만 영향을 받는 상품 비율'),
      `<ul class="trees">${changes.map(([kind, name, text], i) => `<li${from(1)} style="--i:${i}">${treePair(kind)}<div><b>${name}</b> <span data-desc>${text}</span></div></li>`).join('')}</ul>
      <div class="affected"${from(2)}>${affectedGrid(ctx)}<p><b>${ctx.t('{tax.affected}')}</b> <span>영향받은 상품</span></p></div>`,
    )}
    ${facts(
      ctx,
      [
        [dfn('택소노미'), '카테고리 전체 체계, 신상품 트렌드에 따라 분기마다 개편', 3],
        ['배포 방식', '새 체계도 섀도 배포 후 일부 상품부터 적용', 3],
        ['상한', '영향 범위가 {tax.cap}를 넘는 개편은 나눠서 진행하거나 별도 예산 편성', 3],
      ],
      'three',
    )}`,
    says: [['2', '카테고리 체계가 분기마다 변경되므로, 매번 모든 상품을 재분류하면 전수 처리 비용이 반복해서 발생함.']],
    so: '분기마다 카테고리 {tax.leaves}가 변경돼도 상품 {tax.products}만 재분류하면 되므로, 전체 재처리 대비 비용을 {tax.saving} 절감할 수 있음.',
  });
