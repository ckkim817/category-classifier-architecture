import { pouch, tallPage } from '../media/art.js';
import { leafGrid } from '../media/charts.js';
import { figure } from '../media/svg.js';
import { facts, from, scene } from './parts.js';

const inputs = [
  ['상품명', '<strong>포근 실리콘 이어폰 케이스</strong>'],
  ['대표 이미지', `<span class="thumb">${pouch()}</span>`],
  ['상세 텍스트', '<em>말랑한 촉감, 생활 방수, 여러 색상</em>'],
];

/** 액자에는 위쪽 세 조각만 보입니다. 그 아래에 잘려 나갈 글은 빼고 그립니다. */
const peek = (pieces) => {
  let kept = 0;
  return tallPage(pieces).replace(/<text.*?<\/text>/g, (words) => ((kept += 1) <= 3 ? words : ''));
};

export default (ctx) =>
  scene(ctx, {
    id: 'S05',
    tone: 'soft',
    steps: 3,
    title: '상품 {p.products}를 {p.leaves} 카테고리 중 하나로 분류',
    body: `${figure(
      'inputs-to-grid',
      ctx.a('상품별 입력 데이터 네 가지와 {p.leaves} 카테고리 중 정답 하나를 표시한 그림'),
      `<div class="inputs">
        <p class="sub-title"${from(1)}>상품별 입력 데이터</p>
        ${inputs.map(([name, body], i) => `<div class="input"${from(1)} style="--i:${i}"><span>${name}</span> ${body}</div>`).join('')}
        <div class="input long"${from(1)} style="--i:3"><span>상세 이미지</span><div class="peek">${peek(ctx.value('p.tiles'))}</div></div>
        <p class="note"${from(1)}>가상의 예시 상품</p>
      </div>
      <div class="field"${from(2)}><p class="sub-title">${ctx.t('카테고리 {p.leaves}')}</p>${leafGrid()}</div>`,
    )}
    ${facts(ctx, [
      ['규모', '상품 {p.products}, 최하위 카테고리 {p.leaves}, 1회 전수 분류', 3],
      ['예산', '모델 호출, 사람 검수, 인프라 비용을 모두 포함해 {p.budget}', 3],
      ['상품당 예산', '<strong>{p.per_item}</strong> {p.budget} ÷ {p.products}', 3],
    ])}`,
    so: '상품당 쓸 수 있는 비용이 {p.per_item} 수준이라, 모든 상품에 고성능 모델을 똑같이 적용하기는 어려움.',
  });
