import { heading, scene } from './parts.js';

export default (ctx) =>
  scene(ctx, {
    id: 'S01',
    tone: 'paper cover',
    body: `<div class="cover-title">
      ${heading(ctx, 'S01', '대규모 카테고리 <br>분류 모델 설계 과제<svg class="dot" viewBox="0 0 10 10" aria-hidden="true" focusable="false"><rect width="10" height="10" class="f-stop"></rect></svg>', 'h1')}
      <p class="lead" data-desc>Product Engineer Intern (AI/Data) <br class="on-flow">직무 지원자 김창균</p>
    </div>
    <a class="repo" href="https://github.com/ckkim817/category-classifier-architecture" target="_blank" rel="noopener noreferrer">GitHub 저장소</a>`,
  });
