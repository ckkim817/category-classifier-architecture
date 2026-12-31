import { solved } from './solved.js';

const rows = [
  {
    name: '비용과 모델 편향',
    problem: ['상세 이미지를 전수 분석하면 {detail.vlm}', '같은 계열 모델끼리는 오답도 유사'],
    cause: ['쉬운 상품에도 비싼 모델을 똑같이 호출', '분류 모델과 검증 모델이 같은 계열'],
    answer: ['T0~T5 캐스케이드로 전체의 {entry.t4}만 OCR 처리({m.ocr})', '판정 모델과 재학습용 교사 모델의 계열까지 분리'],
    effect: ['상세 이미지 비용', '{detail.vlm} <span class="keep">→ {detail.chosen}</span>'],
  },
  {
    name: '깊은 계층과 희소 카테고리',
    problem: ['이름이 같은 카테고리 {keys.same_name}, 전체 경로까지 같은 경우도 {keys.same_path}', '학습 데이터가 거의 없는 신규 카테고리의 성능 저하'],
    cause: ['최하위 카테고리명만으로는 구분 불가', '분류기 성능이 학습 데이터 수에 의존({alt.labels_mean}일 때 {alt.flat_recall})'],
    answer: ['전체 경로에 고유 번호를 붙인 카테고리 키 규칙 적용', '검증 라벨 {t1.few} 미만이면 임베딩 검색으로 전환'],
    effect: ['공개 분류 체계에 적용한 결과', '중복 키 0개'],
  },
  {
    name: '예산 초과와 동시 처리',
    problem: ['리스크가 겹치면 비용이 {storm.before}까지 증가', '워커 장애 시 중복 과금과 비용 예약 미해제 발생'],
    cause: ['비용을 지출한 뒤 집계하면 초과를 늦게 감지', '작업 큐, 결과, 비용, 검색 인덱스가 각각 따로 갱신'],
    answer: ['PostgreSQL에서 비용 예약 후 지출, 뒤늦게 복귀한 워커의 정산은 fencing token으로 차단', '5단계 서킷 브레이커와 {vec.mb} 검색 인덱스 일괄 교체'],
    effect: ['리스크 6개 동시 발생 시', '{storm.before} <span class="keep">→ {storm.after}</span>'],
  },
];

export default (ctx) =>
  solved(ctx, {
    id: 'S26',
    tone: 'paper',
    title: '1-1 주요 이슈와 해결: 비용, 희소 카테고리, 동시 처리',
    name: 'solved-model',
    rows,
    says: [['1 2', '설계 과정에서 발생한 이슈를 원인별로 정리함. 더 큰 모델을 쓰는 대신 처리 순서와 구조를 바꾸는 방향으로 해결함.']],
    so: '비싼 모델은 필요한 상품에만 사용하고, 희소 카테고리는 검색으로 보완하며, 비용은 지출 전에 먼저 확인하는 구조로 정리함.',
  });
