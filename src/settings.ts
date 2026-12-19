import { formattingSettings } from "powerbi-visuals-utils-formattingmodel";
import FormattingSettingsCard = formattingSettings.SimpleCard;
import FormattingSettingsCompositeCard = formattingSettings.CompositeCard;
import FormattingSettingsGroup = formattingSettings.Group;
import FormattingSettingsSlice = formattingSettings.Slice;
import FormattingSettingsModel = formattingSettings.Model;

import { BackgroundSettings } from "./shared/backgroundSettings";
import { CodexThemeSettings } from "./shared/codexThemeSettings";
import { TitleSettings } from "./shared/titleSettings";
import { LicenceSettings } from "./shared/licenceSettings";
import { alignSlice, alignSelfFor, textAlignFor, makeFontControl } from "./shared/textFormatting";
import { CardSignatureSettings } from "./shared/cardSignatureSettings";
import { BorderSettings } from "./shared/borderSettings";
import { groupFromCard, groupFromGroup, PaneCard } from "./paneLayout";
import { ABC_PADDING_DEFAULTS, PADDING_MAX, PADDING_MIN, TB_PADDING_DEFAULTS } from "./padding";

const ConstantOrRule = powerbi.VisualEnumerationInstanceKinds.ConstantOrRule;

// TitleSettings + text-formatting helpers now live in _shared/formatting/
// (D-13, D-14). Re-exported so visual.ts can import them from "./settings"
// (stable import path).
export { TitleSettings, alignSlice, alignSelfFor, textAlignFor };

export class TimeBreakdownSettings extends FormattingSettingsCompositeCard {
    name = "timeBreakdownStyle";
    displayName = "Time Breakdown";

    barHeight = new formattingSettings.NumUpDown({
        name: "barHeight",
        displayName: "Bar height",
        value: 20,
    });

    barRadius = new formattingSettings.NumUpDown({
        name: "barRadius",
        displayName: "Bar radius",
        value: 4,
    });

    rowSpacing = new formattingSettings.NumUpDown({
        name: "rowSpacing",
        displayName: "Row spacing",
        value: 32,
    });

    // v2 board defaults (D-16): the frozen v3 engine's own categorical
    // ramp (spectrumRamp(index, 3), dark theme) — cyan / violet / magenta —
    // so a brand-new report lands on the board's "brand ramp" language;
    // any report that already set a segment ColorPicker keeps its own
    // saved value untouched.
    segment1Color = new formattingSettings.ColorPicker({
        name: "segment1Color",
        displayName: "Segment 1 colour",
        value: { value: "#00d9ff" },
        instanceKind: ConstantOrRule
    });

    segment1Label = new formattingSettings.TextInput({
        name: "segment1Label",
        displayName: "Segment 1 label",
        value: "Dispatch",
        placeholder: "Segment 1",
    });

    segment2Color = new formattingSettings.ColorPicker({
        name: "segment2Color",
        displayName: "Segment 2 colour",
        value: { value: "#b9a7ff" },
        instanceKind: ConstantOrRule
    });

    segment2Label = new formattingSettings.TextInput({
        name: "segment2Label",
        displayName: "Segment 2 label",
        value: "Travel",
        placeholder: "Segment 2",
    });

    segment3Color = new formattingSettings.ColorPicker({
        name: "segment3Color",
        // Board's categorical ramp: Prep cyan · Build violet · Review LIME.
        // Was #ff3b52 (magenta) which read as the direction-law "time added"
        // colour — segments are stage identity, never judgment (Neil 2026-07-15).
        displayName: "Segment 3 colour",
        value: { value: "#8aff2b" },
        instanceKind: ConstantOrRule
    });

    segment3Label = new formattingSettings.TextInput({
        name: "segment3Label",
        displayName: "Segment 3 label",
        value: "At scene",
        placeholder: "Segment 3",
    });

    totalColor = new formattingSettings.ColorPicker({
        name: "totalColor",
        displayName: "Total colour",
        value: { value: "#130064" },
        instanceKind: ConstantOrRule
    });

    // v2 board addition (LOOK-03, genuinely optional — default "None"
    // preserves pre-plan behaviour exactly, D-16): marks ONE of the three
    // fixed segment roles as dead/idle time so it renders grey instead of
    // its categorical-ramp colour ("Wait is deliberately grey — dead time
    // shouldn't get a hero colour"). This visual's schema is 3 fixed
    // segment measures (not variable categories), so a dropdown selecting
    // which segment is dead time is the additive, non-schema-breaking
    // equivalent of the design board's dedicated "Wait" category.
    deadTimeSegment = new formattingSettings.ItemDropdown({
        name: "deadTimeSegment",
        displayName: "Dead Time Segment",
        description: "Render one segment as dead/idle time (grey, no hero colour). Leave as None to keep every segment on the categorical ramp.",
        items: [
            { displayName: "None", value: "none" },
            { displayName: "Segment 1", value: "segment1" },
            { displayName: "Segment 2", value: "segment2" },
            { displayName: "Segment 3", value: "segment3" }
        ],
        value: { displayName: "None", value: "none" }
    });

    showSegmentLabels = new formattingSettings.ToggleSwitch({
        name: "showSegmentLabels",
        displayName: "Show segment labels",
        value: true,
    });

    showSegmentValues = new formattingSettings.ToggleSwitch({
        name: "showSegmentValues",
        displayName: "Show segment values",
        value: true,
    });

    showTotalLabel = new formattingSettings.ToggleSwitch({
        name: "showTotalLabel",
        displayName: "Show total label",
        value: true,
    });

    // Board Total · Δ: a delta pill after each row's total showing its %
    // difference from the FIRST row (baseline) — lime = less time (saved),
    // magenta = more (added), grey = baseline.
    showDeltaChip = new formattingSettings.ToggleSwitch({
        name: "showDeltaChip",
        displayName: "Show delta chip",
        value: true,
    });

    valueUnit = new formattingSettings.TextInput({
        name: "valueUnit",
        displayName: "Value unit",
        value: "min",
        placeholder: "min",
    });

    showLegend = new formattingSettings.ToggleSwitch({
        name: "showLegend",
        displayName: "Show legend",
        value: true,
    });

    // Legend justification — left (default, preserves prior behaviour) /
    // centre / right, via the shared native alignment control.
    legendAlign = Object.assign(alignSlice("legendAlign", "left"), { displayName: "Legend alignment" });

    // Category label text — FontControl composite reuses the existing
    // "categoryFontSize" property name (D-06/D-07: additive-only, no schema
    // rename) alongside NEW sibling properties (family/bold/italic/
    // underline). Bold defaults false; the off-state renders this surface's
    // own pre-existing hardcoded font-weight:600 (see weightFor idiom in
    // visual.ts), not a flat 400 — render-nothing-default parity (D-06).
    private categoryFontBundle = makeFontControl("category", { fontSize: 12, bold: false });
    categoryFontFamily = this.categoryFontBundle.fontFamily;
    categoryFontSize = this.categoryFontBundle.fontSize;
    categoryBold = this.categoryFontBundle.bold;
    categoryItalic = this.categoryFontBundle.italic;
    categoryUnderline = this.categoryFontBundle.underline;
    categoryFont = Object.assign(this.categoryFontBundle.control, { displayName: "Category label font" });

    // Segment label/value text — reuses "valueFontSize"; bold defaults
    // false (off-state renders the pre-existing hardcoded font-weight:500).
    private valueFontBundle = makeFontControl("value", { fontSize: 11, bold: false });
    valueFontFamily = this.valueFontBundle.fontFamily;
    valueFontSize = this.valueFontBundle.fontSize;
    valueBold = this.valueFontBundle.bold;
    valueItalic = this.valueFontBundle.italic;
    valueUnderline = this.valueFontBundle.underline;
    valueFont = Object.assign(this.valueFontBundle.control, { displayName: "Segment label font" });

    segmentOpacity = new formattingSettings.NumUpDown({
        name: "segmentOpacity",
        displayName: "Segment opacity (0-100)",
        value: 75,
    });

    categoryColor = new formattingSettings.ColorPicker({
        name: "categoryColor",
        displayName: "Category label colour",
        value: { value: "#130064" },
        instanceKind: ConstantOrRule
    });

    // Total/summary label text — brand-new dedicated font composite (this
    // surface had no independent size/family/style controls before; it
    // rendered at categoryFontSize with a hardcoded font-weight:700 and
    // totalColor). Bold defaults TRUE to preserve that exact prior weight
    // at the new property's default (off would otherwise regress to 400).
    private totalFontBundle = makeFontControl("total", { fontSize: 12, bold: true });
    totalFontFamily = this.totalFontBundle.fontFamily;
    totalFontSize = this.totalFontBundle.fontSize;
    totalBold = this.totalFontBundle.bold;
    totalItalic = this.totalFontBundle.italic;
    totalUnderline = this.totalFontBundle.underline;
    totalFont = Object.assign(this.totalFontBundle.control, { displayName: "Total label font" });

    // Collapsible pane groups (pane-only — CardGroupEntity names do NOT map to
    // capabilities objects, so every slice still lives under the locked
    // `timeBreakdownStyle` object; saved reports + fx wiring are unchanged).
    // Declutters the previously-flat ~23-control card.
    groups: FormattingSettingsGroup[] = [
        new FormattingSettingsGroup({
            name: "tbBars",
            displayName: "Bars",
            collapsible: true,
            slices: [this.barHeight, this.barRadius, this.rowSpacing, this.segmentOpacity],
        }),
        new FormattingSettingsGroup({
            name: "tbSegments",
            displayName: "Segments",
            collapsible: true,
            slices: [
                this.segment1Color, this.segment1Label,
                this.segment2Color, this.segment2Label,
                this.segment3Color, this.segment3Label,
                this.deadTimeSegment,
            ],
        }),
        new FormattingSettingsGroup({
            name: "tbLabels",
            displayName: "Category & values",
            collapsible: true,
            slices: [
                this.categoryColor, this.categoryFont,
                this.showSegmentLabels, this.showSegmentValues,
                this.valueUnit, this.valueFont,
            ],
        }),
        new FormattingSettingsGroup({
            name: "tbTotals",
            displayName: "Total & delta",
            collapsible: true,
            slices: [this.showTotalLabel, this.totalColor, this.totalFont, this.showDeltaChip],
        }),
        new FormattingSettingsGroup({
            name: "tbLegend",
            displayName: "Legend",
            collapsible: true,
            slices: [this.showLegend, this.legendAlign],
        }),
    ];
}

export class AxisSettingsCard extends formattingSettings.SimpleCard {
    showAxisTitles = new formattingSettings.ToggleSwitch({
        name: "showAxisTitles",
        displayName: "Show Axis Titles",
        description: "Display titles below X axis (time values) and beside Y axis (categories)",
        value: false
    });

    xAxisTitle = new formattingSettings.TextInput({
        name: "xAxisTitle",
        displayName: "X Axis Title",
        placeholder: "X axis title",
        value: ""
    });

    yAxisTitle = new formattingSettings.TextInput({
        name: "yAxisTitle",
        displayName: "Y Axis Title",
        placeholder: "Y axis title",
        value: ""
    });

    name: string = "axisSettings";
    displayName: string = "Axis Titles";
    slices: FormattingSettingsSlice[] = [
        this.showAxisTitles,
        this.xAxisTitle,
        this.yAxisTitle
    ];
}

/**
 * Display Mode Card (ABC Classification, card #1140, ported from Progress Bar Card
 * feat/abc-classification @ fb3b3d8). Additive: a saved report from before this card
 * has no `displayMode` object and resolves to Time breakdown, exactly as an invalid
 * persisted value does (see resetUnknownEnums below).
 */
const MODE_ITEMS = [
    { displayName: "Time breakdown", value: "timeBreakdown" },
    { displayName: "ABC Classification", value: "abc" }
];
const STYLE_ITEMS = [
    { displayName: "Split share bars", value: "split" },
    { displayName: "Class-marked rows", value: "rows" },
    { displayName: "Twin bars", value: "twin" }
];
const BOUNDARY_ITEMS = [
    { displayName: "By share before item", value: "before" },
    { displayName: "By share after item", value: "after" }
];

export class DisplayModeCard extends FormattingSettingsCard {
    mode = new formattingSettings.ItemDropdown({
        name: "mode",
        displayName: "Mode",
        description: "Time breakdown: one stacked bar per category. ABC Classification: rank categories by their Total (or, without a Total, the sum of their segments) and class them by cumulative share",
        items: MODE_ITEMS,
        value: MODE_ITEMS[0]
    });

    name: string = "displayMode";
    displayName: string = "Display mode";
    slices: FormattingSettingsSlice[] = [this.mode];
}

/**
 * ABC Classification Card. Shown only in ABC mode; hiding a card or slice never
 * clears its persisted value, so toggling mode or style keeps every setting.
 * Class colours default to "" = the theme's accent ramp (never a segment colour);
 * a chosen colour overrides that class only.
 */
export class AbcSettingsCard extends FormattingSettingsCard {
    style = new formattingSettings.ItemDropdown({
        name: "style",
        displayName: "Style",
        description: "Split share bars: share of items over share of value. Class-marked rows: ranked rows with class and running share. Twin bars: one row per class with its concentration",
        items: STYLE_ITEMS,
        value: STYLE_ITEMS[0]
    });

    aCut = new formattingSettings.NumUpDown({
        name: "aCut",
        displayName: "Class A cumulative cutoff (%)",
        description: "Cumulative share of value that closes class A (between 0 and the B cutoff)",
        value: 80
    });

    bCut = new formattingSettings.NumUpDown({
        name: "bCut",
        displayName: "Class B cumulative cutoff (%)",
        description: "Cumulative share of value that closes class B (between the A cutoff and 100)",
        value: 95
    });

    rowLimit = new formattingSettings.NumUpDown({
        name: "rowLimit",
        displayName: "Individual rows before folding",
        description: "Class-marked rows: how many ranked rows show individually (a whole number from 1 to 500) before the rest fold into one row per class",
        value: 6,
        options: {
            minValue: { type: powerbi.visuals.ValidatorType.Min, value: 1 },
            maxValue: { type: powerbi.visuals.ValidatorType.Max, value: 500 },
        }
    });

    boundaryRule = new formattingSettings.ItemDropdown({
        name: "boundaryRule",
        displayName: "Classify crossing item",
        description: "Before: the item that crosses a cutoff stays in the class it completes. After: it joins the next class when its own share takes the running total past the cutoff",
        items: BOUNDARY_ITEMS,
        value: BOUNDARY_ITEMS[0]
    });

    aColor = new formattingSettings.ColorPicker({
        name: "aColor",
        displayName: "Class A colour",
        description: "Leave empty for the theme accent ramp",
        value: { value: "" }
    });

    bColor = new formattingSettings.ColorPicker({
        name: "bColor",
        displayName: "Class B colour",
        description: "Leave empty for the theme accent ramp",
        value: { value: "" }
    });

    cColor = new formattingSettings.ColorPicker({
        name: "cColor",
        displayName: "Class C colour",
        description: "Leave empty for the theme accent ramp",
        value: { value: "" }
    });

    name: string = "abcSettings";
    displayName: string = "ABC Classification";
    slices: FormattingSettingsSlice[] = [
        this.style,
        this.aCut,
        this.bCut,
        this.boundaryRule,
        this.rowLimit,
        this.aColor,
        this.bColor,
        this.cColor
    ];
}

/**
 * Content padding (#1140 wave, ported from Progress Bar Card fb3b3d8). The space between the
 * visual's edge and its content, per side, 0..64 px. A side with no persisted value takes the
 * current mode's own default (Time breakdown 8/12/0/12, ABC 8/12/8/12: today's spacing), set by
 * resetUnknownEnums from the DataView metadata, so the pane shows the value in effect.
 */
function paddingSide(name: "top" | "right" | "bottom" | "left", displayName: string, key: string): formattingSettings.NumUpDown {
    return new formattingSettings.NumUpDown({
        name,
        displayName,
        displayNameKey: key,
        description: `Space between the visual's edge and its content (${name} side, px, 0 to 64)`,
        value: TB_PADDING_DEFAULTS[name],
        options: {
            minValue: { type: powerbi.visuals.ValidatorType.Min, value: PADDING_MIN },
            maxValue: { type: powerbi.visuals.ValidatorType.Max, value: PADDING_MAX },
        }
    });
}

export class ContentPaddingCard extends FormattingSettingsCard {
    top = paddingSide("top", "Top", "ContentPadding_Top");
    right = paddingSide("right", "Right", "ContentPadding_Right");
    bottom = paddingSide("bottom", "Bottom", "ContentPadding_Bottom");
    left = paddingSide("left", "Left", "ContentPadding_Left");

    name: string = "contentPadding";
    displayName: string = "Content padding";
    displayNameKey: string = "ContentPadding_Card";
    slices: FormattingSettingsSlice[] = [this.top, this.right, this.bottom, this.left];
}

/** An ItemDropdown resolves a persisted value with items.find and leaves `value`
 *  undefined when it is absent or unknown (feedback_pbi_dropdown_enum_shrink_undefined);
 *  put the declared default back so every reader sees a real item. */
function resetUnknown(slice: formattingSettings.ItemDropdown, items: Array<{ displayName: string; value: string }>, fallback: number): void {
    const current = slice.value?.value;
    const match = items.find(item => item.value === current);
    slice.value = match ?? items[fallback];
}

export class VisualFormattingSettingsModel extends FormattingSettingsModel {
    cardSignature = new CardSignatureSettings();
    titleSettings = new TitleSettings();
    timeBreakdownCard = new TimeBreakdownSettings();
    axisSettingsCard = new AxisSettingsCard();
    background = new BackgroundSettings();
    codexTheme = new CodexThemeSettings();
    visualBorder = new BorderSettings();

    constructor() {
        super();
        // D-06 default-preservation override (per-visual instance only —
        // _shared/formatting/backgroundSettings.ts itself is untouched,
        // D-11): pbiTimeBreakdown's PRE-EXISTING default was "no background
        // painted" — neither the scroll container, the SVG, nor the
        // content <g> ever had a background-color set (confirmed against
        // style/visual.less and the pre-plan render() path). The frozen
        // shared Background card's own default (opaque white, transparency
        // 0) would regress every old saved report that never touched this
        // brand-new property to a suddenly-opaque white background.
        // Overriding the TRANSPARENCY default to 100 on this instance makes
        // toRgba(...) resolve to alpha 0 regardless of colour — pixel-
        // identical to "nothing painted" — while still exposing a real,
        // working Colour + Transparency control for any report that opts in.
        this.background.transparency.value = 100;
    }

    licence = new LicenceSettings();

    displayModeCard = new DisplayModeCard();
    abcSettingsCard = new AbcSettingsCard();
    contentPadding = new ContentPaddingCard();

    /** True when the (reset) Display Mode is ABC Classification. */
    get isAbc(): boolean {
        return this.displayModeCard.mode.value?.value === "abc";
    }

    /**
     * Call right after populateFormattingSettingsModel. Missing or unknown
     * mode/style/boundary values fall back to their defaults (mode: Time breakdown).
     * Visibility then follows the mode, and ONLY in ABC mode does anything change:
     * the ABC card shows, Axis Titles and the Time Breakdown groups ABC never reads
     * hide. ABC reads Category label font (its size) and Value unit (when set).
     * Visibility never touches a persisted value.
     */
    resetUnknownEnums(persisted?: { [side: string]: unknown }): void {
        resetUnknown(this.displayModeCard.mode, MODE_ITEMS, 0);
        resetUnknown(this.abcSettingsCard.style, STYLE_ITEMS, 0);
        resetUnknown(this.abcSettingsCard.boundaryRule, BOUNDARY_ITEMS, 0);
        const abc = this.isAbc;
        // Content padding: an unset side shows (and applies) the current mode's default.
        const defaults = abc ? ABC_PADDING_DEFAULTS : TB_PADDING_DEFAULTS;
        for (const side of ["top", "right", "bottom", "left"] as const) {
            if (typeof persisted?.[side] !== "number") this.contentPadding[side].value = defaults[side];
        }
        this.abcSettingsCard.visible = abc;
        this.abcSettingsCard.rowLimit.visible = this.abcSettingsCard.style.value?.value === "rows";
        if (!abc) return;   // Time breakdown: every pre-existing card, group and slice exactly as on main
        this.axisSettingsCard.visible = false;
        const tb = this.timeBreakdownCard;
        for (const group of tb.groups) group.visible = group.name === "tbLabels";
        for (const slice of [tb.categoryColor, tb.showSegmentLabels, tb.showSegmentValues, tb.valueFont]) slice.visible = false;
    }

    // Grouped Format pane (#1184 standard, required for every submission from 2026-12-18): Appearance (Theme first) >
    // Chart settings > Licence. Pane-only: paneLayout.ts pins every slice to the capabilities object it has always
    // lived on, so saved reports bind exactly as on 1.1.0.20 (tests/pane_grouped.py).
    appearanceCard = new PaneCard("appearance", "Appearance", [
        groupFromCard(this.codexTheme, { name: "appearanceTheme", displayNameKey: "appearanceTheme", displayName: "Theme" }),
        groupFromCard(this.titleSettings, { name: "appearanceTitle", displayNameKey: "appearanceTitle", toggle: this.titleSettings.showTitle }),
        groupFromCard(this.background, { name: "appearanceBackground", displayNameKey: "appearanceBackground" }),
        groupFromCard(this.visualBorder, { name: "appearanceBorder", displayNameKey: "appearanceBorder" }),
        groupFromCard(this.cardSignature, { name: "appearanceCornerAccents", displayNameKey: "appearanceCornerAccents" }),
        groupFromCard(this.contentPadding, { name: "appearancePadding", displayNameKey: "appearancePadding" }),
    ]);
    chartSettingsCard = new PaneCard("chartSettings", "Chart settings", [
        groupFromCard(this.displayModeCard, { name: "chartDisplayMode", displayNameKey: "chartDisplayMode" }),
        groupFromCard(this.abcSettingsCard, { name: "chartAbc", displayNameKey: "chartAbc" }),
        ...this.timeBreakdownCard.groups.map(g => groupFromGroup(this.timeBreakdownCard, g, { name: `chart_${g.name}`, displayNameKey: `chart_${g.name}` })),
        groupFromCard(this.axisSettingsCard, { name: "chartAxisTitles", displayNameKey: "chartAxisTitles" }),
    ]);
    cards: formattingSettings.Cards[] = [this.appearanceCard, this.chartSettingsCard, this.licence];
}
