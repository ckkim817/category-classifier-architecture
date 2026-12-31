import { figure } from '../media/svg.js';
import { from, lines, scene } from './parts.js';

const heads = [
  ['1-1', '대규모 상품 분류 아키텍처'],
  ['1-2', '서비스 배포와 지속 고도화 로드맵'],
];
const rows = [
  [
    '주어진 조건',
    ['상품 {p.products}를 {p.leaves} 계층 카테고리로 분류, 이미지와 텍스트를 함께 사용', '예산 {p.budget} 이내에서 1회 전수 처리, 이후 상시 운영'],
    ['초기 모델을 프로덕션에 배포하고 지속적으로 개선', '셀러, 고객, 카테고리 체계가 운영 중에도 계속 변경'],
  ],
  [
    '트레이드오프',
    ['정확도를 높이면 비용과 처리 시간 증가', '비용을 줄이면 희소 카테고리와 유사 상품부터 오분류'],
    ['배포를 서두르면 오분류가 고객에게 노출', '배포를 늦추면 개선에 쓸 운영 데이터 부족'],
  ],
  [
    '문제 정의',
    ['모든 상품에 같은 비용을 쓰지 않고, 분류가 어려운 상품에만 비싼 모델 호출을 배분'],
    ['일부 상품부터 배포해 검증하며 확대하고, 운영 데이터로 다음 모델을 재학습'],
  ],
];

export default (ctx) =>
  scene(ctx, {
    id: 'S04',
    tone: 'paper',
    steps: 3,
    title: '두 과제의 핵심: {p.budget} 예산 배분과 단계적 배포',
    body: figure(
      'task-map',
      '과제 1-1과 1-2의 주어진 조건, 트레이드오프, 문제 정의 비교표',
      `<div class="task-row head"${from(1)}><p></p>${heads.map(([no, name]) => `<p><b>${no}</b> ${name}</p>`).join('')}</div>
      ${rows
        .map(
          ([name, ...cells], i) =>
            `<div class="task-row${i === 2 ? ' answer' : ''}"${from(i + 1)}><p class="task-name">${name}</p>${cells.map((cell) => `<div>${lines(ctx, cell)}</div>`).join('')}</div>`,
        )
        .join('')}`,
      { role: 'group' },
    ),
    so: '어려운 상품에만 비싼 모델 호출과 사람 검수를 쓰고, 여기서 확보한 정답 데이터를 재학습에 사용하는 구조로 두 과제를 연결함.',
  });
