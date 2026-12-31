import { bundleSwap, memoryIndex, servers } from '../media/art.js';
import { figure } from '../media/svg.js';
import { dfn, from, lines, scene } from './parts.js';

const rows = [
  [servers, '{vec.server}', '별도 벡터 검색 서버', [`${dfn('벡터 DB')}: 임베딩 유사도 검색 전용 서버`, '분류 설정과 검색 인덱스를 따로 배포하면 버전이 어긋날 위험']],
  [memoryIndex, '{vec.exact}', '워커 메모리에 올린 인덱스', ['인메모리: 별도 서버 없이 워커 메모리에서 바로 검색', '검색 대상이 상품이 아닌 카테고리라서 벡터 {vec.count}, 인덱스 크기 {vec.mb}', '전체를 비교해도 p99 {vec.p99}(노트북 실측)']],
  [bundleSwap, '{bundle.seconds}', '인덱스와 설정 일괄 교체', ['인덱스와 분류 설정을 한 버전으로 묶어 배포해 버전 불일치 방지', '이전 버전은 {bundle.keep_days} 보관, 이슈 발생 시 같은 시간 안에 롤백']],
];

export default (ctx) =>
  scene(ctx, {
    id: 'S17',
    tone: 'paper',
    steps: 3,
    title: `별도 검색 서버 없이 ${dfn('인메모리')} 인덱스로 후보 검색`,
    body: figure(
      'server-to-memory',
      ctx.a('별도 검색 서버 {vec.server}를 제거하고 워커 메모리의 인덱스 {vec.exact}로 대체한 뒤 {bundle.seconds} 안에 일괄 교체하는 그림'),
      rows
        .map(
          ([draw, value, name, text], i) =>
            `<div class="shift"${from(i + 1)}>${draw()}<p class="shift-sum"><b>${ctx.t(value)}</b> <span>${name}</span></p><p class="shift-text">${lines(ctx, text)}</p></div>`,
        )
        .join(''),
    ),
    says: [['1', 'T1 후보 검색에 별도 서버를 두면 서버 비용과 장애 지점이 추가됨.']],
    so: '별도 서버 없이 {vec.p99} 안에 모든 카테고리 비교 가능, 이슈가 발생하면 인덱스와 설정을 {bundle.seconds} 안에 함께 롤백',
  });
