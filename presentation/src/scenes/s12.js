import { mapSketch } from '../media/art.js';
import { scoreBar } from '../media/charts.js';
import { choice, score } from './choice.js';
import { facts } from './parts.js';

const pair = (ctx, title, rows) =>
  `<div class="pair"><p>${ctx.t(title)}</p>${rows
    .map(([name, id], i) => `<div class="pair-row"><span>${name}</span> <div class="lane">${scoreBar(ctx, id, 1, i ? 'f-line' : 'f-key')}</div> <b>${ctx.t(`{${id}}`)}</b></div>`)
    .join('')}</div>`;

export default (ctx) =>
  choice(ctx, {
    id: 'S12',
    title: 'T1 인코더 선정: 공개 벤치마크 1위, 직접 실측에서도 우위',
    sketch: mapSketch(),
    job: '상품과 카테고리를 같은 임베딩 공간에 매핑해 가까운 후보를 검색하는 모델',
    models: [['선정', '{m.t1}'], ['예비', '{m.t1_spare}']],
    name: 'compare-encoder',
    label: 'MMEB-V2 이미지 점수 막대. {m.t1} {mmeb.ovis}, {m.wemm} {mmeb.wemm}, {m.openembed} {mmeb.openembed}, {m.t1_spare} {mmeb.qwen}, {m.gemma} {mmeb.gemma}',
    axis: '공개 벤치마크 MMEB-V2 이미지 점수(높을수록 우수)',
    bar: score(ctx),
    rivals: [
      ['{m.t1}', '', 'mmeb.ovis', '', '선정'],
      ['{m.wemm}', '', 'mmeb.wemm', '', '점수 낮음'],
      ['{m.openembed}', '비상업용 라이선스', 'mmeb.openembed', '', '사용 불가'],
      ['{m.t1_spare}', '가장 많이 쓰이는 모델', 'mmeb.qwen', '', '예비'],
      ['{m.gemma}', '', 'mmeb.gemma', '', '점수 낮음'],
    ],
    why: `<p class="chart-name">${ctx.t('Shopify 공개 데이터 실측: 카테고리 {bench.leaves}, 상품 {bench.items}')}</p>
      ${pair(ctx, 'Top-1 정확도(p-value {top1.p})', [['Ovis', 'top1.ovis'], ['Qwen3', 'top1.qwen']])}
      ${pair(ctx, '한국어 카테고리 경로 기준, 후보 {t1.candidates}의 정답 포함률', [['Ovis', 'ko.ovis'], ['Qwen3', 'ko.qwen']])}
      ${facts(ctx, [['리스크 대응', '공개된 지 3개월 된 신규 모델이라, {pilot.cost} 규모의 파일럿 학습으로 예비 모델과 비교한 뒤 최종 확정']])}`,
    says: [['1', '단계별 역할이 달라 모델도 각각 선정함. 공개 벤치마크, 직접 실측 결과, 비용, 앞 단계와의 계열 중복 여부를 기준으로 비교함.']],
    so: '공개 벤치마크만으로 결정하지 않고 같은 조건에서 직접 측정해 비교함. 두 모델의 성능 차이는 Top-1 정확도에서 가장 크게 나타남.',
  });
