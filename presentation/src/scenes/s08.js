import { earbuds, pouch } from '../media/art.js';
import { figure } from '../media/svg.js';
import { facts, from, scene } from './parts.js';

export default (ctx) =>
  scene(ctx, {
    id: 'S08',
    tone: 'soft',
    steps: 2,
    title: '이슈 3. 상품명이 비슷한 본품과 액세서리의 오분류',
    body: `${figure(
      'twin-words',
      '무선 이어폰과 무선 이어폰 실리콘 케이스의 상품명 비교. 뒤에 붙은 실리콘 케이스만 다름',
      `<div class="twin-art">${earbuds()}<p>본품</p></div>
      <p class="twin"><span class="whole"><span class="same">무선 이어폰</span> <mark${from(1)}>실리콘 케이스</mark></span></p>
      <div class="twin-art right"${from(1)}>${pouch()}<p>액세서리</p></div>
      <p class="twin-note">상품명은 거의 같지만 카테고리는 완전히 다름</p>`,
    )}
    ${facts(
      ctx,
      [
        ['원인', '상품명 앞부분이 같아 텍스트 유사도만으로는 구분이 어려움', 2],
        ['실측 결과', 'Shopify 공개 상품 {bench.total} 기준, 학습 전 모델 오답의 {swap.errors}가 본품과 액세서리 혼동', 2],
        ['액세서리 비중', '공개 분류 체계 기준 전체 카테고리의 {swap.leaf_share}가 액세서리와 부품', 2],
      ],
      'three',
    )}`,
    so: '상품명 유사도만으로는 같은 유형의 오류가 계속 발생함, 이미지를 함께 보고 액세서리 여부를 별도로 판정하는 단계 추가',
  });
