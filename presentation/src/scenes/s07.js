import { tallPieces } from '../media/art.js';
import { detailBars, overlay } from '../media/charts.js';
import { figure } from '../media/svg.js';
import { dfn, facts, from, scene } from './parts.js';

export default (ctx) => {
  const { limit, heights, body } = detailBars(ctx);
  const tag = (id, name, left) =>
    `<p class="bar-tag" style="top:${(heights[id] * 100).toFixed(3)}%;left:${left}%">${name} <b>${ctx.t(`{${id}}`)}</b></p>`;
  return scene(ctx, {
    id: 'S07',
    tone: 'soft',
    steps: 3,
    title: '이슈 2. 상세 이미지 전수 분석 비용만으로 예산 초과',
    body: `${figure(
      'tall-page',
      ctx.a('{p.tiles}으로 분할한 상세 이미지와 예산 {p.budget}을 초과한 비용 막대 {detail.vlm}'),
      `<div class="tilt-box"><div class="tilt">${tallPieces(ctx.value('p.tiles'))}</div></div>
      <div class="bars"${from(3)}>${body}<div class="over-tall" style="top:${(heights['detail.vlm'] * 100).toFixed(3)}%;height:${((limit - heights['detail.vlm']) * 100).toFixed(3)}%">${overlay('h-detail', 0, 100, 'f-soft')}</div>
        <p class="limit" style="top:${(limit * 100).toFixed(3)}%">${ctx.t('예산 {p.budget}')}</p>
        ${tag('detail.vlm', '이미지 분석', 4)}${tag('detail.gvision', '외부 OCR', 52)}
      </div>`,
    )}
    ${facts(ctx, [
      ['국내 상세페이지', '상품명에 없는 소재, 용도 정보가 세로로 긴 이미지 안에 포함', 1],
      ['이미지 분할', '모델이 처리할 수 있는 크기로 분할해 입력, 상품당 평균 {p.tiles}', 2],
      ['이미지 분석 모델', '모든 상품에 적용하면 {detail.vlm}, 예산 {p.budget} 초과', 3],
      [dfn('OCR', '외부 OCR(텍스트 추출)'), 'Google Vision 공식 단가 기준 {detail.gvision}, 분류 비용은 별도', 3],
    ])}`,
    so: '모든 상품의 상세 이미지를 분석하는 방식은 비용상 적용이 어려움, 필요한 상품만 선별해 분석하는 방향으로 진행',
  });
};
