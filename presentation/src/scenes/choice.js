// 모델을 고른 근거 네 장이 함께 쓰는 틀입니다. 왼쪽에는 맡은 일과 고른 모델이 남고, 오른쪽에서 후보 비교와 선정 이유가 차례로 열립니다.
import { costBar, scoreBar } from '../media/charts.js';
import { figure } from '../media/svg.js';
import { only, scene } from './parts.js';

/** 후보 한 줄: 이름, 덧붙이는 말, 막대가 될 수치, 막대가 없을 때의 글, 판정 */
const list = (ctx, bar, rows) =>
  `<ul class="rivals">${rows
    .map(
      ([name, extra, id, plain, verdict], i) =>
        `<li class="${i ? '' : 'chosen'}"><p class="rival"><b>${ctx.t(name)}</b> <small>${ctx.t(extra)}</small></p><div class="lane">${id ? `${bar(id, i)}<p class="sum"><b>${ctx.t(`{${id}}`)}</b></p>` : `<p class="plain">${ctx.t(plain)}</p>`}</div><p class="verdict-tag">${verdict}</p></li>`,
    )
    .join('')}</ul>`;

/** 막대의 눈금: 가장 비싼 후보의 금액이나 점수의 만점 */
export const money = (ctx, max) => (id, i) => costBar(ctx, id, ctx.value(max), { cls: i ? 'f-line' : 'f-key', limit: false });
export const score = (ctx) => (id, i) => scoreBar(ctx, id, 100, i ? 'f-line' : 'f-key');

export const choice = (ctx, { id, title, says, so, sketch, job, models, name, label, axis, bar, rivals, why }) =>
  scene(ctx, {
    id,
    tone: 'paper',
    steps: 2,
    title,
    says,
    so,
    body: `<div class="choice">
      <div class="choice-who">${sketch}<p class="choice-job" data-desc>${ctx.t(job)}</p>
        <dl class="models">${models.map(([role, model]) => `<div><dt>${role}</dt><dd>${ctx.t(model)}</dd></div>`).join('')}</dl></div>
      <div class="swap">
        <div class="panel"${only('1')}><p class="chart-name">${ctx.t(axis)}</p>${figure(name, ctx.a(label), list(ctx, bar, rivals), { role: 'group' })}</div>
        <div class="panel choice-why"${only('2')}>${why}</div>
      </div>
    </div>`,
  });
