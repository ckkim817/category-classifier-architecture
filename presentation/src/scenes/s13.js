import { pickSketch } from '../media/art.js';
import { arrow } from '../media/flow.js';
import { choice, money } from './choice.js';
import { facts } from './parts.js';

const FAMILIES = [
  ['T1', 'Qwen'],
  ['T2, T3', 'Google'],
  ['T4', 'OpenAI'],
];

export default (ctx) =>
  choice(ctx, {
    id: 'S13',
    title: 'T2, T3 판정 모델 선정: 다른 단계와 계열이 겹치지 않는 저비용 모델',
    sketch: pickSketch(),
    job: '텍스트를 생성하지 않고 후보 중 하나를 선택하는 판정 전용 모델',
    models: [['선정', '{m.t2}'], ['예비', '{m.t2_spare}']],
    name: 'compare-judge',
    label: '모든 상품의 판정 비용 막대. {m.t2} {save.t2}, Clef-Flash {cost.clef}, {m.rerank} {cost.rerank}, {m.t2_spare}는 단가 {price.luna}로 동일',
    axis: '모든 상품 1회 판정 비용(공식 단가 기준)',
    bar: money(ctx, 'cost.rerank'),
    rivals: [
      ['{m.t2}', 'Google 계열, 100만 토큰당 {price.t2}', 'save.t2', '', '선정'],
      ['{m.t2_spare}', 'OpenAI 계열, T4와 중복', '', '단가 동일 {price.luna}', '예비'],
      ['Clef-Flash', 'Qwen 계열, T1과 중복', 'cost.clef', '', '계열 중복'],
      ['{m.rerank}', 'Qwen 계열, T1과 중복', 'cost.rerank', '', '비용, 계열 중복'],
    ],
    why: `<ol class="families">${FAMILIES.map(([tier, family], i) => `<li${i === 1 ? ' class="on"' : ''}><span>${tier}</span> <b>${family}</b></li>`).join(`<li class="link">${arrow()}</li>`)}</ol>
      ${facts(ctx, [
        ['계열을 분리한 이유', '두 모델이 함께 틀릴 때 약 {wrong.same}는 같은 오답, 같은 계열이면 오류가 더 유사(arXiv 2506.07962)'],
        ['Clef-Flash 제외 이유', '{cost.clef_gap} 더 저렴하지만, T1과 같은 계열이라 교차 검증 효과 감소'],
        ['비용', '출력 과금 0원, 모든 상품 처리에 {save.t2}'],
      ])}`,
    so: '더 저렴한 모델 대신 T1과 계열이 다른 모델을 선택함. 같은 오류를 낼 가능성이 낮아 두 결과가 일치할 때 더 신뢰할 수 있음.',
  });
