#!/usr/bin/env node
// 계약과 설계서의 수치로 장면을 미리 그려 presentation/index.html 한 파일로 묶습니다.
// 사용법: node scripts/build.mjs [--out <폴더>]
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = fileURLToPath(new URL('..', import.meta.url));
const ROOT = path.join(HERE, '..');
const MAX_BYTES = 1_500_000;

class BuildError extends Error {}
const fail = (message) => {
  throw new BuildError(message);
};

// ---------------------------------------------------------------- 정확한 수

/** 십진 글자를 분수로 읽어 사칙연산을 오차 없이 합니다. */
class Num {
  constructor(n, d = 1n) {
    if (d < 0n) [n, d] = [-n, -d];
    this.n = n;
    this.d = d;
  }
  static parse(text) {
    const hit = String(text).replaceAll(',', '').trim().match(/^(-?)(\d+)(?:\.(\d+))?(?:[eE]([+-]?\d+))?$/);
    if (!hit) fail(`숫자가 아님: ${text}`);
    const [, sign, whole, frac = '', exp = '0'] = hit;
    const scale = frac.length - Number(exp);
    const digits = BigInt(sign + whole + frac);
    return scale >= 0 ? new Num(digits, 10n ** BigInt(scale)) : new Num(digits * 10n ** BigInt(-scale));
  }
  add(o) { return new Num(this.n * o.d + o.n * this.d, this.d * o.d); }
  sub(o) { return new Num(this.n * o.d - o.n * this.d, this.d * o.d); }
  mul(o) { return new Num(this.n * o.n, this.d * o.d); }
  div(o) { return o.n === 0n ? fail('0으로 나눔') : new Num(this.n * o.d, this.d * o.n); }
  pow(o) { return Num.parse((this.toNumber() ** o.toNumber()).toFixed(15)); }
  toNumber() {
    const digits = 10n ** 18n;
    return Number((this.n * digits) / this.d) / 1e18;
  }
  /** 0.5는 올립니다. */
  round(places = 0) {
    const scaled = this.n * 10n ** BigInt(places);
    const up = scaled >= 0n ? (2n * scaled + this.d) / (2n * this.d) : -((-2n * scaled + this.d) / (2n * this.d));
    return up;
  }
}

const commas = (digits) => String(digits).replace(/\B(?=(\d{3})+(?!\d))/g, ',');
const fixed = (num, places) => {
  const digits = num.round(places).toString().padStart(places + 1, '0');
  return places ? `${commas(digits.slice(0, -places))}.${digits.slice(-places)}` : commas(digits);
};

// ---------------------------------------------------------------- 소스 읽기

function read(file) {
  const full = path.join(ROOT, file);
  if (!fs.existsSync(full)) fail(`파일이 없음: ${file}`);
  return fs.readFileSync(full, 'utf8');
}
const readJson = (file) =>
  JSON.parse(read(file), (_key, value, context) => (typeof value === 'number' ? Num.parse(context.source) : value));

function loadSources() {
  return {
    json: {
      cc1: readJson('docs/contracts/cc1-model-contract.json'),
      cc2: readJson('docs/contracts/cc2-pipeline-contract.json'),
      cc3: readJson('docs/contracts/cc3-roadmap-contract.json'),
    },
    doc: {
      doc1: read('docs/1-1-model-architecture.md'),
      doc2: read('docs/1-1-production-pipeline-cost.md'),
      doc3: read('docs/1-2-evolution-deployment-roadmap.md'),
    },
  };
}

function pointer(sources, ref) {
  const [, file, rest] = ref.match(/^(\w+)#\/(.+)$/) ?? fail(`경로 형식이 아님: ${ref}`);
  let node = sources.json[file] ?? fail(`모르는 계약: ${file}`);
  for (const key of rest.split('/')) {
    if (node === null || typeof node !== 'object' || node instanceof Num || !(key in node)) fail(`경로를 찾지 못함: ${ref}`);
    node = node[key];
  }
  return node;
}

function section(text, heading) {
  const lines = text.split('\n');
  const start = lines.indexOf(heading);
  if (start < 0) fail(`제목을 찾지 못함: ${heading}`);
  const level = heading.match(/^#+/)[0].length;
  let end = start + 1;
  while (end < lines.length && !(/^#+ /.test(lines[end]) && lines[end].match(/^#+/)[0].length <= level)) end += 1;
  return lines.slice(start + 1, end).join('\n');
}

const cells = (line) => line.trim().replace(/^\||\|$/g, '').split('|').map((cell) => cell.trim());

function tableCell(text, heading, first, column) {
  const rows = section(text, heading).split('\n').filter((line) => line.startsWith('|')).map(cells);
  const hits = rows.filter((row) => row[0].startsWith(first));
  if (hits.length !== 1) fail(`표의 행이 ${hits.length}개: ${heading} | ${first}`);
  const at = /^\d+$/.test(column) ? Number(column) - 1 : rows[0].indexOf(column);
  return hits[0][at] ?? fail(`표의 열을 찾지 못함: ${heading} | ${first} | ${column}`);
}

const capture = (text, pattern, where) =>
  String(text).match(new RegExp(pattern))?.[1] ?? fail(`정규식이 맞지 않음: ${where}`);

// ---------------------------------------------------------------- 수치 계산

const OPERATORS = [{ '^': 'pow' }, { '*': 'mul', '/': 'div' }, { '+': 'add', '-': 'sub' }];

function calculate(expression, value) {
  let items = expression.trim().split(/\s+/).map((token, index) => (index % 2 ? token : value(token)));
  for (const level of OPERATORS) {
    const next = [items[0]];
    for (let i = 1; i < items.length; i += 2) {
      const method = level[items[i]];
      if (method) next.push(next.pop()[method](items[i + 1]));
      else next.push(items[i], items[i + 1]);
    }
    items = next;
  }
  return items.length === 1 ? items[0] : fail(`식을 읽지 못함: ${expression}`);
}

const won = (num) => {
  const man = num.div(Num.parse('10000')).round();
  const [eok, rest] = [man / 10000n, man % 10000n];
  if (!eok) return `${commas(rest)}만 원`;
  return rest ? `${eok}억 ${commas(rest)}만 원` : `${eok}억 원`;
};

function format(value, spec) {
  const [kind, ...rest] = spec.split(' ');
  const unit = rest.join(' ').replaceAll('_', ' ');
  if (kind === 'months') return value === null ? '회수 불가' : `${fixed(value, 0)}개월`;
  if (kind === 'name') return typeof value === 'string' ? value.split('/').at(-1) : fail(`이름이 아님: ${value}`);
  if (!(value instanceof Num)) fail(`숫자가 아님: ${value}`);
  if (kind === 'krw' || kind === 'krw_from_man' || kind === 'krw_text') return won(value);
  if (kind === 'man_count') return `${commas(value.div(Num.parse('10000')).round())}만${unit && ` ${unit}`}`;
  if (kind === 'int') return `${fixed(value, 0)}${unit}`;
  if (/^dec\d$/.test(kind)) return `${fixed(value, Number(kind[3]))}${unit}`;
  if (/^pct\d$/.test(kind)) return `${fixed(value.mul(Num.parse('100')), Number(kind[3]))}%`;
  return fail(`모르는 형식: ${spec}`);
}

function parseWonText(text) {
  const hit = text.match(/(?:(\d+)억 )?([\d,]+)만 원/) ?? fail(`금액을 찾지 못함: ${text}`);
  return Num.parse(hit[1] ?? '0').mul(Num.parse('100000000')).add(Num.parse(hit[2]).mul(Num.parse('10000')));
}

function computeFigures(sources, figures) {
  const values = new Map();
  const active = new Set();
  const valueOf = (id) => {
    if (values.has(id)) return values.get(id);
    if (!(id in figures)) fail(`모르는 수치 ID: ${id}`);
    if (active.has(id)) fail(`서로를 부르는 수치: ${id}`);
    active.add(id);
    let value;
    try {
      value = resolve(...figures[id]);
    } catch (error) {
      if (!(error instanceof BuildError) || error.id) throw error;
      const wrapped = new BuildError(`수치 ${id}: ${error.message}`);
      wrapped.id = id;
      throw wrapped;
    }
    active.delete(id);
    values.set(id, value);
    return value;
  };
  const token = (text) => {
    if (/^\d+(\.\d+)?$/.test(text)) return Num.parse(text);
    if (text.includes('#/')) return pointer(sources, text);
    return valueOf(text);
  };
  const resolve = (source, spec) => {
    if (source.startsWith('= ')) return calculate(source.slice(2), token);
    if (/^doc\d:/.test(source)) {
      const text = sources.doc[source.slice(0, 4)] ?? fail(`모르는 설계서: ${source}`);
      const rest = source.slice(5);
      if (rest.includes(' ~ ')) {
        const [heading, pattern] = rest.split(' ~ ');
        const hit = capture(section(text, heading), pattern, source);
        return spec === 'name' ? hit : Num.parse(hit);
      }
      const cell = tableCell(text, ...rest.split(' | '));
      if (spec === 'krw_text') return parseWonText(cell);
      const num = Num.parse(cell);
      return spec === 'krw_from_man' ? num.mul(Num.parse('10000')) : num;
    }
    if (source.includes(' ~ ')) {
      const [ref, pattern] = source.split(' ~ ');
      const hit = capture(pointer(sources, ref), pattern, source);
      if (spec === 'name') return hit;
      const num = Num.parse(hit);
      return spec.startsWith('pct') ? num.div(Num.parse('100')) : num;
    }
    return pointer(sources, source);
  };
  const result = {};
  for (const [id, [source, spec]] of Object.entries(figures)) {
    let value = valueOf(id);
    // 정규식으로 꺼낸 만 원 단위의 수도 원 단위로 맞춥니다.
    if (spec === 'krw_from_man' && source.includes(' ~ ')) value = value.mul(Num.parse('10000'));
    result[id] = { value: value instanceof Num ? value.toNumber() : value, text: format(value, spec) };
  }
  return result;
}

// ---------------------------------------------------------------- 장면 그리기

const escape = (text) => String(text).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);

function context(figures, sources) {
  const figure = (id) => figures[id] ?? fail(`장면이 모르는 수치 ID를 씀: ${id}`);
  const fill = (template, wrap) => template.replace(/\{([a-z][\w.]*)\}/gi, (_all, id) => wrap(id, escape(figure(id).text)));
  // 수치와 바로 뒤의 조사가 줄 끝에서 갈라지지 않게 묶습니다.
  const joined = (template) => template.replace(/(\{[a-z][\w.]*\})([가-힣]+)/gi, '<span class="keep">$1$2</span>');
  const hours = (ref) => pointer(sources, `cc1#/${ref}`).toNumber();
  return {
    /** 시간표의 구간 길이. 화면에 숫자로 적지 않습니다. */
    stage: {
      'time.t1_pass_hours': hours('derived/base/time.t1_pass_hours'),
      'time.decision_api_hours': hours('derived/base/time.decision_api_hours'),
      'time.ocr_hours': hours('derived/base/time.ocr_hours'),
      window: hours('capacity/t4_batch_window_hours'),
    },
    value: (id) => figure(id).value,
    text: (id) => figure(id).text,
    /** 화면 글: {id}를 data-fig 요소로 바꿉니다. */
    t: (template) => fill(joined(template), (id, text) => `<span data-fig="${id}">${text}</span>`),
    /** SVG 글 */
    x: (template) => fill(template, (id, text) => `<tspan data-fig="${id}">${text}</tspan>`),
    /** 속성에 넣는 글 */
    a: (template) => fill(template, (_id, text) => text),
  };
}

async function renderPage(ctx) {
  const { default: page } = await import(new URL('../src/scenes/page.js', import.meta.url));
  return page(ctx);
}

// ---------------------------------------------------------------- 글꼴

/** 파일 하나만 전달되어도 남아 있어야 하는 저작권 표기 */
const NOTICE = `/*!
Wanted Sans: Copyright 2024 Wanted Lab, Inc., SIL Open Font License 1.1, https://scripts.sil.org/OFL
*/
`;

/** 글꼴의 cmap에 있는 글자인지 확인합니다. */
function supported(font) {
  const view = new DataView(font.buffer, font.byteOffset, font.byteLength);
  let cmap = 0;
  for (let i = 0; i < view.getUint16(4); i += 1) {
    const at = 12 + i * 16;
    if (font.toString('latin1', at, at + 4) === 'cmap') cmap = view.getUint32(at + 8);
  }
  const groups = [];
  for (let i = 0; i < view.getUint16(cmap + 2); i += 1) {
    const table = cmap + view.getUint32(cmap + 4 + i * 8 + 4);
    if (view.getUint16(table) !== 12) continue;
    for (let g = 0; g < view.getUint32(table + 12); g += 1) {
      const at = table + 16 + g * 12;
      groups.push([view.getUint32(at), view.getUint32(at + 4)]);
    }
  }
  if (!groups.length) fail('글꼴의 글자표를 읽지 못함');
  return (char) => groups.some(([from, to]) => char.codePointAt(0) >= from && char.codePointAt(0) <= to);
}

async function fontFace(html) {
  const { default: subsetFont } = await import('subset-font');
  const font = fs.readFileSync(path.join(HERE, 'node_modules/wanted-sans/fonts/variable/WantedSansVariable.ttf'));
  const plain = html
    .replace(/<[^>]*>/g, ' ')
    .replace(/&(amp|lt|gt|quot);/g, (_all, name) => ({ amp: '&', lt: '<', gt: '>', quot: '"' })[name]);
  const chars = [...new Set(`${plain}0123456789,.% `)].filter((c) => !/[\n\r\t]/.test(c)).sort();
  const has = supported(font);
  const missing = chars.filter((c) => !has(c));
  if (missing.length) fail(`글꼴에 없는 글자: ${missing.join(' ')}`);
  const woff2 = await subsetFont(font, chars.join(''), {
    targetFormat: 'woff2',
    variationAxes: { wght: { min: 400, max: 900 } },
  });
  return `<style>${NOTICE}@font-face{font-family:"Wanted Sans";font-weight:400 900;font-display:block;src:url(data:font/woff2;base64,${Buffer.from(woff2).toString('base64')}) format("woff2")}</style>`;
}

// ---------------------------------------------------------------- 묶기

async function bundle(page, font) {
  const { build } = await import('vite');
  const outDir = fs.mkdtempSync(path.join(os.tmpdir(), 'presentation-build-'));
  try {
    await build({
      configFile: path.join(HERE, 'vite.config.mjs'),
      build: { outDir },
      plugins: [
        {
          name: 'presentation-page',
          transformIndexHtml: {
            order: 'pre',
            handler: (html) => html.replace('<!--page-->', () => page).replace('<!--font-->', () => font),
          },
        },
      ],
    });
    return fs.readFileSync(path.join(outDir, 'index.html'), 'utf8');
  } finally {
    fs.rmSync(outDir, { recursive: true, force: true });
  }
}

async function main(argv) {
  const at = argv.indexOf('--out');
  const out = at < 0 ? HERE : path.resolve(argv[at + 1] ?? fail('--out 뒤에 폴더가 필요함'));
  const bindings = JSON.parse(read('presentation/data/bindings.json'));
  const sources = loadSources();
  const figures = computeFigures(sources, bindings.figures);
  const page = await renderPage(context(figures, sources));
  const html = await bundle(page, await fontFace(page));
  const bytes = Buffer.byteLength(html);
  if (bytes > MAX_BYTES) fail(`파일이 ${bytes}바이트로 상한 ${MAX_BYTES}바이트를 넘음`);
  if (html.includes('<!--')) fail('채우지 못한 자리표가 남음');
  fs.mkdirSync(out, { recursive: true });
  const target = path.join(out, 'index.html');
  fs.writeFileSync(`${target}.tmp`, html);
  fs.renameSync(`${target}.tmp`, target);
  console.log(`빌드함: ${path.relative(process.cwd(), target) || target} (${Math.round(bytes / 1000)}KB, 수치 ${Object.keys(figures).length}개)`);
}

main(process.argv.slice(2)).catch((error) => {
  console.error(`빌드 실패: ${error instanceof BuildError ? error.message : error.stack}`);
  process.exitCode = 1;
});
