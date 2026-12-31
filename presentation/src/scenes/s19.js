import { budgetStage } from '../media/charts.js';
import { figure } from '../media/svg.js';
import { scene, step } from './parts.js';

const steps = [
  ['전체 예산 {p.budget}', ['한 칸 = {tile.krw}', '비용이 발생한 만큼 아래에서부터 채워지는 구조']],
  ['기본 시나리오 {total.b}', ['잔여 예산 {part.left.b}', '낙관 시나리오는 {total.o}']],
  ['보수 시나리오 {total.c}', ['환율, 재처리율, 어려운 상품 비율을 모두 불리하게 가정', '예산 이내, 잔여 예산은 {part.left.c}']],
  [
    '리스크 6개 동시 발생\u00a0시 {storm.before}',
    ['환율 {storm.fx}, 이미지 용량 2배, 데이터 전송비 추가', 'GPU 중단, API 응답 지연, 재시도 급증', '빨간 빗금 = 대응하지 않을 때의 초과분'],
  ],
  [
    '비용 예약과 5단계 서킷 브레이커',
    [
      '<b>L0 정상</b> 예상 총액 {level.warn} 이하, 계획대로 진행',
      '<b>L1 경보</b> {level.warn} 초과 예상, 담당자 알림',
      '<b>L2 T4 축소</b> {level.target} 초과 예상, 운영 비용 절감 후 T4 물량 축소',
      '<b>L3 T3 축소</b> T4를 중단해도 초과 예상, 상세 이미지 분석 축소',
      '<b>L4 차단</b> 예약 금액 {level.reserve} 초과, 신규 유료 호출 중단',
    ],
  ],
  [
    '서킷 브레이커 적용 후 {storm.after}',
    ['보관, 전송, GPU 유휴 비용 절감, T4 진입 상한 {entry.t4.c} → {storm.t4_cap}', '트레이드오프: 예상 정확도 {acc.c} → {storm.accuracy}', '모든 상품에 결과 제공, T4 미처리 상품은 추정 결과로 표시'],
  ],
];

export default (ctx) =>
  scene(ctx, {
    id: 'S19',
    tone: 'soft',
    steps: 6,
    title: '비용이 급증해도 {p.budget}을 넘지 않는 5단계 서킷 브레이커',
    body: `<div class="sticky flip">
      <div class="stage">${figure(
        'budget-frame',
        ctx.a('예산 {p.budget} 대비 비용을 칸으로 채운 그림. 기본 {tiles.base}, 보수 {tiles.cons}, 리스크 동시 발생 {tiles.storm}, 서킷 브레이커 적용 후 {tiles.after}'),
        budgetStage(ctx),
      )}</div>
      <ol class="steps">${steps.map(([title, body], i) => step(ctx, i + 1, title, body)).join('')}</ol>
    </div>`,
    says: [
      ['2 3', '계획대로 진행되면 예산에 여유가 있음. 다만 환율이나 재시도 비율은 직접 통제할 수 없는 변수임.'],
      ['5', '유료 호출 전에 비용을 먼저 예약하고, 한도에 가까워지면 비싼 단계의 물량부터 줄이도록 설계함.'],
    ],
    so: '리스크가 겹치면 정확도를 일부 낮추더라도 예산을 지키는 방향으로 트레이드오프를 선택함. 축소할 단계의 순서도 사전에 정의함.',
  });
