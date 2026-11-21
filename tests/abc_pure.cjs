// Transpiles the pure ABC modules (src/abc.ts, src/abcRenderers.ts) to CommonJS in
// $TB_OUT/pure and evaluates a batch of calls read as JSON from stdin:
//   [{"fn": "classifyAbc", "args": [...]}, ...]  ->  [{"ok": true, "value": ...} | {"ok": false, "error": "..."}]
// abcRenderers' DOM functions are never called here; only its pure formatters (pct, pctSet, multiple).
const fs = require('fs');
const path = require('path');
const { execSync } = require('child_process');
const { createRequire } = require('module');

const repo = path.resolve(__dirname, '..');
const toolchain = path.join(execSync('npm root -g').toString().trim(), 'powerbi-visuals-tools');
const ts = createRequire(path.join(toolchain, 'package.json'))('typescript');
const out = path.join(path.resolve(process.env.TB_OUT || '/tmp/tb-abc-harness'), 'pure');
fs.mkdirSync(out, { recursive: true });
// fix round 8: abcRenderers prints through numberText, which imports the shared formatter
fs.mkdirSync(path.join(out, 'shared'), { recursive: true });
for (const name of ['abc', 'abcRenderers', 'numberText', 'shared/numberFormat']) {
    const source = fs.readFileSync(path.join(repo, 'src', `${name}.ts`), 'utf8');
    const js = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 } }).outputText;
    fs.writeFileSync(path.join(out, `${name}.js`), js);
}
const abc = require(path.join(out, 'abc.js'));
const renderers = require(path.join(out, 'abcRenderers.js'));
const fns = Object.assign({}, abc, { pct: renderers.pct, pctSet: renderers.pctSet, multiple: renderers.multiple });
const TAGS = { '@@undef': undefined, '@@Inf': Infinity, '@@-Inf': -Infinity, '@@NaN': NaN, '@@MAX': Number.MAX_VALUE, '@@false': false, '@@true': true };
const decode = v => Array.isArray(v) ? v.map(decode) : (v && typeof v === 'object') ? Object.fromEntries(Object.entries(v).map(([k, x]) => [k, decode(x)])) : (typeof v === 'string' && v in TAGS ? TAGS[v] : v);
const calls = JSON.parse(fs.readFileSync(0, 'utf8'));
const results = calls.map(call => {
    try {
        // keyOf: an identity key per ORIGINAL row index (classifyAbc / rankRows tie-break).
        const args = decode(call.args);
        if (call.keyOf) args.push(row => call.keyOf[row.index]);
        return { ok: true, value: fns[call.fn](...args) };
    } catch (e) {
        return { ok: false, error: String(e) };
    }
});
process.stdout.write(JSON.stringify(results, (k, v) => (typeof v === 'number' && !Number.isFinite(v)) ? `@@${v}` : v));
