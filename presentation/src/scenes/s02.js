import { scene } from './parts.js';

const items = [
  ['harness', '설계 및 검증 하네스 구조', '구현과 검증을 분리한 모델 구성과 작업 흐름'],
  ['problem', '과제 이해 및 문제 정의', '핵심 이슈와 단순한 방식의 한계'],
  ['solution', '해결 방식: 다단계 모델 아키텍처, 파이프라인, 예산', '단계별 모델 선정 근거와 {p.budget} 이내 비용 설계'],
  ['rollout', '서비스 배포 및 지속 고도화 로드맵', '단계별 배포 기준, 롤백 절차, 재학습 구조'],
  ['lessons', '설계 과정에서 마주한 문제와 해결', '설계 중 발생한 주요 이슈와 해결 방법'],
];

export default (ctx) =>
  scene(ctx, {
    id: 'S02',
    tone: 'paper',
    title: '목차',
    body: `<ol class="agenda">${items
      .map(([id, title, text]) => `<li><a href="#${id}"><b>${ctx.t(title)}</b> <span data-desc>${ctx.t(text)}</span></a></li>`)
      .join('')}</ol>`,
  });
