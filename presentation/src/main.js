// 한 화면에 한 장, 한 번에 한 스텝씩 넘깁니다. 글과 수치는 이미 문서에 있고, 여기서는 보이고 감추는 일만 맡습니다.
// 화면이 작으면 넘기지 않고 세로로 이어 읽습니다.
import { budgetSteps, budgetTile, cascade } from './media/layout.js';

const root = document.documentElement;
const all = (selector, from = document) => [...from.querySelectorAll(selector)];
const one = (selector, from = document) => from.querySelector(selector);
const DECK = matchMedia('(min-width: 1000px) and (min-height: 560px)');
const CALM = matchMedia('(prefers-reduced-motion: reduce)');

const pages = all('[data-scene]');
const parts = pages.map((page) => all('[data-in], [data-on]', page));
const steps = pages.map((page) => all('.step', page));
const lengths = pages.map((page) => Number(page.dataset.steps));
const pad = (n) => String(n).padStart(2, '0');

let deck = DECK.matches;
let [page, step] = [0, 1];

// ---------------------------------------------------------------- 무대

/** 스텝 번호 하나로 칸마다의 자리와 상태를 정합니다. 지나온 스텝은 보지 않습니다. */
const STAGES = {
  cascade(svg) {
    const plan = cascade(svg.dataset.counts.split(',').map(Number));
    const tiles = all('[data-tile]', svg);
    const ring = one('.ring', svg);
    const start = plan.layout(1);
    const right = Math.max(...start.map(({ x }) => x));
    tiles.forEach((tile, i) => tile.style.setProperty('--d', Math.round((start[i].x / right) * 260)));
    ring.style.setProperty('--d', tiles[plan.example].style.getPropertyValue('--d'));
    return (now) => {
      plan.layout(now).forEach(({ x, y, state }, i) => {
        tiles[i].style.transform = `translate(${x}px, ${y}px)`;
        tiles[i].dataset.state = state;
      });
      ring.style.transform = tiles[plan.example].style.transform;
    };
  },
  budget(svg) {
    const tiles = all('[data-tile]', svg);
    const [, base, cons, storm, , after] = svg.dataset.fills.split(',').map(Number);
    const fills = budgetSteps({ base, cons, storm, after });
    let shown = fills.at(-1);
    return (now) => {
      const next = fills[now - 1];
      const moved = Math.abs(next - shown);
      tiles.forEach((tile, i) => {
        const rank = next > shown ? i - shown : shown - 1 - i;
        tile.style.setProperty('--d', rank >= 0 && rank < moved ? Math.round((rank / moved) * 300) : 0);
        tile.dataset.state = i >= next ? 'pending' : budgetTile(i).over ? 'over' : 'spent';
      });
      shown = next;
    };
  },
};
const stages = pages.map((item) => {
  const svg = one('[data-stage]', item);
  const draw = svg && STAGES[svg.dataset.stage](svg);
  return svg && ((now) => ((svg.dataset.now = now), draw(now)));
});

/** 한 장을 어느 스텝의 모습으로 만듭니다. 0은 들어오기 직전의 빈 모습입니다. */
function paint(index, now) {
  pages[index].dataset.now = now;
  for (const part of parts[index]) {
    const hidden = part.dataset.in ? Number(part.dataset.in) > now : !part.dataset.on.split(' ').includes(String(now || 1));
    part.toggleAttribute('data-off', deck && (hidden || now === 0));
  }
  steps[index].forEach((item, i) => item.classList.toggle('now', i + 1 === Math.max(now, 1)));
  stages[index]?.(Math.max(now, 1));
}

/** 움직임 없이 모습만 바꿉니다. */
function settle(index, now) {
  const wrap = one('.wrap', pages[index]);
  wrap.classList.add('settling');
  paint(index, now);
  void wrap.offsetWidth;
  wrap.classList.remove('settling');
}

/** 숫자가 끝나야 할 글자. 오르는 도중의 글자를 다시 읽지 않도록 문서를 연 직후에 한 번만 적어 둡니다. */
const finals = new WeakMap(all('[data-count-up]').map((node) => [node, node.firstChild.data]));
const frames = new WeakMap();

/** 오르던 것을 멈추고 문서에 있던 글자로 돌려놓습니다. */
function stopCount(node) {
  cancelAnimationFrame(frames.get(node));
  node.firstChild.data = finals.get(node);
  node.removeAttribute('style');
}

/** 최종값의 60%에서 출발합니다. 오르는 도중에 다시 들어오면 멈추고 처음부터 다시 오릅니다. */
function countUp(node) {
  stopCount(node);
  const end = Number(finals.get(node).replaceAll(',', ''));
  let begin;
  node.style.cssText = `display:inline-block;min-width:${node.offsetWidth}px`;
  const tick = (time) => {
    begin ??= time;
    const k = (time - begin) / 800;
    if (k >= 1) return stopCount(node);
    node.firstChild.data = Math.round(end * (0.6 + 0.4 * (1 - (1 - k) ** 3))).toLocaleString('en-US');
    frames.set(node, requestAnimationFrame(tick));
  };
  frames.set(node, requestAnimationFrame(tick));
}

// ---------------------------------------------------------------- 넘기기

const links = all('.bar nav a');
const chapterOf = (index) => pages[index].closest('[data-chapter]')?.id;

/** 머리글, 아래 막대, 주소를 지금 자리에 맞춥니다. */
function chrome(hash = `#${pages[page].id}`) {
  const chapter = chapterOf(page);
  for (const link of links) {
    if (link.hash === `#${chapter}`) link.setAttribute('aria-current', 'true');
    else link.removeAttribute('aria-current');
  }
  one('.pager b').textContent = pad(page + 1);
  root.dataset.tone = pages[page].classList.contains('key-tone') ? 'key' : pages[page].classList.contains('soft') ? 'soft' : 'paper';
  const count = deck ? lengths[page] : 1;
  one('.marks').innerHTML = count > 1 ? Array.from({ length: count }, (_, i) => `<i${i + 1 === step ? ' class="on"' : ''}></i>`).join('') : '';
  one('.prev').disabled = page === 0 && (step === 1 || !deck);
  one('.next').disabled = page === pages.length - 1 && (step === lengths[page] || !deck);
  // 첫 장의 주소는 비워 둡니다. 붙이면 탭 키가 머리글을 건너뜁니다.
  if (location.hash !== hash && (page || location.hash)) history.replaceState(null, '', hash);
}

function go(nextPage, nextStep, hash) {
  if (nextPage !== page) {
    const entering = nextStep === 1 && !CALM.matches;
    all('[data-count-up]', pages[page]).forEach(stopCount);
    settle(nextPage, entering ? 0 : nextStep);
    pages[page].classList.remove('here');
    pages[nextPage].classList.add('here');
    if (entering) all('[data-count-up]', pages[nextPage]).forEach(countUp);
  }
  [page, step] = [nextPage, nextStep];
  paint(page, step);
  chrome(hash);
}

/** 다음 스텝, 스텝이 끝나면 다음 장. 되돌아갈 때는 앞 장의 마지막 스텝부터 보입니다. */
function turn(way) {
  if (!deck) return jump(page + way);
  const next = step + way;
  if (next >= 1 && next <= lengths[page]) go(page, next);
  else if (pages[page + way]) go(page + way, way > 0 ? 1 : lengths[page - 1]);
}

function jump(index, hash) {
  if (!pages[index]) return;
  if (deck) return go(index, 1, hash);
  (hash ? document.getElementById(hash.slice(1)) : pages[index]).scrollIntoView({ behavior: CALM.matches ? 'auto' : 'smooth' });
}

/** 장이나 챕터의 주소를 몇 번째 장인지로 바꿉니다. */
const indexOf = (hash) => {
  const target = hash.length > 1 && document.getElementById(hash.slice(1));
  return target ? pages.findIndex((item) => item === target || target.contains(item)) : -1;
};

const busy = () => root.classList.contains('sheet-open');

const WAYS = { ArrowRight: 1, ArrowDown: 1, PageDown: 1, ' ': 1, ArrowLeft: -1, ArrowUp: -1, PageUp: -1 };

function keys(event) {
  if (event.defaultPrevented || event.altKey || event.ctrlKey || event.metaKey || busy()) return;
  const { key } = event;
  // 작은 화면에서는 좌우 키만 장을 넘기고 나머지는 브라우저의 스크롤에 맡깁니다.
  if (!deck && key !== 'ArrowRight' && key !== 'ArrowLeft') return;
  if (key === ' ' && event.target.closest?.('button, a')) return;
  if (key === 'Home' || key === 'End') {
    event.preventDefault();
    return go(...(key === 'Home' ? [0, 1] : [pages.length - 1, lengths.at(-1)]));
  }
  const way = WAYS[key];
  if (!way || (event.shiftKey && key !== ' ')) return;
  event.preventDefault();
  turn(event.shiftKey ? -way : way);
}

/** 휠이나 트랙패드를 한 번 굴리면 한 스텝입니다. 손을 뗀 뒤 이어지는 관성은 세지 않습니다. */
function wheel() {
  let [last, turned, before, sum, armed, side] = [0, -Infinity, 0, 0, true, 0];
  return (event) => {
    if (!deck || event.ctrlKey || busy()) return;
    event.preventDefault();
    const unit = [1, 16, innerHeight][event.deltaMode];
    const delta = (Math.abs(event.deltaY) >= Math.abs(event.deltaX) ? event.deltaY : event.deltaX) * unit;
    const force = Math.abs(delta);
    if (!force) return;
    const now = event.timeStamp;
    const since = now - turned;
    const rested = now - last > 140;
    const flicked = since > 300 && force > before * 1.5 + 20;
    const notched = since > 600 && force === before && force >= 80;
    if (rested || flicked || notched || (Math.sign(delta) !== side && since > 200)) [armed, sum] = [true, 0];
    [last, before, side] = [now, force, Math.sign(delta)];
    if (!armed) return;
    sum += delta;
    if (Math.abs(sum) < 10 || since < 200) return;
    [armed, turned] = [false, now];
    turn(Math.sign(sum));
  };
}

function swipe() {
  let start = null;
  addEventListener('touchstart', ({ touches }) => (start = touches.length === 1 ? touches[0] : null), { passive: true });
  addEventListener('touchend', ({ changedTouches: [end] }) => {
    if (!deck || !start || busy()) return;
    const [dx, dy] = [end.clientX - start.clientX, end.clientY - start.clientY];
    const far = Math.abs(dx) > Math.abs(dy) ? dx : dy;
    if (Math.abs(far) > 48) turn(far < 0 ? 1 : -1);
  });
}

// ---------------------------------------------------------------- 작은 화면

/** 스크롤한 자리에 맞춰 지금 장과 고정 무대의 스텝을 고릅니다. */
function follow() {
  if (deck) return;
  const line = innerHeight * 0.45;
  const now = pages.findLastIndex((item) => item.getBoundingClientRect().top <= line);
  steps.forEach((items, index) => {
    if (!items.length) return;
    const at = Math.max(1, items.filter((item) => item.getBoundingClientRect().top <= innerHeight * 0.78).length);
    if (Number(pages[index].dataset.now) !== at) paint(index, at);
  });
  page = Math.max(now, 0);
  step = lengths[page];
  chrome();
}

/** 그림은 화면에 들어올 때 한 번 움직입니다. */
const watcher = new IntersectionObserver(
  (entries) => {
    for (const { target, isIntersecting } of entries) {
      if (!isIntersecting) continue;
      target.removeAttribute('data-off');
      watcher.unobserve(target);
    }
  },
  { rootMargin: '0px 0px -12% 0px' },
);

function switchMode() {
  deck = DECK.matches;
  root.classList.toggle('deck', deck);
  watcher.disconnect();
  const figures = all('[data-viz]').filter((figure) => !one('[data-stage]', figure));
  figures.forEach((figure) => figure.removeAttribute('data-off'));
  if (deck) {
    pages.forEach((item, i) => item.classList.toggle('here', i === page));
    settle(page, step);
    scrollTo(0, 0);
    return chrome();
  }
  pages.forEach((_, i) => settle(i, lengths[i]));
  pages[page].scrollIntoView();
  if (!CALM.matches) {
    for (const figure of figures) {
      if (figure.getBoundingClientRect().top < innerHeight) continue;
      figure.setAttribute('data-off', '');
      watcher.observe(figure);
    }
  }
  follow();
}

// ---------------------------------------------------------------- 메뉴

function sheet() {
  const button = one('.menu');
  const nav = one('.bar nav');
  const set = (open, focus = true) => {
    if (open === root.classList.contains('sheet-open')) return;
    root.classList.toggle('sheet-open', open);
    button.setAttribute('aria-expanded', open);
    one('main').inert = open;
    if (focus) (open ? one('a', nav) : button).focus({ preventScroll: true });
  };
  button.addEventListener('click', () => set(!root.classList.contains('sheet-open')));
  one('.scrim').addEventListener('click', () => set(false));
  nav.addEventListener('click', (event) => event.target.closest('a') && set(false, false));
  addEventListener('keydown', (event) => event.key === 'Escape' && set(false));
  DECK.addEventListener('change', () => set(false, false));
}

// ---------------------------------------------------------------- 시작

const landed = indexOf(location.hash);
if (landed > 0) page = landed;

addEventListener('keydown', keys);
addEventListener('wheel', wheel(), { passive: false });
swipe();
sheet();
one('.next').addEventListener('click', () => turn(1));
one('.prev').addEventListener('click', () => turn(-1));
document.addEventListener('click', (event) => {
  const link = event.target.closest('a[href^="#"]');
  if (link) {
    event.preventDefault();
    jump(indexOf(link.hash), link.hash);
  }
  // 마우스로 누른 단추에 초점이 남으면 스페이스가 다음 장 대신 그 단추를 누릅니다.
  if (event.detail) event.target.closest('button, a')?.blur();
});
addEventListener('hashchange', () => {
  const index = indexOf(location.hash);
  if (index >= 0 && index !== page && deck) go(index, 1, location.hash);
});
let queued = false;
addEventListener(
  'scroll',
  () => {
    if (deck || queued) return;
    queued = true;
    requestAnimationFrame(() => ((queued = false), follow()));
  },
  { passive: true },
);
DECK.addEventListener('change', switchMode);

switchMode();
if (deck && !CALM.matches) {
  settle(page, 0);
  paint(page, step);
  all('[data-count-up]', pages[page]).forEach(countUp);
}
root.dataset.ready = '';
