// What must hold between the words of the result, read from the page itself. The browser check reads them from the page it has open
// (`gathered`); the Python tests read the same fields from the built page and send them here, so that no rule waits for a browser:
//   node tests/browser/page-rules.mjs < fields.json        prints the list of what is wrong, as JSON
import { fileURLToPath } from 'node:url';

// Runs inside the page. Nothing here judges: it only reads.
export const gathered = () => {
  const text = (node) => (node ? node.textContent : '');
  const rows = (id) => [...document.querySelectorAll(`#${id} tbody tr`)].map((row) => [...row.children].map(text));
  const range = document.createRange();
  range.setStartBefore(document.getElementById('result-title'));
  range.setEndBefore(document.getElementById('practice-title'));
  return {
    inTime: rows('in-time'),
    beforeEnd: rows('before-end'),
    toldMore: rows('told-more'),
    trained: rows('with-trained'),
    pairs: rows('model-pairs'),
    twoParts: rows('two-parts'),
    order: [...document.querySelectorAll('#result .c-figure')].map((figure) => figure.id),
    closed: range.toString(),
    money: [...document.querySelectorAll('#result p, #result figcaption')].filter((node) => !node.querySelector('p')).map((node) => [text(node), text(node.closest('.c-figure') || node)]),
    result: text(document.getElementById('result')),
    body: document.body.innerText,
  };
};

const ends = (range) => (range.match(/[+−]?\d+/g) || []).map((n) => Number(n.replace('−', '-')));
// The side a printed range is on: 1 above zero, -1 below, 0 when it holds zero. An end printed as 0 was rounded, and settles nothing.
const side = (range) => {
  const [low, high] = ends(range);
  return low > 0 ? 1 : high < 0 ? -1 : low < 0 && high > 0 ? 0 : undefined;
};

// Each word on a model beside a program, against the range of its own row: the last cell and the one before it.
function against(rows) {
  return rows.flatMap((row) => {
    const [said, range] = [row[row.length - 1], row[row.length - 2]];
    const word = /^More than/.test(said) ? 1 : /^Fewer than/.test(said) ? -1 : /^Cannot be told apart/.test(said) ? 0 : undefined;
    return word === undefined || (side(range) !== undefined && word !== side(range)) ? [`${row[0]}: "${said}" beside the range ${range}`] : [];
  });
}

// A sentence about money shows its figure, in its own words or in the figure it belongs to, or that figure says plainly that none is given; never both.
function money(sentences) {
  return sentences.filter(([words]) => /\b(price|cost)s?\b/i.test(words)).flatMap(([words, figure]) => {
    const [shown, none] = [/\$\d/.test(figure), /\bno cost in dollars is given\b/i.test(figure)];
    if (shown && none) return [`the result says that no dollar figure is given, beside one: "${words.slice(0, 80)}"`];
    return shown || none ? [] : [`the result speaks of money without a dollar figure: "${words.slice(0, 80)}"`];
  });
}

const ORDER = ['the-companies', 'told-sides', 'same-companies', 'in-time', 'before-end', 'told-more', 'with-trained', 'two-parts', 'without-facts', 'model-pairs', 'kinds-first', 'kinds-second', 'first-look', 'readers-figure'];

export function rules(page) {
  const wrong = [...against(page.inTime), ...against(page.beforeEnd), ...against(page.toldMore), ...against(page.trained), ...money(page.money)];
  if ([page.inTime, page.beforeEnd, page.toldMore].some((rows) => rows.length < 6)) wrong.push('a model of the result is not on the page');
  // The trained program's table stands once that program has read the closed companies.
  // So do the two figures of the third run, once it is read.
  const stands = (id) => (id === 'with-trained' ? page.trained.length : id === 'two-parts' || id === 'without-facts' ? page.twoParts.length : true);
  if (page.order.join() !== ORDER.filter(stands).join()) wrong.push('the figures of the result do not stand in their order');
  if (!page.pairs.length || !page.pairs.every((row) => / against /.test(row[0]) && /^\d+ and \d+, of \d+$/.test(row[6]))) wrong.push('the models two by two are not told with their false alarms');
  if (/\bday \d|Company \d/.test(page.closed)) wrong.push('the result of the closed companies names a day or a company');
  // The middle company is said with what it is, where its figures stand; the run's own limit is said where the numbers are called development numbers.
  if (/middle company/.test(page.body) && !/half of them took more, half took less/.test(page.body)) wrong.push('the middle company is named and never explained');
  if (!/a model was stopped after \d+\sturns, a turn being one message from the model/.test(page.result)) wrong.push('the result does not say what the practice runs allowed');
  // No word of the benchmark's own jargon on the page.
  const jargon = page.body.match(/\b(struck|twin|sealed|readable day|readable|records could show|records can show|could not show it yet|at the clock|limit of turns|from a cache|another draw of companies|held out|fitted on)\b/i);
  if (jargon) wrong.push(`the page says "${jargon[0]}"`);
  return wrong;
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  let sent = '';
  for await (const part of process.stdin) sent += part;
  console.log(JSON.stringify(rules(JSON.parse(sent))));
}
