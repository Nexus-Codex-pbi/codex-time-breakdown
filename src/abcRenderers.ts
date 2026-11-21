"use strict";

// ABC Classification renderers (#1140, ported from pbiProgressBarCard fb3b3d8): A Split Share Bars, B Class-Marked Rows,
// C Class Rows, Twin Bars. Plain DOM construction (no innerHTML). Every renderer
// reads the ONE classified model; B additionally reads the fold view. Interaction
// (selection, tooltip, context menu, keyboard) is wired by the visual through
// AbcHost.bindMark, so listeners go through the visual's own disposal path.
// The body is in the document when a renderer runs, so layout may be measured.

import { AbcClass, AbcClassAggregate, AbcModel, AbcViewRow, ABC_CLASSES } from "./abc";
import { cutLabelText, exactText, multipleText, shareText } from "./numberText";

type OkModel = Extract<AbcModel, { status: "ok" }>;

export interface AbcClassColours {
    fill: string;
    ink: string;
    outline: string;
    /** High contrast: background-image hatch for class B (non-colour cue). */
    pattern?: string;
}

export interface AbcPalette {
    ink: string;
    muted: string;
    track: string;
    /** Opaque fill for the running share before a row (null: no prior fill, high contrast). */
    prior: string | null;
    rule: string;
    accent: string;
    hc: boolean;
    /** Background behind text that sits on a hatched fill (HC only). */
    hcBg: string;
    cls: Record<AbcClass, AbcClassColours>;
    fontSize: number;
}

export interface AbcMark {
    kind: "class" | "fold" | "item";
    cls: AbcClass;
    /** Category name, fold name, or the class name for a class mark. */
    name: string;
    /** Original category indexes of every member (one for an item). */
    members: number[];
    label: string;
    tooltip: Array<[string, string]>;
}

export interface AbcHost {
    t(key: string, ...args: Array<string | number>): string;
    /** A value total in the model format (null = not representable). */
    value(v: number | null): string;
    /** A legend amount: the value with the explicit unit, else the measure name. */
    amount(v: number | null): string;
    count(n: number): string;
    /** focusable false: a pointer-only duplicate (no tab stop, hidden from assistive tech). */
    bindMark(el: HTMLElement, mark: AbcMark, focusable?: boolean): void;
    /** Tooltip lines shared by every class mark (figures, then rule and data completeness). */
    classTooltip(agg: AbcClassAggregate): Array<[string, string]>;
    /** The rule and data-completeness lines every mark's tooltip ends with. */
    contextTooltip(): Array<[string, string]>;
    /** CSS subgrid support (Class-Marked Rows aligns every track through it). */
    subgrid: boolean;
}

/** The space the body may use (px). */
export interface AbcBox {
    width: number;
    height: number;
    /** Review F2: chrome shed so the body fits without scrolling, in a stated order per style
     *  (0 = everything). Split: 1 legend detail lines, 2 the legend (the items bar segments
     *  become the class tab stops), 3 the bar totals, 4 labels too small for their segment move
     *  from leaders under the bar to the bar's head line (chip + share, in class order). Rows: 1 the Running column (the item rows
     *  the author set are kept; a longer list scrolls). Twin: 1 the footer, 2 the range text, 3 the column header,
     *  4 the class title line (the chip's letter names the class), 5 the two share labels join
     *  on one line under both tracks.
     *  Fix round 4, the height-driven levels past the chrome (the visual hides the "Ranked by"
     *  caption first; Rows lowers its item rows to fit before level 2):
     *  Split: 5 the second bar's head line (title and its share labels), 6 one bar (the share of
     *  value; its segments become the class tab stops), 7 that bar's head line.
     *  Rows: 2 the scale header (cut-off ticks, column headings and the dashed guides), 3 tight rows,
     *  4 the tracks (chip, name and share on one line; names no longer stack).
     *  Fix round 6 (review 6 F2), the width-driven Rows levels: the visual moves Rows to level 4 (no tracks)
     *  whenever the body is wider than its box at a lighter level, and to 5 (ABC_ROWS_FIGURELESS: chip and
     *  name, the Share column dropped) when level 4 is still too wide. Never reached by height.
     *  Twin: 6 one line per class (chip, value track, multiple), 7 a one-line summary (chip and
     *  share of value per class).
     *  Every figure shed stays in the tooltips and accessible names; every class (and in Rows
     *  every category, through its row or its "N more" fold) stays a mark the keyboard reaches. */
    shed?: number;
}

/** The last chrome level of each style's ladder (review F2); levels above it shed data by height. */
export const ABC_CHROME_SHED: Record<string, number> = { split: 4, rows: 1, twin: 5 };
/** Highest shed level each style defines (see AbcBox.shed). */
export const ABC_MAX_SHED: Record<string, number> = { split: 7, rows: 4, twin: 7 };
/** Rows: the level without tracks (chip, name, share), the first a too-wide body moves to (fix round 6). */
export const ABC_ROWS_BARE = 4;
/** Rows: past every height level, reached only by width: chip and name; the Share figure stays in the tooltip and
 *  the accessible name (fix round 6, review 6 F2: every piece of text is whole or absent). */
export const ABC_ROWS_FIGURELESS = 5;
/** Twin: past its last height level (7, the one-line summary), reached only by width: the summary's chips without
 *  their share figures, which stay in each class mark's tooltip and accessible name (fix round 7, review 7 F6: at
 *  90x60 beside a scrollbar "93.2%" was cut at the clip edge). */
export const ABC_TWIN_FIGURELESS = 8;

// ─── formatting ─────────────────────────────────────────────────────

/** Share as a percentage with one decimal that never rounds a partial share to 100% or a non-zero share to 0%.
 *  Fix round 5 (item 2): a share that would read 0.0 or 100.0 reads as the bound it is ("<0.1%", ">99.9%"), never
 *  as a measured 0.1 or 99.9.
 *  Fix round 7 (review 7 F4): `positive` says the share stands for a positive amount (value / max can underflow to 0),
 *  `partial` that a positive amount lies outside it (a share of 1 is then not the whole). */
export function pct(share: number, positive = false, partial = false): string {
    // fix round 8 (T2): every figure, the bounds' too, through the shared formatter (numberText)
    if (!(share > 0)) return positive ? BELOW_TENTH() : shareText(0, 0);
    if (share >= 1) return partial ? ABOVE_LAST_TENTH() : shareText(1, 0);
    const text = shareText(share);
    if (text === shareText(1)) return ABOVE_LAST_TENTH();
    if (text === shareText(0)) return BELOW_TENTH();
    return text;
}

/** The bounds "<0.1%" and ">99.9%", printed by the shared formatter like every other figure. */
const BELOW_TENTH = (): string => `<${shareText(0.001)}`;
const ABOVE_LAST_TENTH = (): string => `>${shareText(0.999)}`;

/** A SET of shares that make up one whole (the three classes of one bar, the rows of one view)
 *  as one-decimal percentages (review F5: rounding each share alone showed 36.4 + 36.4 + 27.3 = 100.1).
 *  Largest remainder in tenths of a percent: every share takes its floor, then the tenths still missing go to the
 *  largest remainders; equal remainders go to the EARLIER share (class A before B before C, a higher ranked row
 *  before a lower one). Ordinary sets total exactly 100.0.
 *  Fix round 5 (item 2): truthful bounds beat an exact displayed sum. A non-zero share under half a tenth (it would
 *  read 0.0) reads "<0.1%" and takes no tenth, from the remainders or from a donor (it used to be handed 0.1 taken
 *  from the largest share, so Main=1000000 / Tail=1 read 99.9% and 0.1%, true 99.9999% and 0.0001%); a partial
 *  share that reaches 100.0 reads ">99.9%". Geometry never reads these: bars and tracks keep the exact shares.
 *  Fix round 7 (review 7 F3): when any share of the set reads as the bound "<0.1%", the exact figures beside it
 *  share 999 tenths, not 1000 (800000 / 199999 / 1 read 80.0%, 20.0%, <0.1%: already the whole before a positive
 *  tail; now 80.0%, 19.9%, <0.1%). A share that the hand-out leaves at zero tenths joins the bounds and the hand-out
 *  runs again; a share that would still read 100.0 or more beside a bound reads ">99.9%".
 *  Fix round 7 (review 7 F4): `positive[i]` marks a share that stands for a positive amount even where it underflowed
 *  to 0 (1e-100 beside 1e300): it reads "<0.1%", never "0%". */
export function pctSet(shares: number[], positive?: boolean[]): string[] {
    const clean = shares.map(s => (s > 0 && Number.isFinite(s) ? s : 0));
    const pos = clean.map((s, i) => s > 0 || !!(positive && positive[i]));
    const sum = clean.reduce((a, b) => a + b, 0);
    if (!(sum > 0)) return clean.map((s, i) => (pos[i] ? BELOW_TENTH() : shareText(0, 0)));
    const raw = clean.map(s => (s / sum) * 1000);
    // a positive share under half a tenth (or underflowed to 0): the bound "<0.1%", never handed a tenth
    const bound = raw.map((r, i) => pos[i] && r < 0.5);
    let units: number[] = [];
    for (;;) {
        const budget = bound.some(b => b) ? 999 : 1000;
        units = raw.map((r, i) => (bound[i] ? 0 : Math.min(budget, Math.floor(r))));
        let missing = budget - units.reduce((a, b) => a + b, 0);
        // remainders equal to 1e-9 tie (the earlier share wins): float noise decided 7997 / 1997 / 6 for the second
        // share (199.7 - 199 > 799.7 - 799 in doubles), against the exact oracle (fix5 K02)
        const rem = (i: number): number => raw[i] - Math.floor(raw[i]);
        const order = raw.map((r, i) => i).filter(i => !bound[i])
            .sort((a, b) => (Math.abs(rem(b) - rem(a)) > 1e-9 ? rem(b) - rem(a) : a - b));
        for (let k = 0; missing > 0 && k < order.length; k++, missing--) units[order[k]]++;
        // fix round 6 (review 6 F1): a share of half to one tenth that lost the hand-out floors to 0 units; it reads as
        // the bound, never "0.0%" (round 7: and the others then share 999 tenths)
        const lost = units.map((u, i) => !bound[i] && pos[i] && u === 0);
        if (!lost.some(x => x)) break;
        lost.forEach((x, i) => { if (x) bound[i] = true; });
    }
    const anyBound = bound.some(b => b);
    return units.map((u, i) => {
        if (!pos[i]) return shareText(0, 0);
        if (bound[i]) return BELOW_TENTH();
        const others = pos.some((p, j) => j !== i && p);
        if (u >= 1000 || (anyBound && raw[i] >= 999.5)) return others ? ABOVE_LAST_TENTH() : shareText(1, 0);
        return shareText(u / 1000);
    });
}

/** The class percentages of a classified model, one largest-remainder set per measure. */
export function classShareTexts(model: OkModel): { item: Record<AbcClass, string>; value: Record<AbcClass, string> } {
    const items = pctSet(ABC_CLASSES.map(c => model.classes[c].itemShare));
    // fix round 7 (review 7 F4): a class holding a positive amount never reads 0% (its share may have underflowed)
    const values = pctSet(ABC_CLASSES.map(c => model.classes[c].valueShare), ABC_CLASSES.map(c => model.classes[c].positive));
    const item = {} as Record<AbcClass, string>, value = {} as Record<AbcClass, string>;
    ABC_CLASSES.forEach((c, i) => { item[c] = items[i]; value[c] = values[i]; });
    return { item, value };
}

/** Concentration multiple: share of value / share of items. A non-zero multiple under 0.005 reads "<0.01×".
 *  Fix round 7 (review 7 F4): `positive` says the class holds a positive amount, so a multiple that underflowed to 0
 *  is still the bound. */
export function multiple(r: number | null, unavailable: string, positive = false): string {
    if (r === null || !Number.isFinite(r)) return unavailable;
    const text = multipleText(r, r < 1 ? 2 : 1);
    // fix round 6 (review 6 F3): a non-zero multiple that rounds to 0.00 reads as the bound, never "0.00×"
    if ((r > 0 || positive) && text === multipleText(0, 2)) return `<${multipleText(0.01, 2)}`;
    return text;
}

/** A cutoff exactly as configured, for rule text (tooltip, accessible description): the
 *  shortest representation that round-trips (String(v): 99.99999999999999 stays itself, never
 *  100). Below 1e-6 JavaScript writes an exponent; a plain decimal is used only when it still
 *  round-trips, otherwise the exponent form (1e-21), so a non-zero cutoff never reads as 0. */
export function cutExact(v: number): string {
    // fix round 8 (T2): the shared formatter prints it (numberText.exactText); the exponent form reads 1E-21
    return exactText(v);
}

/** An ON-CHART cutoff label (percent, 0 < v < 100) with at most one decimal, never shown as
 *  0 or 100. Rule text uses cutExact: a rounded cutoff there would misstate the rule. */
export function cutText(v: number): string {
    const rounded = Math.round(v * 10) / 10;
    return cutLabelText(rounded <= 0 ? 0.1 : rounded >= 100 ? 99.9 : rounded);
}

const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v));

// ─── DOM helpers ────────────────────────────────────────────────────

function el(tag: string, className: string, parent?: HTMLElement, text?: string): HTMLElement {
    const node = document.createElement(tag);
    node.className = className;
    if (text !== undefined) node.textContent = text;
    if (parent) parent.appendChild(node);
    return node;
}

function paintClass(node: HTMLElement, colours: AbcClassColours, hc: boolean): void {
    node.style.backgroundColor = colours.fill;
    if (colours.pattern) node.style.backgroundImage = colours.pattern;
    node.style.boxShadow = `inset 0 0 0 ${hc ? 2 : 1}px ${colours.outline}`;
}

/** Square class chip carrying the class letter: the non-colour cue. On a hatched
 *  (high contrast B) chip the letter sits on an opaque plate inside a 3px hatch frame. */
function chip(parent: HTMLElement, cls: AbcClass, p: AbcPalette, requested: number): HTMLElement {
    // High contrast: the hatched chip needs room for its frame and a legible plate,
    // and every chip matches it.
    const size = p.hc ? Math.max(20, requested) : requested;
    const c = el("span", "tb-abc-chip", parent);
    c.style.width = `${size}px`;
    c.style.height = `${size}px`;
    c.style.fontSize = `${Math.max(9, Math.round(size * 0.62))}px`;
    paintClass(c, p.cls[cls], p.hc);
    const letter = el("span", "tb-abc-chip-letter", c, cls);
    letter.style.color = p.cls[cls].ink;
    if (p.cls[cls].pattern) {
        c.classList.add("tb-abc-chip-hatched");
        letter.style.backgroundColor = p.hcBg;
        c.style.fontSize = `${Math.max(9, Math.round((size - 6) * 0.72))}px`;
    }
    c.setAttribute("aria-hidden", "true");
    return c;
}

function sizeText(node: HTMLElement, px: number, weight = 400, colour?: string): void {
    node.style.fontSize = `${px}px`;
    node.style.fontWeight = String(weight);
    if (colour) node.style.color = colour;
}

/** "amount · share": wraps at spaces, never inside a number. */
function legendLine(parent: HTMLElement, amount: string, share: string, px: number, colour: string): void {
    const line = el("div", "tb-abc-legend-line", parent);
    sizeText(line, px, 400, colour);
    el("span", "tb-abc-amount", line, amount);
    line.appendChild(document.createTextNode(" · "));
    el("span", "tb-abc-nowrap", line, share);
}

function itemsText(host: AbcHost, n: number): string {
    return n === 1 ? host.t("Abc_Item") : host.t("Abc_Items", host.count(n));
}

function classMark(model: OkModel, cls: AbcClass, host: AbcHost): AbcMark {
    const agg = model.classes[cls];
    const name = host.t("Abc_Class", cls);
    return { kind: "class", cls, name, members: agg.members, label: name, tooltip: host.classTooltip(agg) };
}

/** Grow the layout into the card's height: apply(level) sets every height-dependent size
 *  for a level in [0, 1] (0 = the minimum layout, 1 = the caps, which are fractions of the
 *  card height); the largest level whose content still fits is kept. */
function fillLevel(root: HTMLElement, available: number, apply: (level: number) => void): void {
    apply(0);
    if (!(available > 0) || root.getBoundingClientRect().height >= available) return;
    apply(1);
    if (root.getBoundingClientRect().height <= available) return;
    let lo = 0, hi = 1;
    for (let i = 0; i < 12; i++) {
        const mid = (lo + hi) / 2;
        apply(mid);
        if (root.getBoundingClientRect().height <= available) lo = mid; else hi = mid;
    }
    apply(lo);
}

const lerp = (a: number, b: number, t: number) => a + (b - a) * t;

const rectOf = (node: HTMLElement) => node.getBoundingClientRect();

// ─── A: Split Share Bars ────────────────────────────────────────────

export function renderSplitShares(parent: HTMLElement, model: OkModel, p: AbcPalette, host: AbcHost, box: AbcBox): void {
    const root = el("div", "tb-abc-split", parent);
    const shed = box.shed || 0;
    const f = p.fontSize;
    const small = Math.max(10, f - 1);
    // The bar starts at 12% of the card (never under the label's need) and may grow to 16%.
    const barMin = Math.round(Math.max(28, f + 14, Math.min(box.height * 0.12, 72)));
    const barMax = Math.max(barMin, Math.round(box.height * 0.16));
    const barHeight = barMin;
    const texts = classShareTexts(model);
    const both: Array<[string, (a: AbcClassAggregate) => number, string, Record<AbcClass, string>]> = [
        [host.t("Abc_ShareOfItems"), a => a.itemShare, host.t("Abc_TotalSuffix", itemsText(host, model.itemCount)), texts.item],
        [host.t("Abc_ShareOfValue"), a => a.valueShare, host.t("Abc_TotalSuffix", host.value(model.valueTotal)), texts.value],
    ];
    // Fix round 4: from level 6 one bar, the share of value, is drawn (the items figures stay in
    // every class mark's tooltip and accessible name).
    const bars = shed >= 6 ? both.slice(1) : both;
    const blocks: HTMLElement[] = [];
    for (const [title, shareOf, total, shown] of bars) {
        const block = el("div", "tb-abc-split-block", root);
        // the first bar drawn carries the class tab stops once the legend is shed
        const itemsBar = blocks.length === 0;
        blocks.push(block);
        // Level 5 drops the second bar's head line; level 7 the single bar's.
        const headless = bars.length === 1 ? shed >= 7 : (shed >= 5 && !itemsBar);
        const head = headless ? null : el("div", "tb-abc-split-head", block);
        if (head) sizeText(el("span", "tb-abc-split-title", head, title), f, 600, p.ink);
        if (head && shed < 3) sizeText(el("span", "tb-abc-split-total", head, total), small, 400, p.muted);
        const bar = el("div", "tb-abc-split-bar", block);
        bar.style.height = `${barHeight}px`;
        // One tab stop per class (review F10): the legend items carry every class figure
        // (count and share of items, value and share of value, multiple), so the bar segments
        // are pointer-only duplicates and the bars are hidden from assistive technology. With
        // the legend shed (F2) the items bar's segments are the class stops instead.
        const segStops = shed >= 2 && itemsBar;
        if (!segStops) bar.setAttribute("aria-hidden", "true");
        const outside: Array<[AbcClass, string, HTMLElement]> = [];
        for (const cls of ABC_CLASSES) {
            const share = shareOf(model.classes[cls]);
            if (!(share > 0)) continue;                       // empty class: no segment, no negative width
            const seg = el("div", "tb-abc-seg", bar);
            seg.style.flexBasis = `${share * 100}%`;
            seg.style.flexGrow = "0";
            seg.style.flexShrink = "1";
            paintClass(seg, p.cls[cls], p.hc);
            const lab = el("span", "tb-abc-seg-label", seg, `${cls} ${shown[cls]}`);
            sizeText(lab, f, 700, p.cls[cls].ink);
            if (p.cls[cls].pattern) { lab.style.backgroundColor = p.hcBg; lab.style.padding = "2px 5px"; }
            host.bindMark(seg, classMark(model, cls, host), segStops);
            outside.push([cls, shown[cls], seg]);
        }
        // Measured: a label that does not fit inside its segment moves outside it.
        const out = outside.filter(([, , seg]) => {
            const lab = seg.querySelector(".tb-abc-seg-label") as HTMLElement;
            const fits = lab.getBoundingClientRect().right <= seg.getBoundingClientRect().right - 4;
            if (!fits) lab.remove();
            return !fits;
        });
        if (!head) {
            // headless bar: labels that do not fit their segment are read from the tooltip and the class marks
        } else if (out.length && shed >= 4) {
            const inline = el("span", "tb-abc-seg-outs-inline", head);
            for (const [cls, shareText] of out) {
                const callout = el("span", "tb-abc-seg-out-inline", inline);
                callout.dataset.abcClass = cls;
                chip(callout, cls, p, Math.max(12, small));
                sizeText(el("span", "", callout, shareText), small, 600, p.muted);
            }
        } else if (out.length) {
            placeOutside(block, bar, out, p, small);
        }
    }
    const legend = el("div", "tb-abc-legend", root);
    legend.style.gridTemplateColumns = `repeat(auto-fit, minmax(min(100%, ${Math.round(f * (shed >= 1 ? 6 : 8.4))}px), 1fr))`;
    if (shed >= 2) legend.remove();
    else for (const cls of ABC_CLASSES) {
        const agg = model.classes[cls];
        const item = el("div", "tb-abc-legend-item", legend);
        const head = el("div", "tb-abc-legend-head", item);
        chip(head, cls, p, Math.max(16, f + 4));
        sizeText(el("span", "tb-abc-legend-name", head, host.t("Abc_Class", cls)), f + 0.5, 700, p.ink);
        if (shed < 1) {
            legendLine(item, itemsText(host, agg.count), texts.item[cls], small, p.muted);
            legendLine(item, host.amount(agg.valueSum), texts.value[cls], small, p.muted);
        }
        host.bindMark(item, classMark(model, cls, host));
    }
    // Spare height goes into the two block gaps (up to 10% of the card each) and the bars (up to 16%).
    const gapMin = Math.round(clamp(f, 14, 22));
    const gapMax = Math.max(gapMin, box.height * 0.10);
    const barEls = Array.from(root.querySelectorAll(".tb-abc-split-bar")) as HTMLElement[];
    fillLevel(root, box.height, t => {
        root.style.gap = `${Math.round(lerp(gapMin, gapMax, t))}px`;
        barEls.forEach(b => { b.style.height = `${Math.round(lerp(barMin, barMax, t))}px`; });
    });
    // Narrow cards (TB port fix: the source scrolled by 7px at 176x456 and by 44px at 296x456
    // with long names while a tighter layout fitted): when even the minimum layout overflows,
    // give back the 12%-of-card bar allowance down to the label's own need, the block gap down
    // to 8px and the legend's 10px row gap down to 4px, only as far as needed. Only content that
    // cannot fit at those floors scrolls.
    const barFloor = Math.round(Math.max(28, f + 14));
    const gapFloor = 8;
    if (box.height > 0 && root.getBoundingClientRect().height > box.height && (barMin > barFloor || gapMin > gapFloor)) {
        squeezeLevel(root, box.height, s => {
            root.style.gap = `${Math.round(lerp(gapMin, gapFloor, s))}px`;
            legend.style.rowGap = `${Math.round(lerp(10, 4, s))}px`;
            barEls.forEach(b => { b.style.height = `${Math.round(lerp(barMin, barFloor, s))}px`; });
        });
    }
}

/** The inverse of fillLevel: the smallest squeeze s in [0, 1] (0 = minimum layout, 1 = the
 *  floors) at which `root` fits `available`; s = 1 when nothing fits. */
function squeezeLevel(root: HTMLElement, available: number, apply: (squeeze: number) => void): void {
    apply(1);
    if (root.getBoundingClientRect().height > available) return;
    let lo = 0, hi = 1;
    for (let i = 0; i < 12; i++) {
        const mid = (lo + hi) / 2;
        apply(mid);
        if (root.getBoundingClientRect().height <= available) hi = mid; else lo = mid;
    }
    apply(hi);
}

const TICK = 6;      // leader length to the first tier, px
const TICK_PAD = 7;  // callout padding above its content (the leader's lane)

/** Labels for segments too small to hold their own: each hangs from a leader at its own
 *  segment's right end, extending left under the segment (or right, when the segment sits
 *  too near the bar's start). A label that would overlap another, or whose leader would
 *  pass through one, drops a tier: one line further down, its leader longer by the line
 *  height + 2px. Labels never leave their segment's end. With at most three labels every
 *  side x tier assignment is scored (crossings, then the deepest tier, then labels moved
 *  off their preferred side) and the best kept. */
type Side = "left" | "right";
type Spot = { left: number; right: number; tickX: number; tier: number; side: Side };

function solveTiers(cands: Array<{ end: number; width: number; sides: Side[] }>): Spot[] {
    const n = cands.length;
    const options = cands.map(c => {
        const opts: Spot[] = [];
        for (let tier = 0; tier < Math.max(1, n); tier++) {
            for (const side of c.sides) {
                const [left, right] = side === "left" ? [c.end - c.width, c.end] : [c.end - 1, c.end - 1 + c.width];
                opts.push({ left, right, tickX: c.end, tier, side });
            }
        }
        return opts;
    });
    // a and b conflict when their labels touch on one tier, or the lower one's label lies
    // across the upper one's leader (the leader runs from the bar down to its own tier)
    const conflicts = (a: Spot, b: Spot): boolean => {
        if (a.tier === b.tier) return a.left < b.right + 4 && b.left < a.right + 4;
        const [upper, lower] = a.tier < b.tier ? [a, b] : [b, a];
        return upper.left - 2 < lower.tickX && lower.tickX < upper.right + 2;
    };
    let best: Spot[] = options.map(o => o[0]), bestScore = Infinity;
    const pick: Spot[] = [];
    const walk = (i: number) => {
        if (i === n) {
            let bad = 0;
            for (let a = 0; a < n; a++) for (let b = a + 1; b < n; b++) if (conflicts(pick[a], pick[b])) bad++;
            const forcedRight = (k: number) => cands[k].sides[0] === "right";
            const score = bad * 1e6 + Math.max(...pick.map(x => x.tier)) * 1e3
                + pick.filter((x, k) => x.side === "right" && !forcedRight(k)).length * 10 + pick.reduce((m, x) => m + x.tier, 0);
            if (score < bestScore) { bestScore = score; best = pick.slice(); }
            return;
        }
        for (const o of options[i]) { pick[i] = o; walk(i + 1); }
    };
    walk(0);
    return best;
}

function placeOutside(block: HTMLElement, bar: HTMLElement, out: Array<[AbcClass, string, HTMLElement]>, p: AbcPalette, px: number): void {
    const layer = el("div", "tb-abc-seg-outs", block);
    const barBox = rectOf(bar);
    const made: Array<[HTMLElement, HTMLElement]> = [];
    const cands: Array<{ end: number; width: number; sides: Side[] }> = [];
    let lineH = 0;
    for (const [cls, shareText, seg] of out) {
        const s = rectOf(seg);
        const callout = el("span", "tb-abc-seg-out", layer);
        callout.dataset.abcClass = cls;
        const tick = el("span", "tb-abc-seg-tick", callout);
        tick.style.backgroundColor = p.hc ? p.ink : p.muted;
        chip(callout, cls, p, Math.max(12, px));
        sizeText(el("span", "", callout, shareText), px, 600, p.muted);
        const r = rectOf(callout);
        lineH = Math.max(lineH, r.height - TICK_PAD);
        // Hang left from the segment end (label ends there); hang right (label starts there)
        // when hanging left would leave the bar, or as the second choice when it is blocked.
        const sides: Side[] = [];
        if (s.right - r.width >= barBox.left) sides.push("left");
        if (s.right - 1 + r.width <= barBox.right || !sides.length) sides.push("right");
        cands.push({ end: s.right, width: r.width, sides });
        made.push([callout, tick]);
    }
    const spots = solveTiers(cands);
    const step = Math.ceil(lineH) + 2;
    let deepest = 0;
    made.forEach(([callout, tick], i) => {
        const sp = spots[i];
        if (sp.side === "left") {
            callout.style.right = `${barBox.right - sp.tickX}px`;
            tick.style.right = "0";
        } else {
            callout.style.left = `${sp.tickX - barBox.left - 1}px`;
            tick.style.left = "0";
        }
        const drop = sp.tier * step;
        callout.style.top = `${drop}px`;
        tick.style.top = `${-drop}px`;
        tick.style.height = `${TICK + drop}px`;
        deepest = Math.max(deepest, sp.tier);
    });
    layer.style.height = `${TICK_PAD + Math.ceil(lineH) + deepest * step}px`;
}

// ─── B: Class-Marked Rows ───────────────────────────────────────────

/** Cut-off labels over the track: centred on their lines when they fit apart; otherwise
 *  the A label ends at its line and the B label starts after it; merged into one label
 *  only when even that cannot fit. The scale spans the chip, name and track header cells,
 *  so a label may use the empty space left of the track but never reaches the Share
 *  column. "0" drops when it would touch. */
function placeTicks(scale: HTMLElement, track: HTMLElement | null, ticks: HTMLElement[], cuts: number[], aCut: number, bCut: number): void {
    const box = rectOf(scale);
    const lane = track ? rectOf(track) : box;
    const origin = lane.left - box.left;
    const width = lane.width;
    if (!(width > 0)) return;
    const lo = 0, hi = origin + width;
    const space = Math.max(6, Math.round(rectOf(ticks[1]).height * 0.4));
    const w = ticks.map(t => rectOf(t).width);
    const x = cuts.map(c => origin + c / 100 * width);
    const fit = (l: number, i: number) => clamp(l, lo, Math.max(lo, hi - w[i]));
    const left = [fit(origin, 0), fit(x[1] - w[1] / 2, 1), fit(x[2] - w[2] / 2, 2)];
    if (left[1] + w[1] + space > left[2]) {
        left[1] = fit(x[1] - 3 - w[1], 1);
        left[2] = fit(Math.max(x[2] + 3 - w[2] / 2, left[1] + w[1] + space), 2);
        if (left[1] + w[1] + space > left[2]) left[1] = left[2] - space - w[1];
        if (left[1] < lo) {
            ticks[1].style.display = "none";
            ticks[2].textContent = `${cutText(aCut)} · ${cutText(bCut)}%`;
            w[2] = rectOf(ticks[2]).width;
            left[2] = fit(x[2] - w[2] / 2, 2);
            left[1] = left[2];
            w[1] = 0;
        }
    }
    const firstLeft = ticks[1].style.display === "none" ? left[2] : left[1];
    if (left[0] + w[0] + space > firstLeft) ticks[0].style.display = "none";
    ticks.forEach((t, i) => { t.style.left = `${left[i]}px`; });
}

export function renderClassRows(parent: HTMLElement, model: OkModel, view: AbcViewRow[], p: AbcPalette, host: AbcHost, box: AbcBox): void {
    const f = p.fontSize;
    // Compact by characters per line, not pixels: under ~40 em the Running column drops
    // (it stays in the tooltip and the accessible name).
    const compact = box.width / f < 40 || (box.shed || 0) >= 1;
    // Fix round 4 height levels: 2 drops the scale header (ticks, headings, guides), 3 tightens the rows.
    // 4 (bare) drops the tracks: chip, name and share on one line per row (the interval stays in the tooltip).
    const headless = (box.shed || 0) >= 2;
    const tight = (box.shed || 0) >= 3;
    const bare = (box.shed || 0) >= ABC_ROWS_BARE;
    const figureless = (box.shed || 0) >= ABC_ROWS_FIGURELESS;
    const small = Math.max(10, f - 1.5);
    const chipSize = Math.max(p.hc ? 20 : 16, f + 4);
    const numWidth = Math.ceil(Math.max(48, small * 4.6, f * 3.6));
    // The inline name column: at most ~34% of the list (48% once Running has dropped, so the
    // freed width goes to the names, not the track) and what the fixed columns leave.
    const nameFrac = compact ? 0.48 : 0.34;
    const nameRoom = Math.min(nameFrac * box.width, box.width - 4 - chipSize - 72 - numWidth * (compact ? 1 : 2) - 8 * (compact ? 3 : 4));
    // Under ~6 em a name would cut to a letter or two: each name takes its own line instead.
    const stacked = !bare && nameRoom < 6 * f;
    const grid = host.subgrid;
    const root = el("div", `tb-abc-rows${grid ? " tb-abc-rows-grid" : ""}${compact ? " tb-abc-rows-compact" : ""}${stacked ? " tb-abc-rows-stacked" : ""}${tight ? " tb-abc-rows-tight" : ""}${bare ? " tb-abc-rows-bare" : ""}${figureless ? " tb-abc-rows-figureless" : ""}`, parent);
    const { aCut, bCut } = model.settings;
    // Stacked drops the name column: chip, track, Share[, Running]; the name spans the line above.
    const trackCol = stacked ? 2 : 3;
    if (grid && figureless) {
        root.style.gridTemplateColumns = `${chipSize}px minmax(0, 1fr)`;
    } else if (grid && bare) {
        root.style.gridTemplateColumns = `${chipSize}px minmax(0, 1fr) max-content`;
    } else if (grid) {
        root.style.gridTemplateColumns = `${chipSize}px${stacked ? "" : ` fit-content(${Math.round(nameFrac * 100)}%)`} minmax(72px, 1fr) max-content${compact ? "" : " max-content"}`;
    } else {
        root.style.setProperty("--tb-abc-num", `${numWidth}px`);
    }
    let line = 1;
    const place = (node: HTMLElement) => { if (grid) node.style.gridRow = String(line); line++; };

    const cuts = [0, aCut, bCut];
    let scale: HTMLElement | null = null;
    let ticks: HTMLElement[] = [];
    if (!headless) {
        const head = el("div", "tb-abc-row tb-abc-row-head", root);
        place(head);
        scale = el("div", "tb-abc-scale", head);
        scale.style.gridColumn = `1 / ${trackCol + 1}`;
        scale.style.height = `${Math.ceil(small * 1.25)}px`;
        const scaleEl = scale;
        ticks = [cutLabelText(0), `${cutText(aCut)}%`, `${cutText(bCut)}%`].map(text => {
            const tick = el("span", "tb-abc-scale-tick", scaleEl, text);
            sizeText(tick, small, 600, p.muted);
            return tick;
        });
        sizeText(el("span", "tb-abc-num", head, host.t("Abc_Col_Share")), small, 600, p.muted);
        if (!compact) sizeText(el("span", "tb-abc-num", head, host.t("Abc_Col_Running")), small, 600, p.muted);
    }

    const firstBody = line;
    let folded = false;
    // The Share column is one set (every item and fold of the view): largest remainder (F5).
    const shareTexts = pctSet(view.map(e => (e.kind === "fold" ? e.fold.share : e.row.share)),
        view.map(e => (e.kind === "fold" ? e.fold.positive : e.row.positive)));
    view.forEach((entry, at) => {
        const isFold = entry.kind === "fold";
        if (isFold && !folded) {
            folded = true;
            const rule = el("div", "tb-abc-fold-rule", root);
            rule.style.backgroundColor = p.rule;
            place(rule);
        }
        const cls = isFold ? entry.fold.cls : entry.row.cls;
        const before = isFold ? entry.fold.cumBefore : entry.row.cumBefore;
        const after = isFold ? entry.fold.cumAfter : entry.row.cumAfter;
        // "N more" only when this class already shows an individual row above the fold.
        const name = isFold
            ? (view.some(e => e.kind === "item" && e.row.cls === cls) ? host.t("Abc_More", host.count(entry.fold.count)) : itemsText(host, entry.fold.count))
            : (entry.row.label || " ");

        const row = el("div", `tb-abc-row${isFold ? " tb-abc-row-fold" : ""}`, root);
        place(row);
        chip(row, cls, p, chipSize);
        const nameEl = el("span", "tb-abc-name", row, name);
        sizeText(nameEl, f, isFold ? 400 : 600, isFold ? p.muted : p.ink);
        if (isFold) nameEl.style.fontStyle = "italic";

        const track = el("div", "tb-abc-track", row);
        if (bare) track.style.display = "none";
        track.style.height = `${Math.round(clamp(f * 0.8, 8, 16))}px`;
        track.style.backgroundColor = p.track;
        if (p.hc) track.style.boxShadow = `inset 0 0 0 1px ${p.ink}`;
        if (before > 0 && p.prior) {
            const prior = el("div", "tb-abc-prior", track);
            prior.style.width = `${before * 100}%`;
            prior.style.backgroundColor = p.prior;
        }
        const seg = el("div", "tb-abc-own", track);
        seg.style.left = `${before * 100}%`;
        seg.style.width = `${Math.max(0, (after - before) * 100)}%`;
        paintClass(seg, p.cls[cls], p.hc);
        if (!grid && !headless) {
            for (const cut of [aCut, bCut]) {
                const cutLine = el("div", "tb-abc-cut", track);
                cutLine.style.left = `${cut}%`;
                cutLine.style.borderLeftColor = p.hc ? p.ink : p.muted;
            }
        }

        const shareEl = el("span", "tb-abc-num", row, shareTexts[at]);
        sizeText(shareEl, f, 700, p.ink);
        if (figureless) shareEl.remove();
        const tailPositive = isFold ? entry.fold.tailPositive : entry.row.tailPositive;
        const runEl = compact ? null : el("span", "tb-abc-num", row, pct(after, true, tailPositive));
        if (runEl) sizeText(runEl, small, 400, p.muted);
        if (stacked) {
            // name on line 1 beside the chip, full width; track and figures on line 2
            const at = (node: HTMLElement | null, col: string, line: number) => { if (node) { node.style.gridColumn = col; node.style.gridRow = String(line); } };
            at(row.querySelector(".tb-abc-chip") as HTMLElement, "1", 1);
            at(nameEl, "2 / -1", 1);
            at(track, "2", 2);
            at(shareEl, "3", 2);
            at(runEl, "4", 2);
        }

        const context = host.contextTooltip();
        if (isFold) {
            const fold = entry.fold;
            host.bindMark(row, {
                kind: "fold", cls, name, members: fold.members, label: `${name} (${host.t("Abc_Class", cls)})`,
                tooltip: [
                    [host.t("Abc_Tip_Category"), name],
                    [host.t("Abc_Tip_Class"), cls],
                    [host.t("Abc_Tip_Items"), host.count(fold.count)],
                    [host.t("Abc_Tip_Value"), host.value(fold.valueSum)],
                    [host.t("Abc_Tip_ShareOfValue"), shareTexts[at]],
                    [host.t("Abc_Tip_Interval"), `${pct(fold.cumBefore, fold.beforePositive)} – ${pct(fold.cumAfter, true, fold.tailPositive)}`],
                    ...context,
                ],
            });
        } else {
            const r = entry.row;
            host.bindMark(row, {
                kind: "item", cls, name, members: [r.index], label: `${name} (${host.t("Abc_Class", cls)})`,
                tooltip: [
                    [host.t("Abc_Tip_Category"), name],
                    [host.t("Abc_Tip_Class"), cls],
                    [host.t("Abc_Tip_Value"), host.value(r.value)],
                    [host.t("Abc_Tip_ShareOfValue"), shareTexts[at]],
                    [host.t("Abc_Tip_Running"), pct(r.cumAfter, true, r.tailPositive)],
                    ...context,
                ],
            });
        }
    });
    if (grid && !headless) {
        // One continuous dashed guide per cut-off down the whole track column.
        for (const cut of [aCut, bCut]) {
            const guide = el("div", "tb-abc-cut-guide", root);
            guide.style.gridRow = `${firstBody} / ${line}`;
            if (stacked) guide.style.gridColumn = String(trackCol);
            guide.style.marginLeft = `${cut}%`;
            guide.style.borderLeftColor = p.hc ? p.ink : p.muted;
            guide.setAttribute("aria-hidden", "true");
        }
    }
    if (scale) placeTicks(scale, root.querySelector(".tb-abc-track") as HTMLElement | null, ticks, cuts, aCut, bCut);
}

// ─── C: Class Rows, Twin Bars ───────────────────────────────────────

export function renderTwinShares(parent: HTMLElement, model: OkModel, p: AbcPalette, host: AbcHost, box: AbcBox): void {
    const root = el("div", "tb-abc-twin", parent);
    const shed = box.shed || 0;
    const f = p.fontSize;
    const small = Math.max(10, f - 1);
    const { aCut, bCut } = model.settings;
    const ranges: Record<AbcClass, string> = {
        A: host.t("Abc_Range_First", cutText(aCut)),
        B: host.t("Abc_Range_Next", cutText(bCut - aCut)),
        C: host.t("Abc_Range_Last", cutText(100 - bCut)),
    };
    const texts = classShareTexts(model);
    const valueTrack = Math.round(clamp(box.height * 0.022, 10, 18));
    const itemTrack = Math.round(clamp(box.height * 0.013, 6, 11));
    if (shed >= 6) {
        renderTwinShort(root, model, p, host, shed >= 7, texts, valueTrack, shed >= ABC_TWIN_FIGURELESS);
        return;
    }

    if (shed < 3) {
        const head = el("div", "tb-abc-twin-head", root);
        sizeText(el("span", "", head, host.t("Abc_Col_Multiple")), Math.max(10, f - 1.5), 600, p.muted);
    }

    const rows: HTMLElement[] = [];
    ABC_CLASSES.forEach((cls, i) => {
        const agg = model.classes[cls];
        const row = el("div", "tb-abc-twin-row", root);
        rows.push(row);
        if (i > 0) row.style.borderTopColor = p.rule;
        chip(row, cls, p, Math.max(20, f + 10));

        const body = el("div", "tb-abc-twin-body", row);
        const title = el("div", "tb-abc-twin-title", body);
        if (shed >= 4) title.style.display = "none";
        sizeText(el("span", "", title, host.t("Abc_Class", cls)), f + 0.5, 700, p.ink);
        if (shed < 2) sizeText(el("span", "tb-abc-twin-range", title, ranges[cls]), small, 400, p.muted);

        const valueLine = el("div", "tb-abc-twin-line", body);
        const vTrack = el("div", "tb-abc-twin-track tb-abc-twin-track-value", valueLine);
        vTrack.style.height = `${valueTrack}px`;
        vTrack.style.backgroundColor = p.track;
        if (p.hc) vTrack.style.boxShadow = `inset 0 0 0 1px ${p.ink}`;
        if (agg.valueShare > 0) {
            const vFill = el("div", "tb-abc-twin-fill", vTrack);
            vFill.style.width = `${agg.valueShare * 100}%`;
            paintClass(vFill, p.cls[cls], p.hc);
        }
        if (shed < 5) sizeText(el("span", "tb-abc-twin-label", valueLine, host.t("Abc_OfValue", texts.value[cls])), small, 700, p.ink);

        const itemLine = el("div", "tb-abc-twin-line", body);
        const iTrack = el("div", "tb-abc-twin-track tb-abc-twin-track-items", itemLine);
        iTrack.style.height = `${itemTrack}px`;
        iTrack.style.backgroundColor = p.track;
        if (p.hc) iTrack.style.boxShadow = `inset 0 0 0 1px ${p.ink}`;
        if (agg.itemShare > 0) {
            const iFill = el("div", "tb-abc-twin-fill", iTrack);
            iFill.style.width = `${agg.itemShare * 100}%`;
            iFill.style.backgroundColor = p.muted;
            iFill.style.opacity = p.hc ? "1" : "0.7";
        }
        if (shed < 5) {
            sizeText(el("span", "tb-abc-twin-label", itemLine, host.t("Abc_OfItems", texts.item[cls])), small, 400, p.muted);
        } else {
            const pair = el("div", "tb-abc-twin-pair", body);
            sizeText(pair, small, 400, p.muted);
            sizeText(el("span", "tb-abc-nowrap", pair, host.t("Abc_OfValue", texts.value[cls])), small, 700, p.ink);
            pair.appendChild(document.createTextNode(" · "));
            el("span", "tb-abc-nowrap", pair, host.t("Abc_OfItems", texts.item[cls]));
        }

        const mult = el("div", "tb-abc-twin-multiple", row, multiple(agg.concentration, host.t("Abc_Unavailable"), agg.positive));
        sizeText(mult, Math.round(Math.min(f * 1.6, Math.max(f, box.width / 10))), 700, agg.concentration === null ? p.muted : p.ink);

        host.bindMark(row, classMark(model, cls, host));
    });

    // One item reads "1 item" (review F6), as the legend and fold rows already do.
    if (shed < 1) {
        const foot = el("div", "tb-abc-twin-foot", root, model.itemCount === 1
            ? host.t("Abc_FooterOne", host.value(model.valueTotal))
            : host.t("Abc_Footer", host.count(model.itemCount), host.value(model.valueTotal)));
        sizeText(foot, Math.max(10, f - 1.5), 400, p.muted);
    }
    placeTwinLabels(root, rows);
    // Spare height goes into the row padding (up to 6% of the card) and the track heights
    // (up to 4% and 2.5%), never past the card.
    const padMax = Math.max(8, box.height * 0.06);
    const vMax = Math.max(valueTrack, box.height * 0.04);
    const iMax = Math.max(itemTrack, box.height * 0.025);
    const vTracks = Array.from(root.querySelectorAll(".tb-abc-twin-track-value")) as HTMLElement[];
    const iTracks = Array.from(root.querySelectorAll(".tb-abc-twin-track-items")) as HTMLElement[];
    fillLevel(root, box.height, t => {
        const pad = Math.round(lerp(shed >= 5 ? 4 : 8, padMax, t));
        rows.forEach(r => { r.style.paddingTop = `${pad}px`; r.style.paddingBottom = `${pad}px`; });
        vTracks.forEach(v => { v.style.height = `${Math.round(lerp(valueTrack, vMax, t))}px`; });
        iTracks.forEach(v => { v.style.height = `${Math.round(lerp(itemTrack, iMax, t))}px`; });
    });
}

/** Fix round 4, Twin's height levels. 6: one line per class (chip, the share-of-value track, the
 *  multiple); 7: one summary line, chip and share of value per class. Each class stays one mark
 *  whose tooltip and accessible name carry every figure the full layout shows. */
function renderTwinShort(root: HTMLElement, model: OkModel, p: AbcPalette, host: AbcHost, summary: boolean,
    texts: { item: Record<AbcClass, string>; value: Record<AbcClass, string> }, valueTrack: number, figureless = false): void {
    const f = p.fontSize;
    const small = Math.max(10, f - 1);
    const chipSize = Math.max(16, f + 4);
    if (summary) {
        root.classList.add("tb-abc-twin-summary");
        for (const cls of ABC_CLASSES) {
            const item = el("div", "tb-abc-twin-sum", root);
            chip(item, cls, p, chipSize);
            if (!figureless) sizeText(el("span", "tb-abc-nowrap", item, texts.value[cls]), small, 700, p.ink);
            host.bindMark(item, classMark(model, cls, host));
        }
        return;
    }
    root.classList.add("tb-abc-twin-lines");
    ABC_CLASSES.forEach((cls, i) => {
        const agg = model.classes[cls];
        const row = el("div", "tb-abc-twin-row tb-abc-twin-row-line", root);
        if (i > 0) row.style.borderTopColor = p.rule;
        chip(row, cls, p, chipSize);
        const track = el("div", "tb-abc-twin-track tb-abc-twin-track-value", row);
        track.style.height = `${valueTrack}px`;
        track.style.backgroundColor = p.track;
        if (p.hc) track.style.boxShadow = `inset 0 0 0 1px ${p.ink}`;
        if (agg.valueShare > 0) {
            const fill = el("div", "tb-abc-twin-fill", track);
            fill.style.width = `${agg.valueShare * 100}%`;
            paintClass(fill, p.cls[cls], p.hc);
        }
        const mult = el("div", "tb-abc-twin-multiple", row, multiple(agg.concentration, host.t("Abc_Unavailable"), agg.positive));
        sizeText(mult, Math.max(10, f), 700, agg.concentration === null ? p.muted : p.ink);
        host.bindMark(row, classMark(model, cls, host));
    });
}

/** Twin labels sit beside their tracks while the track keeps at least 40% of the row;
 *  otherwise every label goes under its track (one decision for all rows, so value and item
 *  tracks keep one scale). When even a line of its own in the body cannot hold a label, the
 *  multiple moves up beside the class title and the lines take the row's full width. */
function placeTwinLabels(root: HTMLElement, rows: HTMLElement[]): void {
    // the joined label line (shed 5) counts by its parts: it wraps between them
    const labels = Array.from(root.querySelectorAll(".tb-abc-twin-label, .tb-abc-twin-pair .tb-abc-nowrap")) as HTMLElement[];
    if (!rows.length || !labels.length) return;
    // (an inline part of the joined line has no scrollWidth: its box width is its need)
    const need = Math.max(...labels.map(l => (l.classList.contains("tb-abc-nowrap") ? Math.ceil(l.getBoundingClientRect().width) : l.scrollWidth))) + 1;
    const rowWidth = rectOf(rows[0]).width;
    const bodyWidth = rectOf(rows[0].querySelector(".tb-abc-twin-body") as HTMLElement).width;
    if (bodyWidth - need - 8 >= 0.4 * rowWidth) return;
    root.classList.add("tb-abc-twin-under");
    const bodyAfter = rectOf(rows[0].querySelector(".tb-abc-twin-body") as HTMLElement).width;
    if (need <= bodyAfter && bodyAfter >= 0.4 * rowWidth) return;
    root.classList.add("tb-abc-twin-stacked");
    for (const row of rows) {
        const title = row.querySelector(".tb-abc-twin-title") as HTMLElement;
        const mult = row.querySelector(".tb-abc-twin-multiple") as HTMLElement;
        const top = el("div", "tb-abc-twin-top", row);
        row.insertBefore(top, row.firstChild);
        top.appendChild(row.querySelector(".tb-abc-chip") as HTMLElement);
        top.appendChild(title);
        top.appendChild(mult);
    }
}
