// 1180.2.4 Many Rows (Now vs Then 1.1.0.35 rejected 2026-12-12: "stops responding" at 100,004 rows; same class here).
// The host still hands the visual up to the dataReductionAlgorithm cap (30000, capabilities.json),
// but drawing every row costs layout time that grows faster than the row count, so only the first
// ROW_RENDER_LIMIT rows in display order are drawn and a notice states how many were received.
// Below the limit nothing changes. Guarded by tests/rowlimit-unit.cjs; do not remove without
// re-running the Many Rows bench (tests/README.md, "Many Rows").
export const ROW_RENDER_LIMIT = 1000;

export function limitRows<T>(rows: T[], limit: number = ROW_RENDER_LIMIT): { rows: T[]; total: number; limited: boolean } {
    const total = rows.length;
    if (total <= limit) return { rows, total, limited: false };
    return { rows: rows.slice(0, limit), total, limited: true };
}
