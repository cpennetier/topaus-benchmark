// The public page in a browser with the network refused, at four widths and once with motion reduced: the scroll is an
// exact clock both ways, the scene takes each choice and tells what was true, every part is drawn, with no console error,
// no text cut or touching another, nothing wider than the window, and every figure saying in plain words what it shows.
//
// It is not part of `make test`: the repository pins no browser. From the repository's root:
//   PYTHONPATH=src python3 -m topaus_bench.replay build --out build/site
//   PYTHONPATH=src python3 -m topaus_bench.replay show build/site --port 8941 &
//   npx --yes playwright@1 install chromium
//   node tests/browser/site-check.mjs build/shots        (with `playwright` resolvable, e.g. `npm i --no-save playwright@1`)
// It writes pictures to the folder given and exits 1 with one line for each thing that is wrong.
//
// The last part, `walk`, takes the page through many widths and looks at its tables and figures. It walks the page served, and pages that it
// builds itself with made-up numbers of the other makers' run (`tests/made_up_second_run.py`), which together print every wording that section has.
// A copy of this folder outside the repository names the repository in REPO.
import { execFileSync } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright';
import { gathered, rules } from './page-rules.mjs';

const out = process.argv[2] || 'shots';
const base = process.env.SITE || 'http://127.0.0.1:8941/';
const sizes = { 320: [320, 568], 375: [375, 812], 768: [768, 1024], 1440: [1440, 900], still: [375, 812] };
const WIDTHS = [...Array.from({ length: 57 }, (_, n) => 320 + 20 * n), 375, 390, 768, 834, 896, 900, 1024, 1088, 1366, 1600, 1920];   // the walk's: every 20 px from 320 to 1440, and the usual ones and the page's own breakpoints beside them
const STEPS = [7, 113, 333, 900];   // px of scroll between two readings of the clock: a slow wheel, a fast one, a page, a throw
mkdirSync(out, { recursive: true });
const wrong = [];
// CHROMIUM names a browser already on the machine; ONLY keeps one of the runs: a size above, plain or walk.
const browser = await chromium.launch(process.env.CHROMIUM ? { executablePath: process.env.CHROMIUM } : {});

// The page holds some words together with spaces that do not break. What this script reads through a locator has plain ones: a search for words
// never depends on where a line may break.
const plain = (text) => (typeof text === 'string' ? text.replace(/\u00a0/g, ' ') : text);
const blank = await browser.newPage();
const Locator = Object.getPrototypeOf(blank.locator('body'));
for (const read of ['textContent', 'innerText']) {
  const own = Locator[read];
  Locator[read] = async function (...how) { return plain(await own.apply(this, how)); };
}
const every = Locator.allTextContents;
Locator.allTextContents = async function (...how) { return (await every.apply(this, how)).map(plain); };
await blank.close();

// Inside the page, strip by strip: two pieces of text that overlap, a piece of text a curve runs through, a piece cut by
// the edge of its strip; then any button or heading wider than its own box. A graze of one pixel is allowed.
const touching = () => {
  const GRAZE = 1;
  const found = [...document.querySelectorAll('svg.lane')].flatMap((svg) => {
    const texts = [...svg.querySelectorAll('text')].filter((t) => t.textContent.trim()).map((t) => [t.textContent, t.getBoundingClientRect()]);
    const faults = texts.flatMap(([a, p], i) => texts.slice(i + 1)
      .filter(([, q]) => p.left < q.right - GRAZE && q.left < p.right - GRAZE && p.top < q.bottom - GRAZE && q.top < p.bottom - GRAZE)
      .map(([b]) => `labels touch: ${a} / ${b}`));
    for (const curve of svg.querySelectorAll('path.line')) {
      const length = curve.getTotalLength();
      const matrix = curve.getScreenCTM();
      const hit = new Set();
      for (let at = 0; at <= length; at += 2) {
        const point = curve.getPointAtLength(at).matrixTransform(matrix);
        for (const [words, box] of texts) {
          if (point.x > box.left + GRAZE && point.x < box.right - GRAZE && point.y > box.top + GRAZE && point.y < box.bottom - GRAZE) hit.add(words);
        }
      }
      for (const words of hit) faults.push(`a curve runs through: ${words}`);
    }
    const edge = svg.getBoundingClientRect();
    for (const [words, box] of texts) if (box.left < edge.left - GRAZE || box.right > edge.right + GRAZE) faults.push(`cut at the edge: ${words}`);
    return faults;
  });
  for (const node of document.querySelectorAll('.c-button, h1, h2, h3, .t-h2, .t-h3, .t-h4, .t-figure-title, .c-chip')) {
    if (node.offsetParent && node.scrollWidth > node.clientWidth + GRAZE) found.push(`cut: ${node.textContent.trim().slice(0, 40)}`);
  }
  // A number, or a table's heading, cut by a box that hides what passes its edge reads as another number: none may be.
  for (const node of document.querySelectorAll('.t-num, .c-table th, .c-table td, .reader p')) {
    if (!node.offsetParent || !node.textContent.trim()) continue;
    const box = node.getBoundingClientRect();
    if (!box.width) continue;
    for (let holder = node.parentElement; holder; holder = holder.parentElement) {
      if (getComputedStyle(holder).overflowX === 'visible') continue;
      const edge = holder.getBoundingClientRect();
      // A heading kept for a screen reader only is hidden from sight on purpose: it is not a number cut short.
      if (edge.width <= 2 && edge.height <= 2) break;
      if (box.right > edge.right + GRAZE || box.left < edge.left - GRAZE || holder.scrollWidth > holder.clientWidth + GRAZE) found.push(`cut by its box: ${node.textContent.trim().slice(0, 40)}`);
      break;
    }
    if (box.right > document.documentElement.clientWidth + GRAZE) found.push(`off the screen: ${node.textContent.trim().slice(0, 40)}`);
  }
  return found;
};

// Inside the page, table by table: none is wider than its box, so none scrolls sideways or loses its last column.
const tables = () => {
  const found = [];
  for (const box of document.querySelectorAll('.c-table-wrap')) {
    if (box.offsetParent && box.scrollWidth > box.clientWidth + 1) found.push(`a table is ${box.scrollWidth} px wide in a box of ${box.clientWidth}: ${box.getAttribute('aria-label') || box.closest('figure').id}`);
  }
  // A table drawn in columns: each figure stands under its own heading (their words end, or begin, on the same line down the page),
  // and two neighbours in a row never touch, or a figure reads as the next column's.
  const words = (cell) => {
    const range = document.createRange();
    range.selectNodeContents(cell);
    return range.getBoundingClientRect();
  };
  for (const table of document.querySelectorAll('table.c-table')) {
    const heads = [...table.querySelectorAll('thead th')];
    // Drawn as one block a day, a table has no columns: its headings are kept for a screen reader only.
    if (!table.offsetParent || !heads.length || table.querySelector('thead').getBoundingClientRect().width <= 2) continue;
    for (const row of [...table.querySelectorAll('tbody tr')].slice(0, 12)) {
      const cells = [...row.children].filter((cell) => cell.textContent.trim());
      cells.forEach((cell, i) => {
        const [mine, head] = [words(cell), words(heads[[...row.children].indexOf(cell)])];
        if (Math.abs(mine.right - head.right) > 2 && Math.abs(mine.left - head.left) > 2) found.push(`a figure is not under its heading: ${cell.textContent.trim()} / ${heads[[...row.children].indexOf(cell)].textContent.trim()}`);
        if (i && mine.left - words(cells[i - 1]).right < 6) found.push(`two figures of a row touch: ${cells[i - 1].textContent.trim()} ${cell.textContent.trim()}`);
      });
    }
    heads.forEach((head, i) => {
      if (i && words(head).left - words(heads[i - 1]).right < 6) found.push(`two headings touch: ${heads[i - 1].textContent.trim()} / ${head.textContent.trim()}`);
    });
  }
  return found;
};

// Inside the page: a figure stands on one line with what it is counted of and with the word it counts, and a model's name with its version, in a table and in running text, the text a script wrote included; and
// where a cell carries its own label, a colon parts the two, not a colour alone.
const broken = () => {
  const found = [];
  for (const node of document.querySelectorAll('p, li, dt, dd, summary, h1, h2, h3, h4, :is(thead, tbody) :is(td, th)')) {
    // A model's own notes may break anywhere: they are quoted as written.
    if (!node.offsetParent || getComputedStyle(node).overflowWrap === 'anywhere') continue;
    const texts = document.createTreeWalker(node, NodeFilter.SHOW_TEXT);
    let whole = 0;
    while (texts.nextNode()) {
      for (const m of texts.currentNode.data.matchAll(/[+−]?\$?\d[\d.,]*%?[ \u00a0](?:of[ \u00a0]the|of|and|to)[ \u00a0][+−]?\$?\d[\d.,]*%?|(?<![\w.\u00a0])[+−]?\$?\d(?:[\d.,]*\d)?%?[ \u00a0](?:cases|closed|companies|company|comparisons|day|days|false|healthy|kinds|looks|million|minutes|models|pairs|people|point|points|practice|problems|questions|readers|records|row|rows|teams|times|tokens|turns|uses|watches|ways)\b|\b(?:[Tt]wo|[Tt]hree|[Ff]our|[Ff]ive|[Ss]ix|[Ss]even|[Ee]ight|[Nn]ine|[Tt]en)[ \u00a0](?:cases|closed|companies|company|comparisons|day|days|false|healthy|kinds|looks|million|minutes|models|pairs|people|point|points|practice|problems|questions|readers|records|row|rows|teams|times|tokens|turns|uses|watches|ways)\b|\bof(?:[ \u00a0]the)?[ \u00a0]\d+|\b(?:Claude[ \u00a0])?[A-Z][a-z]+[ \u00a0]\d+\.\d+|\b[A-Z]{2,}-\d[\d.]*[ \u00a0][A-Z][a-z]+/g)) {
        whole += /^[+−$\d]/.test(m[0]);
        const range = document.createRange();
        range.setStart(texts.currentNode, m.index);
        range.setEnd(texts.currentNode, m.index + m[0].length);
        if (new Set([...range.getClientRects()].map((box) => Math.round(box.top))).size > 1) found.push(`"${m[0]}" is cut over two lines`);
      }
    }
    if (!node.matches('td, th')) continue;
    if (/\d of \d/.test(node.textContent) && !whole) found.push(`"${node.textContent}" holds a figure in pieces`);
    const label = getComputedStyle(node, '::before').content;
    if (node.dataset.label && label !== 'none' && !/: ?"?$/.test(label)) found.push(`the label "${node.dataset.label}" runs into its figure`);
  }
  // What the page holds together by a style, whatever a model is called.
  for (const node of document.querySelectorAll('.whole, .figure')) {
    if (node.offsetParent && new Set([...node.getClientRects()].map((box) => Math.round(box.top))).size > 1) found.push(`"${node.textContent}" is cut over two lines`);
  }
  return [...new Set(found)].slice(0, 5);
};

// The list of "Replay another" is filled only when it comes near the window: it is brought there, and its first company waited for, before one is chosen.
const listed = async (page) => {
  await page.locator('#company').scrollIntoViewIfNeeded();
  await page.locator('#company option').first().waitFor({ state: 'attached', timeout: 20000 });
};

// The clock, swept down and back up in steps of one size: the day never goes back on the way down nor forward on the way
// up, the day drawn and the day written are the day of the position, and the sweep reaches the last day and returns to the first.
const sweep = async (step) => {
  const watch = window.topausWatch;
  const points = watch.points();
  const [top, bottom] = [Math.max(0, points[0][0] - 600), points[points.length - 1][0] + 600];
  const faults = [];
  const settle = () => new Promise((done) => { setTimeout(done, 130); });
  const at = async (y, n) => {
    scrollTo({ top: y, behavior: 'instant' });
    const day = Math.round(watch.dayAt(scrollY));
    if (n % Math.ceil(400 / step) === 0) {
      await settle();
      const written = document.getElementById('watch-day').textContent;
      if (watch.shown() !== day || !written.endsWith(` ${day}`)) faults.push(`at ${Math.round(scrollY)} px the day is ${day}, drawn ${watch.shown()}, written "${written}"`);
    }
    return day;
  };
  // The positions of one sweep: every step from the top, and the bottom itself, which a step may jump over.
  const down = [];
  for (let y = top; y < bottom; y += step) down.push(y);
  down.push(bottom);
  let before = -Infinity;
  let n = 0;
  for (const y of down) {
    const day = await at(y, n);
    if (day < before) faults.push(`down by ${step}: day ${before} then ${day}`);
    before = day;
    n += 1;
  }
  if (before !== points[points.length - 1][1]) faults.push(`down by ${step}: stops on day ${before}`);
  for (const y of down.reverse()) {
    const day = await at(y, n);
    if (day > before) faults.push(`up by ${step}: day ${before} then ${day}`);
    before = day;
    n += 1;
  }
  if (before !== points[0][1]) faults.push(`up by ${step}: returns to day ${before}`);
  return faults.slice(0, 5);
};

for (const [name, [width, height]] of Object.entries(sizes).filter(([n]) => !process.env.ONLY || n === process.env.ONLY)) {
  const page = await browser.newPage({ viewport: { width, height }, reducedMotion: name === 'still' ? 'reduce' : 'no-preference' });
  const say = (words) => wrong.push(`${name}: ${words}`);
  await page.route('**/*', (route) => {
    const url = route.request().url();
    if (url.startsWith(base) || url.startsWith('data:')) return route.continue();
    say(`asked for ${url}`);
    return route.abort();
  });
  page.on('console', (m) => m.type() === 'error' && say(`console: ${m.text()}`));
  page.on('pageerror', (e) => say(`error: ${e.message}`));
  const shot = (label, locator) => (locator || page).screenshot({ path: `${out}/${name}-${label}.png` });
  const marks = async (where) => {
    for (const look of [touching, tables, broken]) [...new Set(await page.evaluate(look))].forEach((fault) => say(`${where}: ${fault}`));
  };
  const sideways = async (where) => {
    if (await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth)) say(`${where}: the page scrolls sideways`);
  };
  const top = (id) => page.locator(`#${id}`).evaluate((part) => part.scrollIntoView({ block: 'start' }));
  try {
    await page.goto(base);
    await page.waitForFunction(() => window.topausWatch && document.querySelector('#scene-lanes svg'));
    await shot('1-first-screen');
    if (!(await page.locator('.c-header .wordmark').isVisible()) || (await page.locator('.c-header svg, .c-footer svg').count())) say('the name is not the wordmark alone');
    // The cue that says to scroll is inside the window before any scroll, whole: drawn below the fold it says nothing.
    const cue = await page.locator('[data-cue]').first().boundingBox();
    if (!cue || !(await page.locator('[data-cue]').first().isVisible()) || cue.y < 0 || cue.y + cue.height > height) say(`the cue that says to scroll stands at ${cue ? Math.round(cue.y + cue.height) : 'no'} px in a window of ${height}`);
    await sideways('the first screen');

    // The opening: the scroll is the clock.
    for (const step of STEPS) (await page.evaluate(sweep, step)).forEach(say);
    if (await page.locator('[data-cue]:visible').count()) say('a cue still says to scroll after the reader has');
    await page.evaluate(() => {
      const points = window.topausWatch.points();
      scrollTo({ top: (points[3][0] + points[4][0]) / 2, behavior: 'instant' });
    });
    await page.waitForTimeout(300);
    const pinned = await page.evaluate(() => {
      const stage = document.querySelector('.watch__stage').getBoundingClientRect();
      const plot = document.querySelector('#watch-plot svg').getBoundingClientRect();
      return { top: stage.top, bottom: stage.bottom, plot: plot.bottom, height: innerHeight, lines: document.querySelectorAll('#watch-plot path.line').length };
    });
    if (pinned.top < 0 || pinned.bottom > pinned.height + 1) say(`the pinned figure stands from ${Math.round(pinned.top)} to ${Math.round(pinned.bottom)} px in a window of ${pinned.height}`);
    if (pinned.plot > pinned.bottom + 1 || !pinned.lines) say('the pinned figure does not hold its drawing');
    await shot('2-the-watch');
    await marks('the watch');
    // The line of the three parts is never covered: from above the pinned figure to past it, each link and the rule under the line stay on top,
    // and while the figure is pinned it stands under the line, not over it.
    (await page.evaluate(async () => {
      const faults = new Set();
      const line = document.querySelector('.acts');
      const stage = document.querySelector('.watch__stage');
      const from = document.getElementById('watch').getBoundingClientRect().top + scrollY - 200;
      const to = document.getElementById('scene').getBoundingClientRect().top + scrollY + 400;
      let before = NaN;
      for (let y = from; y <= to; y += 40) {
        scrollTo({ top: y, behavior: 'instant' });
        await new Promise((done) => { setTimeout(done, 20); });
        const bar = line.getBoundingClientRect();
        for (const link of line.querySelectorAll('a')) {
          const box = link.getBoundingClientRect();
          const top = document.elementFromPoint(box.left + box.width / 2, box.top + box.height / 2);
          if (!top || !line.contains(top)) faults.add(`the link ${link.textContent} is covered`);
        }
        for (const x of [bar.left + 4, bar.left + bar.width / 2, bar.right - 4]) {
          const top = document.elementFromPoint(x, bar.bottom - 0.5);
          if (!top || !line.contains(top)) faults.add('the rule under the line of the three parts is covered');
        }
        const box = stage.getBoundingClientRect();
        // Pinned: it stood at the same height one step of scroll ago. Then its top is the line's bottom, not above it.
        if (Math.abs(box.top - before) < 0.5 && box.top < bar.bottom - 1) faults.add(`the pinned figure starts ${Math.round(bar.bottom - box.top)} px inside the line of the three parts`);
        before = box.top;
      }
      return [...faults];
    })).forEach(say);
    await sideways('the watch');

    // The scene: the title names exactly the advisers whose strip shows a call.
    await top('scene-figure');
    await page.waitForTimeout(300);
    const named = async (mark, after) => {
      const title = await page.locator('#scene-title').textContent();
      for (const adviser of await page.locator('.adviser').all()) {
        const who = await adviser.locator('.t-h4').textContent();
        const drawn = (await adviser.locator(mark).count()) > 0;
        if (title.includes(`${who}${after}`) !== drawn) say(`the scene's title "${title}" and the strip of ${who} disagree`);
      }
      return title;
    };
    const asked = await named('.alarm', '');
    if (!/ call management/.test(asked)) say(`the scene does not open on the day of the question: "${asked}"`);
    await shot('3-the-scene');
    await marks('the scene, asked');
    const choices = page.locator('#scene-choices button');
    const count = await choices.count();
    if (count < 2) say('the scene offers no choice');
    for (let n = 0; n < count; n += 1) {
      await page.locator('#scene-question').scrollIntoViewIfNeeded();
      await choices.nth(n).click();
      if (n === 0 && name !== 'still') {
        // The year plays on a timer; the same button pauses it and resumes it.
        const play = page.locator('#scene-play');
        await page.waitForTimeout(700);
        await play.click();
        const day = await page.locator('#scene-day').inputValue();
        await page.waitForTimeout(400);
        if ((await play.textContent()) !== 'Resume' || (await page.locator('#scene-day').inputValue()) !== day) say('Pause does not hold the day');
        await play.click();
      }
      await page.locator('#scene-verdict').waitFor({ timeout: 30000 });
      await page.waitForTimeout(600);
      if ((await page.evaluate(() => document.activeElement.id)) !== 'verdict-title') say('the verdict does not take the focus');
      const title = await named('.gold', ' on day ');
      const gold = await page.locator('#scene-lanes .gold').count();
      if (gold !== Number(await page.locator('#scene-figure').getAttribute('data-named')) || gold !== (title.match(/ on day /g) || []).length) say(`${gold} gold points, and the title says "${title}"`);
      if (!(await page.locator('#verdict-title').textContent()) || !(await page.locator('#verdict-words').textContent())) say(`choice ${n + 1} has no verdict`);
      // Each verdict says what it cost, in dollars, beside what happened.
      if (!/\$[\d,]+/.test(await page.locator('#verdict-words').textContent())) say(`the verdict of choice ${n + 1} gives no cost`);
      await marks(`choice ${n + 1}, revealed`);
      const costs = await page.locator('#cost-table tbody td:last-child').allTextContents();
      if (!costs.length || costs.some((cell) => !/^\$[\d,]+$/.test(cell))) say(`what the problem had cost reads ${costs.join(' | ') || 'nothing'}`);
      if (n === 0) {
        await shot('4-the-verdict', page.locator('#scene-verdict'));
        await top('scene-figure');
        await page.waitForTimeout(300);
        await shot('5-the-year');
        await shot('6-the-cost', page.locator('#cost-figure'));
        await marks('the scene, revealed');
        await sideways('the scene, revealed');
      }
      // What each adviser had asked before its first call stands under the cost, and leads into all its looks.
      if ((await page.locator('#paths .path').count()) !== (await page.locator('.adviser').count())) say('not every adviser says what it had asked before its first call');
      if (n === 0) {
        await shot('6-what-each-had-asked', page.locator('#paths-figure'));
        await page.locator('#paths button').first().click();
        await page.locator('#stage-path [data-role="trail"]').waitFor({ timeout: 20000 });
        const [told, first] = [await page.locator('#stage-path [data-role="look-title"]').textContent(), await page.locator('#paths .path .t-ui').first().textContent()];
        if (!first.includes(told)) say(`the way into the looks opens on "${told}", not on the look of the call`);
        await marks('the looks of an adviser');
        await sideways('the looks of an adviser');
      }
      await page.locator('#scene-again').click();
      if (await page.locator('#scene-verdict').isVisible()) say('Choose again leaves the verdict on the page');
    }
    if (!(await page.locator('#scene-open').isVisible())) say('the scene does not say its numbers are development numbers on open companies');

    await top('twice');
    await page.locator('#twice-show').click();
    await page.locator('#stage-twice [data-role="play"]', { hasText: 'Play again' }).waitFor({ timeout: 60000 });
    await shot('7-twice', page.locator('#twice'));
    await marks('the two runs');

    // What the words of the result must say beside its numbers is held at the end, by the rules that the tests hold too.
    await top('result');
    await page.waitForTimeout(300);
    await marks('the result');
    await shot('8-in-time', page.locator('#in-time'));
    const rows = await page.locator('.reader').evaluateAll((readers) => readers.map((reader) => [...reader.querySelectorAll('.reader__part')].map((part) => ({
      words: part.querySelector('p').textContent.replace(/\u00a0/g, ' '), all: part.querySelectorAll('.sq').length, yes: part.querySelectorAll('.sq--hit, .sq--rang').length }))));
    if (rows.length < 2) say('the result shows fewer than two readers');
    for (const row of rows) {
      for (const part of row) {
        const [, yes, all] = part.words.match(/ in (\d+) of the (\d+) /) || [];
        if (Number(yes) !== part.yes || Number(all) !== part.all) say(`"${part.words}" stands beside ${part.yes} of ${part.all} squares`);
      }
      if (row.some((part, i) => part.all !== rows[0][i].all)) say('two readers are not shown on the same companies');
    }
    // How much a reader read is drawn in the same terms: one square a million tokens, as its sentence says; a program that calls no model has none.
    for (const read of await page.locator('.reader__read').evaluateAll((parts) => parts.map((part) => ({ words: part.querySelector('p').textContent, squares: part.querySelectorAll('.sq').length })))) {
      const tokens = (read.words.match(/ ([\d.]+)\smillion\stokens/) || [])[1];
      if (tokens === undefined ? read.squares !== 0 || !/no AI model/.test(read.words) : Math.round(Number(tokens)) !== read.squares) say(`"${read.words}" stands beside ${read.squares} squares`);
    }
    if ((await page.locator('.reader__read').count()) !== rows.length) say('a reader is shown without how much it read');
    await shot('8-the-result', page.locator('#result'));

    // A legend names a mark while the mark is drawn under it, and at no other time: read from the drawing, not from the data.
    const legend = (figure) => figure.evaluate((node) => {
      const words = ['.shows', '.c-figure__foot .t-caption', '[data-role="cue"]'].map((name) => node.querySelector(name)).filter(Boolean).map((p) => p.textContent).join(' ');
      const named = { 'blue line': '.line--subject', 'pale grey': '.line--other', 'dashed line': '.line--base', 'blue square': '.alarm', 'gold point': '.gold', 'bar under': '.window', 'The square is': '.you' };
      const faults = Object.entries(named).filter(([said, mark]) => words.includes(said) !== Boolean(node.querySelector(`.plot ${mark}`))).map(([said]) => said);
      return /named above/.test(words) ? [...faults, 'named above'] : faults;
    });

    for (const id of ['roads', 'where', 'limits']) {
      const section = page.locator(`#${id}`);
      await top(id);
      await page.waitForTimeout(1500);
      if (!(await section.isVisible())) { say(`part ${id} is not shown`); continue; }
      await shot(`9-${id}`, section);
    }
    await top('roads');
    await page.locator('#roads-options button').first().click();
    await page.locator('#roads-play', { hasText: 'Play again' }).waitFor({ timeout: 30000 });
    if ((await page.locator('#roads-plot svg').count()) < 2 || !(await page.locator('#costs-rows .row').count())) say('the roads are not drawn');
    // A number is printed the same wherever it stands: the title's change is in the key of the revenue strip.
    const change = ((await page.locator('#roads-finding').textContent()).match(/[+−]\d+\.\d%/) || [])[0];
    const keys = await page.locator('#roads-plot .keys').allTextContents();
    if (!change || !keys.some((words) => words.includes(change))) say(`the roads' title says ${change} and the keys say ${keys.join(' | ')}`);
    await shot('9-roads-drawn', page.locator('#roads'));
    // The road that cost the most wears a square, and the legend says so, unless it is the road the visitor chose.
    for (const button of await page.locator('#roads-options button').all()) {
      await button.click();
      await page.locator('#roads-day').evaluate((slider) => { slider.value = slider.max; slider.dispatchEvent(new Event('input', { bubbles: true })); });
      const words = await page.locator('#roads-shows').textContent();
      if (words.includes('The square is') !== Boolean(await page.locator('#roads-plot .you').count())) say(`the roads' legend and their drawing disagree on the square after "${await button.textContent()}"`);
    }

    // Replay another, once for each kind of reader, an AI model and a program: a company's own figures, the visitor's call, the reader's belief,
    // the truth, then the fold of its numbers opened. Nothing may be cut and the page may not grow wider than the window.
    const any = page.locator('#stage-any');
    await top('another-title');
    await listed(page);
    // The sentence above the list counts the list: as many companies as the list offers.
    const counted = Number(((await page.locator('#another-count').textContent()).match(/^(\d+)\spractice companies/) || [])[1]);
    if (counted !== (await page.locator('#company option').count())) say(`the list of replays is said to hold ${counted} companies and offers ${await page.locator('#company option').count()}`);
    const kinds = await page.evaluate(async () => {
      const cases = (await (await fetch('data/index.json')).json()).cases;
      const model = (by) => by.name.endsWith('-graded');
      const pick = (wanted) => {
        const found = cases.find((c) => c.by.some((by) => model(by) === wanted));
        return found && { company: found.id, by: found.by.find((by) => model(by) === wanted).name, words: wanted ? 'a model' : 'a program' };
      };
      // And a company whose records empty before the watch ends, if the open companies hold one: it must be said to have closed.
      let shut = null;
      for (const c of cases) {
        const seen = await (await fetch(`data/seen/${c.id}.${c.by[0].name}.json`)).json();
        if (seen.closed) { shut = { company: c.id, by: c.by[0].name, words: 'a company that closes', closed: seen.closed.day, program: !model(c.by[0]) }; break; }
      }
      // A healthy company, met by a model: it has no true problem to draw.
      let healthy = null;
      for (const c of cases) {
        const by = c.by.find(model);
        if (by && !(await (await fetch(`data/revealed/${c.id}.${by.name}.json`)).json()).changed) { healthy = { company: c.id, by: by.name, words: 'a healthy company', program: false }; break; }
      }
      return [{ ...pick(true), program: false }, { ...pick(false), program: true }, healthy, shut].filter((kind) => kind && kind.company);
    });
    if (kinds.filter((kind) => !kind.closed).length < 2) say('the open companies do not offer both kinds of reader');
    for (const kind of kinds) {
      await page.locator('#company').selectOption(kind.company);
      await page.locator('#by').selectOption(kind.by);
      await any.locator('[data-role="play"]').click();
      await any.locator('[data-role="ask"]').waitFor({ timeout: 20000 });
      // The fold of its numbers is not offered while it is empty.
      if (await any.locator('[data-role="numbers"]').isVisible()) say(`the numbers of ${kind.words} are offered before there are any`);
      // Before the answer only the company's own figures are drawn: no caption speaks yet of the reader's lines.
      if (await any.locator('[data-role="caption"]').isVisible()) say(`a caption names ${kind.words}'s lines before they are drawn`);
      await any.locator('[data-role="options"] button').first().click();
      if (!(await any.locator('[data-role="caption"]').isVisible())) say(`the figure of ${kind.words} has no caption once its lines are drawn`);
      // The cue beside Play speaks of this reader's own kind of line: a chance for an AI model, a score for a program, as the caption does.
      const cue = await any.locator('[data-role="cue"]').textContent();
      const caption = await any.locator('[data-role="caption"]').textContent();
      if (kind.program ? /chance/.test(cue) || !/score/.test(cue) || !/not a probability/.test(caption) : !/chance/.test(cue) || /score/.test(cue)) say(`${kind.words}: the cue "${cue.slice(0, 60)}" is not of its reader's kind`);
      if (!kind.program) {
        // On every answer of an AI model the title, the large number under it and the row of its table give the same percentage: rounded once.
        (await any.evaluate(async (stage) => {
          const role = (name) => stage.querySelector(`[data-role="${name}"]`);
          const slider = role('day');
          const faults = [];
          for (const row of role('table').querySelectorAll('tbody tr')) {
            slider.value = row.children[0].textContent;
            slider.dispatchEvent(new Event('input', { bubbles: true }));
            await new Promise((done) => { setTimeout(done, 5); });
            const title = (role('title').textContent.match(/(\d+%) that nothing has changed/) || [])[1];
            const [readout, cell] = [role('nothing').textContent, row.children[1].textContent];
            if (title !== readout || readout !== cell) faults.push(`day ${row.children[0].textContent}: the title says ${title}, the readout ${readout}, the table ${cell}`);
          }
          return faults.slice(0, 3);
        })).forEach(say);
      }
      (await legend(any.locator('figure').first())).forEach((mark) => say(`${kind.words}, before the truth: the legend and the drawing disagree on "${mark}"`));
      await any.locator('[data-role="reveal"]').click();
      await any.locator('[data-role="revealed"]').waitFor();
      (await legend(any.locator('figure').first())).forEach((mark) => say(`${kind.words}, after the truth: the legend and the drawing disagree on "${mark}"`));
      if (!(await any.locator('[data-role="open"]').isVisible())) say('a replay does not say its numbers are development numbers on open companies');
      if (kind.closed) {
        // Its lines stop on the day its records empty, the word "closed" stands where a change would, and the truth says in which runs it closed.
        const text = await any.innerText();
        const moved = await any.locator('.record__moved').allTextContents();
        if (!text.includes(`By day ${kind.closed} this company`) || !/The company closed/.test(text) || moved.some((words) => /100%/.test(words)) || !moved.every((words) => words === 'closed')) say(`a company that closed is not said to have: ${moved.join(' ')}`);
      }
      await any.locator('[data-role="numbers"] summary').click();
      await any.locator('[data-role="table"] tbody tr').first().waitFor();
      // The table says what it lists: a program's is a selection of the days it read, and its last column is one thing on every row.
      const note = await any.locator('[data-role="table-note"]').textContent();
      if (kind.program ? !/^A selection of days/.test(note) : !/^Every answer/.test(note)) say(`the numbers of ${kind.words} do not say what they list: "${note.slice(0, 50)}"`);
      await page.waitForTimeout(300);
      await sideways(`the numbers of ${kind.words}`);
      await marks(`the numbers of ${kind.words}`);
      const wide = await any.evaluate((stage) => {
        const limit = document.documentElement.clientWidth;
        return [...stage.querySelectorAll('p, summary, th, td, figcaption')].filter((node) => node.offsetParent && node.getBoundingClientRect().right > limit + 1).map((node) => node.textContent.trim().slice(0, 40));
      });
      wide.slice(0, 3).forEach((words) => say(`the numbers of ${kind.words}: off the screen: ${words}`));
      await any.locator('[data-role="numbers"]').scrollIntoViewIfNeeded();
      await shot(`9-numbers-of-${kind.words.replace(/ /g, '-')}`);
    }
    // The trail of a model: one look at a time on the replay's own clock, and no bar of a day after the day on the screen. A program has none, and says so.
    for (const kind of kinds.slice(0, 3)) {
      await page.locator('#company').selectOption(kind.company);
      await page.locator('#by').selectOption(kind.by);
      await any.locator('[data-role="play"]').click();
      await any.locator('[data-role="ask"]').waitFor({ timeout: 20000 });
      if (await any.locator('[data-role="trail"]').isVisible() || await any.locator('[data-role="no-trail"]').isVisible()) say(`the trail of ${kind.words} is told before the visitor's own call`);
      await any.locator('[data-role="options"] button').first().click();
      if (kind.program) {
        if (await any.locator('[data-role="trail"]').isVisible() || !/same calculation on every day/.test(await any.locator('[data-role="no-trail"]').innerText())) say('a program does not say that it has no trail');
        continue;
      }
      (await any.evaluate(async (stage, { company, by }) => {
        const role = (name) => stage.querySelector(`[data-role="${name}"]`);
        const v = await (await fetch(`data/seen/${company}.${by}.json`)).json();
        const faults = [];
        const wait = () => new Promise((done) => { setTimeout(done, 5); });
        role('day').value = role('day').max;
        role('day').dispatchEvent(new Event('input', { bubbles: true }));
        await wait();
        for (let k = v.trail.looks.length - 1; k >= 0; k -= 1) {
          const look = v.trail.looks[k];
          if (k < v.trail.looks.length - 1) role('earlier').click();
          await wait();
          const at = Number(role('day').value);
          const bars = stage.querySelectorAll('[data-role="trail-plot"] :is(.look--told, .look--other)').length;
          if (role('look-title').textContent !== look.title || (k < v.trail.looks.length - 1 && at !== look.day)) faults.push(`look ${k + 1}: "${role('look-title').textContent}" on day ${at}`);
          if (bars !== v.trail.looks.filter((l) => l.day <= at).length || stage.querySelectorAll('.look--told').length !== 1) faults.push(`look ${k + 1}: ${bars} bars on day ${at}`);
          const words = role('look-body').textContent;
          if (![look.asked, ...look.questions, look.cited, look.said].every((said) => words.includes(said))) faults.push(`look ${k + 1} is not told whole`);
          const more = role('look-body').querySelector('.look__more');
          if (Boolean(more) !== Boolean(look.more) || (more && !look.more.questions.every((said) => more.textContent.includes(said)))) faults.push(`look ${k + 1}: its other questions cannot be opened`);
          if (stage.querySelector('.look__missed') && [...stage.querySelectorAll('.look__missed')].some((p) => p.offsetParent)) faults.push(`look ${k + 1} tells the truth before it is asked for`);
          const legend = role('trail-shows').textContent;
          if (legend.includes('blue square') !== Boolean(role('trail-plot').querySelector('.alarm')) || !legend.includes('blue bar')) faults.push(`look ${k + 1}: the legend and the bars disagree`);
        }
        if (!role('earlier').disabled) faults.push('an earlier look is offered before the first');
        return faults.slice(0, 3);
      }, kind)).forEach((fault) => say(`the trail of ${kind.words}: ${fault}`));
      await any.locator('[data-role="reveal"]').click();
      await any.locator('[data-role="revealed"]').waitFor();
      if (!(await any.locator('[data-role="trail-missed"]').isVisible())) say(`the trail of ${kind.words} does not say, once the truth is shown, what it had asked for`);
      const call = any.locator('[data-role="to-call"]');
      if (await call.isVisible()) {
        await call.click();
        if (!/It called management\./.test(await any.locator('[data-role="look-body"]').textContent())) say(`the way back to the call of ${kind.words} does not lead to it`);
        await shot(`9-trail-of-${kind.words.replace(/ /g, '-')}`, any.locator('[data-role="trail"]'));
      }
      const note = any.locator('[data-role="look-note"]');
      if (await note.isVisible()) await note.locator('summary').click();
      await sideways(`the trail of ${kind.words}`);
      await marks(`the trail of ${kind.words}`);
    }
    await shot('9-another-revealed', any);
    await marks('every part drawn');
    await sideways('every part drawn');

    // Every figure says in plain words what it shows, and figures are numbered in order.
    const silent = await page.locator('.c-figure:visible').evaluateAll((figures) => figures
      .filter((figure) => !/^What this shows: \S/.test((figure.querySelector('.shows') || {}).textContent || '')).map((figure) => (figure.querySelector('.t-figure-title, .t-h2, .t-h3') || figure).textContent.trim().slice(0, 50)));
    silent.forEach((title) => say(`a figure does not say what it shows: ${title}`));
    if (!/^What this shows: \S/.test(await page.locator('#watch-shows').textContent()) || !(await page.locator('#watch-shows').isVisible())) say('the pinned figure does not say what it shows');
    const figures = await page.locator('.t-figure-number:visible').allTextContents();
    if (figures.some((words, i) => !words.endsWith(` ${i + 1}`))) say(`figures are numbered ${figures.join(', ')}`);
    // What the words of the page must say beside its numbers, and the words that never stand on it.
    rules(await page.evaluate(gathered)).forEach(say);

    // Each link of the top line brings its part's top under the line, on a fresh page and by a click.
    for (const [id, words] of [['roads', 'Anticipate'], ['where', 'Where this goes']]) {
      for (const how of ['address', 'click']) {
        if (how === 'address') await page.goto(`${base}#${id}`);
        else { await page.goto(base); await page.locator('.acts__link', { hasText: words }).click(); }
        await page.waitForTimeout(2500);
        const from = await page.locator(`#${id}`).evaluate((part) => Math.round(part.getBoundingClientRect().top));
        if (from < 0 || from > 120) say(`${words} by ${how} lands ${from} px from the top`);
      }
    }
    if ((await page.locator('.acts__link[aria-current]').count()) !== 1) say('the line of the three parts does not say where the reader is');
  } catch (e) {
    say(e.message.split('\n')[0]);
    await shot('failed').catch(() => {});
  }
  await page.close();
}
// The walk: the served page with its two hidden tables opened, then each made-up page, through every width; and the rules of the words on each.
if (!process.env.ONLY || process.env.ONLY === 'walk') {
  const repo = process.env.REPO || fileURLToPath(new URL('../..', import.meta.url));
  const folder = mkdtempSync(join(tmpdir(), 'made-up-'));
  const made = execFileSync(process.env.PYTHON || 'python3', [join(repo, 'tests/made_up_second_run.py'), folder, 'words'], { encoding: 'utf8' }).trim().split('\n').map(dirname);
  for (const [n, root] of [undefined, ...made].entries()) {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, reducedMotion: 'reduce' });
    const name = root ? `made-up page ${n}` : 'the page';
    const say = (words) => wrong.push(`walk, ${name}: ${words}`);
    // A made-up page is read from its folder: no server, and still no network.
    const from = root ? 'http://made-up.test/' : base;
    await page.route('**/*', (route) => {
      const url = route.request().url();
      if (url.startsWith('data:') || (!root && url.startsWith(base))) return route.continue();
      const path = root && url.startsWith(from) && join(root, new URL(url).pathname === '/' ? 'index.html' : new URL(url).pathname);
      if (path && existsSync(path)) return route.fulfill({ path });
      say(`asked for ${url}`);
      return route.abort();
    });
    page.on('pageerror', (e) => say(`error: ${e.message}`));
    try {
      await page.goto(from);
      await page.waitForFunction(() => window.topausWatch && document.querySelector('#scene-lanes svg'));
      if ((await page.locator('#in-time').count()) !== 1) say('its result is not on the page');
      if (!root) {
        await page.locator('#scene-choices button').first().click();
        await page.locator('#cost-table tbody tr').first().waitFor({ timeout: 30000 });
        const model = await page.evaluate(async () => {
          const { cases } = await (await fetch('data/index.json')).json();
          const found = cases.find((c) => c.by.some((by) => by.name.endsWith('-graded')));
          return { company: found.id, by: found.by.find((by) => by.name.endsWith('-graded')).name };
        });
        await listed(page);
        await page.locator('#company').selectOption(model.company);
        await page.locator('#by').selectOption(model.by);
        const any = page.locator('#stage-any');
        await any.locator('[data-role="play"]').click();
        await any.locator('[data-role="ask"]').waitFor({ timeout: 20000 });
        await any.locator('[data-role="options"] button').first().click();
        await any.locator('[data-role="numbers"] summary').click();
        await any.locator('[data-role="table"] tbody tr').first().waitFor();
      }
      rules(await page.evaluate(gathered)).forEach(say);
      for (const width of WIDTHS) {
        await page.setViewportSize({ width, height: 900 });
        await page.waitForTimeout(250);
        for (const look of [tables, broken]) [...new Set(await page.evaluate(look))].slice(0, 5).forEach((fault) => say(`${width} px: ${fault}`));
        if (await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth)) say(`${width} px: the page scrolls sideways`);
        if (root && [320, 768, 1024, 1440].includes(width)) await page.locator('#in-time').screenshot({ path: `${out}/walk-${n}-${width}.png` });
      }
    } catch (e) {
      say(e.message.split('\n')[0]);
    }
    await page.close();
  }
  rmSync(folder, { recursive: true });
}
// Scripts off: the steps, what each adviser says on the day of the question, what was true and the result are all read.
if (!process.env.ONLY || process.env.ONLY === 'plain') {
  const context = await browser.newContext({ viewport: { width: 375, height: 812 }, javaScriptEnabled: false });
  const page = await context.newPage();
  const say = (words) => wrong.push(`plain: ${words}`);
  try {
    await page.goto(base);
    if (await page.locator('.js-only:visible').count()) say('a control that needs scripts is offered without them');
    if (!(await page.locator('.watch__step:visible').count())) say('the opening has no words without scripts');
    if ((await page.locator('#scene .c-definitions__row:visible').count()) < 2) say('the advisers say nothing without scripts');
    if (!(await page.locator('#scene table.c-table tbody tr:visible').count())) say('what was true is not told without scripts');
    if ((await page.locator('.reader:visible').count()) < 2 || !(await page.locator('.reader .sq').count())) say('the result is not shown without scripts');
    if (await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth).catch(() => false)) say('the page scrolls sideways');
    await page.screenshot({ path: `${out}/plain-page.png`, fullPage: true });
  } catch (e) {
    say(e.message.split('\n')[0]);
  }
  await context.close();
}
await browser.close();
console.log(wrong.length ? wrong.join('\n') : 'site: the scroll is an exact clock, the scene takes each choice and tells the truth, and every part is drawn, with the network refused');
process.exit(wrong.length ? 1 : 0);
