// 문제와 해결 두 장이 함께 쓰는 틀입니다. 한 스텝에 문제 하나씩, 문제에서 해결까지를 옆으로 읽고 아래의 효과로 맺습니다.
import { arrow } from '../media/flow.js';
import { figure } from '../media/svg.js';
import { lines, only, scene } from './parts.js';

const COLUMNS = ['이슈', '원인', '해결'];

/** 신규 상품 하나가 지나는 길. 셋째 칸부터는 셀러가 기다리지 않는 구간이라 점선입니다. */
const trip = (ctx, { stops, note }) => `<div class="trip"><ol>${stops
  .map(([name, time, what], i) => `<li${i > 1 ? ' class="behind"' : ''}><span>${name}</span> <b>${ctx.t(time)}</b> <small>${ctx.t(what)}</small></li>`)
  .join(`<li class="link">${arrow()}</li>`)}</ol> <p class="note" data-desc>${ctx.t(note)}</p></div>`;

const one = (ctx, row, i) => `<div class="panel case${row.trip ? ' with-trip' : ''}"${only(i + 1)}>
  <h3>${row.name}</h3>
  <div class="case-row">${[row.problem, row.cause, row.answer].map((cell, k) => `<div class="case-cell"><i>${COLUMNS[k]}</i> ${lines(ctx, cell)}</div>`).join('')}</div>
  ${row.trip ? trip(ctx, row.trip) : ''}
  <p class="case-gain"><i>효과</i> <span data-desc>${row.effect[0]}</span> <b>${ctx.t(row.effect[1])}</b></p>
</div>`;

export const solved = (ctx, { name, rows, ...rest }) =>
  scene(ctx, {
    ...rest,
    steps: rows.length,
    body: figure(
      name,
      `${COLUMNS.join(', ')}과 효과. ${rows.map((row) => `${row.name}: ${ctx.a(row.effect.join(' ')).replace(/<[^>]*>/g, '')}`).join(', ')}`,
      `<div class="swap">${rows.map((row, i) => one(ctx, row, i)).join('')}</div>`,
      { role: 'group' },
    ),
  });
