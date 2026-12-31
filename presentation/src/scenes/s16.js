import { costBar, overlay } from '../media/charts.js';
import { figure } from '../media/svg.js';
import { from, scene } from './parts.js';

const rows = [
  ['상세 이미지 선택 분석', 'detail.vlm', 'detail.chosen', '모든 상품 대신 판정이 엇갈린 {entry.t3}만 분석'],
  ['24시간 Batch 처리', 'save.t4_sync', 'save.t4_batch', '실시간 응답이 필요 없는 물량이라 절반 단가 적용'],
  ['OCR 자체 호스팅', 'save.ocr_vendor', 'save.ocr_self', '외부 API 대신 오픈소스 모델을 직접 운영'],
  ['모든 상품 2차 판정', null, 'save.t2', '출력 과금이 없는 저비용 모델로 {p.products} 전체 재확인'],
];

export default (ctx) => {
  const max = ctx.value('detail.vlm');
  const limit = (ctx.value('p.budget') / max) * 100;
  const cell = (id, cls, i) =>
    id
      ? `<div class="cell ${cls}"><b>${ctx.t(`{${id}}`)}</b><div class="lane">${costBar(ctx, id, max, { cls: cls === 'ours' ? 'f-key' : 'f-line', height: 16 })}${
          ctx.value(id) > ctx.value('p.budget') ? overlay(`h-led-${i}`, limit, (ctx.value(id) / max) * 100) : ''
        }</div></div>`
      : `<div class="cell ${cls}"><b class="none">일반적인 방식에는 없는 단계</b></div>`;
  return scene(ctx, {
    id: 'S16',
    tone: 'soft',
    steps: 4,
    title: '정확도를 유지하면서 비용을 줄인 결정 4가지',
    body: figure(
      'ledger-lines',
      ctx.a('네 결정의 비용 비교. 상세 이미지 {detail.vlm}에서 {detail.chosen}, Batch {save.t4_sync}에서 {save.t4_batch}, OCR {save.ocr_vendor}에서 {save.ocr_self}, 모든 상품 2차 판정 {save.t2}'),
      `<div class="ledger" style="--limit:${limit.toFixed(3)}%">
        <div class="ledger-row head"><p>결정</p>${['일반적인 방식', '적용한 방식'].map((name) => `<p>${name} <span class="limit-tag">${ctx.t('예산 {p.budget}')}</span></p>`).join('')}</div>
        ${rows
          .map(
            ([name, usual, ours, text], i) =>
              `<div class="ledger-row"${from(i + 1)}><div><p class="name">${name}</p><p data-desc>${ctx.t(text)}</p></div>${cell(usual, 'usual', i)}${cell(ours, 'ours', i)}</div>`,
          )
          .join('')}
      </div>`,
    ),
    says: [['1 2 3', '좋은 모델을 골라도 모든 상품에 그대로 적용하면 과다한 비용이 지출됨, 따라서 비싼 모델을 사용하는 물량을 줄이고, 나머지 물량들의 단가를 낮추는 방향으로 진행']],
    so: '앞의 세 가지로 절감한 비용을 활용해, 모든 상품을 다른 계열 모델로 한 번 더 판정할 수 있게 됨.',
  });
};
