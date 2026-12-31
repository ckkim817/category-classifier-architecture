import { calendarStrip, rampGrids } from '../media/charts.js';
import { figure } from '../media/svg.js';
import { dfn, facts, from, scene } from './parts.js';

export default (ctx) =>
  scene(ctx, {
    id: 'S21',
    tone: 'key-tone',
    steps: 4,
    title: '{days.b}에 걸쳐 {ramp.S1.share}부터 단계적으로 확대 배포',
    body: `${figure(
      'release-calendar',
      ctx.a('하루를 한 칸으로 표시한 {days.b} 일정과 {ramp.S1.share}, {ramp.S2.share}, {ramp.S3.share}, {ramp.S4.share}, 100%로 확대되는 적용 비율'),
      `<div class="strip"${from(1)}>${calendarStrip(ctx)}</div>${rampGrids(ctx)}`,
    )}
    ${facts(ctx, [
      ['기간', '사전 준비 {days.prepare.b}, 단계별 배포 {days.ramp}, 전환 후 모니터링 {ramp.observe}', 1],
      [dfn('Shadow', '섀도 배포(Shadow)'), '사용자에게 노출하지 않고 {ramp.S0.days} 동안 {ramp.shadow_items}을 기존 결과와 비교', 2],
      [dfn('Canary', '카나리 배포(Canary)'), '일부 상품에 먼저 적용하는 방식, 셀러 추천으로 시작해 {ramp.S3.share}까지 제한적으로 자동 적용', 3],
      ['전면 전환', '{ramp.S4.share}에서 구매 지표까지 확인한 뒤 100% 적용', 4],
    ])}`,
    says: [['1', '{p.products}의 카테고리를 한 번에 변경하면 작은 오류도 검색과 매출에 바로 영향을 줌. 이에 섀도 배포, 셀러 추천, 일부 자동 적용, 전체 적용 순으로 진행함.']],
    so: '이슈가 발생해도 영향 범위를 일부 상품으로 제한할 수 있으며, 네 가지 배포 기준을 모두 통과해야 다음 단계로 진행',
  });
