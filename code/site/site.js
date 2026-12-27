// Draws what the build wrote. No sentence is made here: every word on a figure comes from data/ (written by
// `topaus_bench.replay build`) or from the page itself. The only numbers this script writes are a percentage of a value
// it was given and the day the clock stands on. The truth of a case (data/revealed/) is asked for only when the visitor asks.

const SVG = 'http://www.w3.org/2000/svg';
const $ = (id) => document.getElementById(id);
const still = matchMedia('(prefers-reduced-motion: reduce)');
const narrow = matchMedia('(max-width: 56rem)');   // the identity's breakpoint: under it the pinned figure sits above the text

// Geometry, in px. Colours, strokes and type are classes of site.css, which reads the identity's tokens.
const PAD = { left: 38, right: 10, top: 12, bottom: 22, signed: 58 };   // signed: the left room a signed percentage to one decimal needs
const HEIGHT = { belief: 340, narrow: 280, small: 130, adviser: 170, score: 170, row: 46, pair: 120, days: 28 };
const TOP = { small: 14, days: 0 };   // room above a strip that carries no mark
const NARROW = 520;            // below this width a figure keeps its two labels at the clock, half the day ticks, and the first words of each mark
const TICK = 90;               // days between two ticks of the day axis
const GRID = [0, 0.25, 0.5, 0.75, 1];
const LABEL = 14;              // the height one line of axis text needs
const SQUARE = 8;
const WHOLE = 18000;           // ms for a whole watch to play
const BEAT = 1100;             // ms the clock holds on a day the belief moved in view
const GAP = 8;                 // px kept between two labels of a row
const ROW = 19;                // px from one row of mark labels to the next: a line of text and air
const LIFT = 11;               // px a line's name stands above its line, clear of the halo around the words
const SHORT = 7000;            // ms for the company's own figures to reach the question
const FRAME = 40;              // ms between two frames of a playback: a timer, since a page that is not painted gets no animation frame
const CUE = 240;               // px of scroll after which a cue that says to scroll has done its work

let index;
const stages = new Map();      // stage element → its state
const loaded = new Map();      // path → promise of its data

// ── Elements ──

function el(name, attributes = {}, ...children) {
  const node = document.createElement(name);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
  node.append(...children);
  return node;
}

function draw(parent, name, attributes, text) {
  const node = document.createElementNS(SVG, name);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
  if (text !== undefined) node.textContent = text;
  parent.append(node);
  return node;
}

function read(path) {
  if (!loaded.has(path)) {
    // A page made for one run of one's own carries its files inside itself, and opens without a server.
    const inside = $(`data/${path}`);
    if (inside) loaded.set(path, Promise.resolve(JSON.parse(inside.textContent)));
  }
  if (!loaded.has(path)) {
    loaded.set(path, fetch(new URL(`data/${path}`, import.meta.url)).then((answer) => {
      if (!answer.ok) throw new Error(path);
      return answer.json();
    }));
  }
  return loaded.get(path);
}

// The marks of a scale only: 0%, 50%, 100%. Every percentage of the data is rounded where the story is built and printed as given.
const percent = (share) => `${Math.round(100 * share)}%`;
const signed = (share) => `${share > 0 ? '+' : share < 0 ? '−' : ''}${Math.abs(Math.round(100 * share))}%`;

function number() {
  const word = document.body.dataset.figure;
  let n = 0;
  for (const p of document.querySelectorAll('.t-figure-number')) {
    if (p.closest('[hidden]') || p.closest('template')) continue;
    n += 1;
    p.textContent = `${word} ${n}`;
  }
}

// ── One lane: a strip of the figure on the shared day axis ──

function lane(host, height, span, title, top = PAD.top, left = PAD.left) {
  if (title) host.append(el('p', { class: 't-overline lane__title' }, title));
  const width = Math.max(host.clientWidth, 280);
  const svg = draw(host, 'svg', { viewBox: `0 0 ${width} ${height}`, width, height, class: 'lane', 'aria-hidden': 'true', focusable: 'false' });
  const inner = { left, right: width - PAD.right, top, bottom: height - PAD.bottom };
  const x = (day) => inner.left + ((day - span.first) / (span.last - span.first)) * (inner.right - inner.left);
  const y = (share) => inner.bottom - share * (inner.bottom - inner.top);
  return { svg, width, height, inner, x, y, narrow: width < NARROW };
}

function axis(l, span, labels, shares) {
  for (const share of shares ? GRID : []) {
    draw(l.svg, 'line', { class: 'grid', x1: l.inner.left, x2: l.inner.right, y1: l.y(share), y2: l.y(share) });
    if (share === 0 || share === 0.5 || share === 1) draw(l.svg, 'text', { class: 't-axis', x: l.inner.left - 6, y: l.y(share) + 4, 'text-anchor': 'end' }, percent(share));
  }
  draw(l.svg, 'line', { class: 'axis', x1: l.inner.left, x2: l.inner.right, y1: l.inner.bottom, y2: l.inner.bottom });
  const step = l.narrow ? 2 * TICK : TICK;
  for (let day = span.first; day <= span.last; day += step) {
    draw(l.svg, 'line', { class: 'axis', x1: l.x(day), x2: l.x(day), y1: l.inner.bottom, y2: l.inner.bottom + 4 });
    draw(l.svg, 'text', { class: 't-axis', x: l.x(day), y: l.inner.bottom + 4 + LABEL, 'text-anchor': day === span.first ? 'start' : day === span.last ? 'end' : 'middle' },
      day === span.first ? `${labels.day} ${day}` : `${day}`);
  }
}

// A value that stands until the next one: a step, drawn up to the clock.
function steps(l, days, values, at) {
  let path = '';
  let last = null;
  for (let i = 0; i < days.length && days[i] <= at; i += 1) {
    path += last === null ? `M${l.x(days[i])},${l.y(values[i])}` : `H${l.x(days[i])}V${l.y(values[i])}`;
    last = i;
  }
  return last === null ? null : { path: `${path}H${l.x(at)}`, last };
}

// Labels above a strip, each on a hairline at its day. They are laid out in rows, first row that is free, so that no two
// touch whatever the width; the strip then leaves that many rows of room above itself.
function wide(host, words) {
  const svg = draw(host, 'svg', { width: 0, height: 0 });
  const text = draw(svg, 'text', { class: 't-axis' }, words);
  const length = text.getComputedTextLength ? text.getComputedTextLength() : 0;
  svg.remove();
  return length || words.length * 7;
}

function layout(host, span, marks) {
  const width = Math.max(host.clientWidth, 280);
  const left = PAD.left;
  const right = width - PAD.right;
  const rows = [];
  const clear = (a, b, x) => x + GAP < a || x - GAP > b;
  const placed = [...marks].sort((a, b) => a.day - b.day).map((m) => {
    const x = left + ((m.day - span.first) / (span.last - span.first)) * (right - left);
    const size = wide(host, m.words);
    const end = x + 4 + size > right;
    const from = Math.max(0, end ? x - 4 - size : x + 4);
    const to = from + size;
    // A row is free if no label of it is in the way, no hairline from a row above runs through this label, and this
    // mark's own hairline runs through no label of a row below.
    const free = (row) => rows[row].every((p) => to + GAP < p.from || from - GAP > p.to)
      && rows.slice(0, row).flat().every((p) => clear(from, to, p.x))
      && rows.slice(row + 1).flat().every((p) => clear(p.from, p.to, x));
    let row = rows.findIndex((_, i) => free(i));
    if (row < 0) row = rows.push([]) - 1;
    rows[row].push({ from, to, x });
    return { ...m, row, end, from };
  });
  return { placed, top: PAD.top + rows.length * ROW };
}

function marksOf(v, state, truth, host) {
  const found = marksAt(v, state, truth).sort((a, b) => a.day - b.day);
  if (host.clientWidth >= NARROW) return found;
  return found.map((m, i) => ({ ...m, said: m.words, words: `${i + 1}` }));
}

// Under a narrow strip: what each numbered mark is.
function markList(host, placed) {
  const said = placed.filter((m) => m.shown && m.said).sort((a, b) => a.day - b.day);
  if (!said.length) return;
  host.append(el('ol', { class: 't-small marks' }, ...said.map((m) => el('li', { value: m.words }, m.said))));
}

function marksAt(v, state, truth) {
  const marks = [];
  if (truth && truth.changed) marks.push(...truth.marks.map((m) => ({ day: m.day, words: m.words, shown: true })));
  if ((!truth || !truth.changed) && v.called) marks.push({ day: v.alarms[0], words: v.called, shown: v.alarms[0] <= state.at });
  if (state.pick) marks.push({ day: v.pause, words: `${v.labels.you}, ${v.labels.day} ${v.pause}`, shown: true });
  return marks;
}

function drawMarks(l, placed) {
  for (const m of placed) {
    if (!m.shown) continue;
    const x = l.x(m.day);
    const y = PAD.top + ROW * m.row;
    draw(l.svg, 'line', { class: 'leader', x1: x, x2: x, y1: y - LABEL + 3, y2: l.inner.bottom });
    draw(l.svg, 'text', { class: 't-axis mark-label', x: m.from, y }, m.words);
  }
}

function inTime(l, truth) {
  if (!truth || !truth.changed || !truth.window) return;
  const y = l.inner.bottom + 3;
  draw(l.svg, 'line', { class: 'window', x1: l.x(truth.window.from), x2: l.x(truth.window.to), y1: y, y2: y });
}

// What an investigator believed: one line per answer, to the day the clock stands on.
function beliefLane(host, v, state, span, title) {
  const small = Boolean(state.small);
  const truth = state.truth;
  const set = small ? { placed: [], top: TOP.small } : layout(host, span, marksOf(v, state, truth, host));
  const tall = state.height || (small ? HEIGHT.small : (host.clientWidth < NARROW ? HEIGHT.narrow : HEIGHT.belief) + set.top);
  const l = lane(host, tall, span, title, set.top);
  const b = v.belief;
  if (state.bare) draw(l.svg, 'line', { class: 'axis', x1: l.inner.left, x2: l.inner.right, y1: l.inner.bottom, y2: l.inner.bottom });
  else axis(l, span, v.labels, true);
  const at = Math.min(state.at, span.last);
  const base = v.base.filter((p) => p[0] <= at).map((p, i) => `${i ? 'L' : 'M'}${l.x(p[0])},${l.y(p[1])}`).join('');
  if (base && !small) draw(l.svg, 'path', { class: 'line line--base', d: base });
  const first = steps(l, b.days, b.chances.map((c) => c[0]), at);
  if (!first) {
    drawMarks(l, set.placed);
    return { l, now: null, favourite: -1 };
  }
  const now = b.chances[first.last];
  const said = b.percent[first.last];
  let favourite = -1;
  if (truth) favourite = b.answers.indexOf(truth.answer) || -1;
  else for (let i = 1; i < now.length; i += 1) if (favourite < 0 || now[i] > now[favourite]) favourite = i;
  const subject = favourite > 0 ? steps(l, b.days, b.chances.map((c) => c[favourite]), at).path : null;
  // A flat wash under the answer the figure is about: its drop and its jump are seen from far.
  if (subject) draw(l.svg, 'path', { class: 'fill--subject', d: `${subject}V${l.inner.bottom}H${l.x(b.days[0])}Z` });
  for (let i = b.answers.length - 1; i >= 0; i -= 1) {
    if (i === favourite) continue;
    draw(l.svg, 'path', { class: i === 0 ? 'line line--nothing' : 'line line--other', d: steps(l, b.days, b.chances.map((c) => c[i]), at).path });
  }
  if (subject) draw(l.svg, 'path', { class: 'line line--subject', d: subject });
  for (let k = 0; k <= first.last; k += 1) {
    draw(l.svg, 'circle', { class: 'dot dot--nothing', cx: l.x(b.days[k]), cy: l.y(b.chances[k][0]), r: 3 });
    if (favourite > 0) draw(l.svg, 'circle', { class: 'dot dot--subject', cx: l.x(b.days[k]), cy: l.y(b.chances[k][favourite]), r: 3 });
  }
  // A square on every answer that is a call to management, at the chance given to the problem it names most.
  for (const called of v.alarms) {
    const k = b.days.indexOf(called);
    if (called > at || k < 0) continue;
    const top = b.chances[k].indexOf(Math.max(...b.chances[k].slice(1)), 1);
    draw(l.svg, 'rect', { class: 'alarm', x: l.x(called) - SQUARE / 2, y: l.y(b.chances[k][top]) - SQUARE / 2, width: SQUARE, height: SQUARE });
  }
  if (!small) {
    drawMarks(l, set.placed);
    inTime(l, truth);
  } else if (truth && truth.changed) {
    draw(l.svg, 'line', { class: 'leader', x1: l.x(truth.marks[0].day), x2: l.x(truth.marks[0].day), y1: l.inner.top, y2: l.inner.bottom });
  }
  if (truth && truth.gold !== null && truth.gold <= at && favourite > 0) {
    const k = b.days.indexOf(truth.gold);
    if (k >= 0) draw(l.svg, 'circle', { class: 'gold', cx: l.x(truth.gold), cy: l.y(b.chances[k][favourite]), r: 4.5 });
  }
  if (state.bare) return { l, now, favourite, said };
  if (!small) markList(host, set.placed);
  if (state.key || small) {
    // Several strips on one clock: each names its two lines above itself, never on them.
    const entry = (i, cls) => el('span', { class: 'key-entry' }, el('span', { class: `key ${cls}`, 'aria-hidden': 'true' }), `${b.percent[first.last][i]} ${v.answers[i].words}`);
    const key = el('p', { class: 't-small keys' }, entry(0, 'key--nothing'));
    if (favourite > 0) key.append(entry(favourite, 'key--subject'));
    host.insertBefore(key, l.svg);
  }
  return { l, now, favourite, said };
}

// A program's one number a day, on its own scale, and the level from which it alarms.
function scoreLane(host, v, state, span, title) {
  const set = layout(host, span, marksOf(v, state, state.truth, host));
  const l = lane(host, HEIGHT.score + set.top, span, title, set.top);
  axis(l, span, v.labels, false);
  const s = v.score;
  const at = Math.min(state.at, span.last);
  if (s.level !== null) {
    draw(l.svg, 'line', { class: 'line line--base', x1: l.inner.left, x2: l.inner.right, y1: l.y(s.level), y2: l.y(s.level) });
  }
  const names = [el('span', { class: 'key-entry' }, el('span', { class: 'key key--nothing', 'aria-hidden': 'true' }), v.labels.score)];
  if (s.level !== null) names.push(el('span', { class: 'key-entry' }, el('span', { class: 'key key--base', 'aria-hidden': 'true' }), v.labels.level));
  host.insertBefore(el('p', { class: 't-small keys' }, ...names), l.svg);
  const line = steps(l, s.days, s.values, at);
  if (line) draw(l.svg, 'path', { class: 'line line--nothing', d: line.path });
  for (const day of v.alarms) {
    if (day > at) continue;
    const k = s.days.indexOf(day);
    if (k >= 0) draw(l.svg, 'rect', { class: 'alarm', x: l.x(day) - SQUARE / 2, y: l.y(s.values[k]) - SQUARE / 2, width: SQUARE, height: SQUARE });
  }
  drawMarks(l, set.placed);
  inTime(l, state.truth);
  if (state.truth && state.truth.gold !== null && state.truth.gold <= at) {
    const k = s.days.indexOf(state.truth.gold);
    if (k >= 0) draw(l.svg, 'circle', { class: 'gold', cx: l.x(state.truth.gold), cy: l.y(s.values[k]), r: 4.5 });
  }
  markList(host, set.placed);
  return { l, now: null, favourite: -1 };
}

// A model that gave no chances: the days on which it called management, and nothing else.
function callsLane(host, v, state, span, title) {
  const set = layout(host, span, marksOf(v, state, state.truth, host));
  const l = lane(host, HEIGHT.small + set.top, span, title, set.top);
  axis(l, span, v.labels, false);
  for (const day of v.alarms) {
    if (day <= state.at) draw(l.svg, 'rect', { class: 'alarm', x: l.x(day) - SQUARE / 2, y: l.inner.bottom - 2 * SQUARE, width: SQUARE, height: SQUARE });
  }
  drawMarks(l, set.placed);
  inTime(l, state.truth);
  if (state.truth && state.truth.gold !== null && state.truth.gold <= state.at) draw(l.svg, 'circle', { class: 'gold', cx: l.x(state.truth.gold), cy: l.inner.bottom - 3 * SQUARE, r: 4.5 });
  markList(host, set.placed);
  return { l, now: null, favourite: -1 };
}

function trace(values, first, at, x, y, low, high) {
  let path = '';
  for (let day = first; day <= at; day += 1) {
    const value = values[day - first];
    if (value === null || value === undefined) continue;
    path += `${path ? 'L' : 'M'}${x(day).toFixed(1)},${y((value - low) / (high - low || 1)).toFixed(1)}`;
  }
  return path;
}

const bounds = (...series) => {
  const all = series.flat().filter((value) => value !== null && value !== undefined);
  return [Math.min(...all), Math.max(...all)];
};

// The company's own figures: one row a figure, each on its own scale, with how far it has moved since the first day.
function recordLanes(host, v, state, span) {
  host.append(el('p', { class: 't-overline lane__title' }, v.labels.records));
  const at = Math.min(state.at, span.last);
  for (const line of v.lines) {
    const row = el('div', { class: 'record' });
    host.append(row);
    const start = line.values.find((value) => value !== null);
    const value = line.values[at - span.first];
    // A company whose records have emptied has closed: its lines stop on that day, and the word says so where a change would stand.
    const shut = v.closed && at >= v.closed.day;
    const moved = shut ? v.closed.label : start && value !== null && value !== undefined ? signed(value / start - 1) : '';
    row.append(el('p', { class: 't-ui record__name' }, line.name), el('p', { class: 't-num record__moved' }, moved));
    const l = lane(row, HEIGHT.row, span, null);
    l.inner.top = 6;
    l.inner.bottom = HEIGHT.row - 6;
    const [low, high] = bounds(line.values);
    const y = (share) => l.inner.bottom - share * (l.inner.bottom - l.inner.top);
    draw(l.svg, 'path', { class: 'line line--nothing', d: trace(line.values, span.first, shut ? v.closed.day - 1 : at, l.x, y, low, high) });
    if (state.truth && state.truth.changed) draw(l.svg, 'line', { class: 'leader', x1: l.x(state.truth.marks[0].day), x2: l.x(state.truth.marks[0].day), y1: 0, y2: HEIGHT.row });
  }
  axis(lane(host, HEIGHT.days, span, null, TOP.days), span, v.labels, false);
  host.append(el('p', { class: 't-caption' }, v.note));
  if (v.closed && at >= v.closed.day) host.append(el('p', { class: 't-small closed' }, v.closed.words));
}

// A company and its twin: one line until the start, then two.
function pairLanes(host, pair, labels, state) {
  const span = { first: pair.first, last: pair.first + pair.lines[0].company.length - 1 };
  const at = Math.min(state.at, span.last);
  for (const line of pair.lines) {
    const one = { day: pair.start, words: `${labels.day} ${pair.start}`, shown: true };
    const set = layout(host, span, host.clientWidth >= NARROW ? [one] : [{ ...one, said: one.words, words: '1' }]);
    const l = lane(host, HEIGHT.pair + set.top, span, line.name, set.top);
    axis(l, span, labels, false);
    const [low, high] = bounds(line.company, line.twin);
    draw(l.svg, 'path', { class: 'line line--other', d: trace(line.twin, span.first, at, l.x, l.y, low, high) });
    draw(l.svg, 'path', { class: 'line line--subject', d: trace(line.company, span.first, at, l.x, l.y, low, high) });
    drawMarks(l, set.placed);
    const a = line.company[at - span.first];
    const b = line.twin[at - span.first];
    if (a !== null && a !== undefined && b) {
      host.insertBefore(el('p', { class: 't-small keys' }, el('span', { class: 'key-entry' }, el('span', { class: 'key key--subject', 'aria-hidden': 'true' }), `${signed(a / b - 1)} ${labels.company}`),
        el('span', { class: 'key-entry' }, el('span', { class: 'key key--other', 'aria-hidden': 'true' }), labels.other)), l.svg);
    }
    markList(host, set.placed);
  }
  return span;
}

// What a figure shows, and what each of its marks is: a mark is named only while it is drawn.
function describe(plot, words, legend) {
  return [words, ...legend.filter(([mark]) => plot.querySelector(`.${mark}`)).map(([, said]) => said)].join(' ');
}

// ── The clock: the reader holds it; play runs once and stops ──

function clock(button, slider, onDay, onEnd) {
  const c = { first: 0, last: 0, at: 0, timer: null, ms: WHOLE, beats: [] };
  const show = () => {
    slider.min = c.first;
    slider.max = c.last;
    slider.value = c.at;
    slider.setAttribute('aria-valuetext', `${c.at}`);
    const paused = c.at > c.first && button.dataset.resume ? button.dataset.resume : button.dataset.play;
    button.textContent = c.timer ? button.dataset.pause : c.at >= c.last ? button.dataset.again : paused;
  };
  c.stop = () => {
    clearInterval(c.timer);
    c.timer = null;
    show();
  };
  c.go = (day) => {
    c.at = Math.max(c.first, Math.min(c.last, Math.round(day)));
    show();
    onDay(c.at);
    if (c.at >= c.last) {
      c.stop();
      onEnd();
    }
  };
  c.range = (first, last, at) => {
    c.stop();
    Object.assign(c, { first, last });
    c.at = at;
    show();
    onDay(c.at);
  };
  c.play = () => {
    if (c.at >= c.last) c.at = c.first;
    if (still.matches) return c.go(c.last);
    const rate = (c.last - c.first) / c.ms;
    let from = c.at;
    let began = performance.now();
    let held = 0;
    c.timer = setInterval(() => {
      const now = performance.now();
      if (now < held) return;
      const next = from + (now - began) * rate;
      // A day on which the belief moved in view: the clock stands on it for a beat, then goes on from there.
      const beat = c.beats.find((day) => day > c.at && day <= next && day < c.last);
      if (beat !== undefined) {
        held = now + BEAT;
        from = beat;
        began = held;
        c.go(beat);
      } else {
        c.go(next);
      }
    }, FRAME);
    return show();
  };
  button.addEventListener('click', () => (c.timer ? c.stop() : c.play()));
  slider.addEventListener('input', () => {
    const day = Number(slider.value);
    c.stop();
    c.go(day);
  });
  return c;
}

// ── A case: the company's figures, the visitor's call, the investigator, the truth ──

function parts(host) {
  host.replaceChildren($('stage').content.cloneNode(true));
  const role = (name) => host.querySelector(`[data-role="${name}"]`);
  return role;
}

function fail(role) {
  role('loading').hidden = true;
  role('case').hidden = true;
  role('failed').hidden = false;
}

// Every column is set to the right, heading and figures alike, with the table's own space between two columns: a figure
// stands under its own heading and never against the next one. A program answers every day; its rows are the days the page tells.
function table(role, v) {
  const head = v.belief ? v.answers.map((a) => a.words) : [v.labels.score];
  const days = v.belief ? v.belief.days.map((day, k) => [day, v.belief.percent[k]]) : v.visits.map((visit) => [visit.day, [visit.said]]);
  const rows = days.map(([day, cells]) => el('tr', {}, el('th', { class: 't-td c-table__num', scope: 'row', 'data-label': v.labels.today }, `${day}`),
    ...cells.map((c, i) => el('td', { class: 't-td t-num c-table__num', 'data-label': head[i] }, c)),
    el('td', { class: 't-td c-table__num', 'data-label': v.labels.alarm }, v.alarms.includes(day) ? v.labels.yes : '')));
  role('table-note').textContent = v.table;
  role('table').replaceChildren(
    el('thead', {}, el('tr', {}, ...[v.labels.day, ...head, v.labels.alarm].map((words) => el('th', { class: 't-th c-table__num', scope: 'col' }, words)))),
    el('tbody', {}, ...rows));
}

// ── The trail: what a model did before each answer, one look at a time, on the clock of the replay ──

// One look, as it stands on the page: what it asked, what it cited, its answer, and what it had not asked for.
function lookBody(look, missed) {
  const list = (lines) => el('ul', { class: 't-body look__questions' }, ...lines.map((words) => el('li', {}, words)));
  return [el('p', { class: 't-body' }, look.asked), ...(look.questions.length ? [list(look.questions)] : []),
    // The questions beyond the first ones are one press away, on the same look.
    ...(look.more ? [el('details', { class: 'c-expand look__more' }, el('summary', { class: 'c-expand__summary t-ui' }, look.more.words), el('div', { class: 'c-expand__body' }, list(look.more.questions)))] : []),
    el('p', { class: 't-body' }, look.cited), ...(look.terms ? [el('p', { class: 't-small' }, look.terms)] : []), el('p', { class: 't-body' }, look.said), ...(missed ? [el('p', { class: 't-body look__missed' }, missed)] : [])];
}

function trailLane(host, v, state, span, k) {
  host.replaceChildren();
  const l = lane(host, HEIGHT.adviser, span, null);
  axis(l, span, v.labels, false);
  const most = Math.max(1, ...v.trail.looks.map((look) => look.count));
  v.trail.looks.forEach((look, i) => {
    if (look.day > state.at) return;
    const top = l.y(look.count / most);
    draw(l.svg, 'line', { class: i === k ? 'look--told' : 'look--other', x1: l.x(look.day), x2: l.x(look.day), y1: l.inner.bottom, y2: Math.min(top, l.inner.bottom - 2) });
    if (v.alarms.includes(look.day)) draw(l.svg, 'rect', { class: 'alarm', x: l.x(look.day) - SQUARE / 2, y: Math.max(l.inner.top, top) - SQUARE - 1, width: SQUARE, height: SQUARE });
  });
}

function openTrail(role, v, state) {
  const trail = v.trail;
  role('no-trail').textContent = trail.none || '';
  if (trail.none) return { show: () => { role('no-trail').hidden = false; }, paint: () => {} };
  const plot = role('trail-plot');
  const at = () => trail.looks.findLastIndex((look) => look.day <= state.at);
  const go = (k) => {
    state.clock.stop();
    state.clock.go(trail.looks[k].day);
  };
  role('trail-title').textContent = trail.title;
  role('trail-caption').textContent = trail.caption;
  for (const name of ['earlier', 'later']) role(name).textContent = trail[name];
  role('to-call').textContent = trail.call || '';
  role('look-note-name').textContent = trail.note;
  role('earlier').addEventListener('click', () => go(at() - 1));
  role('later').addEventListener('click', () => go(at() + 1));
  role('to-call').addEventListener('click', () => go(trail.looks.findIndex((look) => look.day === v.alarms[0])));
  let told = null;
  const paint = () => {
    if (role('trail').hidden) return;
    const k = at();
    trailLane(plot, v, state, { first: v.first, last: v.days }, k);
    const shows = describe(plot, trail.shows, trail.legend);
    if (role('trail-shows').textContent !== shows) role('trail-shows').textContent = shows;
    role('earlier').disabled = k <= 0;
    role('later').disabled = k >= trail.looks.length - 1;
    // A call is offered only once the days on the screen have reached it, or the truth is shown.
    role('to-call').hidden = !trail.call || (!state.truth && v.alarms[0] > state.at);
    // While the days play, a reader of the screen aloud is not told of every look.
    role('look-title').setAttribute('aria-live', state.clock.timer ? 'off' : 'polite');
    const missed = state.truth && state.truth.missed;
    role('trail-missed').hidden = !missed;
    role('trail-missed').textContent = missed ? missed.words : '';
    const key = `${k} ${Boolean(missed)}`;
    if (told === key) return;
    told = key;
    role('look').hidden = k < 0;
    if (k < 0) return;
    const look = trail.looks[k];
    role('look').dataset.day = look.day;
    role('look-title').textContent = look.title;
    role('look-body').replaceChildren(...lookBody(look, missed && missed.looks[look.day]));
    role('look-note').hidden = !look.note;
    role('look-note').open = false;
    role('look-note-words').textContent = look.note || '';
  };
  return { show: () => { role('trail').hidden = false; }, paint };
}

async function openCase(host, id, by, options = {}) {
  const role = parts(host);
  const state = { at: 0, phase: 'records', pick: null, truth: null };
  stages.set(host, state);
  let v;
  try {
    v = await read(`seen/${id}.${by}.json`);
  } catch {
    return fail(role);
  }
  if (stages.get(host) !== state) return null;
  const span = { first: v.first, last: v.days };
  const plot = role('plot');
  const title = role('title');
  const say = (words) => {
    if (title.textContent !== words) title.textContent = words;
  };
  const trail = openTrail(role, v, state);
  const paint = () => {
    trail.paint();
    plot.replaceChildren();
    if (state.phase !== 'records' && state.phase !== 'asked') {
      const head = el('div', { class: 'lanes' });
      plot.append(head);
      const drawn = (v.belief ? beliefLane : v.score ? scoreLane : callsLane)(head, v, state, span, v.labels.said);
      // The two numbers the figure is about, large, above it: they change in view when the clock holds.
      role('readout').hidden = !drawn.now;
      if (drawn.now) {
        role('nothing').textContent = drawn.said[0];
        role('nothing-name').textContent = v.answers[0].words;
        role('favourite-item').hidden = drawn.favourite <= 0;
        if (drawn.favourite > 0) {
          role('favourite').textContent = drawn.said[drawn.favourite];
          role('favourite-name').textContent = v.answers[drawn.favourite].words;
        }
      }
    }
    const records = el('div', { class: 'lanes' });
    plot.append(records);
    recordLanes(records, v, state, span);
    const before = state.phase === 'records' || state.phase === 'asked';
    const shows = before ? v.shows.records : describe(plot, v.shows.machine, (state.truth || v).legend);
    if (role('shows').textContent !== shows) role('shows').textContent = shows;
    // The caption names the reader's lines: it stands under the figure only once those lines are drawn.
    const caption = before ? '' : v.caption;
    if (role('caption').textContent !== caption) role('caption').textContent = caption;
    role('caption').hidden = before;
    const cue = role('cue');
    const words = state.phase === 'machine' ? v.cue : cue.dataset[state.phase] || '';
    if (cue.textContent !== words) cue.textContent = words;
    if (state.phase === 'records') say(v.titles.records);
    else if (state.phase === 'asked') say(v.titles.paused);
    else if (state.truth) say(state.truth.verdict.words);
    else if (v.belief) {
      let k = -1;
      while (k + 1 < v.belief.days.length && v.belief.days[k + 1] <= state.at) k += 1;
      say(k < 0 ? v.titles.before : v.belief.days[k] === state.at ? v.leaning[k] : v.standing[k]);
    } else {
      const visit = v.visits.filter((x) => x.day <= state.at).pop();
      say(visit ? visit.finding : v.titles.before);
    }
  };
  const ask = () => {
    if (state.phase !== 'records') return;
    state.phase = 'asked';
    role('ask').hidden = false;
    paint();
  };
  const c = clock(role('play'), role('day'), (day) => {
    state.at = day;
    paint();
  }, () => {
    if (state.phase === 'records') ask();
  });
  state.clock = c;
  state.repaint = paint;
  role('intro').textContent = v.intro;
  role('question').textContent = v.ask.question;
  // The reader's own lines, its numbers and its trail come on together.
  const machine = () => {
    state.phase = 'machine';
    role('ask').hidden = true;
    role('numbers').hidden = !v.belief && !v.visits.length;
    trail.show();
    number();
  };
  role('options').replaceChildren(...v.ask.options.map((o) => {
    const button = el('button', { class: 'c-button t-ui', type: 'button' }, o.words);
    button.addEventListener('click', () => {
      state.pick = o.key;
      machine();
      role('then').hidden = false;
      role('picked').textContent = v.ask.picked.replace('{pick}', o.words);
      table(role, v);
      c.ms = WHOLE;
      c.beats = v.beats;
      c.range(v.first, v.days, v.first);
      c.play();
      role('play').focus();
    });
    return button;
  }));
  const reveal = async () => {
    let truth;
    try {
      truth = await read(`revealed/${id}.${by}.json`);
    } catch {
      role('reveal-failed').hidden = false;
      return;
    }
    if (stages.get(host) !== state) return;
    state.truth = truth;
    state.phase = 'revealed';
    c.stop();
    role('then').hidden = true;
    role('chip').textContent = role('chip').dataset.revealed;
    role('statement').textContent = truth.statement;
    role('verdict').textContent = truth.verdict.words;
    role('yours').textContent = truth.yours[state.pick] || '';
    role('facts').replaceChildren(...truth.facts.map(([term, words]) =>
      el('div', { class: 'c-definitions__row' }, el('dt', { class: 't-ui' }, term), el('dd', { class: 't-body' }, words))));
    role('chosen').textContent = truth.chosen || '';
    role('revealed').hidden = false;
    c.range(v.first, v.days, v.days);
    if (options.revealed) options.revealed(truth);
    if (options.day === undefined) role('revealed').focus({ preventScroll: true });
    else c.go(options.day);
  };
  role('reveal').addEventListener('click', reveal);
  // The fold of its numbers is offered once there are numbers in it: after the visitor's call.
  role('numbers').hidden = true;
  role('loading').hidden = true;
  role('case').hidden = false;
  // A company whose truth the visitor has already seen opens on the day asked for, with everything drawn.
  if (options.day !== undefined) {
    machine();
    table(role, v);
    await reveal();
    return state;
  }
  c.ms = SHORT;
  c.range(v.first, v.pause, v.first);
  if (v.pause <= v.first) ask();
  number();
  return state;
}

// ── Where the reader is among the three parts ──

function acts() {
  const links = [...document.querySelectorAll('.acts__link')];
  // What stays in the window under the line of the three parts stands below it, however many rows the line takes.
  const line = document.querySelector('.acts');
  const under = () => document.documentElement.style.setProperty('--acts-height', `${line.offsetHeight}px`);
  new ResizeObserver(under).observe(line);
  under();
  const seen = new Map();
  const watch = new IntersectionObserver((entries) => {
    for (const entry of entries) seen.set(entry.target, entry.isIntersecting);
    const first = [...document.querySelectorAll('[data-act]')].find((section) => seen.get(section));
    if (!first) return;
    for (const link of links) {
      if (link.dataset.to === first.dataset.act) link.setAttribute('aria-current', 'true');
      else link.removeAttribute('aria-current');
    }
  }, { rootMargin: '-20% 0px -60% 0px' });
  document.querySelectorAll('[data-act]').forEach((section) => watch.observe(section));
}

// ── One company on every road it could have taken ──

async function openRoads() {
  let seen;
  try {
    seen = await read('roads.json');
  } catch {
    $('roads').hidden = true;
    return;
  }
  $('roads-intro').textContent = seen.intro;
  $('roads-question').textContent = seen.question;
  $('roads-loading').hidden = true;
  $('roads-case').hidden = false;
  const state = { at: 0, pick: null };
  let found = null;
  const plot = $('roads-plot');
  const paint = () => {
    if (!found) return;
    plot.replaceChildren();
    const r = found.revealed;
    const span = { first: r.days[0], last: r.days[r.days.length - 1] };
    for (const part of r.lanes) {
      const all = r.roads.flatMap((road) => road.gaps[part.key]);
      const low = Math.min(0, ...all);
      const high = Math.max(0, ...all);
      const l = lane(plot, HEIGHT.narrow, span, part.name, PAD.top, PAD.signed);
      const y = (gap) => l.inner.bottom - ((gap - low) / (high - low || 1)) * (l.inner.bottom - l.inner.top);
      draw(l.svg, 'line', { class: 'line line--nothing', x1: l.inner.left, x2: l.x(state.at), y1: y(0), y2: y(0) });
      const scale = r.scale[part.key];
      const marks = [[low, low === 0 ? scale.zero : scale.low], [0, scale.zero], [high, high === 0 ? scale.zero : scale.high]];
      const ticks = marks.filter(([, words], i) => marks.findIndex((other) => other[1] === words) === i);
      const apart = ticks.filter(([gap]) => gap === low || gap === high || [low, high].every((edge) => Math.abs(y(edge) - y(gap)) > LABEL + 2));
      for (const [gap, words] of apart) draw(l.svg, 'text', { class: 't-axis', x: l.inner.left - 6, y: y(gap) + 4, 'text-anchor': 'end' }, words);
      for (const day of r.ticks) draw(l.svg, 'text', { class: 't-axis', x: l.x(day), y: l.inner.bottom + 4 + LABEL, 'text-anchor': day === span.first ? 'start' : day === span.last ? 'end' : 'middle' }, `${day}`);
      const said = [];
      const host = l.svg.parentNode;
      const ordered = [...r.roads].sort((a, b) => (a.key === state.pick) - (b.key === state.pick));
      for (const road of ordered) {
        const gaps = road.gaps[part.key];
        let path = '';
        let end = 0;
        for (let i = 0; i < r.days.length; i += 1) {
          if (r.days[i] <= state.at) {
            path += `${i ? 'L' : 'M'}${l.x(r.days[i])},${y(gaps[i])}`;
            end = gaps[i];
          } else {
            const share = (state.at - r.days[i - 1]) / (r.days[i] - r.days[i - 1]);
            end = gaps[i - 1] + share * (gaps[i] - gaps[i - 1]);
            path += `L${l.x(state.at)},${y(end)}`;
            break;
          }
        }
        const mine = road.key === state.pick;
        draw(l.svg, 'path', { class: mine ? 'line line--subject' : 'line line--other', d: path });
        if (mine || road.key === r.worst) {
          if (!mine) draw(l.svg, 'rect', { class: 'you', x: l.x(state.at) - SQUARE / 2, y: y(end) - SQUARE / 2, width: SQUARE, height: SQUARE });
          said.push(el('span', { class: 'key-entry' }, el('span', { class: mine ? 'key key--subject' : 'key key--square', 'aria-hidden': 'true' }), `${road.said[part.key][Math.max(0, r.days.indexOf(state.at))]} ${road.words}`));
        }
      }
      host.insertBefore(el('p', { class: 't-small keys' }, ...said), l.svg);
    }
    const shows = describe(plot, r.shows, r.legend);
    if ($('roads-shows').textContent !== shows) $('roads-shows').textContent = shows;
  };
  const c = clock($('roads-play'), $('roads-day'), (day) => {
    state.at = day;
    paint();
  }, () => {});
  stages.set(plot, { repaint: paint });
  $('roads-options').replaceChildren(...seen.options.map((o) => {
    const button = el('button', { class: 'c-button t-ui', type: 'button', 'aria-pressed': 'false' }, o.words);
    button.addEventListener('click', async () => {
      try {
        found = found || await read('after/roads.json');
      } catch {
        return;
      }
      state.pick = o.key;
      [...$('roads-options').children].forEach((other) => other.setAttribute('aria-pressed', String(other === button)));
      const r = found.revealed;
      $('roads-finding').textContent = r.title;
      $('roads-caption').textContent = r.caption;
      $('costs-shows').textContent = found.costs.shows;
      $('roads-yours').textContent = r.yours[o.key];
      $('roads-yours').hidden = false;
      $('roads-figure').hidden = false;
      $('costs-finding').textContent = found.costs.title;
      $('costs-caption').textContent = found.costs.caption;
      $('costs-figure').hidden = false;
      $('costs-people').textContent = found.costs.people || '';
      $('costs-people').hidden = !found.costs.people;
      $('costs-later').textContent = found.costs.later || '';
      $('costs-later').hidden = !found.costs.later;
      number();
      costRows(found.costs);
      stages.set($('costs-rows'), { repaint: () => costRows(found.costs) });
      c.ms = SHORT;
      c.range(r.days[0], r.days[r.days.length - 1], r.days[0]);
      c.play();
    });
    return button;
  }));
}

function costRows(costs) {
  const holder = $('costs-rows');
  holder.replaceChildren();
  const low = Math.min(0, ...costs.rows.map((row) => row.value));
  const high = Math.max(0, ...costs.rows.map((row) => row.value));
  for (const row of costs.rows) {
    const line = el('div', { class: 'row' });
    holder.append(line);
    line.append(el('p', { class: 't-ui row__name' }, row.words));
    const track = el('div', { class: 'row__track' });
    line.append(track, el('p', { class: 't-small row__said' }, row.said));
    const width = Math.max(track.clientWidth, 200);
    const svg = draw(track, 'svg', { viewBox: `0 0 ${width} 24`, width, height: 24, class: 'lane', 'aria-hidden': 'true', focusable: 'false' });
    const x = (value) => 6 + ((value - low) / (high - low || 1)) * (width - 12);
    draw(svg, 'line', { class: 'axis', x1: x(low), x2: x(high), y1: 12, y2: 12 });
    draw(svg, 'line', { class: 'leader', x1: x(0), x2: x(0), y1: 0, y2: 24 });
    draw(svg, 'circle', { class: 'dot dot--subject', cx: x(row.value), cy: 12, r: 4 });
  }
}

// ── Every company exists twice ──

async function openTwice(scene) {
  const host = $('stage-twice');
  const role = parts(host);
  const first = scene.advisers[0];
  let truth;
  let v;
  try {
    v = await read(`seen/${first.case}.${first.by}.json`);
    truth = await read(`revealed/${first.case}.${first.by}.json`);
  } catch {
    return fail(role);
  }
  if (!truth.pair) return fail(role);
  const state = { at: truth.pair.first };
  const plot = role('plot');
  let span = { first: truth.pair.first, last: v.days };
  const c = clock(role('play'), role('day'), (day) => {
    state.at = day;
    plot.replaceChildren();
    span = pairLanes(plot, truth.pair, v.labels, state);
  }, () => {});
  role('open').hidden = true;
  role('title').textContent = truth.pair.words;
  role('shows').textContent = truth.pair.shows;
  role('caption').textContent = truth.pair.caption;
  role('chip').textContent = role('chip').dataset.revealed;
  role('numbers').hidden = true;
  role('intro').hidden = true;
  role('loading').hidden = true;
  role('case').hidden = false;
  stages.set(host, { repaint: () => c.go(state.at), clock: c });
  c.range(span.first, v.days, span.first);
  number();
  return c.play();
}

// ── The opening: one figure that stays, and the scroll as its clock ──

// The day is one function of the scroll position and of nothing else: a list of (position, day) points, read straight.
// Down is forward and up is backward at any speed, and the day drawn is the day written.
async function openWatch(scene) {
  const host = $('watch-plot');
  const watch = scene.watch;
  const v = await read(`seen/${watch.case}.${watch.by}.json`);
  const span = { first: scene.first, last: scene.last };
  const steps = [...document.querySelectorAll('.watch__step')];
  const [above, beside] = [...document.querySelectorAll('[data-cue]')];
  let points = [];
  let shown = null;
  const dayAt = (y) => {
    if (y <= points[0][0]) return points[0][1];
    for (let i = 1; i < points.length; i += 1) {
      const [a, b] = [points[i - 1], points[i]];
      if (y <= b[0]) return b[0] === a[0] ? b[1] : a[1] + ((b[1] - a[1]) * (y - a[0])) / (b[0] - a[0]);
    }
    return points[points.length - 1][1];
  };
  const update = (force) => {
    const y = scrollY;
    const day = Math.round(dayAt(y));
    const length = points[points.length - 1][0] - points[0][0];
    $('watch-track').style.width = `${Math.max(0, Math.min(100, ((y - points[0][0]) / (length || 1)) * 100))}%`;
    if (y > CUE) above.hidden = true;
    if (y > points[0][0] + CUE) beside.hidden = true;
    if (day === shown && force !== true) return;
    shown = day;
    $('watch-day').textContent = `${v.labels.today} ${day}`;
    let k = -1;
    while (k + 1 < v.belief.days.length && v.belief.days[k + 1] <= day) k += 1;
    $('watch-live').textContent = k < 0 ? v.titles.before : v.belief.days[k] === day ? v.leaning[k] : v.standing[k];
    // The words above the plot are written first: the plot takes the height they leave.
    host.replaceChildren();
    beliefLane(host, v, { at: day, height: Math.max(host.clientHeight, HEIGHT.small) }, span, null);
  };
  const measure = () => {
    // A step begins to count when its top reaches this line of the window, and has given its last day three quarters of its height later.
    const line = innerHeight * (narrow.matches ? 0.9 : 0.6);
    points = [];
    for (const step of steps) {
      const top = step.getBoundingClientRect().top + scrollY - line;
      points.push([top, Number(step.dataset.from)], [top + step.offsetHeight * 0.75, Number(step.dataset.to)]);
    }
    update(true);
  };
  addEventListener('scroll', () => update(false), { passive: true });
  // A window that is not being painted sends no scroll event: the clock also looks at the position itself.
  setInterval(() => update(false), FRAME);
  addEventListener('resize', measure);
  addEventListener('load', measure);
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(measure);
  stages.set(host, { repaint: measure });
  measure();
  // What a check of the clock reads: the day for a position, the points, and the day drawn.
  window.topausWatch = { dayAt, points: () => points, shown: () => shown };
}

// ── The scene: the advisers on one clock, the visitor's choice, and what was true ──

// What each adviser had asked on the day of its first call, and the way into all its looks.
function paths(found) {
  $('paths-title').textContent = found.title;
  $('paths-shows').textContent = found.shows;
  $('paths-caption').textContent = found.caption;
  $('paths').replaceChildren(...found.rows.map((row) => {
    const button = el('button', { class: 'c-button t-ui', type: 'button', 'aria-label': `${found.step}: ${row.name}` }, found.step);
    button.addEventListener('click', async () => {
      const host = $('stage-path');
      host.hidden = false;
      await openCase(host, row.case, row.by, { day: row.look.day });
      const trail = host.querySelector('[data-role="trail"]');
      if (trail) trail.scrollIntoView({ behavior: still.matches ? 'auto' : 'smooth', block: 'start' });
    });
    return el('div', { class: 'path' }, el('p', { class: 't-h4' }, row.name), el('p', { class: 't-ui' }, row.look.title), ...lookBody(row.look, row.missed), button);
  }));
  $('paths-figure').hidden = false;
}

async function openScene(scene) {
  const holder = $('scene-lanes');
  const views = await Promise.all(scene.advisers.map((a) => read(`seen/${a.case}.${a.by}.json`)));
  const span = { first: scene.first, last: scene.last };
  const state = { at: scene.stop, phase: 'asked', pick: null, truths: null, after: null };
  const cells = scene.advisers.map((adviser) => {
    const says = el('p', { class: 't-body adviser__says' });
    const plot = el('div', { class: 'plot' });
    const cell = el('div', { class: 'adviser' }, el('p', { class: 't-h4' }, adviser.name), says, plot);
    holder.append(cell);
    return { adviser, says, plot, cell };
  });
  const title = $('scene-title');
  const cue = $('scene-cue');
  const put = (node, words) => {
    if (node.textContent !== words) node.textContent = words;
  };
  const paint = () => {
    cells.forEach(({ adviser, says, plot, cell }, i) => {
      const v = views[i];
      plot.replaceChildren();
      beliefLane(plot, v, { at: state.at, truth: state.truths && state.truths[i], small: true, height: HEIGHT.adviser }, span, null);
      let k = -1;
      while (k + 1 < v.belief.days.length && v.belief.days[k + 1] <= state.at) k += 1;
      put(says, k < 0 ? v.titles.before : adviser.says[k]);
      cell.dataset.calls = String(k >= 0 && v.alarms.includes(v.belief.days[k]));
    });
    const told = state.phase === 'revealed' && state.at >= span.last ? state.after.title : [...scene.titles].reverse().find((t) => t[0] <= state.at)[1];
    put(title, told);
    put(cue, cue.dataset[state.phase] || '');
  };
  const reveal = async () => {
    let after;
    let truths;
    try {
      after = await read('after/scene.json');
      truths = await Promise.all(scene.advisers.map((a) => read(`revealed/${a.case}.${a.by}.json`)));
    } catch {
      return;
    }
    Object.assign(state, { after, truths, phase: 'revealed' });
    const verdict = after.verdicts[state.pick];
    $('verdict-title').textContent = verdict.title;
    $('verdict-words').textContent = verdict.words;
    $('cost-title').textContent = after.cost.title;
    $('cost-shows').textContent = after.cost.shows;
    $('cost-caption').textContent = after.cost.caption;
    $('cost-table').replaceChildren(
      el('thead', {}, el('tr', {}, ...after.cost.head.map((words, i) => el('th', { class: i === 2 ? 't-th c-table__num' : 't-th', scope: 'col' }, words)))),
      el('tbody', {}, ...after.cost.rows.map((row) => el('tr', {}, el('th', { class: 't-td t-num', scope: 'row', 'data-label': after.cost.head[0] }, `${row.day}`), el('td', { class: 't-td' }, row.words),
        el('td', { class: 't-td t-num c-table__num', 'data-label': after.cost.head[2] }, row.cost)))));
    $('scene-figure').dataset.named = after.named;
    $('scene-verdict').hidden = false;
    $('cost-figure').hidden = false;
    paths(after.paths);
    number();
    c.range(span.first, span.last, span.last);
    $('scene-verdict').scrollIntoView({ behavior: still.matches ? 'auto' : 'smooth', block: 'nearest' });
    $('verdict-title').focus({ preventScroll: true });
  };
  const c = clock($('scene-play'), $('scene-day'), (day) => {
    state.at = day;
    paint();
  }, () => {
    if (state.phase === 'after') reveal();
  });
  const ask = () => {
    Object.assign(state, { phase: 'asked', pick: null, truths: null, after: null });
    $('scene-verdict').hidden = true;
    $('cost-figure').hidden = true;
    $('paths-figure').hidden = true;
    $('stage-path').hidden = true;
    $('scene-chosen').hidden = true;
    $('scene-ask').hidden = false;
    delete $('scene-figure').dataset.named;
    c.ms = SHORT;
    c.range(span.first, scene.stop, scene.stop);
    number();
  };
  $('scene-shows').textContent = scene.shows;
  $('scene-question').textContent = scene.question;
  $('scene-choices').replaceChildren(...scene.choices.map((choice) => {
    const button = el('button', { class: 'c-button t-ui', type: 'button' }, choice.words);
    button.addEventListener('click', () => {
      Object.assign(state, { pick: choice.key, phase: 'after' });
      $('scene-ask').hidden = true;
      $('scene-chosen').textContent = scene.chosen.replace('{pick}', choice.words);
      $('scene-chosen').hidden = false;
      c.ms = SHORT;
      c.range(scene.stop, span.last, scene.stop);
      c.play();
      $('scene-play').focus({ preventScroll: true });
    });
    return button;
  }));
  $('scene-again').addEventListener('click', () => {
    ask();
    $('scene-figure').scrollIntoView({ behavior: 'auto', block: 'start' });
    $('scene-question').focus({ preventScroll: true });
  });
  stages.set(holder, { repaint: paint });
  ask();
}

// ── Replay another ──

function chooser() {
  const company = $('company');
  const by = $('by');
  const fill = (select, items) => select.replaceChildren(...items.map(([value, words]) => el('option', { value }, words)));
  const investigators = () => fill(by, index.cases.find((c) => c.id === company.value).by.map((b) => [b.name, b.words]));
  fill(company, index.cases.map((c) => [c.id, c.label]));
  investigators();
  const open = () => openCase($('stage-any'), company.value, by.value);
  company.addEventListener('change', () => {
    investigators();
    open();
  });
  by.addEventListener('change', open);
  $('choose').addEventListener('submit', (event) => event.preventDefault());
  return open();
}

// ── The page ──

let scene = null;

const OPEN = {
  watch: () => openWatch(scene),
  scene: () => openScene(scene),
  twice: () => $('twice-show').addEventListener('click', () => {
    $('twice-show').parentElement.hidden = true;
    openTwice(scene);
  }, { once: true }),
  result: () => number(),
  roads: openRoads,
  where: () => number(),
  limits: chooser,
};

async function start() {
  document.documentElement.classList.add('js');
  try {
    index = await read('index.json');
    scene = index.scene ? await read('scene.json') : null;
  } catch {
    $('stage-any').replaceChildren($('stage').content.cloneNode(true));
    fail((name) => $('stage-any').querySelector(`[data-role="${name}"]`));
    return;
  }
  if (index.own) {
    document.body.dataset.figure = index.figure;
    openCase($('stage-any'), index.own.id, index.own.by);
    return;
  }
  $('status').textContent = index.status;
  $('another-count').textContent = index.replays;
  document.body.dataset.figure = index.figure;
  // A page built without a company to play, or without the readers' result, does not show their empty frames.
  for (const id of ['watch', 'scene', 'twice']) $(id).hidden = !scene;
  $('result').hidden = !index.readers;
  acts();
  number();
  const sections = [...document.querySelectorAll('[data-part]')].filter((section) => !section.hidden);
  const clip = Number(new URLSearchParams(location.search).get('clip'));
  if (clip >= 1 && clip <= sections.length) {
    document.body.classList.add('clip');
    sections.forEach((section, i) => { section.hidden = i !== clip - 1; });
    addEventListener('keydown', (event) => {
      if (event.code !== 'Space' || event.target.closest('button, input, select, summary')) return;
      event.preventDefault();
      const button = sections[clip - 1].querySelector('.c-button--primary:not([hidden])');
      if (button) button.click();
    });
  }
  // A section reads its files when the visitor comes near it, and once.
  const opened = new Map();
  const open = (section) => {
    if (!opened.has(section)) opened.set(section, Promise.resolve().then(() => OPEN[section.id]()).catch(() => {}));
    return opened.get(section);
  };
  const watch = new IntersectionObserver((entries) => {
    for (const entry of entries) if (entry.isIntersecting) open(entry.target);
  }, { rootMargin: '600px' });
  const shown = sections.filter((section) => !section.hidden);
  shown.forEach((section) => watch.observe(section));
  // The company the visitor plays is the page's first business: it is read at once, not when it comes near.
  shown.filter((section) => section.id === 'watch' || section.id === 'scene').forEach(open);
  // A link to a part of the page: what stands above the part is drawn first, so that the page does not grow under
  // the reader after the jump, and the part's own top is then brought to the top.
  const reach = async (id, smooth) => {
    const target = document.getElementById(id);
    if (!target) return;
    await Promise.all(shown.filter((section) => section === target || (section.compareDocumentPosition(target) & Node.DOCUMENT_POSITION_FOLLOWING)).map(open));
    await new Promise((done) => { setTimeout(done, FRAME); });
    target.scrollIntoView({ block: 'start', behavior: smooth && !still.matches ? 'smooth' : 'auto' });
  };
  document.addEventListener('click', (event) => {
    const link = event.target.closest('a[href^="#"]');
    if (!link || link.getAttribute('href').length < 2) return;
    event.preventDefault();
    const id = link.getAttribute('href').slice(1);
    history.pushState(null, '', `#${id}`);
    reach(id, true);
  });
  addEventListener('popstate', () => reach(location.hash.slice(1), false));
  if (location.hash.length > 1) reach(location.hash.slice(1), false);
}

let width = 0;                            // only a new width needs a new drawing
new ResizeObserver(() => {
  if (document.body.clientWidth === width) return;
  width = document.body.clientWidth;
  for (const state of stages.values()) if (state.repaint) state.repaint();
}).observe(document.body);

start();
