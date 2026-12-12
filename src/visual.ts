"use strict";

import powerbi from "powerbi-visuals-api";
import "./../style/visual.less";
import VisualConstructorOptions = powerbi.extensibility.visual.VisualConstructorOptions;
import VisualUpdateOptions = powerbi.extensibility.visual.VisualUpdateOptions;
import IVisual = powerbi.extensibility.visual.IVisual;
import IVisualHost = powerbi.extensibility.visual.IVisualHost;
import IVisualEventService = powerbi.extensibility.IVisualEventService;
import ISelectionManager = powerbi.extensibility.ISelectionManager;
import ISelectionId = powerbi.visuals.ISelectionId;
import ITooltipService = powerbi.extensibility.ITooltipService;
import VisualTooltipDataItem = powerbi.extensibility.VisualTooltipDataItem;
import ILocalizationManager = powerbi.extensibility.ILocalizationManager;
import DataView = powerbi.DataView;

import { FormattingSettingsService } from "powerbi-visuals-utils-formattingmodel";
import { dataViewWildcard } from "powerbi-visuals-utils-dataviewutils";
import { ColorHelper } from "powerbi-visuals-utils-colorutils";
import { VisualFormattingSettingsModel, TimeBreakdownSettings, AxisSettingsCard, textAlignFor } from "./settings";
import { parseDataView, TimeBreakdownData, TimeBreakdownRow } from "./dataParser";
import { toRgba, compositeOver, surfaceTone, contrastInk, contrastRatio, mutedInk } from "./shared/colorHelpers";
import { formatModelNumber, fractionDigitsFor } from "./shared/numberFormat";
import { countText, exponentText, fixedText, percentUnitsText, setNumberLocale } from "./numberText";

// v3 appearance engine (frozen, 01-15) — accent token, dim-theme
// surfaces, the corner-bracket card signature, the capped/reduced-
// motion-aware settle() helper, and the single HC fallback rule.
// Consumed read-only (D-11). Segment colours themselves resolve through
// the EXISTING segment1/2/3Color pickers (their static defaults now ship
// the v3 categorical ramp — spectrumRamp(index, 3) — see settings.ts);
// this file never forks a second categorical-ramp computation.
import { Theme, accentToken, bandColor } from "./shared/bandEngine";
import { surfaceTokens, TABULAR_NUMS } from "./shared/designTokens";
import { makeCornerBrackets, CardSignatureHandle } from "./shared/cardSignature";
import { applyCardSignature } from "./shared/cardSignatureSettings";
import { resolveBorder } from "./shared/borderSettings";
import { settle, MOTION_MAX_MS } from "./shared/motion";
import { applyHighContrast } from "./shared/highContrast";
import { ResolvedCodexTheme, resolveCodexTheme, neonColorFor, neonFilter, flareHexFor, forcedInk, isFxResolved } from "./shared/codexThemeSettings";

import * as d3 from "d3";
import { LicenseGate } from "./shared/licensing";
import { mix } from "./shared/designTokens";
import { AbcBinding, AbcClass, AbcCompleteness, AbcInputRow, AbcRankingInput, AbcSettingsInput, ABC_CLASSES, ABC_ROW_CAP, bindAbc, checkAbcSettings, clampRowLimit, classifyAbc, completenessOf, foldRows, rankingSource } from "./abc";
import { ABC_PADDING_DEFAULTS, Insets, TB_PADDING_DEFAULTS, clampPadding, clearStrokes, holdRequested, samePadding, yieldAbcPadding, yieldTbPadding } from "./padding";
import { ABC_CHROME_SHED, ABC_MAX_SHED, ABC_ROWS_BARE, ABC_ROWS_FIGURELESS, ABC_TWIN_FIGURELESS, AbcClassColours, AbcHost, AbcMark, AbcPalette, classShareTexts, cutExact, multiple, renderClassRows, renderSplitShares, renderTwinShares } from "./abcRenderers";

/** Unique ids for the per-render ABC accessible description (aria-describedby target). */
let abcDescriptionSeq = 0;

/** What a viewer reads in the ABC body: every visible element's own text with its class and
 *  font size, and the style root's classes (review F3 compares it across paddings). */
function abcContentSignature(body: HTMLElement): string {
    const out: string[] = [];
    body.querySelectorAll<HTMLElement>("*").forEach(e => {
        if (getComputedStyle(e).display === "none") return;
        const own = Array.from(e.childNodes).filter(t => t.nodeType === 3).map(t => (t.textContent || "").trim()).join(" ").trim();
        if (own) out.push(`${e.className}|${own}|${getComputedStyle(e).fontSize}`);
    });
    const root = body.firstElementChild as HTMLElement | null;
    out.push(`root:${root ? root.className : ""}`);
    return out.sort().join("\n");
}

/**
 * Shown wherever the data provides no duration to report (NEXUS cycle-13 §3).
 * An absent reading is a gap, never a measured zero — an all-blank row and an
 * observed all-zero row must not print the same "0 min".
 */
const NO_VALUE = "—";

/**
 * roundedRectPath(x, y, w, h, rTL, rTR, rBR, rBL): a rounded-rect SVG
 * path with an independent radius per corner — SVG's native `rect`
 * only supports one uniform rx/ry, but the LED-gap segment run (§5)
 * needs BIGGER radius on the outer caps of the whole run and a smaller
 * radius on every inner-adjacent edge, so each segment is drawn as its
 * own path rather than a `<rect>`.
 */
function roundedRectPath(x: number, y: number, w: number, h: number, rTL: number, rTR: number, rBR: number, rBL: number): string {
    const maxR = Math.min(w, h) / 2;
    const tl = Math.min(rTL, maxR), tr = Math.min(rTR, maxR), br = Math.min(rBR, maxR), bl = Math.min(rBL, maxR);
    return `M ${x + tl} ${y} ` +
        `H ${x + w - tr} ` +
        `A ${tr} ${tr} 0 0 1 ${x + w} ${y + tr} ` +
        `V ${y + h - br} ` +
        `A ${br} ${br} 0 0 1 ${x + w - br} ${y + h} ` +
        `H ${x + bl} ` +
        `A ${bl} ${bl} 0 0 1 ${x} ${y + h - bl} ` +
        `V ${y + tl} ` +
        `A ${tl} ${tl} 0 0 1 ${x + tl} ${y} Z`;
}

export class Visual implements IVisual {
    private host: IVisualHost & { allowInteractions?: boolean };
    private target: HTMLElement;
    private scrollContainer: d3.Selection<HTMLDivElement, unknown, null, undefined>;
    private svg: d3.Selection<SVGSVGElement, unknown, null, undefined>;
    private backgroundRect: d3.Selection<SVGRectElement, unknown, null, undefined>;
    private borderRect: d3.Selection<SVGRectElement, unknown, null, undefined>;
    private titleEl: d3.Selection<SVGTextElement, unknown, null, undefined>;
    private container: d3.Selection<SVGGElement, unknown, null, undefined>;
    private formattingSettings: VisualFormattingSettingsModel = new VisualFormattingSettingsModel();
    private formattingSettingsService: FormattingSettingsService;
    private events: IVisualEventService;
    private selectionManager: ISelectionManager;
    private localizationManager: ILocalizationManager;
    private tooltipService: ITooltipService;
    private isHighContrast: boolean = false;
    private highContrastForeground: string = "";
    private highContrastBackground: string = "";
    private surfaceHex: string = "#ffffff";

    // ─── Nexus Codex Theme (#819) ──────────────────────────────────────
    // Resolved ONCE per update() and routed from there into render() /
    // renderEmpty() — this visual must never resolve the card twice, or a
    // row could paint against a surface the card no longer describes.
    // Auto reproduces the shipped derivation exactly (surfaceTone of the
    // composited Background fill); Dark/Light/Neon own the surface, and
    // with it every ink this visual adapts to that surface.
    private codex: ResolvedCodexTheme = resolveCodexTheme(undefined, {
        hcActive: false, autoTheme: "light", autoBgHex: "#ffffff",
        autoTransparencyPct: 100, behindHex: "#ffffff",
    });

    /** A forced mode (Dark/Light/Neon) owns the TEXT inks against its own
     *  surface: a swatch the author picked for a white card is not a choice
     *  about the Codex dark surface. Accent, band, segment and fx-rule
     *  colours stay the author's. Auto keeps every pane ink untouched. */
    private get inkOverride(): boolean {
        return this.codex.mode !== "auto";
    }

    // State for tooltips and cross-filtering
    private rowSelectionIds: ISelectionId[] = [];
    private categoricalCategories: powerbi.DataViewCategoryColumn | undefined;
    private totalColorHelper: ColorHelper | null = null;
    // Conditional formatting (fx) state — Category label colour (TEXT-02).
    private categoryColorHelper: ColorHelper | null = null;
    private segmentColorHelpers: ColorHelper[] = [];
    // Desktop 2026-11-28 wildcard constant: pane metadata objects of the
    // current dataView, and the per-dataView cache of wildcardConstantInk.
    private metadataObjects: powerbi.DataViewObjects | undefined;
    private wildcardInkCache: { src: unknown; inks: Map<string, string> } = { src: null, inks: new Map() };

    // v3 card signature — one accent-tinted corner-bracket pair for the
    // whole card (a multi-row list visual, like Progress Bar Card/Now vs
    // Then — the accent cyan is the card's own identity, distinct from
    // any segment's categorical colour).
    private cornerSignature: CardSignatureHandle | null = null;

    // v3 motion — only re-settles a row's total label when its displayed
    // text changes, tracked per category so a full-rebuild render()
    // doesn't replay the settle animation on every update.
    private lastTotalByCategory: Map<string, string> = new Map();

    private licenseGate: LicenseGate;

    private lastUpdateOptions: VisualUpdateOptions | null = null;
    private destroyed = false;

    // ─── ABC Classification (#1140) ────────────────────────────────────
    /** The ABC layer: an HTML box over the SVG surface, present only in ABC mode. */
    private abcLayer: HTMLDivElement | null = null;
    /** Content padding: the legacy content group's x shift this render (left - 12). */
    private legacyPadDx = 0;
    /** Applied left side of the legacy surface (Content padding) and, when the side was moved
     *  in from today's 12px, the Y title's measured baseline in container units (review F4). */
    private legacyPadLeft = 12;
    private yTitleBaseline: number | null = null;
    /** Visually hidden rule (and incomplete-data) text every ABC mark references via aria-describedby. */
    private abcDescription: HTMLElement | null = null;
    /** Member selection keys of every ABC mark this render (selection state, no DOM attribute). */
    private abcMarkKeys: Map<HTMLElement, string[]> = new Map();
    /** The selection id behind every key a row (data-key) or ABC mark member carries, so a selection is matched by
     *  identity (ISelectionId.equals), never by getKey() text (desk4, certified bug class: a bookmark restore hands
     *  back ids rebuilt from saved selectors, equal to the marks' ids with another getKey() text). */
    private idByKey: Map<string, ISelectionId> = new Map();
    // The notices of this render: full and short text (fix round 4, item 1: compactAbcNotices).
    private abcNoticeTexts: Array<{ line: HTMLElement; full: string; short: string }> = [];
    // The explanatory state's short form of this render (fix round 5, item 1: fitAbcState).
    private abcStateShort: HTMLElement | null = null;
    /** Removers for every listener bound to an ABC mark (released before each render). */
    private abcListeners: Array<() => void> = [];


    constructor(options: VisualConstructorOptions) {

        // NO FREE TIER — an unlicensed user gets the whole visual blocked.

        // The check is async, so re-run the last update once it resolves.

        this.licenseGate = new LicenseGate(options.host, () => {

            if (this.lastUpdateOptions) this.update(this.lastUpdateOptions);

        });
        this.host = options.host;
        this.target = options.element;
        this.events = options.host.eventService;
        this.selectionManager = this.host.createSelectionManager();
        this.tooltipService = options.host.tooltipService;
        this.localizationManager = this.host.createLocalizationManager();
        // The localization manager resolves displayNameKey (Content padding's names come from
        // the resource strings); no card before Content padding carries a displayNameKey.
        this.formattingSettingsService = new FormattingSettingsService(this.localizationManager);

        this.scrollContainer = d3.select(options.element)
            .append("div")
            .attr("class", "time-breakdown-scroll")
            .style("width", "100%")
            .style("height", "100%")
            .style("overflow", "auto")
            .style("position", "relative");

        this.svg = this.scrollContainer
            .append("svg")
            .attr("class", "time-breakdown")
            // Block-level so the SVG has no inline descender gap: when its
            // height exactly equals the scroll container (tile-fill case) an
            // inline SVG's baseline whitespace overflows by a few px and
            // spuriously triggers BOTH scrollbars.
            .style("display", "block");

        // Dedicated background layer (D-05) — persistent SVG rect, first
        // child so it never paints over row/legend content. Never whole-
        // root/target opacity.
        this.backgroundRect = this.svg.append("rect").attr("class", "time-breakdown-bg");

        // Iframe-internal title (Policy 1180.2.5) — persistent SVG text,
        // shown/hidden per update() via showTitle/titleText (D-14).
        this.titleEl = this.svg.append("text").attr("class", "time-breakdown-title");

        this.container = this.svg.append("g");
        // Visual's own Border card — a stroke-rect sibling appended AFTER the
        // content <g> so it frames on top; sized/styled per render. (Content is
        // cleared via container.selectAll, so this persistent rect survives.)
        this.borderRect = this.svg.append("rect").attr("class", "time-breakdown-border").attr("fill", "none").style("display", "none");

        // Corner-bracket card signature — accent-tinted (the card's own
        // cyan identity, not any single segment's categorical colour),
        // appended to the scroll container (an HTML overlay above the
        // SVG, pointer-events:none) so it paints above every row.
        const initialHc = applyHighContrast(this.host.colorPalette, { fallbackColor: accentToken("dark") });
        this.cornerSignature = makeCornerBrackets(
            this.scrollContainer.node() as HTMLElement,
            initialHc.color,
            { variant: "cornerBracket", mirror: true }
        );
        applyCardSignature(this.cornerSignature, undefined, {
            autoHex: initialHc.color, hcActive: initialHc.active, hcColor: initialHc.color, mirror: true,
            flareHex: flareHexFor(this.codex),
        });

        // Context menu
        d3.select(this.target)
            .on("contextmenu.timeBreakdown", (e: MouseEvent) => {
                if (this.host.allowInteractions !== false) {
                    this.selectionManager.showContextMenu({} as ISelectionId, { x: e.clientX, y: e.clientY });
                }
                e.preventDefault();
            })
            .on("click.timeBreakdown", () => {
                if (this.host.allowInteractions !== false) this.selectionManager.clear().then(() => this.applySelection());
            });

        this.selectionManager.registerOnSelectCallback(ids => this.applySelection(ids));
        this.svg.attr("role", "listbox").attr("aria-label", "Time breakdown").attr("aria-multiselectable", "true");
    }

    public update(options: VisualUpdateOptions): void {
        if (this.destroyed) return;
        this.events.renderingStarted(options);
        this.lastUpdateOptions = options;
        setNumberLocale(this.host?.locale);

        if (this.licenseGate.blockedThisFrame(options.dataViews)) {
            this.target.style.display = "none";
            this.events.renderingFinished(options);
            return;
        }
        this.target.style.display = "";
        try {
            // High contrast detection
            const colorPalette = this.host.colorPalette as any;
            if (colorPalette.isHighContrast) {
                this.isHighContrast = true;
                this.highContrastForeground = colorPalette.foreground.value;
                this.highContrastBackground = colorPalette.background.value;
            } else {
                this.isHighContrast = false;
            }

            const dv: DataView = options.dataViews?.[0];
            this.formattingSettings = this.formattingSettingsService
                .populateFormattingSettingsModel(VisualFormattingSettingsModel, dv ?? { metadata: { columns: [] } });
            // Display Mode (#1140): unknown/missing enum values back to their defaults
            // (mode Time breakdown); pane visibility changes only in ABC mode.
            this.formattingSettings.resetUnknownEnums((dv?.metadata?.objects as any)?.contentPadding);

            // ─── v3 theme pick + single HC fallback rule, computed once
            // and reused everywhere colour is resolved below (§8, D-16:
            // this visual's own Background card is the source of truth
            // for whether the card reads as a dark or light surface).
            const bgSettingsForTheme = this.formattingSettings.background;
            const bgHexForTheme = bgSettingsForTheme.backgroundColor.value?.value ?? "#ffffff";
            const bgTransparencyForTheme = bgSettingsForTheme.transparency.value ?? 100;
            const behindHex = colorPalette.background?.value ?? "#ffffff";
            this.surfaceHex = this.isHighContrast ? this.highContrastBackground
                : compositeOver(bgHexForTheme, bgTransparencyForTheme, behindHex);
            const autoTheme: Theme = surfaceTone(this.surfaceHex);
            // ─── Nexus Codex Theme (#819): ONE switch above the automatic
            // pick. Auto returns exactly the values derived above (zero
            // pixel change); Dark/Light/Neon paint the Codex surface at the
            // card's own Surface Transparency and force the token set. HC
            // has already collapsed to Auto inside the resolver, so this
            // file adds no high-contrast branch of its own.
            this.codex = resolveCodexTheme(this.formattingSettings.codexTheme, {
                hcActive: this.isHighContrast,
                autoTheme,
                autoBgHex: bgHexForTheme,
                autoTransparencyPct: bgTransparencyForTheme,
                behindHex,
            });
            const theme: Theme = this.codex.theme;
            // Every ink in this visual adapts against this.surfaceHex, so
            // re-pointing it at the Codex surface is what makes the forced
            // modes legible — the per-site inkOverride clauses below only
            // handle the swatches that today adapt ONLY at their default.
            // Fix round 8 (T3; owner 2026-11-21): a Background colour the author set is painted verbatim in every
            // mode outside high contrast, at the Background card's own transparency; the forced mode's tokens still
            // paint everything the author left unset. (The shared codexThemeSettings.ts does not keep it: recorded
            // for a shared round in tests/README.md.)
            const bgSet = (dv?.metadata?.objects as any)?.background?.backgroundColor != null;
            if (this.inkOverride && bgSet && !this.isHighContrast) {
                this.codex = { ...this.codex, bgHex: bgHexForTheme, transparencyPct: bgTransparencyForTheme,
                    surfaceHex: compositeOver(bgHexForTheme, bgTransparencyForTheme, behindHex) };
            }
            if (this.inkOverride) this.surfaceHex = this.codex.surfaceHex;
            const hc = applyHighContrast(colorPalette, { fallbackColor: accentToken(theme) });

            applyCardSignature(this.cornerSignature, this.formattingSettings.cardSignature, {
                autoHex: neonColorFor(accentToken(theme), this.codex),
                flareHex: flareHexFor(this.codex),
                hcActive: hc.active,
                hcColor: hc.color,
                mirror: true,
                glowMix: hc.active ? 0 : this.codex.neon ? this.codex.glow : (theme === "dark" ? 55 : 0),
                muted: false,
            });

            // ─── ABC Classification (#1140) — dispatched BEFORE the Time breakdown
            // parse. Time breakdown (absent/invalid mode included) falls through to the
            // unchanged statements below; the ABC layer exists only after an ABC render.
            if (this.formattingSettings.isAbc) {
                this.renderAbc(options, dv, theme, hc);
                this.events.renderingFinished(options);
                return;
            }
            if (this.abcLayer) this.clearAbc();

            // 1180.2.4 Many Rows: the row-limit notice belongs to the previous update only.
            this.scrollContainer.selectAll(".tb-row-limit-notice").remove();
            const data = parseDataView(dv);
            if (!data || data.rows.length === 0) {
                this.renderEmpty(options, theme, hc);
                this.events.renderingFinished(options);
                return;
            }

            // Build selection IDs per row
            const categories = dv.categorical?.categories?.[0];
            this.categoricalCategories = categories;
            this.metadataObjects = dv.metadata?.objects;
            this.rowSelectionIds = [];
            this.idByKey.clear();
            if (categories) {
                for (let i = 0; i < categories.values.length; i++) {
                    this.rowSelectionIds.push(
                        this.host.createSelectionIdBuilder()
                            .withCategory(categories, i)
                            .createSelectionId()
                    );
                }
            }

            // ─── Conditional formatting (fx) wiring — Total Colour
            // (TRANS-04). A bare `instanceKind: ConstantOrRule` in
            // settings.ts does not make the fx button functional on its own
            // — it also needs a `selector` (dataViewWildcard, so a rule can
            // match this measure's category instances/totals) and an
            // `altConstantSelector` bound to a concrete selectionId for the
            // "set for all" swatch edit path. Resolved per-row at render via
            // ColorHelper.getColorForMeasure against each category's own
            // per-instance object overrides (categoricalCategories.objects[rowIndex]).
            const s = this.formattingSettings.timeBreakdownCard;
            s.totalColor.selector = dataViewWildcard.createDataViewWildcardSelector(
                dataViewWildcard.DataViewWildcardMatchingOption.InstancesAndTotals
            );
            s.totalColor.altConstantSelector = undefined; // card-level constant persistence: swatch edits apply to ALL instances + round-trip into the pane (first-instance binding persisted a row-0-only override); fx rules stay per-instance via the wildcard selector;
            this.totalColorHelper = new ColorHelper(
                this.host.colorPalette,
                { objectName: "timeBreakdownStyle", propertyName: "totalColor" },
                s.totalColor.value.value
            );

            // ─── Conditional formatting (fx) wiring — Category Label
            // Colour (TEXT-02). Same wildcard-selector + altConstantSelector
            // + ColorHelper.getColorForMeasure pattern as Total Colour
            // above, resolved per-row against each category's own
            // per-instance object overrides.
            s.categoryColor.selector = dataViewWildcard.createDataViewWildcardSelector(
                dataViewWildcard.DataViewWildcardMatchingOption.InstancesAndTotals
            );
            s.categoryColor.altConstantSelector = undefined; // card-level constant persistence: swatch edits apply to ALL instances + round-trip into the pane (first-instance binding persisted a row-0-only override); fx rules stay per-instance via the wildcard selector;
            this.categoryColorHelper = new ColorHelper(
                this.host.colorPalette,
                { objectName: "timeBreakdownStyle", propertyName: "categoryColor" },
                s.categoryColor.value.value
            );
            this.segmentColorHelpers = [s.segment1Color, s.segment2Color, s.segment3Color].map((slice, index) => {
                slice.selector = dataViewWildcard.createDataViewWildcardSelector(
                    dataViewWildcard.DataViewWildcardMatchingOption.InstancesAndTotals
                );
                slice.altConstantSelector = undefined;
                return new ColorHelper(this.host.colorPalette,
                    { objectName: "timeBreakdownStyle", propertyName: `segment${index + 1}Color` }, slice.value.value);
            });

            const w = Math.max(0, options.viewport.width);
            const h = Math.max(0, options.viewport.height);
            // Set viewport size on scroll container; render will compute actual content size
            // (ABC mode clips it: fix round 7; the constructor's overflow comes back unchanged)
            this.scrollContainer.style("width", w + "px").style("height", h + "px").style("overflow", "auto");

            // Content padding (layout arithmetic, never on options.element): the rows lay out in
            // a width narrowed by the sides' change from today's 12px and move by (left - 12,
            // top - 8). At the defaults nothing below changes and no attribute is written.
            const reqPad = this.requestedPadding(TB_PADDING_DEFAULTS);
            const strokes = this.strokeExtents(options);
            const pad = clearStrokes(yieldTbPadding(holdRequested(reqPad, TB_PADDING_DEFAULTS, strokes), w), reqPad, TB_PADDING_DEFAULTS, strokes);
            const padded = !samePadding(pad, TB_PADDING_DEFAULTS);
            const dx = pad.left - TB_PADDING_DEFAULTS.left, dy = pad.top - TB_PADDING_DEFAULTS.top;
            const innerW = Math.max(0, w - dx - (pad.right - TB_PADDING_DEFAULTS.right));
            this.legacyPadDx = dx;
            this.legacyPadLeft = pad.left;
            let contentH = this.render(data, innerW, theme, hc);
            // desk13: rows taller than the card scroll with a real vertical scrollbar (4ac85e0, as main), which
            // takes its width out of the scroll box; laid out at the full width, the legend ran under it ("At scen…"
            // at 400x250) and the card scrolled sideways. Measure the bar with the content at its real height and
            // lay out once more in what is left. Where nothing scrolls (or the page hides scrollbars) bar is 0 and
            // nothing changes.
            let layoutW = w;
            const scrollEl = this.scrollContainer.node() as HTMLElement | null;
            if (scrollEl) {
                this.svg.attr("width", 0).attr("height", Math.max(contentH + dy + pad.bottom, h));
                const bar = Math.max(0, scrollEl.offsetWidth - scrollEl.clientWidth);
                if (bar > 0 && bar < w) {
                    layoutW = w - bar;
                    contentH = this.render(data, Math.max(0, innerW - bar), theme, hc);
                }
            }
            this.container.attr("transform", padded ? `translate(${dx},${dy})` : null);
            this.titleEl.attr("transform", padded ? `translate(${dx},${this.titleDy(Math.max(dy, -4), reqPad.top !== TB_PADDING_DEFAULTS.top, strokes.top)})` : null);
            this.applySelection();
            // Fill the tile ("flexible like all the others"): when the natural
            // content is SHORTER than the viewport, stretch the card (svg +
            // background + border) to the full height so there's no dead
            // bottom strip; when TALLER, keep contentH so the scroll container
            // shows scrollbars.
            const fillH = Math.max(contentH + dy + pad.bottom, h);
            this.svg.attr("width", layoutW).attr("height", fillH);
            // 1180.2.4 Many Rows (src/rowLimit.ts): more rows were received than are drawn; say so under the rows.
            if (data.receivedRows > data.rows.length) {
                const count = (v: number): string => v.toLocaleString(this.host?.locale || undefined);
                this.scrollContainer.append("div")
                    .classed("tb-row-limit-notice", true)
                    .style("font", "11px Segoe UI, Tahoma, Geneva, Verdana, sans-serif")
                    .style("padding", "6px 12px 8px")
                    .style("color", this.isHighContrast ? this.highContrastForeground : mutedInk(this.adaptiveInk(), this.surfaceHex))
                    .text(this.localizationManager.getDisplayName("Visual_RowLimit")
                        .replace("{0}", count(data.rows.length)).replace("{1}", count(data.receivedRows)));
            }

            // ─── Dedicated background layer (D-05) ─────────────────────
            // Suite-wide shared Background card (Colour + Transparency,
            // sourced from _shared/formatting/), painted as a persistent
            // SVG rect (first child, behind `this.container`) — never
            // whole-root/target opacity. Its transparency default is
            // overridden to 100 in settings.ts specifically so an OLD saved
            // report (this property never previously existed) renders
            // alpha 0 — pixel-identical to painting nothing (D-06) — while
            // still exposing a real, working Colour + Transparency control.
            // Nexus Codex Theme (#819): a forced mode paints the Codex
            // surface token at the CARD's own Surface Transparency instead
            // of the author's Background fill; Auto is byte-identical to the
            // shipped behaviour (the resolver echoes the fill back).
            this.paintSurface(layoutW, fillH, options);

            this.events.renderingFinished(options);
        } catch (e) {
            this.events.renderingFailed(options, String(e));
        }
    }

    /** Background rect + the visual's own Border card, both edge to edge on the SVG
     *  (shared by Time breakdown and ABC; the ABC layer sits above them). */
    private paintSurface(w: number, fillH: number, options: VisualUpdateOptions): void {
        this.backgroundRect
            .attr("width", w)
            .attr("height", fillH)
            .attr("fill", this.isHighContrast ? this.highContrastBackground
                : toRgba(this.codex.bgHex, this.codex.transparencyPct));

        // Visual's own Border card — stroke-rect framing the visual; inset
        // by half the width so the stroke isn't clipped at the tile edge.
        const b = resolveBorder(this.formattingSettings.visualBorder, {
            hcActive: this.isHighContrast,
            hcColor: this.highContrastForeground,
            palette: this.host.colorPalette,
            metadataObjects: options.dataViews?.[0]?.metadata?.objects,
        });
        if (b) {
            const inset = b.width / 2;
            this.borderRect
                .attr("x", inset).attr("y", inset)
                .attr("width", Math.max(0, w - b.width)).attr("height", Math.max(0, fillH - b.width))
                .attr("rx", b.radius).attr("ry", b.radius)
                .attr("stroke", b.colorCss).attr("stroke-width", b.width)
                .style("display", null);
        } else {
            this.borderRect.style("display", "none");
        }
    }

    private applySelection(ids = this.selectionManager.getSelectionIds()): void {
        if (this.destroyed) return;
        // desk4 (certified bug class, owner Desktop report on VW/AT 2026-11-23): a bookmark restore hands back ids
        // rebuilt from the saved selectors, EQUAL to the marks' own ids but with another getKey() text, so matching by
        // key dimmed everything. A key is held when one selected id equals the id behind it (Power BI's comparison).
        const selected = ((ids || []) as ISelectionId[]).filter(Boolean);
        const memo = new Map<string, boolean>();
        const held = (key: string | null): boolean => {
            if (!key) return false;
            let on = memo.get(key);
            if (on === undefined) {
                const id = this.idByKey.get(key);
                on = !!id && selected.some(s => id.equals(s));
                memo.set(key, on);
            }
            return on;
        };
        const keys = { size: selected.length, has: held };
        const hc = this.isHighContrast;
        const selectedInk = (this.host.colorPalette as any).foregroundSelected?.value ?? this.highContrastForeground;
        this.container?.selectAll<SVGGElement, unknown>("g[data-key]").each(function() {
            const selected = keys.has(this.getAttribute("data-key"));
            d3.select(this).style("opacity", hc || keys.size === 0 || selected ? 1 : 0.35)
                .attr("aria-selected", String(selected));
            d3.select(this).select(".time-breakdown-hit")
                .attr("stroke", hc && selected ? selectedInk : "none")
                .attr("stroke-width", hc && selected ? 1 : 0);
        });
        // ABC marks (#1140): same dimming as a row; a group mark counts as selected
        // when any of its members is. No ABC mark exists in Time breakdown mode.
        this.abcMarkKeys.forEach((members, node) => {
            const selected = members.some(key => keys.has(key));
            node.style.opacity = hc || keys.size === 0 || selected ? "" : "0.35";
            node.setAttribute("aria-pressed", String(selected));
            node.style.outline = hc && selected ? `1px solid ${selectedInk}` : "";
        });
    }

    private renderEmpty(options: VisualUpdateOptions, theme: Theme, hc: ReturnType<typeof applyHighContrast>): void {
        const w = Math.max(0, options.viewport.width), h = Math.max(0, options.viewport.height);
        this.container.selectAll("*").on(".timeBreakdown", null).remove();
        this.rowSelectionIds = [];
        this.idByKey.clear();
        this.categoricalCategories = undefined;
        this.categoryColorHelper = this.totalColorHelper = null;
        this.segmentColorHelpers = [];
        this.lastTotalByCategory.clear();
        this.titleEl.text("").style("display", "none").attr("transform", null);
        // Content padding: the message centres in the padded box (no attribute at the defaults):
        // horizontally between the sides, vertically at today's min(24, half the height) of the
        // box left between the top and BOTTOM sides (review F8: the bottom side was ignored).
        // At the defaults (top 8, bottom 0) that is today's min(24, h / 2) exactly.
        const pad = yieldTbPadding(this.requestedPadding(TB_PADDING_DEFAULTS), w);
        const dy = pad.top - TB_PADDING_DEFAULTS.top;
        const boxH = h - dy - pad.bottom;
        this.container.attr("transform", samePadding(pad, TB_PADDING_DEFAULTS) ? null
            : `translate(${(pad.left - pad.right) / 2},${dy})`);
        this.borderRect.style("display", "none");
        this.scrollContainer.style("width", w + "px").style("height", h + "px").style("overflow", "auto");
        this.svg.attr("width", w).attr("height", h);
        // Same Codex surface as the populated render (#819) — the empty
        // state must not fall back to the author's Background fill while a
        // forced mode is on, or "No data" paints on the wrong surface.
        this.backgroundRect.attr("width", w).attr("height", h)
            .attr("fill", this.isHighContrast ? this.highContrastBackground
                : toRgba(this.codex.bgHex, this.codex.transparencyPct));
        if (w >= 50 && h >= 16) {
            this.container.append("text").attr("class", "time-breakdown-empty")
                .attr("x", w / 2).attr("y", Math.min(24, Math.max(0, boxH) / 2)).attr("dy", "0.35em")
                .attr("text-anchor", "middle").attr("font-family", "Segoe UI, sans-serif").attr("font-size", 12)
                .attr("fill", this.isHighContrast ? this.highContrastForeground : this.adaptiveInk())
                .text("No data");
        }
        applyCardSignature(this.cornerSignature, this.formattingSettings.cardSignature, {
            autoHex: accentToken(theme), hcActive: hc.active, hcColor: hc.color, mirror: true, muted: true,
            flareHex: flareHexFor(this.codex),
        });
    }

    private render(data: TimeBreakdownData, width: number, theme: Theme = "dark", hc: ReturnType<typeof applyHighContrast> = applyHighContrast(null)): number {
        this.container.selectAll("*").on(".timeBreakdown", null).remove();

        const s = this.formattingSettings.timeBreakdownCard;
        const barHeight = Math.max(1, s.barHeight.value);
        const barRadius = Math.max(0, s.barRadius.value);
        // v2 LED-gap inner radius (§5) — smaller than the user's own
        // "outer cap" barRadius so a run of segments reads as LED
        // blocks with a 1px gap, while the true outer ends of the whole
        // run (the very first segment's left corners, the very last
        // segment's right corners) keep the fuller barRadius the user
        // already controls (D-16).
        const ledInnerRadius = Math.min(2, barRadius);
        const ledGap = 1;

        // ─── v2 degradation ladder (§7): callouts -> labels -> title, as
        // the tile shrinks. Each rung only SUPPRESSES a surface that is
        // otherwise on; it never overrides an already-off toggle (D-16).
        const degradeCallouts = width < 260;   // in-segment value/label callouts hide first
        const degradeLabels = width < 200;     // legend + axis titles hide next
        const degradeTitle = width < 140;      // visual title hides last
        const rowSpacing = Math.max(0, s.rowSpacing.value);
        const opacity = this.isHighContrast ? 1 : Math.min(100, Math.max(0, s.segmentOpacity.value)) / 100;
        const unit = s.valueUnit.value || "";
        const catFontSize = Math.max(1, s.categoryFontSize.value);
        const valFontSize = Math.max(1, s.valueFontSize.value);
        const totalColorDefault = s.totalColor.value.value;

        // ─── Text treatment (font family/weight/style/decoration,
        // TEXT-01/TEXT-02) — each `?? default` fallback reproduces this
        // visual's PRE-EXISTING hardcoded style exactly when an old saved
        // report has none of these new properties set (D-06):
        //   category: was hardcoded font-weight 600 -> categoryBold defaults false
        //   segment label/value: was hardcoded 500   -> valueBold defaults false
        //   total: was hardcoded 700                 -> totalBold defaults true
        // "Bold" renders 700; "not bold" renders each surface's own
        // pre-existing rest-weight, not a flat 400.
        const weightFor = (bold: boolean | undefined, restWeight: string): string => bold ? "700" : restWeight;

        const catFontFamily = s.categoryFontFamily.value || "Segoe UI, sans-serif";
        const catWeight = weightFor(s.categoryBold.value, "600");
        const catStyle = s.categoryItalic.value ? "italic" : "normal";
        const catDecoration = s.categoryUnderline.value ? "underline" : "none";

        const valFontFamily = s.valueFontFamily.value || "Segoe UI, sans-serif";
        const valWeight = weightFor(s.valueBold.value, "500");
        const valStyle = s.valueItalic.value ? "italic" : "normal";
        const valDecoration = s.valueUnderline.value ? "underline" : "none";

        const totalFontSize = Math.max(1, s.totalFontSize.value);
        const totalFontFamily = s.totalFontFamily.value || "Segoe UI, sans-serif";
        const totalWeight = weightFor(s.totalBold.value, "400");
        const totalStyle = s.totalItalic.value ? "italic" : "normal";
        const totalDecoration = s.totalUnderline.value ? "underline" : "none";
        const measure = (text: string, size: number, family: string, weight: string, style = "normal"): number => {
            const label = this.container.append("text").attr("font-size", size).attr("font-family", family)
                .style("font-weight", weight).style("font-style", style).text(text);
            const result = label.node().getBBox().width;
            label.remove();
            return result;
        };

        // Dead Time Segment (§2/§5, genuinely optional — "none" default
        // preserves pre-plan behaviour exactly): the one marked segment
        // renders the shared muted/unit-token grey instead of its
        // categorical-ramp colour ("Wait is deliberately grey — dead time
        // shouldn't get a hero colour"), regardless of its own ColorPicker.
        const deadTimeIndex = { none: -1, segment1: 0, segment2: 1, segment3: 2 }
            [String(s.deadTimeSegment.value?.value || "none")] ?? -1;
        const deadTimeGrey = surfaceTokens(theme).muted;

        const segmentConfigs = this.isHighContrast
            ? [
                { color: this.highContrastForeground, label: s.segment1Label.value },
                { color: this.highContrastForeground, label: s.segment2Label.value },
                { color: this.highContrastForeground, label: s.segment3Label.value },
            ]
            : [
                { color: deadTimeIndex === 0 ? deadTimeGrey : s.segment1Color.value.value, label: s.segment1Label.value },
                { color: deadTimeIndex === 1 ? deadTimeGrey : s.segment2Color.value.value, label: s.segment2Label.value },
                { color: deadTimeIndex === 2 ? deadTimeGrey : s.segment3Color.value.value, label: s.segment3Label.value },
            ];

        // ─── Visual Title (iframe-internal, Policy 1180.2.5) ───────────
        // Reserves vertical space above the rows when shown; shares
        // margin.top with the pre-existing 8px breathing room.
        const titleFmt = this.formattingSettings.titleSettings;
        // v2 degradation ladder (§7): the title is the LAST thing to
        // hide as the tile shrinks (after callouts, then legend/axis
        // titles) — see degradeTitle above.
        const showTitle = !!titleFmt.showTitle.value && !!titleFmt.titleText.value && !degradeTitle;
        const titleFontSize = titleFmt.titleFontSize.value || 14;
        const titleH = showTitle ? titleFontSize + 12 : 0;

        // ─── Total · Δ delta chip (board v2) — a pill after each row's total
        // showing that scenario's % difference from the FIRST row (baseline):
        // lime = less time (saved), magenta = more time (added), grey =
        // baseline. Reserves extra right-margin so total+chip fit; hidden with
        // the other callouts on narrow tiles and when there's only one row
        // (nothing to compare against).
        let showDelta = s.showDeltaChip.value && s.showTotalLabel.value
            && data.rows.length > 1 && !degradeCallouts;

        // Layout — reserve a left gutter for the rotated Y-axis title so it
        // doesn't collide with the bars/category labels ("axis titles snug").
        const axisCfg = this.formattingSettings.axisSettingsCard;
        const hasYTitle = axisCfg.showAxisTitles.value && !degradeLabels && !!axisCfg.yAxisTitle.value;
        const margin = { top: 8 + titleH, right: 12, bottom: 30, left: Math.min(width / 2, hasYTitle ? 30 : 12) };
        // Review F4: with the left side moved in from 12px, the rotated Y title's glyphs start at
        // the padded edge (never off the card) and the rows start after its descent plus 2px,
        // measured at the title's own font size (the category label size, up to 36px). At the
        // default left side nothing here runs, so saved reports keep today's pixels.
        this.yTitleBaseline = null;
        if (hasYTitle && this.legacyPadDx < 0) {
            const probe = this.svg.append("text").attr("font-size", `${catFontSize}px`).attr("font-weight", "600")
                .attr("font-family", "Segoe UI, sans-serif").text(String(axisCfg.yAxisTitle.value));
            let ascent = catFontSize * 0.8, descent = catFontSize * 0.25;
            try { const b = (probe.node() as SVGTextElement).getBBox(); if (b.height > 0) { ascent = -b.y; descent = b.y + b.height; } } catch { /* keep the estimate */ }
            probe.remove();
            const baseline = Math.max(12, this.legacyPadLeft + ascent) - this.legacyPadDx;
            this.yTitleBaseline = baseline;
            margin.left = Math.min(width / 2, Math.max(margin.left, Math.ceil(baseline + descent + 2)));
        }
        const maxTotal = data.maxTotal || 1;
        // §3: the baseline row's own total, which may not exist at all — a row
        // with no duration reading has no total to be a reference for, and
        // re-summing its (empty) segments here would reintroduce the asserted
        // zero the parser now refuses to invent.
        const baselineTotal: number | null = data.rows[0]
            ? (data.rows[0].total ?? data.rows[0].derivedTotal)
            : null;
        const hasBaseline = baselineTotal !== null && baselineTotal > 0;
        const totalTextFor = (row: TimeBreakdownRow): string => {
            const total = row.total ?? row.derivedTotal;
            return total !== null && Number.isFinite(total)
                ? `${this.formatDuration(total, data.totalFormat)}${unit ? " " + unit : ""}${row.totalMismatch || row.invalidDuration ? " !" : ""}`
                : row.invalidDuration ? "Invalid duration" : NO_VALUE;
        };
        const deltaTextFor = (row: TimeBreakdownRow, index: number): string => {
            if (index === 0) return "baseline";
            if (!hasBaseline) return "N/A";
            const delta = ((row.total ?? row.derivedTotal) - baselineTotal) / baselineTotal * 100;
            return Math.round(delta) === 0 ? percentUnitsText(0) : (delta < 0 ? "−" : "+") + percentUnitsText(Math.abs(delta));
        };
        if (s.showTotalLabel.value) {
            margin.right += Math.max(...data.rows.map((row, index) => 8
                + measure(totalTextFor(row), totalFontSize, totalFontFamily, totalWeight, totalStyle)
                + (showDelta && (row.total ?? row.derivedTotal) !== null
                    ? 18 + measure(deltaTextFor(row, index), 11, "Segoe UI, sans-serif", "700") : 0)));
        }
        // If the end-label reservation leaves no useful track, move totals
        // below the bars. Both arrangements retain a shared, nonnegative scale.
        const totalsBelow = width - margin.left - margin.right < 24;
        if (totalsBelow) {
            margin.right = Math.min(12, width / 2);
            showDelta = false;
        }
        const trackWidth = Math.max(0, width - margin.left - margin.right);
        const rowWidth = Math.max(0, width - margin.left - Math.min(12, width / 2));

        this.paintTitle(showTitle, width, margin.left, titleFontSize);

        // Legend height — degraded (hidden) before the title as the tile
        // shrinks (§7: callouts -> labels/legend -> title).
        const showLegendResolved = s.showLegend.value && !degradeLabels;

        // Shared flat category-label colour for the legend + axis titles
        // (D-16 sweep: the untouched dark-navy default is invisible on dark
        // surfaces, so swap to the light text token there).
        // #819 rule 3: the mode default at the untouched sentinel, the author's
        // own ink under a forced mode whenever it still reads on the Codex
        // surface (legend labels + axis titles).
        // Sweep 2 (owner ruling 2026-11-23, registered): text the author set is kept under a forced mode while it reads
        // at 4.5:1 on the mode surface, else the mode default (shared forcedInk); f8537e8 drew it verbatim.
        const catFlatColor = forcedInk(s.categoryColor.value.value, this.adaptiveInk(), this.codex,
            s.categoryColor.value.value === "#130064");

        const resolveSegmentColor = (roleIndex: number, categoryIndex: number): string => {
            const fallback = (segmentConfigs[roleIndex] || segmentConfigs[0]).color;
            if (this.isHighContrast || roleIndex === deadTimeIndex) return fallback;
            const objects = this.categoricalCategories?.objects?.[categoryIndex];
            return this.segmentColorHelpers[roleIndex]?.getColorForMeasure(objects, `segment${roleIndex + 1}Color`) ?? fallback;
        };

        let yOffset = margin.top;

        // ─── Legend (board v2: TOP of the card, above the rows) ─────────
        // Previously appended at the BOTTOM without advancing yOffset — and
        // since the SVG is sized to the returned content height, the legend
        // was drawn past the viewport's bottom edge and clipped away
        // entirely (invisible). Rendering it up here reserves its height so
        // the rows flow beneath it, matching the design board's placement.
        if (showLegendResolved) {
            const colorsByRole = new Map<number, Set<string>>();
            for (const row of data.rows) {
                for (const seg of row.segments) {
                    let colors = colorsByRole.get(seg.roleIndex);
                    if (!colors) {
                        colors = new Set<string>();
                        colorsByRole.set(seg.roleIndex, colors);
                    }
                    colors.add(resolveSegmentColor(seg.roleIndex, row.categoryIndex));
                }
            }

            const legendG = this.container.append("g");

            let lx = 0;
            let ly = 0;
            let legendW = 0;
            colorsByRole.forEach((colors, idx) => {
                const cfg = segmentConfigs[idx];
                if (!cfg) return;
                // All rendered bars share this colour for a global wildcard swatch.
                // Mixed conditional fills retain the series' configured legend colour.
                const swatch = colors.size === 1 ? colors.values().next().value ?? cfg.color : cfg.color;
                const itemWidth = Math.min(rowWidth, 14 + measure(cfg.label, 10, "Segoe UI, sans-serif", "400"));
                if (lx > 0 && lx + itemWidth > rowWidth) {
                    lx = 0;
                    ly += 18;
                }

                legendG.append("rect")
                    .attr("x", lx).attr("y", ly)
                    .attr("width", 10).attr("height", 10).attr("rx", 2)
                    .attr("fill", swatch).attr("opacity", opacity);

                const label = legendG.append("text")
                    .attr("x", lx + 14).attr("y", ly + 5).attr("dy", "0.35em")
                    .attr("font-size", "10px").attr("font-family", "Segoe UI, sans-serif")
                    .attr("fill", this.isHighContrast ? this.highContrastForeground : catFlatColor)
                    .text(cfg.label);
                this.fitText(label.node(), Math.max(0, rowWidth - lx - 14));

                const bbox = (label.node() as SVGTextElement).getBBox();
                lx += 14 + bbox.width + 16;
                legendW = Math.max(legendW, lx - 16);
            });

            // Legend alignment (legendAlign): left (default) | centre | right
            // — measure the built run (lx minus the trailing gap) and shift the
            // whole group. Mirrors the title's alignment convention.
            const legAlign = textAlignFor(String((s as any).legendAlign?.value || "left"));
            const legX = legAlign === "center" ? (width - legendW) / 2
                : legAlign === "right" ? (width - margin.left - legendW)
                : margin.left;
            legendG.attr("transform", `translate(${Math.max(margin.left, legX)}, ${yOffset})`);
            yOffset += ly + 24;
        }

        // Rows
        data.rows.forEach((row: TimeBreakdownRow, rowIndex: number) => {
            const identity = this.rowSelectionIds[row.categoryIndex];
            const rowKey = identity?.getKey() ?? "";
            if (identity) this.idByKey.set(rowKey, identity);
            const rowG = this.container.append("g")
                .attr("data-key", rowKey)
                .attr("role", "option").attr("tabindex", this.host.allowInteractions === false ? -1 : 0)
                .attr("transform", `translate(${margin.left}, ${yOffset})`);

            // Per-row Total Colour resolution (TRANS-04 fx): reads the
            // rule-evaluated fill (if a rule is set) via the official
            // ColorHelper.getColorForMeasure path against this row's own
            // per-instance object overrides, falling back to the static
            // format-pane value otherwise.
            const instanceObjects = this.categoricalCategories?.objects?.[row.categoryIndex];
            let resolvedTotalColor = this.totalColorHelper?.getColorForMeasure(instanceObjects, "totalColor") ?? totalColorDefault;
            // D-16 adaptive: the untouched dark-navy default swaps to the light
            // text token on dark surfaces (total value was invisible on dark —
            // Neil sweep pattern); user-set / fx honoured.
            // #819 rule 3: a forced mode GUARDS this ink when it is the
            // card-level swatch (mode default at the sentinel, the author's own
            // ink while it still reads on the Codex surface) — but a per-row fx
            // RULE result is data, not a pane ink ("the author's fx colours stay
            // the author's"), and a resolved colour that differs from the static
            // swatch is exempt from the forced-mode override entirely. That
            // difference does NOT prove a rule: Power BI Desktop saves a
            // CONSTANT swatch on this wildcard-selector slice only as
            // per-instance objects (metadata.objects empty, every row the same
            // colour), so a forced mode first asks wildcardConstantInk whether
            // the "rule" is really the author's constant (Desktop 2026-11-28).
            // #819 pass 2: that test is now the ONE suite-wide `isFxResolved`
            // (shared), not a local `!==` — which also makes it hex-case
            // insensitive, so a rule echoing the pane swatch in upper case is
            // correctly read as a pane ink rather than as data.
            // Desktop 2026-11-28 wildcard constant: one colour on every row with
            // nothing saved in metadata.objects is the author's constant swatch,
            // so it takes the same forcedInk guard as a metadata-saved swatch.
            const totalIsWildcardConstant = !!this.wildcardConstantInk("totalColor", data.rows);
            const totalIsFx = !totalIsWildcardConstant && isFxResolved(resolvedTotalColor, totalColorDefault);
            if (!this.inkOverride || !totalIsFx) {
                resolvedTotalColor = forcedInk(resolvedTotalColor, this.adaptiveInk(), this.codex,
                    resolvedTotalColor === "#130064");
            }
            const totalColor = this.isHighContrast ? this.highContrastForeground : resolvedTotalColor;

            // Per-row Category Label Colour resolution (TEXT-02 fx): same
            // pattern as Total Colour above.
            let resolvedCategoryColor = this.categoryColorHelper?.getColorForMeasure(instanceObjects, "categoryColor") ?? s.categoryColor.value.value;
            // #819 rule 3: same split as the total ink above — forced mode
            // guards the card-level swatch, an fx-rule result stays the author's.
            // #819 pass 2: same shared `isFxResolved` test as the total ink.
            // Desktop 2026-11-28 wildcard constant: same test as the total ink.
            const categoryIsWildcardConstant = !!this.wildcardConstantInk("categoryColor", data.rows);
            const categoryIsFx = !categoryIsWildcardConstant && isFxResolved(resolvedCategoryColor, s.categoryColor.value.value);
            if (!this.inkOverride || !categoryIsFx) {
                resolvedCategoryColor = forcedInk(resolvedCategoryColor, this.adaptiveInk(), this.codex,
                    resolvedCategoryColor === "#130064");
            }
            const catColor = this.isHighContrast ? this.highContrastForeground : resolvedCategoryColor;

            // Category label
            const categoryEl = rowG.append("text")
                .attr("x", 0)
                .attr("y", 0)
                .attr("dy", "0.9em")
                .attr("font-size", `${catFontSize}px`)
                .attr("font-family", catFontFamily)
                .style("font-weight", catWeight)
                .style("font-style", catStyle)
                .style("text-decoration", catDecoration)
                .attr("fill", catColor)
                .text(row.category);
            this.fitText(categoryEl.node(), rowWidth);

            const categoryH = Math.max(catFontSize + 4, categoryEl.node().getBBox().height + 2);
            const bodyH = Math.max(barHeight, !totalsBelow && s.showTotalLabel.value ? totalFontSize * 1.2 : 0);
            const barY = categoryH + (bodyH - barHeight) / 2;
            const totalY = totalsBelow ? categoryH + bodyH + 6 + totalFontSize / 2 : categoryH + bodyH / 2;
            const rowH = categoryH + bodyH + (totalsBelow && s.showTotalLabel.value ? 8 + totalFontSize * 1.2 : 0);
            let xPos = 0;

            // Segments — categorical ramp fill (segmentConfigs above),
            // rendered as a rounded-corner PATH (not a plain <rect>) so
            // the LED-gap rhythm can carry a BIGGER radius only on the
            // true outer ends of the whole run (this row's first
            // segment's left corners, last segment's right corners) and
            // a smaller LED radius on every inner-adjacent edge (§5).
            // ─── Neon flare (#819 rule 1) ──────────────────────────────
            // The stacked bar is this visual's PRIMARY data mark, so that is
            // where the glow goes — but a segment's colour is DATA: which
            // band of time this is. It is never tinted by the flare, in
            // EITHER scope; each segment glows in its own hue (a dead-time
            // segment glows grey), so the halo reads the same run of
            // categories the fills do. Never under high contrast — the
            // resolver already collapsed to Auto (glow 0) there.
            // The <g> is appended BEFORE the in-segment callouts so the
            // callout text still paints above every segment path.
            const segmentsG = rowG.append("g");

            row.segments.forEach((seg, segIdx) => {
                const segW = (seg.value / maxTotal) * trackWidth;
                const baseConfig = segmentConfigs[seg.roleIndex] || segmentConfigs[0];
                const cfg = {
                    ...baseConfig,
                    color: resolveSegmentColor(seg.roleIndex, row.categoryIndex),
                };
                const isFirst = segIdx === 0;
                const isLast = segIdx === row.segments.length - 1;
                const rLeft = isFirst ? barRadius : ledInnerRadius;
                const rRight = isLast ? barRadius : ledInnerRadius;
                // 1px LED gap trimmed from the trailing (right) edge only
                // — the next segment's own xPos is untouched, so the gap
                // appears between the two without disturbing the
                // cumulative total-label math below.
                const renderedW = isLast ? Math.max(0, segW) : Math.max(0, segW - ledGap);

                // Segment path (rounded-rect with per-corner radius)
                segmentsG.append("path")
                    .attr("d", roundedRectPath(xPos, barY, renderedW, barHeight, rLeft, rRight, rRight, rLeft))
                    .attr("fill", cfg.color)
                    .attr("opacity", opacity)
                    .style("filter", this.codex.neon ? neonFilter(cfg.color, this.codex.glow) : null);

                // Segment label + value text — suppressed first in the
                // degradation ladder (§7) even when the tile has room for
                // an individual segment's own segW > 30 threshold.
                const showLabel = s.showSegmentLabels.value && !degradeCallouts;
                const showValue = s.showSegmentValues.value && !degradeCallouts;
                if ((showLabel || showValue) && renderedW > 0) {
                    const parts: string[] = [];
                    if (showLabel) parts.push(cfg.label);
                    if (showValue) parts.push(`${this.formatDuration(seg.value, seg.format)}${unit}`);
                    const labelText = parts.join(" ");
                    const callout = rowG.append("text")
                        .attr("x", xPos + renderedW / 2)
                        .attr("y", barY + barHeight / 2)
                        .attr("dy", "0.35em")
                        .attr("text-anchor", "middle")
                        .attr("font-size", `${valFontSize}px`)
                        .attr("font-family", valFontFamily)
                        .style("font-weight", valWeight)
                        .style("font-style", valStyle)
                        .style("text-decoration", valDecoration)
                        .style("font-feature-settings", TABULAR_NUMS)
                        .attr("fill", this.contrastText(compositeOver(cfg.color, 100 - opacity * 100, this.surfaceHex)))
                        .text(labelText);
                    if (callout.node().getBBox().width + 8 > renderedW && showLabel && showValue) {
                        callout.text(`${this.formatDuration(seg.value, seg.format)}${unit}`);
                    }
                    const box = callout.node().getBBox();
                    if (box.width + 8 > renderedW || box.height + 2 > barHeight) callout.remove();
                }

                xPos += segW;
            });

            // Total label at end — settles via the shared motion helper
            // (§6) once per category when its displayed text changes,
            // capped at MOTION_MAX_MS and skipped under
            // prefers-reduced-motion internally.
            if (s.showTotalLabel.value) {
                // §3/§4: an explicit total wins; otherwise the row's own derived
                // total, which is null when the row has no assertable duration
                // (all blank, no measures bound, or a rejected negative reading)
                // — that renders the no-value dash, never "0 min".
                const totalVal = row.total ?? row.derivedTotal;
                const hasTotal = totalVal !== null && Number.isFinite(totalVal);
                const totalText = totalTextFor(row);
                const totalX = totalsBelow ? 0 : xPos + 8;
                const totalEl = rowG.append("text")
                    .attr("x", totalX)
                    .attr("y", totalY)
                    .attr("dy", "0.35em")
                    .attr("font-size", `${totalFontSize}px`)
                    .attr("font-family", totalFontFamily)
                    .style("font-weight", totalWeight)
                    .style("font-style", totalStyle)
                    .style("text-decoration", totalDecoration)
                    .style("font-feature-settings", TABULAR_NUMS)
                    .attr("fill", totalColor)
                    // Neon (#819 rule 1): the total readout is this visual's
                    // headline — an ACCENT, so it flares in the flare colour
                    // when the card is scoped to "flare". The one exception is
                    // an fx-resolved total: that hue MEANS something (the rule
                    // the author wrote), so it is data and glows in its own
                    // hue. The Δ chip, legend keys and axis ticks stay
                    // unglowed: all are smaller than the headline.
                    .style("filter", this.codex.neon
                        ? neonFilter(totalIsFx ? totalColor : neonColorFor(totalColor, this.codex), this.codex.glow) : null)
                    .text(totalText);
                this.fitText(totalEl.node(), Math.max(0, rowWidth - totalX));

                const animationKey = identity?.getKey() ?? row.category;
                if (this.lastTotalByCategory.get(animationKey) !== totalText) {
                    settle(totalEl.node() as unknown as SVGElement, [
                        { opacity: 0.35, transform: "translateY(2px)" },
                        { opacity: 1, transform: "translateY(0)" },
                    ], { duration: Math.min(200, MOTION_MAX_MS) });
                    this.lastTotalByCategory.set(animationKey, totalText);
                }

                // Δ delta chip (board Total · Δ): pill after the total showing
                // % vs the first row (baseline). rect appended before text so
                // it sits under it; both sized after measuring the label.
                // §3: a row with no total of its own is not a baseline and has
                // no percentage to report — it gets no chip rather than a
                // fabricated "baseline"/"0%" against a value that was never read.
                if (showDelta && hasTotal) {
                    const totalW = (totalEl.node() as SVGTextElement).getBBox().width;
                    const chipX = totalX + totalW + 6;
                    const chipH = 16, chipPadX = 6;
                    let chipStr: string, chipInk: string, chipFill: string;
                    const delta = hasBaseline ? (totalVal - baselineTotal) / baselineTotal * 100 : null;
                    if (rowIndex === 0 || delta === null || Math.round(delta) === 0) {
                        chipStr = rowIndex === 0 ? "baseline" : delta === null ? "N/A" : percentUnitsText(0);
                        const grey = mutedInk(this.adaptiveInk(), this.surfaceHex);
                        chipInk = this.isHighContrast ? this.highContrastForeground : grey;
                        chipFill = this.isHighContrast ? "none" : toRgba(grey, 86);
                    } else {
                        chipStr = (delta <= 0 ? "−" : "+") + percentUnitsText(Math.abs(delta));
                        const band = bandColor(delta <= 0 ? "success" : "danger", theme);
                        chipInk = this.isHighContrast ? this.highContrastForeground : band;
                        chipFill = this.isHighContrast ? "none" : toRgba(band, 85);
                    }
                    if (!this.isHighContrast) {
                        const chipSurface = compositeOver(chipInk, chipStr === "baseline" || chipStr === "N/A" || chipStr === percentUnitsText(0) ? 86 : 85, this.surfaceHex);
                        if (contrastRatio(chipInk, chipSurface) < 4.5) {
                            chipInk = contrastInk(chipSurface, "#000000", "#ffffff");
                        }
                    }
                    const chipRect = rowG.append("rect")
                        .attr("rx", chipH / 2).attr("ry", chipH / 2).attr("fill", chipFill)
                        .attr("stroke", this.isHighContrast ? this.highContrastForeground : "none")
                        .attr("stroke-width", this.isHighContrast ? 1 : 0);
                    const chipTextEl = rowG.append("text")
                        .attr("y", totalY).attr("dy", "0.35em")
                        .attr("font-size", "11px").style("font-weight", "700")
                        .attr("font-family", "Segoe UI, sans-serif")
                        .style("font-feature-settings", TABULAR_NUMS)
                        .attr("fill", chipInk).text(chipStr);
                    const chipTextW = (chipTextEl.node() as SVGTextElement).getBBox().width;
                    chipTextEl.attr("x", chipX + chipPadX);
                    chipRect.attr("x", chipX).attr("y", totalY - chipH / 2)
                        .attr("width", chipTextW + chipPadX * 2).attr("height", chipH);
                }
            }

            // Invisible hit rect for tooltip and cross-filtering
            const hitRect = rowG.append("rect")
                .attr("class", "time-breakdown-hit")
                .attr("x", 0)
                .attr("y", 0)
                .attr("width", rowWidth)
                .attr("height", rowH)
                .attr("fill", "transparent")
                .style("cursor", this.host.allowInteractions === false ? "default" : "pointer");

            const tooltipItems: VisualTooltipDataItem[] = [
                { displayName: "Category", value: row.category }
            ];
            row.readings.forEach((seg) => {
                const cfg = segmentConfigs[seg.roleIndex] || segmentConfigs[0];
                tooltipItems.push({
                    displayName: cfg.label,
                    value: `${this.formatDuration(seg.value, seg.format)}${unit}`
                });
            });
            // Same total contract as the rendered label above (§3/§4): the
            // tooltip must not repeat a rounding the label no longer does, nor
            // report a total the row never had.
            const tooltipTotal = row.total ?? row.derivedTotal;
            tooltipItems.push({
                displayName: "Total",
                value: tooltipTotal !== null && Number.isFinite(tooltipTotal)
                    ? `${this.formatDuration(tooltipTotal, data.totalFormat)}${unit}`
                    : NO_VALUE
            });
            if (row.totalMismatch) {
                tooltipItems.push({
                    displayName: "Data quality",
                    value: `Total ${this.formatDuration(row.total, data.totalFormat)}${unit} differs from segment sum ${this.formatDuration(row.derivedTotal, data.totalFormat)}${unit}.`,
                });
            }
            if (row.invalidDuration) {
                tooltipItems.push({
                    displayName: "Data quality",
                    value: "Negative duration: the stack is not drawn and no segment total is derived.",
                });
            }

            rowG.attr("aria-label", tooltipItems.map(item => `${item.displayName}: ${item.value}`).join(", "));
            const selectRow = (e: MouseEvent | KeyboardEvent): void => {
                if (this.host.allowInteractions !== false && identity) {
                    // Fix round 8 (T4): Ctrl, Cmd or Shift adds to the selection, as in Power BI's own visuals
                    this.selectionManager.select(identity, e.ctrlKey || e.metaKey || e.shiftKey).then(() => this.applySelection());
                }
                e.stopPropagation();
            };
            hitRect.on("mousemove.timeBreakdown", (e: MouseEvent) => {
                this.tooltipService.show({
                    coordinates: [e.clientX, e.clientY],
                    isTouchEvent: false,
                    dataItems: tooltipItems,
                    identities: identity ? [identity] : []
                });
            });
            hitRect.on("mouseleave.timeBreakdown", () => {
                this.tooltipService.hide({ isTouchEvent: false, immediately: false });
            });
            hitRect.on("click.timeBreakdown", selectRow);
            rowG.on("contextmenu.timeBreakdown", (e: MouseEvent) => {
                if (this.host.allowInteractions !== false && identity) {
                    this.selectionManager.showContextMenu(identity, { x: e.clientX, y: e.clientY });
                }
                e.preventDefault();
                e.stopPropagation();
            }).on("keydown.timeBreakdown", (e: KeyboardEvent) => {
                if (this.host.allowInteractions === false) return;
                if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    selectRow(e);
                } else if (e.key === "Escape") {
                    e.preventDefault();
                    this.selectionManager.clear().then(() => this.applySelection());
                } else if (e.key === "ContextMenu" || (e.shiftKey && e.key === "F10")) {
                    e.preventDefault();
                    const box = rowG.node().getBoundingClientRect();
                    this.selectionManager.showContextMenu(identity, { x: box.x, y: box.y });
                }
            }).on("focus.timeBreakdown", () => {
                rowG.style("outline", `2px solid ${this.isHighContrast ? this.highContrastForeground : this.adaptiveInk()}`);
            }).on("blur.timeBreakdown", () => {
                rowG.style("outline", null);
            });

            yOffset += rowH + Math.max(4, rowSpacing);
        });

        // Numeric x-axis tick VALUES on the shared scale (board: 0 · 3 · 6 …).
        // Missing before this pass — the design's key "shared hours scale" cue.
        // Degrades with the labels; nice-rounded step from the data's max total.
        if (!degradeLabels && maxTotal > 0) {
            const rawStep = maxTotal / 6;
            const mag = Math.pow(10, Math.floor(Math.log10(rawStep) || 0));
            const norm = rawStep / mag;
            const niceStep = (norm < 1.5 ? 1 : norm < 3 ? 2 : norm < 7 ? 5 : 10) * mag;
            // §4: decimals the STEP needs. Rounding every tick to a whole number
            // turned a 0.1-minute step into "0,0,0,0,0,1,1" — seven labels, two
            // distinct values, none of them the position they marked.
            const tickDecimals = Math.max(0, Math.ceil(-Math.log10(niceStep)));
            const tickColor = this.isHighContrast ? this.highContrastForeground : mutedInk(this.adaptiveInk(), this.surfaceHex);
            const tickY = yOffset + 12;
            let previousRight = -Infinity;
            for (let i = 0; i <= 12 && niceStep > 0 && Number.isFinite(niceStep); i++) {
                const v = i * niceStep;
                if (v > maxTotal + niceStep * 0.001) break;
                const tick = this.container.append("text")
                    .attr("x", margin.left + (v / maxTotal) * trackWidth)
                    .attr("y", tickY)
                    .attr("text-anchor", i === 0 ? "start" : "middle")
                    .attr("font-size", "10px")
                    .attr("font-family", "Segoe UI, sans-serif")
                    .attr("fill", tickColor)
                    .text(this.formatTick(v, tickDecimals, data.totalFormat));
                const box = tick.node().getBBox();
                if (box.x < previousRight + 6 || box.x + box.width > width) tick.remove();
                else previousRight = box.x + box.width;
            }
            yOffset += 20;
        }

        // Axis titles (X = time values, Y = categories) — degraded
        // (hidden) before the title as the tile shrinks (§7). catFlatColor
        // (the D-16-adapted flat category colour, shared with the legend) is
        // computed once near the top of render().
        const axisS = this.formattingSettings.axisSettingsCard;
        const showAxisTitles = axisS.showAxisTitles.value && !degradeLabels;
        const xAxisTitle = axisS.xAxisTitle.value || "";
        const yAxisTitle = axisS.yAxisTitle.value || "";
        if (showAxisTitles) {
            const axisTitleFontSize = catFontSize;
            // Axis titles are out of this plan's per-surface text-treatment
            // scope (interfaces limit this task to category/segment/total
            // labels) — kept on the static Category Label Colour swatch,
            // unchanged from pre-plan behaviour.
            const titleColor = this.isHighContrast ? this.highContrastForeground : catFlatColor;
            if (xAxisTitle) {
                // Clear gap below the tick numbers. (The legacy
                // `showLegendResolved ? 0 : 8` offset assumed the legend sat
                // here; it's now at the top, which left the title snug on the
                // ticks.)
                const xTitleY = yOffset + 12 + axisTitleFontSize;
                const xTitle = this.container.append("text")
                    .classed("axis-title x-axis-title", true)
                    .attr("x", margin.left + trackWidth / 2)
                    .attr("y", xTitleY)
                    .attr("text-anchor", "middle")
                    .attr("font-size", axisTitleFontSize + "px")
                    .attr("font-weight", "600")
                    .attr("fill", titleColor)
                    .attr("font-family", "Segoe UI, sans-serif")
                    .text(xAxisTitle);
                this.fitText(xTitle.node(), trackWidth);
                yOffset = xTitleY + 6;
            }
            if (yAxisTitle) {
                const chartMidY = margin.top + (yOffset - margin.top) / 2;
                const yTitle = this.container.append("text")
                    .classed("axis-title y-axis-title", true)
                    .attr("x", -chartMidY)
                    // Content padding: the Y title already sits in today's 12px left inset, so
                    // a left side under 12 moves the rows toward it but never pushes it off the card.
                    .attr("y", this.yTitleBaseline ?? 12 + Math.max(0, -this.legacyPadDx))
                    .attr("text-anchor", "middle")
                    .attr("transform", "rotate(-90)")
                    .attr("font-size", axisTitleFontSize + "px")
                    .attr("font-weight", "600")
                    .attr("fill", titleColor)
                    .attr("font-family", "Segoe UI, sans-serif")
                    .text(yAxisTitle);
                this.fitText(yTitle.node(), Math.max(0, yOffset - margin.top - 12));
            }
        }

        return yOffset;
    }

    /** Visual Title (iframe-internal, Policy 1180.2.5), shared by Time breakdown and ABC. */
    private paintTitle(showTitle: boolean, width: number, marginLeft: number, titleFontSize: number): void {
        const titleFmt = this.formattingSettings.titleSettings;
        const margin = { left: marginLeft };
        if (showTitle) {
            const tAlign = textAlignFor(String((titleFmt as any).titleAlign?.value || "left"));
            const x = tAlign === "center" ? width / 2 : tAlign === "right" ? width - margin.left : margin.left;
            const anchor = tAlign === "center" ? "middle" : tAlign === "right" ? "end" : "start";
            // Adaptive default (D-16 sentinel): untouched shared-Title navy
            // swaps to the dark text token on dark surfaces.
            // #819 rule 3: guarded, not replaced. A forced mode takes the
            // mode default when the swatch is untouched, and KEEPS the
            // author's explicit ink whenever it still reads ≥ 4.5:1 on the
            // Codex surface. The mode default is always measured against the
            // shared Title default ink, never against the author's own swatch
            // — feeding a white swatch back in as the "dark ink" candidate
            // would leave the title invisible on the Codex light surface.
            const setTitle = titleFmt.titleColor.value.value;
            const adaptiveTitle = forcedInk(setTitle, this.adaptiveInk("#1a1a2e"), this.codex, setTitle === "#1a1a2e");
            this.titleEl
                .attr("x", x)
                .attr("y", titleFontSize + 4)
                .attr("text-anchor", anchor)
                .style("font-family", titleFmt.titleFontFamily.value || "Segoe UI, sans-serif")
                .style("font-size", `${titleFontSize}px`)
                .style("font-weight", titleFmt.titleBold.value ? "700" : "400")
                .style("font-style", titleFmt.titleItalic.value ? "italic" : "normal")
                .style("text-decoration", titleFmt.titleUnderline.value ? "underline" : "none")
                .style("fill", this.isHighContrast ? this.highContrastForeground : adaptiveTitle)
                .text(String(titleFmt.titleText.value))
                .style("display", null);
            this.fitText(this.titleEl.node(), Math.max(0, width - margin.left * 2));
        } else {
            this.titleEl.style("display", "none");
        }
    }

    /** Model formatting and the author's manual time-unit suffix stay separate. */
    private formatDuration(value: number, format: string | null | undefined): string {
        if (!Number.isFinite(value)) return NO_VALUE;
        return formatModelNumber(value, format, this.host?.locale || undefined);
    }

    /** Fix round 7 (review 7 F5), ABC readouts only: a positive amount that the model format rounds to zero (0.0004
     *  with no format read "0" beside a 57.1% share) is formatted again with the decimals that show its first
     *  significant digit, up to 20 (the format's own literals and percent scaling kept: only its digit pattern
     *  widens); smaller still, it reads as the truthful bound "<" + the smallest step at 20 decimals. Time breakdown
     *  mode never comes here (formatDuration). */
    private abcAmountText(value: number, format: string | null | undefined): string {
        const text = this.formatDuration(value, format);
        if (!(value > 0) || !Number.isFinite(value) || /[1-9]/.test(text)) return text;
        const locale = this.host?.locale || undefined;
        const pattern = format && /[#0]/.test(format) ? format : "0";
        let widened = text;
        // the first digit run's decimals, as formatTick rewrites them; other sections are untouched
        const at = (decimals: number): string =>
            formatModelNumber(value, pattern.replace(/([#0][,#0]*)(?:\.[0#]+)?/, `$1.${"0".repeat(decimals)}`), locale);
        for (let decimals = 1; decimals <= 20; decimals++) {
            widened = at(decimals);
            if (!/[1-9]/.test(widened)) continue;
            // the first non-zero decimal may be a round-up (0.0006 reads 0.001 at three): one more decimal shows the
            // first significant digit itself when it is not a zero (0.0006, never 0.00040 for 0.0004)
            const finer = decimals < 20 ? at(decimals + 1) : widened;
            return /[1-9][^0-9]*$/.test(finer) ? finer : widened;
        }
        // the last digit of the 20-decimal zero becomes 1: "<0.00000000000000000001" (with the format's literals)
        const last = widened.search(/0(?=[^0-9]*$)/);
        return last >= 0 ? `<${widened.slice(0, last)}1${widened.slice(last + 1)}` : text;
    }

    private fitText(node: SVGTextElement, width: number): void {
        const full = node.textContent ?? "";
        if (node.getBBox().width <= width) return;
        const chars = Array.from(full);
        let low = 0, high = chars.length;
        while (low < high) {
            const mid = Math.ceil((low + high) / 2);
            node.textContent = chars.slice(0, mid).join("") + "…";
            if (node.getBBox().width <= width) low = mid;
            else high = mid - 1;
        }
        node.textContent = low ? chars.slice(0, low).join("") + "…" : "";
        const title = document.createElementNS("http://www.w3.org/2000/svg", "title");
        title.textContent = full;
        node.appendChild(title);
    }

    /** Axis tick label — fixed decimals derived from the tick STEP, not the
     *  model format, so a 0.1-minute step reads 0.0 · 0.1 · 0.2 … instead of the
     *  seven rounded, repeated "0,0,0,0,0,1,1" labels (NEXUS cycle-13 §4). */
    private formatTick(value: number, decimals: number, format: string | null): string {
        const precision = Math.max(fractionDigitsFor(format).min, decimals - (format?.includes("%") ? 2 : 0), 0);
        // fix round 8 (T2): both fallbacks through the shared formatter (numberText): an exponent pattern for a step
        // finer than 20 places, a plain pattern (no grouping, as a value with no format prints) with no model format
        if (precision > 20) return exponentText(value, 2);
        if (format) {
            const tickFormat = format.replace(/([#0][,#0]*)(?:\.[0#]+)?/, "$1" + (precision ? "." + "0".repeat(precision) : ""));
            return formatModelNumber(value, tickFormat, this.host?.locale || undefined);
        }
        return fixedText(value, precision);
    }

    private contrastText(bgHex: string): string {
        if (this.isHighContrast) return this.highContrastBackground;
        return contrastInk(bgHex, "#000000", "#ffffff");
    }

    /** Desktop 2026-11-28 wildcard constant (Lyra, Desktop QA): Power BI Desktop saves a CONSTANT text-colour swatch
     *  for a wildcard-selector slice only as per-instance objects, so metadata.objects carries nothing and every
     *  category row arrives with the same colour, which the fx path painted verbatim (#F5F5F5 rows on forced Light at
     *  1.09:1). Under a forced mode, a colour identical (case-insensitive) on every row, with the property absent from
     *  metadata.objects, is the author's constant: the caller routes it through forcedInk like a saved swatch.
     *  "" when the mode is Automatic, the pane property is saved, any row lacks it, or the rows differ (a real rule,
     *  painted verbatim). Cached per dataView (keyed on the category column). */
    private wildcardConstantInk(propertyName: "totalColor" | "categoryColor", rows: TimeBreakdownRow[]): string {
        if (!this.inkOverride || rows.length === 0) return "";
        if (this.wildcardInkCache.src !== this.categoricalCategories) {
            this.wildcardInkCache = { src: this.categoricalCategories, inks: new Map() };
        }
        const hit = this.wildcardInkCache.inks.get(propertyName);
        if (hit !== undefined) return hit;
        let common = "";
        const saved = (this.metadataObjects as any)?.timeBreakdownStyle?.[propertyName] != null;
        if (!saved) {
            for (const row of rows) {
                const c = (this.categoricalCategories?.objects?.[row.categoryIndex]?.timeBreakdownStyle?.[propertyName] as powerbi.Fill | undefined)?.solid?.color;
                if (typeof c !== "string" || !c || (common && c.toLowerCase() !== common.toLowerCase())) { common = ""; break; }
                common = c;
            }
        }
        this.wildcardInkCache.inks.set(propertyName, common);
        return common;
    }

    private adaptiveInk(darkInk = "#130064"): string {
        const ink = contrastInk(this.surfaceHex, darkInk, surfaceTokens("dark").text);
        return contrastRatio(ink, this.surfaceHex) >= 4.5
            ? ink : contrastInk(this.surfaceHex, "#000000", "#ffffff");
    }

    /** Content padding as persisted (clamped to whole 0..64 px); an unset side is `defaults`'
     *  (resetUnknownEnums already put the mode's default into every unset slice). */
    /** How far the strokes drawn on the card's edges reach in from each side (review F1): the
     *  visual's Border (its full width; the stroke is inset by half and drawn both ways) and the
     *  card-signature arms as actually painted (bracket borders, glass-tube arms, flat bar). */
    private strokeExtents(options: VisualUpdateOptions): Insets {
        const out: Insets = { top: 0, right: 0, bottom: 0, left: 0 };
        const b = resolveBorder(this.formattingSettings.visualBorder, {
            hcActive: this.isHighContrast, hcColor: this.highContrastForeground, palette: this.host.colorPalette,
            metadataObjects: options.dataViews?.[0]?.metadata?.objects,
        });
        if (b) out.top = out.right = out.bottom = out.left = b.width;
        const host = this.scrollContainer.node() as HTMLElement;
        const box = host.getBoundingClientRect();
        host.querySelectorAll<HTMLElement>(".codex-card-signature").forEach(el => {
            const cs = getComputedStyle(el);
            if (cs.display === "none" || cs.visibility === "hidden") return;
            out.top = Math.max(out.top, parseFloat(cs.borderTopWidth) || 0);
            out.right = Math.max(out.right, parseFloat(cs.borderRightWidth) || 0);
            out.bottom = Math.max(out.bottom, parseFloat(cs.borderBottomWidth) || 0);
            out.left = Math.max(out.left, parseFloat(cs.borderLeftWidth) || 0);
            // painted boxes (flat bar, tube arms): a box lying along an edge reaches its thickness in
            for (const node of [el, ...Array.from(el.children) as HTMLElement[]]) {
                const ns = getComputedStyle(node);
                const filled = ns.backgroundColor !== "rgba(0, 0, 0, 0)" || ns.backgroundImage !== "none";
                if (!filled) continue;
                const r = node.getBoundingClientRect();
                if (r.width <= 0 || r.height <= 0) continue;
                const horizontal = r.width > r.height;
                if (horizontal && r.top - box.top <= 0.5) out.top = Math.max(out.top, r.bottom - box.top);
                if (horizontal && box.bottom - r.bottom <= 0.5) out.bottom = Math.max(out.bottom, box.bottom - r.top);
                if (!horizontal && r.left - box.left <= 0.5) out.left = Math.max(out.left, r.right - box.left);
                if (!horizontal && box.right - r.right <= 0.5) out.right = Math.max(out.right, box.right - r.left);
            }
        });
        return out;
    }

    /** The title's vertical shift: `wanted`, but when the author moved the top side, never so
     *  far up that the title's ink box starts under the top stroke (review F1). */
    private titleDy(wanted: number, topMoved: boolean, strokeTop: number): number {
        if (!topMoved || this.titleEl.style("display") === "none") return wanted;
        let top = 0;
        try { top = (this.titleEl.node() as SVGTextElement).getBBox().y; } catch { return wanted; }
        return Math.max(wanted, Math.ceil(strokeTop - top));
    }

    private requestedPadding(defaults: Readonly<Insets>): Insets {
        const card = this.formattingSettings.contentPadding;
        return {
            top: clampPadding(card.top.value, defaults.top),
            right: clampPadding(card.right.value, defaults.right),
            bottom: clampPadding(card.bottom.value, defaults.bottom),
            left: clampPadding(card.left.value, defaults.left),
        };
    }

    // ─── ABC Classification (#1140, ported from pbiProgressBarCard fb3b3d8) ──

    /** Localised string with {0}, {1} ... substitution. */
    private t(key: string, ...args: Array<string | number>): string {
        let text = this.localizationManager.getDisplayName(key);
        args.forEach((arg, i) => { text = text.split(`{${i}}`).join(String(arg)); });
        return text;
    }

    private abcCount(n: number): string {
        return countText(n);   // fix round 8 (T2): through the shared formatter (#,0)
    }

    /** The exclusion notices (also the tooltip / accessible "Excluded" line). Ruling 2026-11-17 s2:
     *  "Total is blank, nonnumeric or nonfinite" / "at least one bound segment (...) is blank,
     *  nonnumeric or nonfinite"; review F7: finite segments whose sum overflows get their own
     *  line and are never called nonfinite. */
    private abcExclusionTexts(binding: Extract<AbcBinding, { status: "ok" }>, measureName: string): string[] {
        const out: string[] = [];
        const excluded = binding.excluded;
        let overflow = binding.overflow;   // eslint has no prefer-const here; kept assignable like the pre-fix locals
        const unreadable = excluded - overflow;
        if (unreadable > 0) {
            if (binding.source === "total") {
                out.push(unreadable === 1 ? this.t("Abc_Notice_ExcludedOne", measureName)
                    : this.t("Abc_Notice_Excluded", this.abcCount(unreadable), measureName));
            } else {
                const inputs = binding.inputs.map(x => this.abcInputLabel(x)).join(", ");
                out.push(unreadable === 1 ? this.t("Abc_Notice_ExcludedSegmentsOne", inputs)
                    : this.t("Abc_Notice_ExcludedSegments", this.abcCount(unreadable), inputs));
            }
        }
        if (overflow > 0) out.push(overflow === 1 ? this.t("Abc_Notice_OverflowOne", measureName)
            : this.t("Abc_Notice_Overflow", this.abcCount(overflow), measureName));
        return out;
    }

    /** A ranking input as the author named it, else its own role ("Segment 2", never "Segment 1"). */
    private abcInputLabel(input: AbcRankingInput): string {
        return input.name || this.t(`Abc_Role_${input.role}`);
    }

    /** Removes everything ABC added (layer, hidden description, mark listeners). */
    private clearAbc(): void {
        this.abcListeners.splice(0).forEach(remove => remove());
        this.abcMarkKeys.clear();
        this.abcLayer?.remove();
        this.abcLayer = null;
        this.abcDescription?.remove();
        this.abcDescription = null;
    }

    private listenAbc<K extends keyof HTMLElementEventMap>(
        element: HTMLElement, type: K, listener: (event: HTMLElementEventMap[K]) => void
    ): void {
        element.addEventListener(type, listener);
        this.abcListeners.push(() => element.removeEventListener(type, listener));
    }

    /**
     * ABC mode. The SVG keeps the card surface (background, border, title) edge to
     * edge; the Time breakdown rows are cleared; an HTML layer below the title holds
     * the classes. Ranking value: the Total when bound, else each row's segment sum
     * (abc.ts bindAbc). The caller emits renderingFinished; its catch reports failure.
     */
    /** `title`: "auto" decides by the readings kept (fix round 7, F2), "yield" lays out without the title (its text
     *  read first, visually hidden), "keep" with it. */
    private renderAbc(options: VisualUpdateOptions, dv: DataView | undefined, theme: Theme, hc: ReturnType<typeof applyHighContrast>,
        title: "auto" | "yield" | "keep" = "auto"): void {
        const w = Math.max(0, options.viewport.width);
        const h = Math.max(0, options.viewport.height);
        this.clearAbc();
        this.container.selectAll("*").on(".timeBreakdown", null).remove();
        this.rowSelectionIds = [];
        this.idByKey.clear();
        this.categoricalCategories = undefined;
        this.categoryColorHelper = this.totalColorHelper = null;
        this.segmentColorHelpers = [];
        this.lastTotalByCategory.clear();
        // Fix round 7 (review 7 F7): no scrollbar comes from chrome. The ABC layer is absolute and sized to the card
        // (its body is the only scroller), so the outer frame never scrolls in ABC mode: on a 42 px card the corner
        // signature's fixed 56 px brackets gave it gutters on both axes. Clipped, the brackets end at the card edge.
        this.scrollContainer.style("width", w + "px").style("height", h + "px").style("overflow", "hidden");
        this.svg.attr("width", w).attr("height", h);
        this.paintSurface(w, h, options);

        // Title: the same Visual Title as Time breakdown, at the rows' 12px side margin,
        // hidden on the same rung of the degradation ladder (width < 140).
        const titleFmt = this.formattingSettings.titleSettings;
        const titled = !!titleFmt.showTitle.value && !!titleFmt.titleText.value && w >= 140;
        const showTitle = titled && title !== "yield";
        const titleFontSize = titleFmt.titleFontSize.value || 14;
        const titleH = showTitle ? titleFontSize + 12 : 0;
        const req = this.requestedPadding(ABC_PADDING_DEFAULTS);
        const strokes = this.strokeExtents(options);
        const pad = clearStrokes(yieldAbcPadding(holdRequested(req, ABC_PADDING_DEFAULTS, strokes), w, Math.max(0, h - titleH)), req, ABC_PADDING_DEFAULTS, strokes);
        // The title follows the padding the body settles on (review F3: padding yields before
        // the content changes state), so it is painted once that is known.
        const placeTitle = (applied: Insets): void => {
            const dx = applied.left - ABC_PADDING_DEFAULTS.left;
            const titleW = Math.max(0, w - dx - (applied.right - ABC_PADDING_DEFAULTS.right));
            this.paintTitle(showTitle, titleW, Math.min(titleW / 2, 12), titleFontSize);
            this.titleEl.attr("transform", !samePadding(applied, ABC_PADDING_DEFAULTS)
                ? `translate(${dx},${this.titleDy(Math.max(applied.top - ABC_PADDING_DEFAULTS.top, -4), req.top !== ABC_PADDING_DEFAULTS.top, strokes.top)})` : null);
        };
        placeTitle(pad);
        this.container.attr("transform", null);

        const layer = document.createElement("div");
        layer.className = "tb-abc-layer";
        layer.style.top = `${titleH}px`;
        layer.style.width = `${w}px`;
        layer.style.height = `${Math.max(0, h - titleH)}px`;
        const setLayerPadding = (applied: Insets): void => {
            layer.style.padding = samePadding(applied, ABC_PADDING_DEFAULTS) ? "" : `${applied.top}px ${applied.right}px ${applied.bottom}px ${applied.left}px`;
        };
        setLayerPadding(pad);
        // Above the SVG surface, below the corner signature (appended to the same box first).
        const svgNode = this.svg.node() as SVGSVGElement;
        svgNode.parentNode.insertBefore(layer, svgNode.nextSibling);
        this.abcLayer = layer;
        // The padding the content may yield to: the requested sides held at the defaults (review F3).
        const base: Insets = {
            top: Math.min(pad.top, ABC_PADDING_DEFAULTS.top), right: Math.min(pad.right, ABC_PADDING_DEFAULTS.right),
            bottom: Math.min(pad.bottom, ABC_PADDING_DEFAULTS.bottom), left: Math.min(pad.left, ABC_PADDING_DEFAULTS.left),
        };
        // Fix round 5 (item 1): an explanatory state is fitted by the same available-height policy as the
        // classes (padding yields first; then a short visible form; never centred past its box).
        const showState = (message: string, short: string): void => {
            this.renderAbcState(message, short, hc);
            const fitted = this.fitAbcState(layer, pad, base, setLayerPadding);
            if (showTitle && fitted.lost) {
                // Fix round 7 (review 7 F7): when the title and the message cannot both fit (a 42 px card showed only
                // the title), the message wins: the title yields, its text joins the state's hover text and is read
                // first (visually hidden), and the state is fitted again in the whole card.
                const titleText = String(titleFmt.titleText.value);
                const notices = layer.querySelector(".tb-abc-notices");
                layer.replaceChildren();
                if (notices) {
                    notices.classList.remove("tb-abc-sr");
                    layer.appendChild(notices);
                }
                this.paintTitle(false, w, 12, titleFontSize);
                layer.style.top = "0px";
                layer.style.height = `${h}px`;
                const padFull = clearStrokes(yieldAbcPadding(holdRequested(req, ABC_PADDING_DEFAULTS, strokes), w, h), req, ABC_PADDING_DEFAULTS, strokes);
                const baseFull: Insets = {
                    top: Math.min(padFull.top, ABC_PADDING_DEFAULTS.top), right: Math.min(padFull.right, ABC_PADDING_DEFAULTS.right),
                    bottom: Math.min(padFull.bottom, ABC_PADDING_DEFAULTS.bottom), left: Math.min(padFull.left, ABC_PADDING_DEFAULTS.left),
                };
                setLayerPadding(padFull);
                this.renderAbcState(message, short, hc);
                const state = layer.querySelector(".tb-abc-state") as HTMLElement;
                const said = document.createElement("div");
                said.className = "tb-abc-sr tb-abc-state-title";
                said.textContent = titleText;
                state.insertBefore(said, state.firstChild);
                this.fitAbcState(layer, padFull, baseFull, setLayerPadding);
                state.title = state.title ? `${titleText}\n${state.title}` : `${titleText}\n${message}`;
                return;
            }
            if (!samePadding(fitted.applied, pad)) placeTitle(fitted.applied);
        };

        const binding: AbcBinding = bindAbc(dv?.categorical as any);
        if (binding.status !== "ok") {
            const message = binding.status === "noCategory" ? this.t("Abc_State_NoCategory")
                : binding.status === "multiCategory" ? this.t("Abc_State_MultiCategory")
                : binding.status === "noMeasure" ? this.t("Abc_State_NoMeasure")
                : this.t("Abc_State_MultiMeasure", this.t(`Abc_Role_${(binding as { role: string }).role}`));
            const short = binding.status === "noCategory" ? this.t("Abc_State_NoCategoryShort")
                : binding.status === "multiCategory" ? this.t("Abc_State_MultiCategoryShort")
                : binding.status === "noMeasure" ? this.t("Abc_State_NoMeasureShort")
                : this.t("Abc_State_MultiMeasureShort", this.t(`Abc_Role_${(binding as { role: string }).role}`));
            showState(message, short);
            return;
        }

        const card = this.formattingSettings.abcSettingsCard;
        const settings: AbcSettingsInput = {
            aCut: Number(card.aCut.value),
            bCut: Number(card.bCut.value),
            rule: card.boundaryRule.value?.value === "after" ? "after" : "before",
            // A saved value outside the pane validators' 1..500 (or fractional) is held to the
            // nearest allowed count, never an error state: the author's intent is clear.
            rowLimit: clampRowLimit(card.rowLimit.value),
        };
        const style = String(card.style.value?.value || "split");
        const check = checkAbcSettings(settings);
        // rowLimit only governs Class-marked rows; a bad value never blanks the other styles.
        if (!check.ok && (check.problem === "cutoffs" || style === "rows")) {
            showState(this.t(check.problem === "cutoffs" ? "Abc_State_Cutoffs" : "Abc_State_RowLimit"),
                this.t(check.problem === "cutoffs" ? "Abc_State_CutoffsShort" : "Abc_State_RowLimitShort"));
            return;
        }

        const catColumn = dv.categorical.categories[0];
        // Lazily built, keyed by the ORIGINAL category index carried on every row
        // (a ranked display position never indexes the category column).
        const ids = new Map<number, ISelectionId>();
        const idOf = (index: number): ISelectionId => {
            let id = ids.get(index);
            if (!id) {
                id = this.host.createSelectionIdBuilder().withCategory(catColumn, index).createSelectionId();
                ids.set(index, id);
            }
            return id;
        };
        // One identity key per category per update (fix round 2, brief item 5): the ranking tie-break
        // and every mark's member keys (a fold can hold ~30,000 members) read this cache, so no key
        // is rebuilt per comparison or per draw.
        const keys = new Map<number, string>();
        const keyOfIndex = (index: number): string => {
            let key = keys.get(index);
            if (key === undefined) {
                const id = idOf(index) as ISelectionId & { getKey?: () => string };
                key = typeof id.getKey === "function" ? String(id.getKey()) : "";
                keys.set(index, key);
                if (key) this.idByKey.set(key, id);
            }
            return key;
        };
        const keyOf = (row: AbcInputRow): string => keyOfIndex(row.index);
        const completeness = completenessOf(!!dv.metadata?.segment, binding.received);
        // Ranking source (ruling 2026-11-17 s3): the Total's display name (binding.measureName), or the
        // bound segments by name with role fallbacks; never "Segment 1" for another role.
        const source = rankingSource(binding.source === "total" ? [{ role: "totalValue", name: binding.measureName }] : binding.inputs,
            role => this.t(`Abc_Role_${role}`), this.t("Abc_Source_Sum"));
        const measureName = source.names.join(" + ");
        // Ruling 2026-11-17 s2: a finite negative bound segment rejects the whole calculation,
        // counted per category and naming the segment input(s), never a negative "sum".
        if (binding.negative > 0) {
            this.renderAbcNotices(binding, completeness, measureName, hc);
            const inputs = binding.negativeRoles
                .map(role => this.abcInputLabel(binding.inputs.find(x => x.role === role) ?? { role, name: "" })).join(", ");
            showState(binding.negative === 1 ? this.t("Abc_State_NegativeSegmentOne", inputs)
                : this.t("Abc_State_NegativeSegment", this.abcCount(binding.negative), inputs), this.t("Abc_State_NegativeShort"));
            return;
        }
        const model = classifyAbc(binding.rows, binding.excluded, settings, keyOf);

        if (model.status === "empty" || model.status === "negative" || model.status === "noPositiveTotal") {
            this.renderAbcNotices(binding, completeness, measureName, hc);
            const message = model.status === "empty" ? this.t("Abc_State_Empty", measureName)
                : model.status === "negative" ? (model.negatives === 1 ? this.t("Abc_State_NegativeOne", measureName)
                    : this.t("Abc_State_Negative", this.abcCount(model.negatives), measureName))
                : (model.itemCount === 1 ? this.t("Abc_State_NoPositiveTotalOne") : this.t("Abc_State_NoPositiveTotal", this.abcCount(model.itemCount)));
            showState(message, this.t(model.status === "empty" ? "Abc_State_EmptyShort"
                : model.status === "negative" ? "Abc_State_NegativeShort" : "Abc_State_NoPositiveTotalShort"));
            return;
        }

        const width = Math.max(0, w - pad.left - pad.right);
        let palette = this.abcPalette(theme, hc, width);
        // The Value unit applies only when the author set one explicitly, never the "min"
        // pane default (a saved report that never set it has no unit object).
        const unitObject = (dv.metadata?.objects as any)?.timeBreakdownStyle?.valueUnit;
        const explicitUnit = typeof unitObject === "string" ? unitObject : "";
        const context: Array<[string, string]> = [
            [this.t("Abc_Tip_RankedBy"), source.caption],
            [this.t("Abc_Tip_Rule"), this.t(settings.rule === "after" ? "Abc_Rule_After" : "Abc_Rule_Before", cutExact(settings.aCut), cutExact(settings.bCut))],
            [this.t("Abc_Tip_Data"), completeness === "partial" ? this.t("Abc_Data_Partial")
                : completeness === "unverified" ? this.t("Abc_Data_Unverified", this.abcCount(binding.received), this.abcCount(ABC_ROW_CAP))
                : this.t("Abc_Data_Complete")],
        ];
        // Exclusions travel with every tooltip and the accessible description, not only the notice.
        const exclusions = this.abcExclusionTexts(binding, measureName);
        if (exclusions.length) context.push([this.t("Abc_Tip_Excluded"), exclusions.join(" ")]);
        // One visually hidden description per render, outside the card's text layer, that
        // every mark references: the rule, plus the data line when not all rows arrived.
        const description = document.createElement("div");
        description.className = "tb-abc-sr";
        description.id = `tb-abc-desc-${++abcDescriptionSeq}`;
        const dataKey = this.t("Abc_Tip_Data");
        description.textContent = context
            .filter(([k]) => completeness !== "complete" || k !== dataKey)
            .map(([k, v]) => `${k}: ${v}`).join(". ");
        this.target.appendChild(description);
        this.abcDescription = description;
        const valueText = (v: number): string => this.abcAmountText(v, binding.format);
        // Class percentages as displayed sets totalling 100.0 (review F5), shared by every
        // renderer and the class tooltips / accessible names.
        const shareTexts = classShareTexts(model);
        const host: AbcHost = {
            t: (key, ...args) => this.t(key, ...args),
            count: n => this.abcCount(n),
            value: v => {
                if (v === null) return this.t("Abc_ValueTooLarge");
                const text = valueText(v);
                return explicitUnit ? `${text} ${explicitUnit}` : text;
            },
            // Legend amounts: the explicit unit only (ruling s3: a measure name is not a unit; the
            // "Ranked by" caption says what the amounts measure).
            amount: v => host.value(v),
            contextTooltip: () => context.slice(),
            subgrid: typeof CSS !== "undefined" && typeof CSS.supports === "function" && CSS.supports("grid-template-columns", "subgrid"),
            classTooltip: agg => [
                [this.t("Abc_Tip_Class"), agg.cls],
                [this.t("Abc_Tip_Items"), `${this.abcCount(agg.count)} (${shareTexts.item[agg.cls]})`],
                [this.t("Abc_Tip_Value"), `${host.value(agg.valueSum)} (${shareTexts.value[agg.cls]})`],
                [this.t("Abc_Tip_Multiple"), multiple(agg.concentration, this.t("Abc_Unavailable"), agg.positive)],
                ...context,
            ],
            bindMark: (node, mark, focusable) => this.bindAbcMark(node, mark, idOf, keyOfIndex, description.id, focusable !== false),
        };

        this.renderAbcNotices(binding, completeness, measureName, hc);
        // One "Ranked by" caption above every style's body, outside the scroller so it never scrolls
        // away; it wraps rather than truncates (the tooltip and description carry it too).
        const caption = document.createElement("div");
        caption.className = "tb-abc-source";
        caption.textContent = this.t("Abc_RankedBy", source.caption);
        caption.style.color = hc.active ? this.highContrastForeground : mutedInk(this.adaptiveInk(), this.surfaceHex);
        layer.appendChild(caption);
        const body = document.createElement("div");
        body.className = `tb-abc tb-abc-style-${style}`;
        layer.appendChild(body);
        const listenersBefore = this.abcListeners.length;
        // One draw of the body at a padding, a shed level and (Rows) an item-row limit. The body
        // is the scroller (it fills the layer's content box below the notices), so a classic
        // scrollbar narrows the width the renderer lays out in.
        // `reserve`: the scrollbar width to lay out beside; by default what the emptied body shows.
        let drawnBar = 0;
        const draw = (applied: Insets, shed: number, limit: number, reserve = -1): boolean => {
            this.abcListeners.splice(listenersBefore).forEach(remove => remove());
            this.abcMarkKeys.clear();
            body.replaceChildren();
            // a whole-line viewport (fix round 7) belongs to the layout it was measured on
            if (body.style.height) {
                body.style.removeProperty("height");
                body.style.removeProperty("flex");
            }
            setLayerPadding(applied);
            const bar = reserve >= 0 ? reserve : Math.max(0, body.offsetWidth - body.clientWidth);
            drawnBar = bar;
            const width = Math.max(0, w - applied.left - applied.right - bar);
            palette = this.abcPalette(theme, hc, width);
            // The height the body may fill: the layer's content box below the notices, less
            // the body's own 10px of vertical padding.
            const layerBox = layer.getBoundingClientRect();
            const height = Math.max(0, layerBox.bottom - applied.bottom - body.getBoundingClientRect().top - 10);
            const box = { width, height, shed };
            if (style === "rows") renderClassRows(body, model, foldRows(model.rows, limit), palette, host, box);
            else if (style === "twin") renderTwinShares(body, model, palette, host, box);
            else renderSplitShares(body, model, palette, host, box);
            // any overflow counts: one pixel over still shows a classic scrollbar (fix round 4)
            return body.scrollHeight > body.clientHeight;
        };
        // Review F2: never scroll where the content can fit. Shed chrome in the style's stated
        // order (AbcBox.shed), then the caption, then (fix round 4) data by height: Rows shows at
        // most the author's Rows, fewer when the card is short (the rest fold), Twin and Split
        // shed lines, then classes / a bar. Only what cannot fit at the last level scrolls (below
        // every style's minimum), and then it is laid out again beside the scrollbar it caused.
        // The body's overflow as laid out without a scrollbar (a classic scrollbar narrows the
        // content while it shows, which overstates what hiding the caption would leave over).
        const overflowWithoutScrollbar = (): number => {
            body.style.overflowY = "hidden";
            const over = body.scrollHeight - body.clientHeight;
            body.style.overflowY = "";
            return over;
        };
        // `floor` (Rows, fix round 6): the lightest level the width allows; every ladder starts there.
        // Fix round 7 (review 7 F2): the individual category rows a Rows layout keeps (a larger card never shows fewer).
        const readings = (): number => body.querySelectorAll(".tb-abc-row[data-abc-kind='item']").length;
        const fit = (applied: Insets, notices = "full", floor = 0, alternative = true): { over: boolean; shed: number; limit: number } => {
            // every fit starts from the full notices (the padding yield compares fits)
            if (notices === "full") this.compactAbcNotices(false);
            const chromeShed = ABC_CHROME_SHED[style] ?? 0;
            const maxShed = ABC_MAX_SHED[style] ?? 0;
            let limit = settings.rowLimit;
            caption.style.display = "";
            let shed = 0;
            // The style's chrome ladder: drawn at shed 0, then one level more while the body overflows.
            const ladder = (): boolean => {
                shed = floor;
                let over = draw(applied, shed, limit);
                while (over && shed < chromeShed) {
                    shed++;
                    // Rows level 1 only makes the list compact (renderClassRows reads no other part of it): a list
                    // already compact by its width draws the same at level 1, so that draw is not repeated (tail
                    // round: at 30,000 rows on a narrow card it was a second 500-row draw).
                    if (style === "rows" && shed === 1 && body.querySelector(".tb-abc-rows-compact")) continue;
                    over = draw(applied, shed, limit);
                }
                return over;
            };
            let over = ladder();
            // The "Ranked by" caption yields once the style's chrome is shed, before any data is
            // (fix round 4); every tooltip and the accessible description still name the ranking
            // source (ruling s3: full details stay there when visible text must shorten). Where
            // hiding it lets a lighter chrome level fit, the chrome ladder runs again (F2).
            const captionHeight = caption.offsetHeight;
            if (over) {
                const couldFit = overflowWithoutScrollbar() <= captionHeight;
                caption.style.display = "none";
                // More overflow than the caption's height stays overflow once it is hidden, so no redraw
                // is spent on it (at 30,000 rows / limit 500 that redraw was a third 500-row draw); the
                // next step reads the overflow with the caption hidden and draws.
                over = couldFit ? ladder() : true;
            }
            // Fix round 4 (item 1): the height-driven shed, as width already sheds. Rows lowers its
            // effective row count until the item rows and the "N more" folds fit (the folds always
            // stay: every category stays selectable through its row or its fold), then drops the
            // scale header, then tightens the rows. Twin and Split continue their own ladders
            // (AbcBox.shed). Nothing is left half drawn at the body's edge and the body never scrolls
            // where a level fits; what is shed stays in the tooltips and accessible names.
            if (over && style === "rows") {
                const itemsShown = (): HTMLElement[] => Array.from(body.querySelectorAll(".tb-abc-row[data-abc-kind='item']")) as HTMLElement[];
                while (over && limit > 0) {
                    const items = itemsShown();
                    if (!items.length) { limit = 0; over = draw(applied, shed, limit); break; }
                    // measured pitch of one item row (its height plus the list's row gap)
                    const first = items[0].getBoundingClientRect(), last = items[items.length - 1].getBoundingClientRect();
                    const pitch = items.length > 1 ? (last.bottom - first.top) / items.length : first.height + 2;
                    const drop = Math.max(1, Math.ceil(overflowWithoutScrollbar() / Math.max(1, pitch)));
                    limit = Math.max(0, Math.min(limit, items.length) - drop);
                    over = draw(applied, shed, limit);
                }
            }
            while (over && shed < maxShed) over = draw(applied, ++shed, limit);
            // The caption comes back when the level the data settled on leaves room for it.
            if (!over && (shed > chromeShed || limit < settings.rowLimit) && caption.style.display === "none" && body.clientHeight - body.scrollHeight >= captionHeight) {
                caption.style.display = "";
                over = draw(applied, shed, limit);
                if (over) {
                    caption.style.display = "none";
                    over = draw(applied, shed, limit);
                }
            }
            // Still over at the last level: the notices take their short form and the fit runs again
            // (once per update: the short form stays). Fix round 4 (item 1).
            if (over && notices === "full" && this.compactAbcNotices()) return fit(applied, "short", floor, alternative);
            // Laid out again beside the scrollbar the overflow caused, only when that scrollbar takes
            // width the last draw did not reserve (a classic scrollbar). The width used to be measured
            // on the emptied body, so this redraw repeated the same layout: at 30,000 rows a 500-row
            // Rows list was drawn three times per update (fix round 2, brief item 5).
            if (over) {
                const bar = Math.max(0, body.offsetWidth - body.clientWidth);
                if (bar !== drawnBar) over = draw(applied, shed, limit, bar);
            }
            // Fix round 6 (review 6 F2): every piece of text is whole or absent, and the body never scrolls
            // sideways (overflow-x is hidden, so a too-wide Rows body cut its Share figures at the right edge with
            // nothing to reach them; Split and Twin cut their labels the same way on tiles about 120 px wide). Read on
            // the settled layout (beside its scrollbar when it scrolls): a body wider than its box fits again from a
            // heavier level. Rows: the level without tracks, then the level without the Share column; Split and Twin:
            // their next level, up to their last.
            if (body.scrollWidth > body.clientWidth) {
                if (style === "rows" && shed < ABC_ROWS_FIGURELESS) return fit(applied, "full", shed < ABC_ROWS_BARE ? ABC_ROWS_BARE : ABC_ROWS_FIGURELESS);
                if (style !== "rows" && shed < maxShed) return fit(applied, "full", shed + 1);
                // fix round 7 (review 7 F6): Twin's summary still too wide (beside a scrollbar at 90x60): its chips
                // without their figures (tooltip and accessible name keep them)
                if (style === "twin" && shed < ABC_TWIN_FIGURELESS) return fit(applied, "full", ABC_TWIN_FIGURELESS);
            }
            // Fix round 7 (review 7 F2): widening Rows from 160 to 164 px replaced three named rows with two folds. The
            // height ladder folds rows to keep the tracks and scale; the levels without tracks (4) and without Share
            // figures (5, a narrower card's layouts) can keep more of them. When this layout folded rows by height,
            // those candidates are laid out too and the one keeping the most individual rows wins (ties keep the
            // lighter level; a candidate that scrolls where the best so far does not, or that cuts more text, never
            // wins: level 4 never stacks names, so at 240 px it truncated names that this layout gives their own line).
            if (alternative && style === "rows" && shed < ABC_ROWS_FIGURELESS && limit < Math.min(settings.rowLimit, model.rows.length)) {
                const all = Math.min(settings.rowLimit, model.rows.length);
                // Each layout's settled draw is recorded (level, row limit, caption, notices, the scrollbar width it
                // was laid out beside) so the winner is drawn again ONCE from that record, not fitted again from the
                // full row limit (tail round: at 30,000 rows the winner's re-fit was a second 500-row draw).
                const settled = (r: { over: boolean; shed: number; limit: number }) => ({
                    kept: readings(), cut: this.abcCutTexts(body), over: r.over, shed: r.shed, limit: r.limit, bar: drawnBar,
                    caption: caption.style.display, notices: layer.querySelector(".tb-abc-notices-short") ? "short" : "full",
                });
                let best = settled({ over, shed, limit });
                let drawn = best;
                for (const level of [ABC_ROWS_BARE, ABC_ROWS_FIGURELESS]) {
                    if (level <= shed) continue;
                    const candidate = settled(fit(applied, "full", level, false));
                    drawn = candidate;
                    if (candidate.kept > best.kept && candidate.cut <= best.cut && (!candidate.over || best.over)) best = candidate;
                    if (candidate.limit >= all) break;
                }
                if (drawn !== best) {
                    this.compactAbcNotices(best.notices === "short");
                    caption.style.display = best.caption;
                    draw(applied, best.shed, best.limit, best.bar);
                }
                return { over: best.over, shed: best.shed, limit: best.limit };
            }
            return { over, shed, limit };
        };
        let state = fit(pad);
        // Review F3: padding above the default yields before the content changes state. The
        // content at the default (or smaller) sides is the reference; when the requested sides
        // change it (texts, roles, font sizes, shed level, row limit, or a scroll the reference
        // does not have), the extra padding is cut back by bisection to the largest fraction
        // that keeps it. Padding never takes content away: it takes only spare room. (`base`: above.)
        let applied = pad;
        if (!samePadding(base, pad)) {
            // a body that already scrolls at the reference (a Rows list longer than the card)
            // keeps the requested padding: its content is the same, only its viewport is smaller
            const signature = (st: { over: boolean; shed: number; limit: number }): string =>
                `${st.over}|${st.shed}|${st.limit}|${caption.style.display}|${layer.querySelector(".tb-abc-notices-short") ? "short" : ""}|${abcContentSignature(body)}`;
            const atPad = signature(state);
            state = fit(base);
            const want = signature(state);
            const keeps = (sig: string) => sig === want;
            if (keeps(atPad)) {
                state = fit(pad);
            } else {
                const at = (t: number): Insets => ({
                    top: Math.round(base.top + (pad.top - base.top) * t), right: Math.round(base.right + (pad.right - base.right) * t),
                    bottom: Math.round(base.bottom + (pad.bottom - base.bottom) * t), left: Math.round(base.left + (pad.left - base.left) * t),
                });
                let lo = 0, hi = 1;
                for (let i = 0; i < 7; i++) {
                    const mid = (lo + hi) / 2;
                    if (keeps(signature(fit(at(mid))))) lo = mid; else hi = mid;
                }
                applied = at(lo);
                state = fit(applied);
            }
        }
        if (!samePadding(applied, pad)) placeTitle(applied);
        if (state.over) this.snapAbcViewport(body);
        body.style.setProperty("--tb-abc-focus", palette.accent);
        this.applySelection();
        if (titled && title === "yield") {
            const said = document.createElement("div");
            said.className = "tb-abc-sr tb-abc-title-sr";
            said.textContent = String(titleFmt.titleText.value);
            layer.insertBefore(said, layer.firstChild);
        }
        // Fix round 7 (review 7 F2): the title rung (width 140) took a title's height from the rows, so widening a
        // 100 px tall card from 138 to 140 px folded its last named row. When the title costs individual rows, the
        // card is laid out without it as well and the layout keeping more rows wins (ties keep the title); a
        // yielded title is read first and stays in the formatting pane.
        if (title === "auto" && showTitle && style === "rows" && readings() < Math.min(settings.rowLimit, model.rows.length)) {
            const withTitle = readings(), cutWith = this.abcCutTexts(layer);
            this.renderAbc(options, dv, theme, hc, "yield");
            const yielded = this.abcLayer;
            const without = yielded ? yielded.querySelectorAll(".tb-abc-row[data-abc-kind='item']").length : 0;
            if (without <= withTitle || !yielded || this.abcCutTexts(yielded) > cutWith) this.renderAbc(options, dv, theme, hc, "keep");
        }
    }

    /** Class colours: one ACHROMATIC ramp (A strongest, C faintest): the surface mixed toward
     *  black (light surface) or white (dark surface). Fix round 1 decision: the accent ramp put
     *  dark-mode Class A on #00d9ff, the Segment 1 default, and every chromatic ramp sits next to
     *  one of the suite's meaning colours (accent cyan, target violet, lime / amber / magenta
     *  bands) or an author's segment colour; a neutral ramp cannot be read as a segment or a
     *  judgement, and the letter chips stay the non-colour cue. A pane override replaces one
     *  class. High contrast: system colours only, with a solid / hatched / outlined fill per
     *  class plus the letter. */
    private abcPalette(theme: Theme, hc: ReturnType<typeof applyHighContrast>, width: number): AbcPalette {
        const surface = this.surfaceHex;
        // Category label font size, 9..36, and on a narrow card no larger than about a
        // twelfth of its width, so a large font still leaves whole words on a line.
        const chosen = Math.min(36, Math.max(9, Number(this.formattingSettings.timeBreakdownCard.categoryFontSize.value) || 12));
        const fontSize = Math.max(9, Math.min(chosen, Math.floor(width / 12)));
        if (hc.active) {
            const fg = this.highContrastForeground;
            const bg = this.highContrastBackground;
            return {
                ink: fg, muted: fg, track: bg, prior: null, rule: fg, accent: fg, hc: true, hcBg: bg, fontSize,
                cls: {
                    A: { fill: fg, ink: bg, outline: fg },
                    B: { fill: bg, ink: fg, outline: fg, pattern: `repeating-linear-gradient(45deg, ${fg} 0px, ${fg} 2px, ${bg} 2px, ${bg} 6px)` },
                    C: { fill: bg, ink: fg, outline: fg },
                },
            };
        }
        const accent = accentToken(theme);
        const pole = contrastInk(surface, "#000000", "#ffffff");
        const tiers: Record<AbcClass, number> = theme === "dark" ? { A: 0.86, B: 0.5, C: 0.26 } : { A: 0.72, B: 0.42, C: 0.16 };
        const card = this.formattingSettings.abcSettingsCard;
        const overrides: Record<AbcClass, string> = {
            A: card.aColor.value?.value || "", B: card.bColor.value?.value || "", C: card.cColor.value?.value || "",
        };
        const tokens = surfaceTokens(theme);
        // Fix round 4 (item 3): the smallest step from `from` toward `to` (2% at a time) that passes
        // `ok`, so a default colour moves only as far as it must.
        const reach = (from: string, to: string, ok: (c: string) => boolean): string => {
            for (let t = 0; t <= 1; t += 0.02) {
                const c = mix(from, to, t);
                if (ok(c)) return c;
            }
            return to;
        };
        // The track reads against the card (at least 1.3:1; the light token was 1.27:1 on white).
        const track = reach(mix(surface, tokens.track, theme === "dark" ? 0.9 : 1), pole, c => contrastRatio(c, surface) >= 1.3);
        const muted = mutedInk(this.adaptiveInk(), surface);
        const cls = {} as Record<AbcClass, AbcClassColours>;
        for (const k of ABC_CLASSES) {
            // One validation for fill AND outline (review F9): an override that is not #rrggbb
            // is ignored for both, so it can never leave a default fill with an override outline.
            const valid = /^#[0-9a-f]{6}$/i.test(overrides[k]);
            const fill = valid ? overrides[k] : mix(surface, pole, tiers[k]);
            cls[k] = {
                fill,
                ink: contrastInk(fill, "#14141f", "#ffffff"),
                // A default mark's 1px ink outline reads at least 3:1 against the card AND the track
                // it sits on (fix round 4, item 3); the fills keep their ramp, so A, B and C stay apart,
                // and the letter chips stay the non-colour cue. An author's colour is never changed.
                outline: valid ? mix(fill, pole, 0.25)
                    : reach(mix(surface, pole, Math.min(1, tiers[k] + 0.18)), pole, c => contrastRatio(c, surface) >= 3 && contrastRatio(c, track) >= 3),
            };
        }
        return {
            ink: this.adaptiveInk(),
            muted,
            track,
            // Opaque and quieter than any class fill: the running share before a row is context.
            prior: mix(track, muted, theme === "dark" ? 0.22 : 0.1),
            rule: mix(surface, contrastInk(surface, "#000000", "#ffffff"), 0.12),
            accent: neonColorFor(accent, this.codex),
            hc: false, hcBg: surface, fontSize, cls,
        };
    }

    /** Excluded-category count and completeness, above the classes. A display
     *  fold never clears these: they describe the received population. */
    private renderAbcNotices(binding: Extract<AbcBinding, { status: "ok" }>, completeness: AbcCompleteness, measureName: string,
        hc: ReturnType<typeof applyHighContrast>): void {
        // [full text, short text, prominent]. The short text is what a card too short for the full
        // notices shows (fix round 4: compactAbcNotices); the exclusion lines share one short line.
        const lines: Array<[string, string, boolean]> = [];
        if (completeness === "partial") lines.push([this.t("Abc_Notice_Partial"), this.t("Abc_Notice_PartialShort"), true]);
        if (completeness === "unverified") lines.push([this.t("Abc_Notice_Unverified", this.abcCount(binding.received), this.abcCount(ABC_ROW_CAP)),
            this.t("Abc_Notice_UnverifiedShort"), true]);
        this.abcExclusionTexts(binding, measureName).forEach((text, k) => lines.push([text, k > 0 ? ""
            : binding.excluded === 1 ? this.t("Abc_Notice_ExcludedShortOne") : this.t("Abc_Notice_ExcludedShort", this.abcCount(binding.excluded)), false]));
        if (!lines.length) return;
        const box = document.createElement("div");
        box.className = "tb-abc-notices";
        box.setAttribute("role", "status");
        const strong = hc.active ? this.highContrastForeground : this.adaptiveInk();
        const muted = hc.active ? this.highContrastForeground : mutedInk(this.adaptiveInk(), this.surfaceHex);
        this.abcNoticeTexts = [];
        for (const [text, short, prominent] of lines) {
            const line = document.createElement("div");
            line.className = prominent ? "tb-abc-notice tb-abc-notice-strong" : "tb-abc-notice";
            line.textContent = text;
            line.style.color = prominent ? strong : muted;
            box.appendChild(line);
            this.abcNoticeTexts.push({ line, full: text, short });
        }
        this.abcLayer.appendChild(box);
    }

    /** Fix round 4 (item 1): the notices' short form, for a card that cannot show the full notices
     *  and the classes at the body's last shed level. Each warning stays visible as one short line;
     *  the full text stays in the DOM for screen readers (visually hidden), on hover (title) and in
     *  every mark's tooltip and accessible description. False when there is nothing to shorten. */
    private compactAbcNotices(short = true): boolean {
        const box = this.abcLayer.querySelector(".tb-abc-notices") as HTMLElement | null;
        if (!box || box.classList.contains("tb-abc-notices-short") === short) return false;
        box.classList.toggle("tb-abc-notices-short", short);
        if (short) box.title = this.abcNoticeTexts.map(n => n.full).join("\n");
        else box.removeAttribute("title");
        for (const n of this.abcNoticeTexts) {
            if (!short) { n.line.textContent = n.full; continue; }
            // the full notices as before, only visually hidden; the short line is not read twice
            const full = document.createElement("span");
            full.className = "tb-abc-notice-full tb-abc-sr";
            full.textContent = n.full;
            n.line.replaceChildren(full);
            if (n.short) {
                const brief = document.createElement("span");
                brief.className = "tb-abc-notice-short";
                brief.setAttribute("aria-hidden", "true");
                brief.textContent = n.short;
                n.line.appendChild(brief);
            }
        }
        return true;
    }

    /** Selection for a class, fold or item mark. A group selects the ARRAY of its
     *  members' real identities (never the first member, never an invented id);
     *  Ctrl/Meta adds to the selection exactly as a Time breakdown row does. The context
     *  menu takes one identity in this API, so a group opens the visual's root menu.
     *  Interactions follow the host's allowInteractions, like the rows. */
    private bindAbcMark(node: HTMLElement, mark: AbcMark, idOf: (index: number) => ISelectionId, keyOfIndex: (index: number) => string,
        describedBy: string, focusable = true): void {
        if (focusable) {
            node.tabIndex = 0;
            node.setAttribute("role", "button");
            // The accessible name carries the tooltip's figures; the rule and data lines, shared
            // by every mark, are its accessible description (the hidden abcDescription node).
            node.setAttribute("aria-describedby", describedBy);
            const shared = new Set([this.t("Abc_Tip_Rule"), this.t("Abc_Tip_Data"), this.t("Abc_Tip_RankedBy"), this.t("Abc_Tip_Excluded")]);
            const figures = mark.tooltip.filter(([k]) => !shared.has(k)).map(([k, v]) => `${k} ${v}`);
            node.setAttribute("aria-label", figures.length ? `${mark.label}: ${figures.join(", ")}` : mark.label);
        } else {
            // A pointer-only duplicate of a focusable mark (review F10: Split had 9 tab stops for
            // 3 classes): same click, menu and tooltip, no tab stop, hidden from assistive tech.
            node.setAttribute("aria-hidden", "true");
        }
        node.dataset.abcClass = mark.cls;
        node.dataset.abcKind = mark.kind;
        node.dataset.abcName = mark.name;
        node.classList.add("tb-abc-mark");
        const selectionOf = (): ISelectionId[] => mark.members.map(idOf);
        this.abcMarkKeys.set(node, mark.members.map(keyOfIndex));
        const interactive = () => this.host.allowInteractions !== false;
        const select = (multi: boolean) => {
            if (interactive() && mark.members.length) {
                this.selectionManager.select(selectionOf(), multi).then(ids => this.applySelection(ids as ISelectionId[]));
            }
        };
        const menu = (x: number, y: number) => {
            if (!interactive()) return;
            const target = mark.kind === "item" && mark.members.length === 1 ? idOf(mark.members[0]) : {} as ISelectionId;
            this.selectionManager.showContextMenu(target, { x, y });
        };
        const showTip = (x: number, y: number) => this.tooltipService.show({
            coordinates: [x, y],
            isTouchEvent: false,
            dataItems: mark.tooltip.map(([displayName, value]) => ({ displayName, value })),
            identities: mark.kind === "item" ? mark.members.map(idOf) : [],
        });
        this.listenAbc(node, "mousemove", (e: MouseEvent) => showTip(e.clientX, e.clientY));
        this.listenAbc(node, "mouseleave", () => this.tooltipService.hide({ isTouchEvent: false, immediately: false }));
        // Keyboard: focus opens the same host tooltip, anchored at the mark's bottom centre;
        // blur closes it.
        this.listenAbc(node, "focus", () => {
            const rect = node.getBoundingClientRect();
            showTip(rect.left + rect.width / 2, rect.bottom);
        });
        this.listenAbc(node, "blur", () => this.tooltipService.hide({ isTouchEvent: false, immediately: true }));
        this.listenAbc(node, "click", (e: MouseEvent) => {
            // Fix round 8 (T4): Ctrl, Cmd or Shift adds to the selection, as in Power BI's own visuals
            select(e.ctrlKey || e.metaKey || e.shiftKey);
            e.stopPropagation();
        });
        this.listenAbc(node, "contextmenu", (e: MouseEvent) => {
            menu(e.clientX, e.clientY);
            e.preventDefault();
            e.stopPropagation();
        });
        this.listenAbc(node, "keydown", (e: KeyboardEvent) => {
            if (e.key === "Enter" || e.key === " ") {
                select(e.ctrlKey || e.metaKey || e.shiftKey);
            } else if (e.key === "Escape") {
                // As on a Time breakdown row: Escape clears the selection (and the tooltip).
                this.tooltipService.hide({ isTouchEvent: false, immediately: true });
                this.selectionManager.clear().then(() => this.applySelection());
            } else if (e.key === "ContextMenu" || (e.shiftKey && e.key === "F10")) {
                const rect = node.getBoundingClientRect();
                menu(rect.x + rect.width / 2, rect.y + rect.height / 2);
            } else {
                return;
            }
            e.preventDefault();
            e.stopPropagation();
        });
    }

    /**
     * Fix round 7 (F2): how many pieces of row text a layout cuts: a text box narrower than its text (a truncated name)
     * or a single word wrapped onto a second line (a broken share figure). A layout chosen for keeping more rows may
     * never cut more than the layout it replaces.
     */
    private abcCutTexts(root: HTMLElement): number {
        let cut = 0;
        root.querySelectorAll<HTMLElement>(".tb-abc-row *").forEach(e => {
            if (!Array.from(e.childNodes).some(n => n.nodeType === 3 && !!n.textContent && n.textContent.trim() !== "")) return;
            const cs = getComputedStyle(e);
            if (cs.display === "inline" || cs.display === "none" || e.clientWidth < 1) return;
            if (e.scrollWidth > e.clientWidth + 1) { cut++; return; }
            const text = (e.textContent || "").trim();
            const line = parseFloat(cs.lineHeight) || parseFloat(cs.fontSize) * 1.2;
            if (!/\s/.test(text) && e.clientHeight > line * 1.5) cut++;
        });
        return cut;
    }

    /**
     * Fix round 7 (review 7 F8): a detail list that scrolls rests on whole text lines. The viewport (the body) is cut
     * to the tallest height, at most its own, whose bottom edge crosses no visible text line at the first rest
     * position (scrolled to the top) and whose top edge crosses none at the last (scrolled to the end). At 90x60 the
     * last visible chip letter used to hang 8 px past the viewport. The spare height stays empty below the list.
     */
    private snapAbcViewport(body: HTMLElement): void {
        const full = body.clientHeight;
        const extent = body.scrollHeight;
        if (extent <= full) return;
        body.scrollTop = 0;
        const top0 = body.getBoundingClientRect().top + body.clientTop;
        const lines: Array<[number, number]> = [];
        const walker = document.createTreeWalker(body, NodeFilter.SHOW_TEXT);
        const shown = (node: Element | null): boolean => {
            for (let e = node; e && e !== body; e = e.parentElement) {
                if (e.classList.contains("tb-abc-sr")) return false;
                const cs = getComputedStyle(e);
                if (cs.display === "none" || cs.visibility === "hidden") return false;
            }
            return true;
        };
        for (let n = walker.nextNode(); n; n = walker.nextNode()) {
            if (!n.textContent?.trim() || !shown(n.parentElement)) continue;
            const range = document.createRange();
            range.selectNodeContents(n);
            for (const r of Array.from(range.getClientRects())) {
                if (r.height >= 1 && r.width >= 0.5) lines.push([r.top - top0, r.bottom - top0]);
            }
        }
        const crosses = (edge: number): boolean => lines.some(([t, b]) => t < edge - 0.5 && b > edge + 0.5);
        const cs = getComputedStyle(body);
        const inset = cs.boxSizing === "border-box" ? 0 : parseFloat(cs.paddingTop) + parseFloat(cs.paddingBottom);
        // A viewport no taller than its own padding cannot be cut: a negative height is dropped while the flex basis
        // stays, so the body grew to its content and stopped scrolling (Twin at 140x80 with a title, fix6 L01). With
        // no whole-line height above the padding the viewport keeps its height and its scrollbar.
        for (let h = Math.floor(full); h >= Math.max(1, Math.ceil(inset)); h--) {
            if (crosses(h) || crosses(extent - h)) continue;
            if (h < full) {
                body.style.flex = "0 0 auto";
                body.style.height = `${h - inset}px`;
            }
            return;
        }
    }

    /** One explanatory state (binding, data or settings problem): the full message, and the short form a card
     *  too short for it shows (fix round 5, item 1: fitAbcState). Centred only while it fits its box. */
    private renderAbcState(message: string, short: string, hc: ReturnType<typeof applyHighContrast>): void {
        const state = document.createElement("div");
        state.className = "tb-abc-state";
        state.setAttribute("role", "status");
        const ink = hc.active ? this.highContrastForeground : mutedInk(this.adaptiveInk(), this.surfaceHex);
        const text = document.createElement("div");
        text.className = "tb-abc-state-text";
        text.textContent = message;
        text.style.color = ink;
        state.appendChild(text);
        const brief = document.createElement("div");
        brief.className = "tb-abc-state-short";
        // the full message is read once, from the (then visually hidden) full text
        brief.setAttribute("aria-hidden", "true");
        brief.textContent = short;
        brief.style.color = ink;
        this.abcStateShort = brief;
        this.abcLayer.appendChild(state);
    }

    /**
     * Fix round 5 (item 1): fit the explanatory state by the classes' available-height policy. Levels, lightest
     * first: 0 the full message in its 20px inset; 1 the inset tightened (chrome); 2 the short message, the full one
     * visually hidden (still the status text read aloud) and on hover, the notices in their short form. The level
     * that fits at the padding held to the defaults is the reference; padding above the defaults yields (by
     * bisection) only as far as needed to keep that level, as for the classes (review F3). Below every level the
     * short message keeps only the whole lines that fit (none when not one fits): nothing is half drawn, nothing
     * scrolls. Returns the padding applied.
     */
    private fitAbcState(layer: HTMLElement, pad: Insets, base: Insets, setLayerPadding: (applied: Insets) => void): { applied: Insets; lost: boolean } {
        const state = layer.querySelector(".tb-abc-state") as HTMLElement;
        const text = state.querySelector(".tb-abc-state-text") as HTMLElement;
        const brief = this.abcStateShort;
        const full = text.textContent;
        let level = -1;
        const setLevel = (next: number): void => {
            if (next === level) return;
            level = next;
            state.classList.toggle("tb-abc-state-tight", next >= 1);
            const shortForm = next >= 2;
            text.classList.toggle("tb-abc-sr", shortForm);
            if (shortForm) {
                if (!brief.parentNode) state.appendChild(brief);
                state.title = full;
            } else {
                brief.remove();
                state.removeAttribute("title");
            }
            this.compactAbcNotices(shortForm);
        };
        const fits = (): boolean => {
            if (layer.scrollHeight > layer.clientHeight) return false;
            const box = state.getBoundingClientRect();
            const shown = (level >= 2 ? brief : text).getBoundingClientRect();
            return shown.top >= box.top - 0.5 && shown.bottom <= box.bottom + 0.5;
        };
        const levelAt = (applied: Insets): number => {
            setLayerPadding(applied);
            for (let l = 0; l <= 2; l++) {
                setLevel(l);
                if (fits()) return l;
            }
            return 3;
        };
        let applied = pad;
        const atPad = levelAt(pad);
        let settled = atPad;
        if (atPad > 0 && !samePadding(base, pad)) {
            const want = levelAt(base);
            if (want !== atPad) {
                const at = (t: number): Insets => ({
                    top: Math.round(base.top + (pad.top - base.top) * t), right: Math.round(base.right + (pad.right - base.right) * t),
                    bottom: Math.round(base.bottom + (pad.bottom - base.bottom) * t), left: Math.round(base.left + (pad.left - base.left) * t),
                });
                let lo = 0, hi = 1;
                for (let i = 0; i < 7; i++) {
                    const mid = (lo + hi) / 2;
                    if (levelAt(at(mid)) === want) lo = mid; else hi = mid;
                }
                applied = at(lo);
            }
            settled = levelAt(applied);
        }
        if (settled === 3) {
            // the short message at its last level: whole lines only. Short notices on a card this small are tucked
            // away first (visually hidden, still read; their text joins the state's hover text): the state is the
            // message the card exists to give.
            setLevel(2);
            const notices = layer.querySelector(".tb-abc-notices") as HTMLElement | null;
            if (notices) {
                notices.classList.add("tb-abc-sr");
                state.title = `${this.abcNoticeTexts.map(n => n.full).join("\n")}\n${full}`;
            }
            const cs = getComputedStyle(state);
            const room = state.clientHeight - parseFloat(cs.paddingTop) - parseFloat(cs.paddingBottom);
            const line = parseFloat(getComputedStyle(brief).lineHeight) || 18;
            const lines = Math.floor((room + 0.5) / line);
            if (lines >= 1) {
                brief.classList.add("tb-abc-state-clamp");
                brief.style.setProperty("-webkit-line-clamp", String(lines));
            } else {
                brief.style.display = "none";
            }
        }
        // fix round 7 (review 7 F7): no visible line of the message, or the layer still over its box
        const lost = brief.style.display === "none" || layer.scrollHeight > layer.clientHeight;
        return { applied, lost };
    }

    public getFormattingModel(): powerbi.visuals.FormattingModel {
        this.formattingSettings.codexTheme.reveal();
        return this.formattingSettingsService.buildFormattingModel(this.formattingSettings);
    }

    public destroy(): void {
        if (this.destroyed) return;
        this.destroyed = true;
        // Drop the in-flight licence check FIRST: its redraw callback replays
        // update() against a torn-down target otherwise (NEXUS lifecycle finding).
        this.licenseGate.dispose();
        this.lastUpdateOptions = null;
        d3.select(this.target).on(".timeBreakdown", null);
        this.selectionManager.registerOnSelectCallback(() => {});
        this.cornerSignature?.destroy();
        this.cornerSignature = null;
        this.clearAbc();
        this.container?.selectAll("*").on(".timeBreakdown", null).remove();
        this.svg?.remove();
        this.scrollContainer?.remove();
        this.lastTotalByCategory.clear();
        this.rowSelectionIds = [];
        this.idByKey.clear();
        this.categoricalCategories = undefined;
        this.categoryColorHelper = this.totalColorHelper = null;
        this.segmentColorHelpers = [];
        this.container = null;
        this.svg = null;
        this.scrollContainer = null;
        this.backgroundRect = this.borderRect = null;
        this.titleEl = null;
    }
}
