import { readSketch } from '../media/art.js';
import { choice, money } from './choice.js';
import { facts } from './parts.js';

export default (ctx) =>
  choice(ctx, {
    id: 'S15',
    title: 'OCR 모델 선정: 오픈소스 자체 호스팅으로 비용을 6분의 1로 절감',
    sketch: readSketch(),
    job: '상세 이미지에서 텍스트를 추출하는 모델, T4 진입 상품에만 사용',
    models: [['선정', '{m.ocr}'], ['예비', '{m.ocr_spare}']],
    name: 'compare-ocr',
    label: 'OCR 비용 막대. {m.ocr} {save.ocr_self}, Google Vision {save.ocr_vendor}, Upstage {cost.upstage}',
    axis: '분할 이미지 {ocr.tiles} 처리 비용(외부 API는 공식 단가 기준)',
    bar: money(ctx, 'save.ocr_vendor'),
    rivals: [
      ['{m.ocr}', '자체 호스팅', 'save.ocr_self', '', '선정'],
      ['{m.ocr_spare}', '자체 호스팅', '', '교체용으로 준비', '예비'],
      ['Google Vision', '분당 {gvision.rate} 한도', 'save.ocr_vendor', '', '비용과 시간'],
      ['Upstage', '장당 {price.upstage}', 'cost.upstage', '', '비용'],
    ],
    why: facts(ctx, [
      ['비용', '외부 API {save.ocr_vendor} → 자체 호스팅 {save.ocr_self}'],
      ['처리 시간', 'Google Vision은 호출 한도 때문에 {gvision.hours}, 자체 호스팅은 {ocr.hours}'],
      ['라이선스', 'Apache-2.0, 상업적 이용 가능'],
      ['적용 범위', '모든 상품이 아닌 {entry.t4}에만 적용해 처리 물량 축소'],
    ]),
    so: 'OCR 대상을 {entry.t4}로 줄이고 남은 물량은 자체 호스팅으로 처리해, 비용과 처리 시간을 함께 절감',
  });
