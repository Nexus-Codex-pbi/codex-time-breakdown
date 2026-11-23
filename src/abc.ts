"use strict";

// ABC Classification: pure binding, ranking, classification and folding.
// Ported from pbiProgressBarCard feat/abc-classification @ fb3b3d8 (classifier,
// folding and settings unchanged); the binding adapter is Time Breakdown's own.
// No DOM, no powerbi runtime. visual.ts builds selection identities from the
// `index` carried on every row (the ORIGINAL category index, never a display
// position: a sort desyncs the display index from the category array).

import { categoryText } from "./numberText";

/** 1180.2.4: blank, boolean and non-finite readings are not values (the same rule as
 *  dataParser.ts asNumberOrNull); a numeric string ("12") reads as its number. */
export function safeNumber(v: unknown): number | null {
    if (typeof v !== "number" && typeof v !== "string") return null;
    if (typeof v === "string" && v.trim() === "") return null;
    const n = Number(v);
    return Number.isFinite(n) ? n : null;
}

export type AbcClass = "A" | "B" | "C";
export const ABC_CLASSES: AbcClass[] = ["A", "B", "C"];

/** Host request cap: capabilities.json dataReductionAlgorithm top.count. */
export const ABC_ROW_CAP = 30000;
/** Largest "Individual Rows Before Folding": every individual row is a DOM row. */
export const ABC_ROW_LIMIT_MAX = 500;

// ─── Binding adapter ───────────────────────────────────────────────

/** The minimum of a categorical DataView this adapter reads. */
export interface AbcColumnLike {
    source: { roles?: { [role: string]: boolean }; format?: string; queryName?: string; displayName?: string };
    values: unknown[];
}
export interface AbcCategoricalLike {
    categories?: AbcColumnLike[];
    values?: AbcColumnLike[];
}

export interface AbcInputRow {
    /** Original category index (selection identity / objects lookup key). */
    index: number;
    label: string;
    value: number;
}

export const ABC_SEGMENT_ROLES = ["segment1", "segment2", "segment3"];

export interface AbcRankingInput { role: string; name: string }

export type AbcBinding =
    | {
        status: "ok"; rows: AbcInputRow[]; excluded: number; received: number; format: string | undefined;
        /** Of `excluded`: rows whose finite segment readings overflow the number range when
         *  summed (review F7: their notice must not say "not a finite number"). */
        overflow: number;
        /** The ranking measure as the author named it: the Total's display name, or the
         *  bound segments' display names joined with " + " when no Total is bound. */
        measureName: string;
        /** "total": ranked by the Total measure; "segments": by each row's segment sum. */
        source: "total" | "segments";
        /** The bound ranking inputs in role order (Total alone, or Segment 1..3): role and the
         *  author's display name ("" when the column has none). */
        inputs: AbcRankingInput[];
        /** Segments only (ruling 2026-11-17 s2): categories with at least one finite NEGATIVE
         *  bound segment reading. Detected BEFORE blank exclusion, so a negative beside a blank
         *  still rejects the calculation; these rows are in neither `rows` nor `excluded`. */
        negative: number;
        /** The segment roles that carried a negative reading, in role order. */
        negativeRoles: string[];
    }
    | { status: "noCategory" | "multiCategory" | "noMeasure" }
    | { status: "multiMeasure"; role: string };

/**
 * Time Breakdown's ranking value per category:
 *  - Total bound (exactly one column): the Total reading.
 *  - Total unbound: the sum of the row's bound segment readings (Segment 1..3).
 * 1180.2.4: a blank, nonnumeric text, boolean or non-finite reading is never coerced to 0. A
 * row whose Total, or ANY bound segment, has no numeric reading is EXCLUDED and counted (a
 * missing segment cannot be summed as zero); a sum of finite segments that overflows the number
 * range is excluded too, counted in `excluded` AND in `overflow` (its own notice wording). A
 * negative duration is invalid (dataParser.ts NEXUS cycle-13 §3) and rejects the whole
 * classification: a negative Total stays in `rows` (classifyAbc "negative" state); a finite
 * negative bound SEGMENT is checked first, before a blank sibling could exclude the row, and is
 * counted in `negative` with its role (ruling 2026-11-17 s2: never netted against positive
 * segments, never reported as a negative sum). Zero is a reading: a zero-valued row is class C.
 * Sort Order is ignored: ABC ranks by value. One Category column only; a role bound to
 * more than one column is ambiguous and gives an explicit state.
 */
export function bindAbc(categorical: AbcCategoricalLike | undefined): AbcBinding {
    const categories = categorical?.categories ?? [];
    const values = categorical?.values ?? [];
    if (categories.length === 0) return { status: "noCategory" };
    if (categories.length > 1) return { status: "multiCategory" };
    const withRole = (role: string) => values.filter(c => !!c.source?.roles?.[role]);
    const labels = categories[0].values;
    // class sweep (registered): a numeric caption prints in its model format, else General (was String())
    const labelFormat = categories[0].source?.format;
    const rows: AbcInputRow[] = [];
    let excluded = 0;
    let overflow = 0;
    const totals = withRole("totalValue");
    if (totals.length > 1) return { status: "multiMeasure", role: "totalValue" };
    if (totals.length === 1) {
        const readings = totals[0].values;
        for (let i = 0; i < labels.length; i++) {
            const value = safeNumber(readings[i]);
            if (value === null) { excluded++; continue; }
            rows.push({ index: i, label: categoryText(labels[i], labelFormat), value });
        }
        return { status: "ok", rows, excluded, overflow, received: labels.length, format: totals[0].source.format,
            inputs: [{ role: "totalValue", name: totals[0].source.displayName ?? "" }], negative: 0, negativeRoles: [],
            measureName: totals[0].source.displayName ?? "", source: "total" };
    }
    const segments: AbcColumnLike[] = [];
    const roles: string[] = [];
    for (const role of ABC_SEGMENT_ROLES) {
        const columns = withRole(role);
        if (columns.length > 1) return { status: "multiMeasure", role };
        if (columns.length === 1) { segments.push(columns[0]); roles.push(role); }
    }
    if (segments.length === 0) return { status: "noMeasure" };
    let negative = 0;
    const negativeSeen = roles.map(() => false);
    for (let i = 0; i < labels.length; i++) {
        const readings = segments.map(c => safeNumber(c.values[i]));
        // Negatives first: a finite negative segment rejects the calculation even when a sibling
        // segment of the same category is blank (that row is never quietly excluded instead).
        let rowNegative = false;
        readings.forEach((r, k) => { if (r !== null && r < 0) { rowNegative = true; negativeSeen[k] = true; } });
        if (rowNegative) { negative++; continue; }
        if (readings.some(r => r === null)) { excluded++; continue; }
        // Ruling 2026-11-17 s2: compensated (Neumaier) addition of the at most three non-negative
        // segments, so [1e16, 1, 1] and [1e16, 2, 0] both reach 10000000000000002 and tie as they
        // should (sequential addition drops the two 1s). An overflowing sum reads NaN/Infinity here.
        const finite = readings as number[];
        const sum = new ExactSum();
        for (const r of finite) sum.add(r);
        const value = sum.value;
        if (!Number.isFinite(value)) { excluded++; overflow++; continue; }
        rows.push({ index: i, label: categoryText(labels[i], labelFormat), value });
    }
    // Ruling 2026-11-17 s3: one segment keeps its model format; several keep the format they all
    // share, else neutral numbers (a first segment's currency or percent must not label a sum).
    const formats = segments.map(c => c.source.format);
    const format = formats.every(f => f === formats[0]) ? formats[0] : undefined;
    return { status: "ok", rows, excluded, overflow, received: labels.length, format,
        measureName: segments.map(c => c.source.displayName ?? "").filter(n => n).join(" + "), source: "segments",
        inputs: segments.map((c, k) => ({ role: roles[k], name: c.source.displayName ?? "" })),
        negative, negativeRoles: roles.filter((_, k) => negativeSeen[k]) };
}

/**
 * What the classes are ranked by, for the caption every style shows, the tooltips and the
 * accessible description (ruling 2026-11-17 s3). Each input reads as the author's display
 * name, else its role ("Segment 2", "Total"); a display name used by more than one input is
 * told apart by role. One input: its name. Several: "<sumLabel> (A + B + C)": a sum is never
 * presented as one model measure, and a measure name is never presented as a unit.
 */
export function rankingSource(inputs: AbcRankingInput[], roleLabel: (role: string) => string, sumLabel: string): { caption: string; names: string[] } {
    const raw = inputs.map(x => x.name || roleLabel(x.role));
    const names = raw.map((n, k) => raw.filter(m => m === n).length > 1 ? `${n} (${roleLabel(inputs[k].role)})` : n);
    return { caption: names.length === 1 ? names[0] : `${sumLabel} (${names.join(" + ")})`, names };
}

// ─── Settings ──────────────────────────────────────────────────────

export type AbcBoundaryRule = "before" | "after";
export type AbcStyle = "split" | "rows" | "twin";
export const ABC_STYLES: AbcStyle[] = ["split", "rows", "twin"];

export interface AbcSettingsInput {
    aCut: number;
    bCut: number;
    rule: AbcBoundaryRule;
    rowLimit: number;
}

export interface AbcSettingsCheck { ok: boolean; problem: "cutoffs" | "rowLimit" | null }

/** Finite 0 < aCut < bCut < 100; rowLimit an integer 1..ABC_ROW_LIMIT_MAX. No silent renormalisation. */
export function checkAbcSettings(s: AbcSettingsInput): AbcSettingsCheck {
    if (!Number.isFinite(s.aCut) || !Number.isFinite(s.bCut) || !(s.aCut > 0) || !(s.aCut < s.bCut) || !(s.bCut < 100)) {
        return { ok: false, problem: "cutoffs" };
    }
    if (!Number.isInteger(s.rowLimit) || s.rowLimit < 1 || s.rowLimit > ABC_ROW_LIMIT_MAX) {
        return { ok: false, problem: "rowLimit" };
    }
    return { ok: true, problem: null };
}

// ─── Classification ────────────────────────────────────────────────

export interface AbcRankedRow extends AbcInputRow {
    rank: number;
    cls: AbcClass;
    /** Value share of this row, 0..1 (scaled sums: no overflow). */
    share: number;
    /** Cumulative share before / after this row, 0..1. */
    cumBefore: number;
    cumAfter: number;
    /** Fix round 7 (review 7 F4): the raw value is positive. value / max can underflow to 0 (1e-100 beside 1e300),
     *  so a share of 0 is a zero only when this is false. */
    positive: boolean;
    /** A later ranked row holds a positive value: a cumulative share of 1 after this row is then partial. */
    tailPositive: boolean;
}

export interface AbcClassAggregate {
    cls: AbcClass;
    count: number;
    /** Raw value sum; null when it is not representable (overflow), never Infinity. */
    valueSum: number | null;
    itemShare: number;
    valueShare: number;
    /** valueShare / itemShare; null for an empty class (0/0 is unavailable, not Infinity). */
    concentration: number | null;
    /** Fix round 7 (review 7 F4): some member's raw value is positive (its valueShare and concentration may have
     *  underflowed to 0). */
    positive: boolean;
    /** Original category indexes of every member, in rank order. */
    members: number[];
}

export type AbcCompleteness = "complete" | "partial" | "unverified";

export type AbcModel =
    | {
        status: "ok";
        rows: AbcRankedRow[];
        classes: Record<AbcClass, AbcClassAggregate>;
        itemCount: number;
        valueTotal: number | null;
        excluded: number;
        settings: AbcSettingsInput;
    }
    | { status: "empty"; excluded: number }
    | { status: "negative"; negatives: number; excluded: number }
    | { status: "noPositiveTotal"; itemCount: number; excluded: number };

/** Deterministic rank order: value desc, then identity key, then original index. The label
 *  never breaks a tie: renaming a category must not move it between classes. */
export function rankRows(rows: AbcInputRow[], keyOf?: (row: AbcInputRow) => string): AbcInputRow[] {
    return rows.slice().sort((a, b) => {
        if (a.value !== b.value) return b.value - a.value;
        if (keyOf) {
            const ka = keyOf(a), kb = keyOf(b);
            if (ka !== kb) return ka < kb ? -1 : 1;
        }
        return a.index - b.index;
    });
}

/** Compensated (Neumaier) running sum: the error stays a few ulps of the total at any row count. */
class ExactSum {
    private sum = 0;
    private comp = 0;
    add(x: number): void {
        const t = this.sum + x;
        this.comp += Math.abs(this.sum) >= Math.abs(x) ? (this.sum - t) + x : (x - t) + this.sum;
        this.sum = t;
    }
    get value(): number { return this.sum + this.comp; }
}

/** Fix round 5 (item 5): an amount (overall, class or fold) as the compensated sum of its raw readings, so small
 *  values beside a large one still count ([1e16] + eleven 1s is 10000000000000012, not 1e16). Readings are finite
 *  and non-negative here; a sum past the number range (Infinity, or NaN from its compensation) is null, shown as
 *  "too large", never Infinity. */
export function rawAmount(values: number[]): number | null {
    const sum = new ExactSum();
    for (const v of values) sum.add(v);
    const total = sum.value;
    return Number.isFinite(total) ? total : null;
}

/** Ulps of the compared quantity inside which a running share and a cutoff count as equal. */
export const ABC_CUT_ULPS = 16;

/**
 * Compare a running scaled sum with cut% of the scaled total: running x 100 against
 * cut x total. Every operand is a scaled value (value / max, at most 1) summed with
 * compensation, so nothing overflows or underflows at 1e308 or 5e-324 scale, and the
 * tolerance (ABC_CUT_ULPS ulps of the larger side) does not grow with the row count.
 * The tolerance applies to the computed quantities, AFTER scaling by the max and the
 * multiplications, not to the exact shares: scaling and summation add their own rounding,
 * so this is not a strict bound against exact arithmetic. Inputs whose running share lies
 * within roughly 1e-12 percentage points of a cutoff may fall either side (measured: one
 * 3.85e-13 points from a cutoff of ~100 against the nominal 16 x 2^-52 x 100 = 3.55e-13;
 * tests X06 keeps misses within 2x nominal). Farther than that, ordering is exact; at
 * 30,000 equal rows a cutoff 1e-12 points off a boundary is distinguished (X01).
 * Returns -1 below, 0 equal, 1 above.
 */
export function compareShareToCut(running: number, total: number, cut: number): -1 | 0 | 1 {
    const lhs = running * 100, rhs = cut * total;
    const tolerance = ABC_CUT_ULPS * Number.EPSILON * Math.max(Math.abs(lhs), Math.abs(rhs));
    if (lhs < rhs - tolerance) return -1;
    if (lhs > rhs + tolerance) return 1;
    return 0;
}

/** Saved "Individual Rows Before Folding" as the visual uses it: rounded and held to
 *  1..ABC_ROW_LIMIT_MAX (the pane validators' range); a non-number reads as the default 6. */
export function clampRowLimit(value: unknown): number {
    const n = Number(value);
    if (!Number.isFinite(n)) return 6;
    return Math.min(ABC_ROW_LIMIT_MAX, Math.max(1, Math.round(n)));
}

/**
 * Classify by cumulative value share, once, before any folding or styling.
 *  before (default): class from the share BEFORE the item is added; the item
 *    that crosses a cutoff stays in the class it completes (A gets 90 of [90,10]).
 *  after: class from the share INCLUDING the item: A when <= aCut, B when <= bCut.
 * Zero-valued items are C under either rule and count as items. Negative readings
 * reject the calculation (a negative biases the denominator). Shares and cutoffs use
 * compensated sums of value/max (compareShareToCut), so 1e308- and 5e-324-scale inputs
 * never overflow or vanish; a running share within roughly 1e-12 points of a cutoff may
 * fall either side (see compareShareToCut), anything farther classifies exactly.
 */
export function classifyAbc(
    rows: AbcInputRow[], excluded: number, settings: AbcSettingsInput, keyOf?: (row: AbcInputRow) => string
): AbcModel {
    if (rows.length === 0) return { status: "empty", excluded };
    const negatives = rows.filter(r => r.value < 0).length;
    if (negatives > 0) return { status: "negative", negatives, excluded };
    const ranked = rankRows(rows, keyOf);
    const maxValue = ranked[0].value;
    if (!(maxValue > 0)) return { status: "noPositiveTotal", itemCount: rows.length, excluded };

    const scaled = ranked.map(r => r.value / maxValue);
    const totalSum = new ExactSum();
    for (const v of scaled) totalSum.add(v);
    const scaledTotal = totalSum.value;
    const rawTotal = rawAmount(ranked.map(r => r.value));

    const out: AbcRankedRow[] = [];
    const running = new ExactSum();
    for (let i = 0; i < ranked.length; i++) {
        const sumBefore = running.value;
        running.add(scaled[i]);
        const sumAfter = i === ranked.length - 1 ? scaledTotal : running.value;
        let cls: AbcClass;
        if (ranked[i].value === 0) cls = "C";
        else if (settings.rule === "after") {
            cls = compareShareToCut(sumAfter, scaledTotal, settings.aCut) <= 0 ? "A" : compareShareToCut(sumAfter, scaledTotal, settings.bCut) <= 0 ? "B" : "C";
        } else {
            cls = compareShareToCut(sumBefore, scaledTotal, settings.aCut) < 0 ? "A" : compareShareToCut(sumBefore, scaledTotal, settings.bCut) < 0 ? "B" : "C";
        }
        out.push({
            ...ranked[i], rank: i + 1, cls, share: scaled[i] / scaledTotal, cumBefore: sumBefore / scaledTotal, cumAfter: sumAfter / scaledTotal,
            positive: ranked[i].value > 0, tailPositive: i + 1 < ranked.length && ranked[i + 1].value > 0,
        });
    }

    const classes = {} as Record<AbcClass, AbcClassAggregate>;
    for (const cls of ABC_CLASSES) {
        const members = out.filter(r => r.cls === cls);
        const scaledSum = new ExactSum();
        for (const m of members) scaledSum.add(m.value / maxValue);
        const rawSum = rawAmount(members.map(m => m.value));
        const itemShare = members.length / out.length;
        const valueShare = scaledSum.value / scaledTotal;
        classes[cls] = {
            cls,
            count: members.length,
            valueSum: rawSum,
            itemShare,
            valueShare,
            concentration: members.length > 0 ? valueShare / itemShare : null,
            positive: members.some(m => m.positive),
            members: members.map(m => m.index),
        };
    }
    return {
        status: "ok", rows: out, classes, itemCount: out.length,
        valueTotal: rawTotal, excluded, settings,
    };
}

/** Completeness from the host marker; a received count equal to the cap is unverified, not proof of truncation. */
export function completenessOf(hasSegment: boolean, received: number, cap = ABC_ROW_CAP): AbcCompleteness {
    if (hasSegment) return "partial";
    if (received >= cap) return "unverified";
    return "complete";
}

// ─── Folding (style B) ─────────────────────────────────────────────

export interface AbcFold {
    cls: AbcClass;
    count: number;
    valueSum: number | null;
    share: number;
    cumBefore: number;
    cumAfter: number;
    /** Fix round 7 (review 7 F4): some member is positive (share may have underflowed); a row ranked above the fold
     *  is positive (cumBefore may have underflowed); a row ranked below it is positive (cumAfter of 1 is partial). */
    positive: boolean;
    beforePositive: boolean;
    tailPositive: boolean;
    members: number[];
}

export type AbcViewRow = { kind: "item"; row: AbcRankedRow } | { kind: "fold"; fold: AbcFold };

/**
 * The first `rowLimit` ranked rows individually (a GLOBAL count of individual rows,
 * not per class), then at most one fold per class for that class's remaining members,
 * in rank/class order. Never folds across classes, omits empty folds, keeps a
 * one-member fold as a fold. Changes nothing about classification or shares.
 */
export function foldRows(rows: AbcRankedRow[], rowLimit: number): AbcViewRow[] {
    const view: AbcViewRow[] = [];
    const limit = Math.max(0, Math.floor(rowLimit));
    for (let i = 0; i < rows.length && i < limit; i++) view.push({ kind: "item", row: rows[i] });
    const rest = rows.slice(limit);
    for (const cls of ABC_CLASSES) {
        const members = rest.filter(r => r.cls === cls);
        if (members.length === 0) continue;
        let share = 0;
        for (const m of members) share += m.share;
        view.push({
            kind: "fold",
            fold: {
                cls, count: members.length, valueSum: rawAmount(members.map(m => m.value)), share,
                cumBefore: members[0].cumBefore, cumAfter: members[members.length - 1].cumAfter,
                members: members.map(m => m.index),
                positive: members.some(m => m.positive), beforePositive: members[0].rank > 1,
                tailPositive: members[members.length - 1].tailPositive,
            },
        });
    }
    return view;
}
