"use strict";

// Content padding (format pane card "Content padding", object `contentPadding`), ported
// from pbiProgressBarCard feat/abc-classification @ fb3b3d8 (clamp and starvation rule)
// with Time Breakdown's own per-mode defaults. Pure helpers: no DOM. The padding is
// applied inside the visual (layout arithmetic in Time breakdown, the ABC layer's own
// padding in ABC), never on options.element, so the root stays edge to edge (cert
// 1180.2.5) and a right-click in a padding strip lands on the visual's own surface and
// bubbles to its existing contextmenu listener.

export interface Insets {
    top: number;
    right: number;
    bottom: number;
    left: number;
}

/** Today's spacing in Time breakdown mode (src/visual.ts render(), measured on main
 *  d0280c1): rows start 8px below the title band (margin.top = 8 + titleH), sit 12px from
 *  each side (margin.left/right = 12 before the Y-title and total-label reservations, which
 *  stay additive), and the content ends at the last tick/axis title with no inset below
 *  (the SVG is sized to that content). */
export const TB_PADDING_DEFAULTS: Readonly<Insets> = { top: 8, right: 12, bottom: 0, left: 12 };

/** Today's spacing in ABC mode: the ABC layer's `padding: 8px 12px` (style/visual.less). */
export const ABC_PADDING_DEFAULTS: Readonly<Insets> = { top: 8, right: 12, bottom: 8, left: 12 };

/** Pane validator range (px). */
export const PADDING_MIN = 0;
export const PADDING_MAX = 64;

/** ABC: the smallest content box padding may squeeze the content to (the source's rule:
 *  an 80 px track plus the state panel's 20 px each side, and one 18 px line of 12 px text
 *  inside 20 px above and below, rounded up). */
export const ABC_MIN_CONTENT = { width: 120, height: 60 } as const;

/** Time breakdown: the degradation ladder's rungs (render(): callouts hide under 260 px,
 *  legend and axis titles under 200, the title under 140). Padding may narrow the content
 *  only down to the rung the card already sits on, never across it, so padding alone never
 *  hides a callout, the legend, an axis title or the title. */
export const TB_LADDER = [260, 200, 140] as const;

/** A persisted side as a whole pixel count in 0..64. A missing or non-numeric value
 *  (undefined, null, text, NaN) means "not set": the mode's default for that side.
 *  Numbers are rounded, then held to the range (negative -> 0, > 64 or +Infinity -> 64). */
export function clampPadding(value: unknown, fallback: number): number {
    if (typeof value !== "number" || Number.isNaN(value)) return fallback;
    const n = Math.round(value);
    return Math.min(PADDING_MAX, Math.max(PADDING_MIN, n)) + 0; // + 0 folds -0 to 0
}

/** One axis of the starvation rule. `a`/`b` are the requested sides, `room` the visual's
 *  size on that axis, `today` the default total for the axis, `floor` the least content size
 *  padding may leave. Padding at or under today's total is never touched (defaults reproduce
 *  today's layout at every size). Above it, when the content would get less than
 *  min(floor, room - today), both sides shrink by one factor until it does not (never below
 *  today's total); in whole pixels the first side rounds down and the second takes the rest. */
export function yieldAxis(a: number, b: number, room: number, today: number, floor: number): [number, number] {
    const total = a + b;
    if (total <= today) return [a, b];
    const space = Math.max(0, Number.isFinite(room) ? room : 0);
    const least = Math.min(floor, Math.max(0, space - today));
    const allowed = Math.max(today, space - least);
    if (total <= allowed) return [a, b];
    const whole = Math.floor(allowed);
    const first = Math.floor(a * whole / total);
    return [first, Math.min(b, whole - first)];
}

/** Time breakdown's horizontal floor for a card `width` wide, as content width inside
 *  today's 12 px sides: the ladder rung the card sits on (260 / 200 / 140) less those 24 px.
 *  Under the last rung the card is already fully degraded: no padding above today's fits. */
export function tbWidthFloor(width: number): number {
    const today = TB_PADDING_DEFAULTS.left + TB_PADDING_DEFAULTS.right;
    for (const rung of TB_LADDER) if (width >= rung) return rung - today;
    return Math.max(0, width - today);
}

/** Requested -> applied insets in Time breakdown mode for a card `width` wide.
 *  Horizontal: never across the ladder rung (above). Vertical: the rows scroll when they
 *  do not fit, so top/bottom never starve the content; they apply as requested. */
export function yieldTbPadding(requested: Insets, width: number): Insets {
    const [left, right] = yieldAxis(requested.left, requested.right, width,
        TB_PADDING_DEFAULTS.left + TB_PADDING_DEFAULTS.right, tbWidthFloor(width));
    return { top: requested.top, right, bottom: requested.bottom, left };
}

/** Requested -> applied insets in ABC mode for a `width` x `height` layer. */
export function yieldAbcPadding(requested: Insets, width: number, height: number): Insets {
    const [left, right] = yieldAxis(requested.left, requested.right, width,
        ABC_PADDING_DEFAULTS.left + ABC_PADDING_DEFAULTS.right, ABC_MIN_CONTENT.width);
    const [top, bottom] = yieldAxis(requested.top, requested.bottom, height,
        ABC_PADDING_DEFAULTS.top + ABC_PADDING_DEFAULTS.bottom, ABC_MIN_CONTENT.height);
    return { top, right, bottom, left };
}

/** Review F1: padding is measured INSIDE the strokes drawn on the card's edges (the visual's
 *  Border and the card-signature arms), so a side set under its stroke's extent becomes that
 *  extent: at 0 the content touches the stroke and never sits under it. Only a side the author
 *  moved off its mode default is held: a side AT its default keeps today's pixels in every state
 *  a saved report can be in (Time breakdown's default bottom is 0 and its last tick sits on the
 *  bottom stroke today; that is unchanged). `applied` is the side after the starvation rule,
 *  `requested` decides whether the author moved it. */
/** The request with every moved side raised to its stroke extent, so the starvation rule sees
 *  the sides that will really apply (review F1). */
export function holdRequested(requested: Insets, defaults: Readonly<Insets>, strokes: Insets): Insets {
    const side = (k: keyof Insets) => (requested[k] !== defaults[k] ? Math.max(requested[k], Math.ceil(strokes[k])) : requested[k]);
    return { top: side("top"), right: side("right"), bottom: side("bottom"), left: side("left") };
}

export function clearStrokes(applied: Insets, requested: Insets, defaults: Readonly<Insets>, strokes: Insets): Insets {
    const floor = (k: keyof Insets) => (requested[k] !== defaults[k] ? Math.ceil(strokes[k]) : 0);
    const held = holdRequested(requested, defaults, strokes);
    // Per axis. Where the starvation rule yielded this axis (applied total under the held
    // request's total), a held side takes its room from the opposite side (down to that side's own floor)
    // so the total the rule settled on does not grow and the content box keeps its ladder rung;
    // only when both sides sit at their floors does the stroke win. Elsewhere a side is simply
    // held at its floor.
    const axis = (a: keyof Insets, b: keyof Insets): [number, number] => {
        const fa = floor(a), fb = floor(b);
        let va = applied[a], vb = applied[b];
        const yielded = va + vb < held[a] + held[b];
        if (va < fa) { const need = fa - va; va = fa; if (yielded) vb = Math.max(fb, vb - need); }
        if (vb < fb) { const need = fb - vb; vb = fb; if (yielded) va = Math.max(fa, va - need); }
        return [va, vb];
    };
    const [left, right] = axis("left", "right");
    const [top, bottom] = axis("top", "bottom");
    return { top, right, bottom, left };
}

export function samePadding(a: Insets, b: Insets): boolean {
    return a.top === b.top && a.right === b.right && a.bottom === b.bottom && a.left === b.left;
}
