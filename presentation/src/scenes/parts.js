// 장면이 함께 쓰는 틀입니다. 배치는 장면마다 다르게 두고, 여기에는 글의 묶음만 둡니다.

/**
 * 한 장. steps는 그 장에서 차례로 펼치는 스텝의 수이고, 파일에는 마지막 스텝의 모습이 들어갑니다.
 * 제목 아래에는 설명 줄을 두지 않습니다. 맥락 문장은 그 말이 필요한 스텝의 맨 아래 자리(says)에 놓고,
 * 마지막 스텝에서는 같은 자리에 시사점(so)이 열립니다.
 */
export function scene(ctx, { id, tone, steps = 1, title = '', body, says = [], so = '' }) {
  const name = id.toLowerCase();
  const close = [
    ...says.map(([on, text]) => `<p class="say" data-say${only(on)}>${ctx.t(text)}</p>`),
    so && `<p class="so" data-so${from(steps)}>${SO}<span>${ctx.t(so)}</span></p>`,
  ].join('');
  return `<section class="scene ${tone}${id === 'S01' ? ' here' : ''}" id="${name}" data-scene="${id}" data-layout="${id.replace('S', 'L')}" data-steps="${steps}" data-now="${steps}" aria-labelledby="${name}-title"><div class="wrap">${title && `<div class="top">${heading(ctx, id, title)}</div>`}<div class="body">${body}</div>${close && `<div class="close">${close}</div>`}</div></section>`;
}
const SO = '<svg viewBox="0 0 28 20" aria-hidden="true" focusable="false"><path d="M1 10H25M17 2l8 8-8 8" class="f-none s-stop" stroke-width="3"></path></svg>';

export const heading = (ctx, id, text, tag = 'h2') => `<${tag} id="${id.toLowerCase()}-title">${ctx.t(text)}</${tag}>`;

/** 이 스텝부터 보입니다. */
export const from = (step) => (step ? ` data-in="${step}"` : '');

/** 이 스텝에서만 보입니다. 같은 자리에 겹쳐 두고 바꿔 끼웁니다. */
export const only = (steps) => ` data-on="${steps}"`;

/** 용어 풀이. 처음 나오는 장면에서 한 번만 씁니다. */
export const dfn = (term, shown = term) => `<dfn data-term="${term}">${shown}</dfn>`;

export const lines = (ctx, body) => [body].flat().map((line) => `<span data-desc>${ctx.t(line)}</span>`).join(' ');

/** 한 줄에 사실 하나. [이름, 내용(여러 줄이면 배열), 보이기 시작하는 스텝] */
export const facts = (ctx, rows, cls = '') =>
  `<ul class="facts ${cls}">${rows.map(([name, body, step], i) => `<li${from(step)} style="--i:${i}"><b>${name}</b> ${lines(ctx, body)}</li>`).join('')}</ul>`;

export const note = (ctx, text, step) => `<p class="note" data-desc${from(step)}>${ctx.t(text)}</p>`;

export const step = (ctx, n, title, body) =>
  `<li class="step" data-step="${n}"><h3>${ctx.t(title)}</h3><ul>${body.map((line) => `<li data-desc>${ctx.t(line)}</li>`).join('')}</ul></li>`;

/** 역할을 맡은 쪽의 표시. 표와 흐름도가 같은 표시를 씁니다. */
export const mark = (who) => `<svg class="mark" viewBox="0 0 20 20" aria-hidden="true" focusable="false">${MARKS[who]}</svg>`;
const MARKS = {
  neon: '<rect x="1" y="1" width="18" height="18" class="f-t3"></rect>',
  opus: '<rect x="1" y="1" width="18" height="18" class="f-key"></rect>',
  carbon: '<rect x="2.5" y="2.5" width="15" height="15" class="f-paper s-key" stroke-width="3"></rect>',
  human: '<circle cx="10" cy="10" r="9" class="f-stop"></circle>',
};
