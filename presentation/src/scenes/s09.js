import { costBar, errorChain, overlay } from '../media/charts.js';
import { figure } from '../media/svg.js';
import { from, only, scene } from './parts.js';

const rows = [
  ['단일 대형 모델로 전량 처리', 'alt.big_vlm', '비용', '모델 호출 비용만으로 예산 초과', 1],
  ['카테고리 목록 전체를 매번 입력', 'alt.full_list', '비용', '요청마다 {p.leaves} 목록이 들어가 입력 토큰 비용 급증', 1],
  ['상세 이미지 전수 OCR', 'detail.gvision', '비용과 시간', '호출 한도 때문에 {alt.ocr_hours} 소요, 분류 비용은 별도', 2],
  ['단일 분류기로 {p.leaves} 직접 분류', 'alt.classifier', '정확도', '카테고리당 학습 데이터 {alt.labels_mean}으로 실측한 후보 포함률 {alt.flat_recall}, 임베딩 검색은 {alt.search_recall}', 2],
  ['대분류부터 단계별로 하향 분류', 'alt.topdown', '정확도', '상위 단계에서 틀리면 하위 단계에서 복구 불가', 2],
];

export default (ctx) => {
  const max = Math.max(...rows.map(([, id]) => ctx.value(id)));
  const limit = (ctx.value('p.budget') / max) * 100;
  const bars = rows.map(([name, id, fails, text, step], i) => {
    const share = (ctx.value(id) / max) * 100;
    return `<li${from(step)} style="--i:${i}">
      <p class="name">${ctx.t(name)}</p>
      <div class="lane">${costBar(ctx, id, max)}${share > limit ? overlay(`h-alt-${i}`, limit, share) : ''}<p class="sum" style="--at:${Math.min(share, 100).toFixed(3)}%"><b>${ctx.t(`{${id}}`)}</b></p></div>
      <p class="why"><b>${fails}</b> <span data-desc>${ctx.t(text)}</span></p>
    </li>`;
  });
  return scene(ctx, {
    id: 'S09',
    tone: 'soft',
    steps: 3,
    title: '먼저 검토한 방식 5가지와 탈락 사유',
    body: `<div class="swap">
      <div class="panel"${only('1 2')}>
        <p class="chart-name">같은 조건으로 계산한 1회 전수 처리 비용</p>
        ${figure(
          'alternatives',
          ctx.a('다섯 방식의 비용 막대. 단일 대형 모델 {alt.big_vlm}, 목록 전체 입력 {alt.full_list}, 상세 이미지 전수 OCR {detail.gvision}, 단일 분류기 {alt.classifier}, 하향 분류 {alt.topdown}, 예산 {p.budget}'),
          `<ul class="lanes" style="--limit:${limit.toFixed(3)}">${bars.join('')}<li class="limit-line"><span>${ctx.t('예산 {p.budget}')}</span></li></ul>`,
        )}
      </div>
      <div class="panel chain"${only('3')}>
        <p class="chain-text" data-desc>${ctx.t('하향 분류는 단계별 정확도가 {alt.topdown_step}여도 {alt.topdown_depth}를 거치면 누적 정확도가 <span class="keep"><b>{alt.topdown_accuracy}</b>로</span> 하락')}</p>
        ${figure('error-chain', ctx.a('단계를 거칠 때마다 정답 비율이 줄어 {alt.topdown_accuracy}만 남는 그림'), errorChain(ctx))}
        <p class="note" data-desc>${ctx.t('검은 칸 = 정답을 유지한 상품, 마지막 단계의 누적 정확도 {alt.topdown_accuracy}')}</p>
      </div>
    </div>`,
    says: [['2', '이들 중 3가지는 시간/비용적 효율성 측면에서 탈락, 나머지 둘은 정확도 측면에서 탈락']],
    so: '단일 방식으로는 비용과 정확도를 동시에 만족하기 어려움. 쉬운 상품은 저비용 모델로, 어려운 상품만 고성능 모델로 처리하는 방향으로 결정함.',
  });
};
