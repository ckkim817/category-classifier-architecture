import { gate } from '../media/art.js';
import { figure } from '../media/svg.js';
import { from, lines, scene } from './parts.js';

const gates = [
  ['확정 결과의 정밀도', ['무작위 {gate.items} 사람 검수', '표본 오차를 반영한 정밀도 하한 {gate.floor} 이상']],
  ['셀러 수정 비율', ['추천 카테고리를 수정한 비율 {gate.edit} 이하']],
  ['검색 클릭률(CTR)', ['기존 대비 상대 하락폭 {gate.ctr} 이내']],
  ['구매 전환율(CVR)', ['{ramp.S4.share} 적용 종료 시점에 확인', '기존 대비 상대 하락폭 {gate.cvr} 이내']],
];
const undo = [
  '새 모델 적용 중단, 이전 버전으로 전환({bundle.seconds})',
  '변경된 카테고리를 이전 값으로 복원',
  '샘플 재검수로 원인 확인',
  '실패한 버전은 재배포 금지',
];

export default (ctx) =>
  scene(ctx, {
    id: 'S22',
    tone: 'key-tone',
    steps: 3,
    title: '단계별 배포 기준 4가지, 이슈 발생 시 {bundle.seconds} 안에 롤백',
    body: `${figure(
      'gates',
      ctx.a('배포 기준 네 가지. 정밀도 하한 {gate.floor}, 수정률 {gate.edit}, 클릭률 하락 {gate.ctr}, 전환율 하락 {gate.cvr}'),
      `<ul class="corridor">${gates
        .map(([name, body], i) => `<li${from(1)} style="--i:${i}">${gate()}<div><b>${name}</b> ${lines(ctx, body)}</div></li>`)
        .join('')}</ul>`,
    )}
    <div class="undo"${from(3)}>
      <p class="sub-title">롤백 순서</p>
      <ol class="numbered">${undo.map((line) => `<li><span data-desc>${ctx.t(line)}</span></li>`).join('')}</ol>
      <p class="note" data-desc>${ctx.t('이전 버전은 {bundle.keep_days} 동안 메모리에 보관')}</p>
    </div>`,
    says: [
      ['1', '모델 정밀도부터 실제 구매 지표까지 순서대로 확인함.'],
      ['2', '예정된 일정이 되어도 네 가지 기준 중 하나라도 미달이면 다음 단계 배포를 중단함.'],
    ],
    so: '이 단계까지 완료되면 프로덕션 배포 안정성은 확보되지만, 초기 모델 성능이 그대로 고정되는 한계가 남음. 신상품 유입과 카테고리 변화에 대응해 성능을 지속적으로 개선하는 구조가 필요함.',
  });
