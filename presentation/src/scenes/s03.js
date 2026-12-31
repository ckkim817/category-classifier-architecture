import { arrow, loop } from '../media/flow.js';
import { figure } from '../media/svg.js';
import { dfn, mark, only, scene } from './parts.js';

const ROLES = [
  ['neon', '오케스트레이터(총괄)', 'Gemini Neon', 'Orca + Linear', '과제 이해, 이슈 분해와 의존성 관리, 워커 배정'],
  ['opus', '브레인스토밍 / 스펙 / 리서치', 'Claude Opus 5.6', '', '문제 정의, 아이디에이션, 공식 단가 1차 리서치, 로컬 실측'],
  ['opus', '구현 / 산출물 작성', 'Claude Opus 5.6', '', '확정 스펙 기반 설계서, 정량 검증 시뮬레이터, 발표 자료 제작'],
  ['carbon', `피드백 / ${dfn('블라인드 리뷰')}`, 'Gemini Carbon', '기본은 Gemini Neon, 이번 과제만 심층 검증용 상향', '작성 과정 비공개 상태에서 출처 반증, 수식 재계산, 결함 검증'],
  ['human', '최종 의사결정', '사람(발표자)', '', '제약 조건 정의, 핵심 근거 검토, 중간 점검, 방향 확정'],
];
const FLOW = [
  ['issue', 'neon', '과제 이해 및 이슈 분해', 'Gemini Neon', 'Orca + Linear', '요구사항을 이슈로 분해하고 순서와 담당 지정'],
  ['spec', 'opus', '브레인스토밍, 리서치 및 스펙', 'Claude Opus 5.6', '', '대안 비교, 단가 조사, 로컬 실측 후 합격 기준 작성'],
  ['spec-review', 'carbon', '독립 블라인드 스펙 리뷰', 'Gemini Carbon', '', '출처 확인과 수식 재계산'],
  ['build', 'opus', '구현 및 자동 정량 검증', 'Claude Opus 5.6', '', '확정 스펙 기준으로 구현, 수치는 자동 테스트로 검증'],
  ['final-review', 'carbon', '독립 블라인드 최종 리뷰 및 확정', 'Gemini Carbon', '→ 사람 최종 검수', '결과물만 보고 검증, 확정은 발표자'],
];

const roles = (ctx) => `<div class="panel roles"${only(1)}>
  <p class="sub-title">역할별 AI 모델 배치</p>
  ${figure(
    'harness-roles',
    `역할별 모델 배치 표. ${ROLES.map(([, role, model]) => `${role.replace(/<[^>]*>/g, '')} ${model}`).join(', ')}`,
    `<table>
      <thead><tr><th scope="col">역할</th><th scope="col">담당 모델</th><th scope="col">주요 역할</th></tr></thead>
      <tbody>${ROLES.map(
        ([who, role, model, extra, what]) =>
          `<tr data-role="${who}"><th scope="row">${role}</th><td>${mark(who)}<div><b>${model}</b>${extra && ` <small>${extra}</small>`}</div></td><td data-desc>${ctx.t(what)}</td></tr>`,
      ).join('')}</tbody>
    </table>`,
    { role: 'group' },
  )}
</div>`;

const box = (ctx, [id, who, title, model, extra, what], i) =>
  `<div class="flow-box" data-node="${id}" style="--i:${i}"><p class="flow-name">${title}</p><p class="flow-model">${mark(who)}<span><b>${model}</b>${extra && ` ${extra}`}</span></p><p data-desc>${ctx.t(what)}</p></div>`;
const next = (i, pass = '') => `<div class="flow-next"${pass && ' data-branch="pass"'} style="--i:${i}">${pass && `<span>${pass}</span>`}${arrow()}</div>`;
const back = (i, to) => `<div class="flow-back" data-branch="fail" data-to="${to}" style="--i:${i}">${loop()}<p><b>미달 시 수정 루프</b></p></div>`;

const flow = (ctx) => {
  const [issue, spec, specReview, build, finalReview] = FLOW.map((node, i) => box(ctx, node, i));
  return `<div class="panel"${only(2)}>
  <p class="sub-title">5단계 하네스 워크플로우</p>
  ${figure(
    'harness-flow',
    `다섯 단계의 흐름. ${FLOW.map(([, , title, model]) => `${title} ${model}`).join(' → ')}. 미달이면 직전 작업 단계로 복귀`,
    `<div class="flow">${issue}${next(0)}${spec}${next(1)}${specReview}${back(2, 'spec')}${next(2, '통과')}${build}${next(3)}${finalReview}${back(4, 'build')}</div>
    <p class="flow-record" data-node="record">${ctx.t('Linear: 이슈별 스펙, 합격 기준, 리뷰 결과, 의사결정을 단일 기록으로 관리')}</p>`,
    { role: 'group' },
  )}
</div>`;
};

export default (ctx) =>
  scene(ctx, {
    id: 'S03',
    tone: 'soft',
    steps: 2,
    title: '구현 모델과 검증 모델 분리, 최종 결정은 사람',
    body: `<div class="swap">${roles(ctx)}${flow(ctx)}</div>`,
    says: [['1', '단일 모델, 단일 세션으로 계속 작업할 경우 틀린 방향으로 나아갈 때 잡아줄 수 없다고 생각, 이에 구현과 검증을 서로 다른 모델에게 맡기고, 최종 검토를 사람이 맡는 구조로 진행함.']],
    so: '이후 장의 구조와 수치는 모두 이 리뷰 과정을 거쳐 확정한 결과임.',
  });
