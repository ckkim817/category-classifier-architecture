// 머리글, 표지와 목차, 다섯 챕터, 아래 막대를 이어 붙입니다.
import s01 from './s01.js';
import s02 from './s02.js';
import s03 from './s03.js';
import s04 from './s04.js';
import s05 from './s05.js';
import s06 from './s06.js';
import s07 from './s07.js';
import s08 from './s08.js';
import s09 from './s09.js';
import s10 from './s10.js';
import s11 from './s11.js';
import s12 from './s12.js';
import s13 from './s13.js';
import s14 from './s14.js';
import s15 from './s15.js';
import s16 from './s16.js';
import s17 from './s17.js';
import s18 from './s18.js';
import s19 from './s19.js';
import s20 from './s20.js';
import s21 from './s21.js';
import s22 from './s22.js';
import s23 from './s23.js';
import s24 from './s24.js';
import s25 from './s25.js';
import s26 from './s26.js';
import s27 from './s27.js';

const OPENING = [s01, s02];
const CHAPTERS = [
  { id: 'harness', name: '하네스', scenes: [s03] },
  { id: 'problem', name: '문제 정의', scenes: [s04, s05, s06, s07, s08, s09] },
  { id: 'solution', name: '해결 아키텍처', scenes: [s10, s11, s12, s13, s14, s15, s16, s17, s18, s19, s20] },
  { id: 'rollout', name: '배포 로드맵', scenes: [s21, s22, s23, s24, s25] },
  { id: 'lessons', name: '문제와 해결', scenes: [s26, s27] },
];

/** 스크립트가 꺼진 미리보기에서만 보입니다. */
const preview = '<noscript><p class="preview">미리보기에서는 애니메이션이 제한됨. 브라우저에서 열거나 <a href="https://ckkim817.github.io/category-classifier-architecture/" target="_blank" rel="noopener noreferrer">웹 버전 바로 보기</a></p></noscript>';

const header = `<header class="bar"><p class="brand">대규모 카테고리 분류 모델 설계 과제</p>
<button type="button" class="menu" aria-expanded="false" aria-controls="chapters">메뉴</button>
<nav id="chapters" aria-label="챕터">${CHAPTERS.map(({ id, name }) => `<a href="#${id}">${name}</a>`).join('')}</nav></header>
<div class="scrim"></div>`;

/** 쪽 번호와 스텝 점은 스크립트가 지금 자리에 맞춰 바꿉니다. */
const footer = (total) => `<footer class="foot">
<p class="dots" data-pager><span class="marks" aria-hidden="true"></span></p>
<div class="turn"><button type="button" class="prev" aria-label="이전">←</button><button type="button" class="next" aria-label="다음">→</button></div>
<p class="pager" data-pager aria-live="polite"><b>01</b> / ${total}</p>
</footer>`;

export default function page(ctx) {
  const draw = (scenes) => scenes.map((scene) => scene(ctx));
  const opening = draw(OPENING);
  const chapters = CHAPTERS.map(({ id, scenes }) => ({ id, pages: draw(scenes) }));
  const pages = [...opening, ...chapters.flatMap((chapter) => chapter.pages)];
  const body = chapters.map(({ id, pages: own }) => `<div class="chapter" id="${id}" data-chapter="${id}">${own.join('\n')}</div>`);
  return `${preview}${header}<main>${opening.join('\n')}\n${body.join('\n')}</main>${footer(pages.length)}`;
}
