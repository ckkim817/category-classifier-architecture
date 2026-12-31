import { quoteSketch } from '../media/art.js';
import { choice, money } from './choice.js';
import { facts } from './parts.js';

export default (ctx) =>
  choice(ctx, {
    id: 'S14',
    title: 'T4 최종 판정 모델 선정: 24시간 Batch 적용으로 비용 절반',
    sketch: quoteSketch(),
    job: '끝까지 판정이 엇갈린 상품을 근거 문장 기준으로 최종 판정하는 가장 비싼 모델',
    models: [['선정', '{m.t4} Batch'], ['예비', '{m.t4_spare} Batch']],
    name: 'compare-arbiter',
    label: 'T4 처리 비용 막대. {m.t4} Batch {save.t4_batch}, {m.t4} 실시간 호출 {save.t4_sync}, {m.opus} Batch {cost.opus}, {m.t4_spare} Batch는 같은 단가',
    axis: 'T4 전체 처리 비용, 괄호는 100만 토큰당 입력/출력 공식 단가',
    bar: money(ctx, 'cost.opus'),
    rivals: [
      ['{m.t4} Batch', '({price.t4_in}/{price.t4_out})', 'save.t4_batch', '', '선정'],
      ['{m.t4_spare} Batch', '({price.sonnet_in}/{price.sonnet_out})', '', '단가 동일', '예비'],
      ['{m.opus} Batch', '({price.opus_in}/{price.opus_out})', 'cost.opus', '', '비용 2배'],
      ['{m.t4} 실시간 호출', 'Batch 할인 미적용', 'save.t4_sync', '', '비용 2배'],
    ],
    why: facts(ctx, [
      ['단가가 중요한 이유', '총비용의 {t4.share}를 차지하는 가장 큰 항목'],
      ['Batch 효과', '실시간 호출 대비 {cost.opus_gap} 절감, 1회 전수 처리는 하루 대기 가능'],
      ['계열 분리', 'T1 Qwen, T2 Google과 다른 OpenAI 계열로 독립적인 판정 결과 확보'],
      ['리스크 대응', 'Batch 대기열 한도(공식 문서 미기재)에 걸리면 {m.t4_spare} Batch로 분산 처리'],
    ]),
    so: 'T1은 Qwen, T2와 T3은 Google, T4는 OpenAI 계열로 분리해 여러 단계에서 같은 오류가 반복될 가능성을 낮춤.',
  });
