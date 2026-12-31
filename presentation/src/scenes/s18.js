import { ganttNarrow, ganttWide } from '../media/charts.js';
import { figure } from '../media/svg.js';
import { dfn, facts, from, note, scene } from './parts.js';

export default (ctx) =>
  scene(ctx, {
    id: 'S18',
    tone: 'paper',
    steps: 3,
    title: '중단돼도 결과 유실 없이 이어서 처리하는 {hours.b} 파이프라인',
    body: `${figure('wave-gantt', ctx.a('순차 처리는 {hours.sequential}, {wave.open} 병렬 처리는 {hours.b}이 걸리는 타임라인'), ganttWide(ctx) + ganttNarrow(ctx))}
    <div class="gantt-foot"${from(2)}>
      <ul class="hours">${[
        ['낙관', '{hours.o}'],
        ['기본', '{hours.b}'],
        ['보수', '{hours.c}'],
      ]
        .map(([name, value]) => `<li><span>${name}</span> <b>${ctx.t(value)}</b></li>`)
        .join('')}</ul>
      ${note(ctx, '전체 작업 단위 {wave.count}, 겹친 구간은 개략도')}
    </div>
    ${facts(
      ctx,
      [
        [dfn('트랜잭션'), '결과와 비용을 PostgreSQL에 함께 저장, 하나라도 실패하면 둘 다 롤백', 3],
        ['강제 종료 테스트', '워커를 반복해서 강제 종료해도 상품 {pg.kill_products} 결과 누락 0건, 중복 0건', 3],
        ['저장 속도', '초당 {pg.rate}(노트북 실측), 저장 단계의 병목 없음', 3],
      ],
      'three',
    )}`,
    says: [['1 2', '단계를 순차로 처리하면 {hours.sequential} 소요, 상품을 {wave.products}씩 나눠 {wave.open}를 병렬로 처리해 {hours.b}으로 단축']],
    so: '중간에 중단돼도 이미 완료된 상품은 저장된 결과를 재사용하므로, 다시 처리하거나 비용을 중복 지출하지 않음.',
  });
