/*
 *  Fix round 8 (T2; owner 2026-11-21, "Yes shared format for numbers"): every number this visual prints goes through the
 *  shared formatModelNumber. Model values already did (formatDuration, abcAmountText, formatTick with a model format);
 *  the figures the visual derives itself (shares, multiples, delta chips, counts, cutoffs, axis ticks with no model
 *  format) are printed here with a format string written for the precision they need: no grouping unless the figure is a
 *  count, the percent sign through the format, the host locale's separators. None of these formats on its own.
 */
import { formatModelNumber } from "./shared/numberFormat";

let hostLocale: string | undefined;

/** The host locale every derived figure prints in (set at the top of each update). */
export function setNumberLocale(locale: string | null | undefined): void {
    hostLocale = locale || undefined;
}

/** A decimal pattern with exactly `decimals` places and no grouping comma: "0", "0.0", "0.00", ... */
export function plainPattern(decimals: number): string {
    return decimals > 0 ? `0.${"0".repeat(decimals)}` : "0";
}

/** A plain figure with exactly `decimals` places, no thousands separator (an axis tick with no model format). */
export function fixedText(n: number, decimals: number): string {
    return formatModelNumber(n, plainPattern(decimals), hostLocale);
}

/** A figure in exponent form with `decimals` mantissa places (an axis step finer than 20 decimals). */
export function exponentText(n: number, decimals: number): string {
    return formatModelNumber(n, `${plainPattern(decimals)}E+0`, hostLocale);
}

/** A share of a whole (0..1) as a percentage: `decimals` places, the format's own percent scaling. */
export function shareText(share: number, decimals = 1): string {
    return formatModelNumber(share, `${plainPattern(decimals)}%`, hostLocale);
}

/** A figure already in percent units, whole (the Time breakdown delta chip): the quoted percent sign is text. */
export function percentUnitsText(n: number): string {
    return formatModelNumber(n, "0\"%\"", hostLocale);
}

/** A category caption (class sweep 2026-11-23, registered): a numeric category prints through its column's model format,
 *  or with none through the shared formatter's General rule (1234.56789 -> "1234.568", "1234,568" under de-DE), in the
 *  host locale; text and every other value print as before (String). Identity never reads this text. */
export function categoryText(raw: unknown, format?: string | null): string {
    if (typeof raw === "number") return formatModelNumber(raw, format || undefined, hostLocale);
    return raw == null ? "" : String(raw);
}

/** A count of items, rows or segments: grouped, as a count reads ("1,234 rows"). */
export function countText(n: number): string {
    return formatModelNumber(n, "#,0", hostLocale);
}

/** A concentration multiple with `decimals` places and the multiplication sign. */
export function multipleText(r: number, decimals: number): string {
    return formatModelNumber(r, `${plainPattern(decimals)}"×"`, hostLocale);
}

/** A configured cutoff on the chart: at most one decimal, no trailing zero ("80", "80.5"). */
export function cutLabelText(v: number): string {
    return formatModelNumber(v, "0.#", hostLocale);
}

/** A configured value exactly as set, for rule text: the places of its shortest round-trip form (99.99999999999999
 *  keeps its fourteen), in exponent form when that needs more than 20 places or the plain form would not read back as
 *  the same number (1e-21 reads 1E-21, never 0). */
export function exactText(v: number): string {
    const shortest = String(v);
    const m = /^-?(\d)(?:\.(\d+))?e([+-]\d+)$/i.exec(shortest);
    const mantissa = m ? (m[2] || "").length : 0;
    const places = m ? Math.max(0, mantissa - Number(m[3])) : (shortest.split(".")[1] || "").length;
    const plain = plainPattern(places);
    if (places <= 20 && Number(formatModelNumber(v, plain, "en-US")) === v) return formatModelNumber(v, plain, hostLocale);
    return formatModelNumber(v, `${plainPattern(mantissa)}E+0`, hostLocale);
}
