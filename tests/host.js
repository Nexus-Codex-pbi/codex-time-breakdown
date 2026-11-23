// Synthetic Power BI host for the Time Breakdown test harness. Runs in the page, next to the
// compiled bundle (window.ReviewVisual.Visual). Adapted from the pbiProgressBarCard harness
// (feat/abc-classification @ fb3b3d8); nothing is imported from it.
// This file never reaches the .pbiviz package (tests/package_check.sh greps for the sentinel).
const TB_HARNESS_SENTINEL = "TB_HARNESS_SENTINEL_9c1d";

(function () {
    const TAGS = {
        '@@undef': undefined, '@@Inf': Infinity, '@@-Inf': -Infinity, '@@NaN': NaN,
        '@@MAX': Number.MAX_VALUE, '@@-MAX': -Number.MAX_VALUE, '@@false': false, '@@true': true,
    };
    // JSON cannot carry undefined / Infinity / NaN / booleans-as-measure-values: decode tagged strings.
    const decode = value => (typeof value === 'string' && Object.prototype.hasOwnProperty.call(TAGS, value)) ? TAGS[value] : value;

    // Measure columns in the order capabilities.json binds them: [role, row key, default display name].
    // `s1b` / `total2` are a SECOND column carrying the same role (ambiguous binding fixtures).
    const MEASURES = [
        ['segment1', 's1', 'Avg Dispatch'], ['segment1', 's1b', 'Avg Dispatch 2'],
        ['segment2', 's2', 'Avg Travel'], ['segment3', 's3', 'Avg At Scene'],
        ['totalValue', 'total', 'Avg Total Time'], ['totalValue', 'total2', 'Avg Total Time 2'],
        ['sortOrder', 'sortOrder', 'Sort Order'],
    ];
    const has = (r, key) => Object.prototype.hasOwnProperty.call(r, key);

    // rows: [{category?, category2?, s1?, s2?, s3?, total?, sortOrder?, ...}] -> categorical dataView.
    // The category column exists only when some row carries `category`; a measure column exists
    // only when some row carries its key.
    // options: {segment: bool, formats: {s1: '0.00', ...}, names: {s1: 'Dispatch (min)', ...}}
    function buildDataView(rows, objects, options = {}) {
        const columns = [];
        const categories = [];
        const catKeys = [['category', 't.category'], ['category2', 't.category2']];
        for (const [key, queryName] of catKeys) {
            if (!rows.some(r => has(r, key))) continue;
            const source = { displayName: key === 'category' ? 'Scenario' : 'Scenario 2', queryName, roles: { category: true }, type: { text: true } };
            // class sweep (2026-11-23): options.categoryNumeric types the category column numeric, options.categoryFormat
            // gives it a model format string (absent: text, no format, as before)
            if (options.categoryNumeric) source.type = { numeric: true };
            if (options.categoryFormat !== undefined) source.format = options.categoryFormat;
            columns.push(source);
            categories.push({ source, values: rows.map(r => decode(r[key])), identity: rows.map((r, i) => ({ index: i })), objects: options.categoryObjects });
        }
        const values = [];
        const formats = options.formats || {};
        const names = options.names || {};
        for (const [role, key, name] of MEASURES) {
            if (!rows.some(r => has(r, key))) continue;
            const source = {
                displayName: names[key] !== undefined ? names[key] : name, queryName: `t.${key}`, roles: { [role]: true },
                type: { numeric: true },
                format: formats[key] !== undefined ? formats[key] : '0', isMeasure: true,
            };
            columns.push(source);
            values.push({ source, values: rows.map(r => decode(has(r, key) ? r[key] : null)) });
        }
        values.grouped = () => [{ values }];
        const categorical = { values };
        if (categories.length) categorical.categories = categories;
        return { metadata: Object.assign({ columns, objects: objects || {} }, options.segment ? { segment: {} } : {}), categorical };
    }

    function makeHost(config, receipts) {
        const constant = !!config.constantIdentity;
        const keyOf = index => constant ? 'row0' : `cat:${index}`;
        // `canon` is the identity; getKey() is only its serialised text. Equality compares identities, so a restored id
        // (receipts.hostRestore, below) whose getKey() text differs still equals the row's own id, as in Desktop (desk4).
        const canonOf = o => o.canon !== undefined ? o.canon : o.getKey();
        const makeIdentity = (index, measure) => ({
            index, canon: measure ? `measure:${measure}` : keyOf(index),
            getKey: () => { receipts.keyCalls++; return measure ? `measure:${measure}` : keyOf(index); },
            equals: o => !!o && canonOf(o) === (measure ? `measure:${measure}` : keyOf(index)),
            includes: o => !!o && canonOf(o) === (measure ? `measure:${measure}` : keyOf(index)),
            hasIdentity: () => true,
            getSelector: () => ({ data: [{ index }] }),
            getSelectorsByColumn: () => ({}),
        });
        // The builder records the category index handed to withCategory: a constant identity would let
        // every identity assertion pass vacuously, so this one encodes the index; the constantIdentity
        // flag exists only for the negative control.
        const makeBuilder = () => {
            let index = -1;
            let measure = null;
            const builder = {
                withTable: () => builder, withSeries: () => builder,
                withMeasure: (m) => { measure = m; return builder; },
                withCategory: (column, i) => { index = i; return builder; },
                createSelectionId: () => { receipts.idBuilds++; return makeIdentity(index, measure); },
            };
            return builder;
        };
        const keysOf = id => Array.isArray(id) ? id.map(x => x && x.getKey ? x.getKey() : null) : [id && id.getKey ? id.getKey() : null];
        // The mock keeps the selection the visual asked for, so getSelectionIds() and the
        // visual's own applySelection() see the same state a host would report.
        let current = [];
        let onSelect = null;
        const selection = {
            select: (id, multi) => {
                receipts.selectCalls.push({ keys: keysOf(id), isArray: Array.isArray(id), multi: !!multi });
                const ids = Array.isArray(id) ? id : [id];
                if (multi) {
                    for (const x of ids) {
                        const at = current.findIndex(c => c.getKey() === x.getKey());
                        if (at >= 0) current.splice(at, 1); else current.push(x);
                    }
                } else current = ids.slice();
                return Promise.resolve(current.slice());
            },
            clear: () => { receipts.clearCalls++; current = []; return Promise.resolve([]); },
            getSelectionIds: () => current.slice(),
            showContextMenu: (id, position) => { receipts.contextMenus.push({ keys: id && id.getKey ? [id.getKey()] : [], empty: !(id && id.getKey), position: position || null }); return Promise.resolve(); },
            registerOnSelectCallback: cb => { onSelect = cb; }, hasSelection: () => current.length > 0,
        };
        // desk4 (the VW/AT Desktop restore class): a bookmark restore hands back ids REBUILT from the saved selectors,
        // equal to the rows' ids with a different getKey() text. They go to the registered callback and stay for
        // getSelectionIds() on the next update.
        receipts.hostRestore = indices => {
            current = indices.map(index => ({ index, canon: keyOf(index), getKey: () => `restored|${keyOf(index)}`,
                equals: o => !!o && canonOf(o) === keyOf(index), includes: o => !!o && canonOf(o) === keyOf(index),
                hasIdentity: () => true, getSelector: () => ({ data: [{ index }] }), getSelectorsByColumn: () => ({}) }));
            if (onSelect) onSelect(current.slice());
        };
        const hc = !!config.highContrast;
        const page = config.pageBackground || '#ffffff';
        const host = {
            colorPalette: {
                isHighContrast: hc,
                foreground: { value: hc ? (config.hcForeground || '#ffffff') : '#14141f' },
                background: { value: hc ? (config.hcBackground || '#000000') : page },
                hyperlink: { value: '#ffff00' }, foregroundSelected: { value: '#ffff00' },
                getColor: () => ({ value: '#0078d4' }),
            },
            locale: config.locale || 'en-US',   // fix round 8: fix8 T2 mounts other locales
            allowInteractions: config.allowInteractions === undefined ? true : config.allowInteractions,
            createSelectionIdBuilder: makeBuilder,
            createSelectionManager: () => selection,
            // The mock localisation returns config.strings[key] (render.py loads the real resjson), else the key.
            createLocalizationManager: () => ({ getDisplayName: key => (config.strings && config.strings[key] !== undefined) ? config.strings[key] : key }),
            tooltipService: {
                show: args => receipts.tooltipShows.push({
                    items: (args.dataItems || []).map(d => [d.displayName, d.value]),
                    keys: (args.identities || []).map(i => i.getKey()),
                    coordinates: args.coordinates || null,
                }),
                hide: () => { receipts.tooltipHides++; }, move: () => {}, enabled: () => true,
            },
            eventService: {
                renderingStarted: () => { receipts.started++; },
                renderingFinished: () => { receipts.finished++; },
                renderingFailed: (...args) => { receipts.failed.push(args.slice(1).map(v => String(v))); },
            },
            persistProperties: () => { receipts.persistCalls++; }, applyJsonFilter: () => {}, launchUrl: () => {},
        };
        let resolveLicence;
        receipts.licence = new Promise(resolve => { resolveLicence = resolve; });
        const plans = config.licencePlans || { isLicenseInfoAvailable: true, isLicenseUnsupportedEnv: false, plans: [{ state: 1, spIdentifier: 'review-plan' }] };
        if (config.noLicenseManager) { setTimeout(resolveLicence, 0); return host; }
        const delay = config.licenceDelayMs || 0;
        const later = value => delay ? new Promise(resolve => setTimeout(() => resolve(value), delay)) : Promise.resolve(value);
        host.licenseManager = {
            getAvailableServicePlans: () => {
                receipts.licenceCalls++;
                if (config.licenceReject) return later(null).then(() => Promise.reject(new Error('licence service error'))).finally(() => setTimeout(resolveLicence, 0));
                return later(plans).then(p => { setTimeout(resolveLicence, 0); return p; });
            },
            notifyLicenseRequired: () => { receipts.licenceNotices++; return Promise.resolve(true); },
            notifyFeatureBlocked: () => { receipts.licenceNotices++; return Promise.resolve(true); },
            clearLicenseNotification: () => Promise.resolve(),
        };
        return host;
    }

    const instances = {};

    // config: {width, height, pageBackground, highContrast, objects, rows, constantIdentity, segment, strings, formats, names}
    function mountVisual(config, hostId = 'host') {
        let root = document.getElementById(hostId);
        if (!root) {
            root = document.createElement('div');
            root.id = hostId;
            document.body.appendChild(root);
        }
        root.style.width = `${config.width || 480}px`;
        root.style.height = `${config.height || 260}px`;
        document.body.style.background = config.pageBackground || '#ffffff';
        const receipts = { failed: [], started: 0, finished: 0, selectCalls: [], clearCalls: 0, tooltipShows: [], tooltipHides: 0, contextMenus: [], persistCalls: 0, licenceCalls: 0, licenceNotices: 0, keyCalls: 0, idBuilds: 0 };
        const host = makeHost(config, receipts);
        const visual = new window.ReviewVisual.Visual({ element: root, host });
        const inst = { root, receipts, visual, config, host };
        instances[hostId] = inst;
        inst.options = {
            type: 2, viewport: { width: config.width || 480, height: config.height || 260 },
            dataViews: config.noDataView ? [] : [buildDataView(config.rows || [], config.objects, config)],
        };
        visual.update(inst.options);
        return true;
    }

    // Re-run update() with changed data / objects / size on a mounted instance.
    function updateVisual(hostId, change = {}) {
        const inst = instances[hostId];
        const config = Object.assign(inst.config, change);
        inst.root.style.width = `${config.width}px`;
        inst.root.style.height = `${config.height}px`;
        inst.options = {
            type: 2, viewport: { width: config.width, height: config.height },
            dataViews: config.noDataView ? [] : [buildDataView(config.rows || [], config.objects, config)],
        };
        inst.visual.update(inst.options);
    }

    const frame = () => new Promise(resolve => requestAnimationFrame(() => resolve()));
    // Settle rule: licence resolved, no running animations, two frames, 150 ms.
    async function settle(hostId = 'host') {
        const inst = instances[hostId];
        await inst.receipts.licence;
        await new Promise(r => setTimeout(r, 20));
        const deadline = Date.now() + 4000;
        while (document.getAnimations().length > 0 && Date.now() < deadline) await new Promise(r => setTimeout(r, 25));
        await frame(); await frame();
        await new Promise(r => setTimeout(r, 150));
        return true;
    }

    function formattingDescriptors(hostId = 'host') {
        const inst = instances[hostId];
        const found = [];
        const cards = [];
        let error = null;
        const visit = value => {
            if (!value || typeof value !== 'object') return;
            if (value.descriptor && value.descriptor.objectName && value.descriptor.propertyName) {
                found.push({ object: value.descriptor.objectName, property: value.descriptor.propertyName, value: value.value });
            }
            for (const child of Object.values(value)) if (child && typeof child === 'object') visit(child);
        };
        try {
            const model = inst.visual.getFormattingModel();
            (model.cards || []).forEach(c => cards.push(c.uid || c.displayName));
            visit(model);
        } catch (e) { error = String(e); }
        return { found, cards, error };
    }

    window.TBH = { buildDataView, mountVisual, updateVisual, settle, formattingDescriptors, instances, decode, sentinel: TB_HARNESS_SENTINEL };
})();
