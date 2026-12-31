import { flywheelNarrow, flywheelWide } from '../media/charts.js';
import { figure } from '../media/svg.js';
import { dfn, from, lines, only, scene } from './parts.js';

const signals = [
  ['섀도 배포 결과 불일치', ['새 모델과 기존 결과가 다른 상품부터 사람이 확인']],
  ['셀러의 카테고리 수정', ['서로 다른 셀러 {fly.unanimous} 전원 또는 {fly.majority} 중 {fly.majority_min} 이상 일치할 때만 반영', '하루 {fly.burst} 이상 같은 카테고리로 옮기는 등 어뷰징 의심 수정은 제외']],
  ['보류 상품의 사람 검수', ['희소 카테고리와 판정이 어려운 상품부터 사람이 라벨링']],
];

/** 바퀴의 정거장마다 하나씩: 몇 번째 장치인지, 이름, 설명. 바퀴가 돌 때 설명도 함께 넘어갑니다. */
const stations = [
  ['전체 구조', dfn('플라이휠'), ['운영 데이터로 모델 성능을 높이고, 개선된 모델을 다시 배포하는 선순환 구조', '오프라인 테스트로 얻기 어려운 정답 데이터를 운영 과정에서 확보']],
  ['첫 번째 방법', '정답 데이터 정제 후 재학습', ['희소 카테고리와 본품, 액세서리 오분류 유형부터 학습 데이터 보강']],
  ['두 번째 방법', dfn('증류', '경량 모델 증류'), ['검증된 T4 결과와 사람 라벨을 T1에 학습시켜 앞 단계의 성능 개선', '비싼 단계의 진입 비율 감소: <span class="keep">T3 {entry.t3} → {fly.t3_after},</span> <span class="keep">T4 {entry.t4} → {fly.t4_after}</span>']],
  ['세 번째 방법', '드리프트 모니터링과 선택적 재분류', ['신상품 유입과 카테고리 개편을 감지해 영향받은 상품만 재분류', '학습 효과는 아직 가정, 첫 재학습 후 실측값으로 교체']],
];

export default (ctx) =>
  scene(ctx, {
    id: 'S23',
    tone: 'paper',
    steps: 4,
    title: '운영 데이터로 모델 성능을 지속적으로 개선하는 방법 3가지',
    body: `<div class="wheel-box">
      <ul class="signals">${signals.map(([name, body], i) => `<li${from(1)} style="--i:${i}"><b>${name}</b> ${lines(ctx, body)}</li>`).join('')}</ul>
      ${figure('flywheel', ctx.a('운영 데이터 세 종류가 필터링을 거쳐 운영 데이터, 정답 정제, 재학습, 개선 모델 배포 순환으로 들어가는 그림. 예상 정확도 {acc.b} → {fly.acc_after}'), flywheelWide(ctx) + flywheelNarrow(ctx))}
      <div class="swap">${stations.map(([label, name, body], i) => `<div class="panel station-note"${only(i + 1)}><p class="note">${label}</p><h3>${name}</h3> ${lines(ctx, body)}</div>`).join('')}</div>
    </div>`,
    says: [['1', '누적된 정답 데이터로 재학습하면 정확도가 {acc.b}에서 1년 뒤 {fly.acc_after}로 향상될 것으로 예상함.']],
    so: '성능이 개선될수록 앞 단계에서 확정되는 상품이 늘고, 비싼 모델 호출과 사람 검수 물량은 줄어드는 구조',
  });
