// The badge renderer, in one file a repository can copy.
//
// SPEC.md's `## Badges` states the format: `docs/platforms.json` is the machine-readable
// column of a README table, seven states carry seven colors, and the count is `3/5` and
// never a percentage. This module is that format as code - the pure forms first, then the
// `main` a CI job runs - and it stays in one file with node's built-ins behind it, because
// the trees it renders for have no checkout of this one. `src/badge.js` re-exports it rather
// than keeping a second renderer beside it.
//
// Deterministic bytes are the contract, not a nicety: an image is committed beside the count
// it shows, so a run that rewrites the same badge is a diff that says nothing, and a
// `--check` that cannot tell stale from fresh is a check that cannot fail.

import { existsSync, mkdirSync, readdirSync, readFileSync, realpathSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

/** The shields color each state reads as, in the order SPEC's table lists them. */
export const STATE_COLORS = {
  planned: 'lightgrey',
  building: 'orange',
  beta: 'yellow',
  live: 'brightgreen',
  deprecated: 'red',
  paused: 'blue',
  archived: 'darkgrey',
};

/** The seven states, and only these: a word outside the table is a badge that lies. */
export const STATES = Object.keys(STATE_COLORS);

/** The hex each shields name fills with, so the committed file needs no service. */
export const COLORS = {
  lightgrey: '#9f9f9f',
  orange: '#fe7d37',
  yellow: '#dfb317',
  brightgreen: '#4c1',
  red: '#e05d44',
  blue: '#007ec6',
  darkgrey: '#555',
};

// Verdana at 11 px, in px per character, over printable ASCII. The table is the geometry: a
// width guessed from character count is a badge whose halves do not meet its text, and the
// one look this programme allows (shields' flat-square) is measured, not estimated.
const WIDTH = {
  ' ': 4, '!': 5, '"': 6, '#': 9, $: 7, '%': 11, '&': 9, "'": 3, '(': 5, ')': 5, '*': 7, '+': 9,
  ',': 4, '-': 5, '.': 4, '/': 6, '0': 7, '1': 7, '2': 7, '3': 7, '4': 7, '5': 7, '6': 7, '7': 7,
  '8': 7, '9': 7, ':': 4, ';': 4, '<': 9, '=': 9, '>': 9, '?': 7, '@': 12, A: 9, B: 8, C: 8,
  D: 9, E: 7, F: 7, G: 9, H: 9, I: 4, J: 5, K: 8, L: 7, M: 10, N: 9, O: 9, P: 7, Q: 9, R: 8,
  S: 7, T: 7, U: 9, V: 9, W: 12, X: 8, Y: 7, Z: 7, '[': 5, '\\': 6, ']': 5, '^': 9, _: 7, '`': 5,
  a: 7, b: 7, c: 6, d: 7, e: 7, f: 4, g: 7, h: 7, i: 3, j: 4, k: 7, l: 3, m: 11, n: 7, o: 7, p: 8,
  q: 7, r: 5, s: 6, t: 4, u: 7, v: 7, w: 9, x: 7, y: 7, z: 7, '{': 6, '|': 3, '}': 6, '~': 9,
};

/** An id SPEC has: the image's name, lowercase and without spaces. */
const PLATFORM_ID = /^[a-z0-9][a-z0-9._-]*$/;

/** The count badge's own file, which no platform may claim. */
export const PROGRESS_ID = 'progress';

/** A shields color name for a state, or '' for a word outside the seven. */
export function colorOf(state) {
  return STATE_COLORS[state] ?? '';
}

/** The hex for a shields name, or '' - the one lookup the SVG and the endpoint share. */
export function hexOf(color) {
  return COLORS[color] ?? '';
}

/**
 * `3/5`, never `60%`: the denominator is the claim, and a tree that finished two of three
 * must not read like one that finished forty of sixty.
 */
export function progressText(progress) {
  const closed = whole(progress?.closed, 'closed');
  const total = whole(progress?.total, 'total');
  if (closed > total) {
    throw new TypeError(`progress.closed (${closed}) is more than progress.total (${total})`);
  }
  return `${closed}/${total}`;
}

/**
 * The one color a badge derives: nothing closed is the empty grey, everything closed is the
 * green, and the space between is the working orange. SPEC states the rule; this is it.
 */
export function progressColor(progress) {
  const closed = whole(progress?.closed, 'closed');
  const total = whole(progress?.total, 'total');
  if (closed > total) {
    throw new TypeError(`progress.closed (${closed}) is more than progress.total (${total})`);
  }
  if (closed === 0) return 'lightgrey';
  return closed === total ? 'brightgreen' : 'orange';
}

/** A whole, non-negative count, or a refusal naming the field. */
function whole(value, field) {
  if (!Number.isInteger(value) || value < 0) {
    throw new TypeError(`progress.${field} must be a whole number, not ${JSON.stringify(value)}`);
  }
  return value;
}

/** The text's width at 11 px Verdana, or a refusal for a character with no measurement. */
export function measure(text) {
  if (typeof text !== 'string' || text === '') {
    throw new TypeError(`measured text must be a non-empty string, not ${JSON.stringify(text)}`);
  }
  let total = 0;
  for (const ch of text) {
    const unit = WIDTH[ch];
    if (unit === undefined) {
      const at = ch.codePointAt(0).toString(16).toUpperCase().padStart(4, '0');
      throw new TypeError(`no width for U+${at}: a badge is printable ASCII`);
    }
    total += unit;
  }
  return total;
}

/** `&`, `<`, `>` and `"` as entities: a label is a claim, never markup. */
function escapeXml(text) {
  const map = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' };
  return text.replace(/[&<>"]/g, (ch) => map[ch]);
}

/** A number as SVG spells it: `63`, `31.5` - never `63.0` and never a float's tail. */
function px(number) {
  return String(Number(number.toFixed(1)));
}

/**
 * The flat-square badge SPEC names: 20 px tall, Verdana 11 px, a grey left half and a
 * colored right half, no radius because the square corner is the look.
 *
 * The bytes are a function of the badge and nothing else - no date, no host, no locale -
 * so the same entry renders the same file in CI and on this machine.
 */
export function svgOf(badge) {
  const fill = hexOf(badge?.color);
  if (fill === '') {
    throw new TypeError(`not a shields color: ${JSON.stringify(badge?.color)}`);
  }
  const left = measure(badge.label) + 10;
  const right = measure(badge.message) + 10;
  const aria = `${badge.label}: ${badge.message}`;
  return (
    [
      `<svg xmlns="http://www.w3.org/2000/svg" width="${px(left + right)}" height="20" role="img" aria-label="${escapeXml(aria)}">`,
      `  <title>${escapeXml(aria)}</title>`,
      `  <rect width="${px(left)}" height="20" fill="#555"/>`,
      `  <rect x="${px(left)}" width="${px(right)}" height="20" fill="${fill}"/>`,
      '  <g fill="#fff" text-anchor="middle" font-family="Verdana,Geneva,DejaVu Sans,sans-serif" font-size="11">',
      `    <text x="${px(left / 2)}" y="14">${escapeXml(badge.label)}</text>`,
      `    <text x="${px(left + right / 2)}" y="14">${escapeXml(badge.message)}</text>`,
      '  </g>',
      '</svg>',
      '',
    ].join('\n')
  );
}

/** The four fields a shields endpoint answers with, and the color name rather than the hex. */
export function endpointOf(badge) {
  if (hexOf(badge?.color) === '') {
    throw new TypeError(`not a shields color: ${JSON.stringify(badge?.color)}`);
  }
  return { schemaVersion: 1, label: badge.label, message: badge.message, color: badge.color };
}

/** One platform's badge, from its entry: the two halves are copied, never derived. */
export function platformBadge(platform) {
  const state = platform?.state;
  if (colorOf(state) === '') {
    throw new TypeError(`${JSON.stringify(platform?.id)}: not one of the seven states: ${JSON.stringify(state)}`);
  }
  return { label: platform.name, message: state, color: colorOf(state) };
}

/** The count badge: the word `progress`, the fold, and the one derived color. */
export function progressBadge(progress) {
  return { label: 'progress', message: progressText(progress), color: progressColor(progress) };
}

/**
 * Every image `docs/platforms.json` asks for, as `{ id, file, text }`, in file order.
 *
 * The refusals are the format: an id that is not lowercase, a duplicate, a platform named
 * `progress`, a state outside the seven, a count that is not whole. Each one is a stopped
 * run rather than a guessed image, because a badge a person trusts must not be invented.
 */
export function badgesOf(data) {
  const progress = data?.progress;
  if (progress === null || typeof progress !== 'object') {
    throw new TypeError('the entry needs a `progress` object with `closed` and `total`');
  }
  const platforms = data?.platforms;
  if (!Array.isArray(platforms)) {
    throw new TypeError('the entry needs a `platforms` array');
  }
  const seen = new Set();
  const wanted = [];
  for (const platform of platforms) {
    const id = platform?.id;
    if (typeof id !== 'string' || !PLATFORM_ID.test(id)) {
      throw new TypeError(`not a platform id: ${JSON.stringify(id)} (lowercase, no spaces)`);
    }
    if (id === PROGRESS_ID) {
      throw new TypeError(`\`${PROGRESS_ID}\` is the count badge's own file, so no platform may claim it`);
    }
    if (seen.has(id)) throw new TypeError(`two platforms share the id ${JSON.stringify(id)}`);
    seen.add(id);
    wanted.push({ id, file: `docs/badges/${id}.svg`, text: svgOf(platformBadge(platform)) });
  }
  wanted.push({ id: PROGRESS_ID, file: `docs/badges/${PROGRESS_ID}.svg`, text: svgOf(progressBadge(progress)) });
  return wanted;
}

/**
 * What one run would do, as `{ code, lines }`: 0 when every image is there and current, 1
 * when `--check` found one stale, missing or orphaned, 2 when the entry cannot be read.
 *
 * A write is skipped when the bytes already match, so a committed badge does not churn, and
 * `--check` is the same comparison without the write - one rule, two exits.
 */
export function render(root, { check = false } = {}) {
  const entry = path.join(root, 'docs', 'platforms.json');
  let data;
  try {
    data = JSON.parse(readFileSync(entry, 'utf8'));
  } catch (error) {
    return { code: 2, lines: [`cannot read ${entry}: ${error.code ?? error.message}`] };
  }
  let wanted;
  try {
    wanted = badgesOf(data);
  } catch (error) {
    return { code: 2, lines: [`${entry}: ${error.message}`] };
  }

  const lines = [];
  const findings = [];
  for (const item of wanted) {
    const full = path.join(root, ...item.file.split('/'));
    const before = existsSync(full) ? readFileSync(full, 'utf8') : '';
    if (before === item.text) {
      lines.push(`keep  ${item.file}`);
      continue;
    }
    if (check) {
      findings.push(`${before === '' ? 'missing' : 'stale'} ${item.file}`);
      continue;
    }
    mkdirSync(path.dirname(full), { recursive: true });
    writeFileSync(full, item.text, 'utf8');
    lines.push(`${before === '' ? 'write' : 'update'} ${item.file}`);
  }

  if (check) {
    for (const orphan of orphans(root, wanted)) findings.push(`orphan ${orphan}`);
    if (findings.length === 0) return { code: 0, lines: [`ok   ${wanted.length} badge(s) current`] };
    const tail = ['', `${findings.length} finding(s): run the renderer, then commit the images`];
    return { code: 1, lines: [...findings, ...tail] };
  }
  const changed = lines.filter((line) => !line.startsWith('keep')).length;
  return { code: 0, lines: [...lines, '', `${wanted.length} badge(s), ${changed} written`] };
}

/** A committed image with no entry behind it: a claim about a platform that no longer exists. */
function orphans(root, wanted) {
  const dir = path.join(root, 'docs', 'badges');
  let entries = [];
  try {
    entries = readdirSync(dir);
  } catch {
    return [];
  }
  const known = new Set(wanted.map((item) => path.basename(item.file)));
  return entries
    .filter((name) => name.endsWith('.svg') && !known.has(name))
    .sort()
    .map((name) => `docs/badges/${name}`);
}

/** The one screen this file prints. */
const USAGE = [
  'badges  render docs/platforms.json into docs/badges/<id>.svg',
  '',
  '  node scripts/badges.mjs            write every image the entry asks for',
  '  node scripts/badges.mjs --check    exit 1 when one is stale, missing or orphaned',
];

/**
 * The entry point a CI job runs. `--check` is the only flag that changes the exit, because
 * it is the only one that decides something: 0 current, 1 stale, 2 the entry cannot be read.
 */
export function main(argv = [], { stdout = () => {}, stderr = () => {} } = {}, root = process.cwd()) {
  let check = false;
  for (const arg of argv) {
    if (arg === '--check') check = true;
    else if (arg === '--help' || arg === '-h') {
      for (const line of USAGE) stdout(line);
      return 0;
    } else {
      stderr(`badges: not a flag: ${arg}`);
      return 2;
    }
  }
  const result = render(root, { check });
  const out = result.code === 2 ? stderr : stdout;
  for (const line of result.lines) out(line);
  return result.code;
}

/** This file's own path, resolved: a copied file is invoked from a path this module cannot guess. */
function isEntry(file) {
  if (typeof file !== 'string' || file === '') return false;
  try {
    const here = pathToFileURL(realpathSync(fileURLToPath(import.meta.url))).href;
    return pathToFileURL(realpathSync(file)).href === here;
  } catch {
    return false;
  }
}

if (isEntry(process.argv[1])) {
  process.exit(
    main(process.argv.slice(2), {
      stdout: (line) => process.stdout.write(`${line}\n`),
      stderr: (line) => process.stderr.write(`${line}\n`),
    }),
  );
}
