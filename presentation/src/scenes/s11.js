import { cascadeStage } from '../media/charts.js';
import { apportion } from '../media/layout.js';
import { figure } from '../media/svg.js';
import { dfn, facts, scene } from './parts.js';

/** 단계마다: 이름, 들어온 비율, 나가는 비율, 쓰는 모델, 설명 줄 */
const TIERS = [
  {
    id: 'T0', name: '전처리', enter: '100%', leave: '',
    models: [['처리', '모델 호출 없이 CPU 규칙으로 처리']],
    rows: [
      ['필터링', '빈 상품명, 스팸 문구, 깨진 이미지를 모델 입력에서 제거'],
      ['중복 제거', '상품명과 이미지 해시(pHash)가 같으면 대표 1건만 처리하고 결과 재사용'],
      ['조기 종료', '사용할 수 있는 입력이 없으면 모델 호출 없이 종료'],
      ['목적', '중복 상품과 무효 입력에 대한 불필요한 호출 비용 제거'],
    ],
  },
  {
    id: 'T1', name: '후보 검색', enter: '100%', leave: '후보 {t1.candidates}',
    models: [['기본', '{m.t1} 파인튜닝'], ['예비', '{m.t1_spare}']],
    rows: [
      ['입력', '상품명, 대표 이미지, 상세 텍스트'],
      ['방식', '{p.leaves} 카테고리 분류 점수와 {t1.dim} 임베딩 검색 점수를 결합'],
      ['희소 카테고리', '검증 라벨 {t1.few} 미만이면 분류기 대신 카테고리 정의 임베딩 검색만 사용'],
      ['후보 {t1.candidates} 선정 근거', '후보 10개일 때 정답 포함률 {r10.ovis}, {t1.candidates}일 때 {r24.ovis}, 한국어 경로 실측 {ko.ovis}'],
    ],
  },
  {
    id: 'T2', name: '교차 판정', enter: '100%', leave: '{route.t2} 확정',
    models: [['기본', '{m.t2}'], ['예비', '{m.t2_spare}']],
    rows: [
      ['비용', '출력 과금 0원, 입력 100만 토큰당 {price.t2}, 전수 처리 {save.t2}'],
      ['블라인드 판정', 'T1의 순위와 점수를 제공하지 않고 다른 계열 모델이 독립적으로 판정'],
      ['함께 판정하는 항목', '액세서리 여부, 묶음 상품 여부, 상품명과 이미지 불일치 여부'],
      ['확정 조건', '정밀도의 {floor.level} 신뢰하한 {floor.t2} 이상, {count.t2} 즉시 확정'],
    ],
  },
  {
    id: 'T3', name: '상세 이미지 분석', enter: '{entry.t3}', leave: '{route.t3} 확정',
    models: [['기본', '{m.t3} + 상세 이미지'], ['예비', '{m.t2_spare}']],
    rows: [
      ['입력', '폭 {t3.tile_width}, 높이 {t3.tile_height}로 분할(겹침 {t3.tile_overlap}), 최대 {t3.max_tiles}'],
      ['공통 배너 제외', '서로 다른 상품 묶음 {t3.banner} 이상에서 반복되는 배송, 공지 배너는 분석에서 제외'],
      ['목적', '판정이 엇갈린 {entry.t3_count}만 상세 이미지를 분석해 비용 절감'],
      ['확정 조건', '정밀도 신뢰하한 {floor.t3} 이상, {count.t3} 추가 확정'],
    ],
  },
  {
    id: 'T4', name: '최종 판정', enter: '{entry.t4}', leave: '{route.t4} 확정',
    models: [['OCR', '{m.ocr} 자체 호스팅'], ['판정', '{m.t4} Batch'], ['예비', '{m.t4_spare} Batch']],
    rows: [
      ['후보 재검색', '이미지에서 추출한 텍스트로 다시 검색해 후보 {t4.candidates} 재구성'],
      ['근거 인용 필수', '원문 {t4.quote} 이상을 그대로 인용(evidence_quote), 원문에 없는 문장이면 무효 처리'],
      [dfn('Batch', 'Batch API'), '24시간 이내에 응답을 받는 대신 단가가 절반'],
      ['확정 조건', '정밀도 신뢰하한 {floor.t4} 이상, {count.t4} 추가 확정'],
    ],
  },
  {
    id: 'T5', name: '보류', enter: '{route.t5}', leave: '사람 검수',
    models: [['처리', '추정 결과를 표시하고 사람 검수 대기']],
    rows: [
      ['무리한 확정 방지', '추정 결과와 확률 {t5.ancestor} 이상인 상위 카테고리를 함께 제공'],
      ['검수 우선순위', '중복 상품이 많고 확신도가 낮은 상위 {t5.review}부터 사람이 검수'],
      ['대상', '{count.t5}, 전체의 {route.t5}'],
    ],
  },
];

const RECAP = [
  ['T0 전처리', 'CPU 규칙', '100%', '', ''],
  ['T1 후보 검색', '{m.t1}', '100%', '후보 {t1.candidates}', '{cost.t1}'],
  ['T2 교차 판정', '{m.t2}', '100%', '{route.t2} 확정', '{save.t2}'],
  ['T3 상세 이미지 분석', '{m.t3}', '{entry.t3}', '{route.t3} 확정', '{cost.t3}'],
  ['T4 최종 판정', '{m.ocr}<br>{m.t4} Batch', '{entry.t4}', '{route.t4} 확정', '{cost.t4}'],
  ['T5 보류', '사람 검수', '{route.t5}', '', ''],
];

const tier = (ctx, { id, name, enter, leave, models, rows }, i) => `<li class="step" data-step="${i + 1}">
  <div class="tier-head"><h3>${dfn(id)} ${name}</h3><p class="tier-flow">${ctx.t(`진입 <b>${enter}</b>`)}${leave && ctx.t(` → <b>${leave}</b>`)}</p></div>
  <dl class="models">${models.map(([role, model]) => `<div><dt>${role}</dt><dd>${ctx.t(model)}</dd></div>`).join('')}</dl>
  ${facts(ctx, rows.map(([head, text]) => [ctx.t(head), text]))}
</li>`;

const recap = (ctx) => `<li class="step" data-step="7">
  <div class="tier-head"><h3>단계별 처리 물량과 비용</h3><p class="tier-flow">${ctx.t('모델 호출 비용 합계 <b>{part.infer.b}</b>')}</p></div>
  <table class="recap"><thead><tr><th scope="col">단계</th><th scope="col">모델</th><th scope="col">진입</th><th scope="col">결과</th><th scope="col">비용</th></tr></thead>
  <tbody>${RECAP.map(([name, ...cells]) => `<tr><th scope="row">${name}</th>${cells.map((cell) => `<td>${ctx.t(cell)}</td>`).join('')}</tr>`).join('')}</tbody></table>
</li>`;

export default (ctx) => {
  const counts = apportion(['route.t2', 'route.t3', 'route.t4', 'route.t5'].map(ctx.value));
  return scene(ctx, {
    id: 'S11',
    tone: 'paper',
    steps: 7,
    title: 'T0~T5: {route.t2}는 저비용으로 확정, {entry.t3}만 추가 분석',
    body: `<div class="sticky">
      <div class="stage">${figure(
        'cascade',
        ctx.a('상품을 {tile.count}으로 나타낸 단계별 처리 현황. T2 {route.t2}, T3 {route.t3}, T4 {route.t4}, 보류 {route.t5}'),
        cascadeStage(ctx, counts),
      )}<p class="note stage-note">${ctx.t('한 칸 = 상품 {tile.products}')}</p></div>
      <ol class="steps">${TIERS.map((one, i) => tier(ctx, one, i)).join('')}${recap(ctx)}</ol>
    </div>`,
    says: [['1', '앞 단계에서 확신도 기준을 넘으면 바로 확정하고, 넘지 못한 상품만 다음 단계로 전달하는 구조']],
    so: '가장 비싼 모델은 전체의 {entry.t4}에만 사용해 모델 호출 비용을 {part.infer.b} 수준으로 낮춤.',
  });
};
