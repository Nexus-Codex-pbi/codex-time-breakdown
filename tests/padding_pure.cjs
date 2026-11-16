// Transpiles src/padding.ts (pure, no DOM) to CommonJS in $TB_OUT/pure-padding and evaluates a batch of
// calls read as JSON from stdin, like tests/abc_pure.cjs:
//   [{"fn": "yieldAxis", "args": [...]}, ...]  ->  [{"ok": true, "value": ...} | {"ok": false, "error": "..."}]
// Tagged strings carry what JSON cannot: "@@NaN", "@@Inf", "@@-Inf", "@@undef", "@@true".
const fs = require('fs');
const path = require('path');
const { execSync } = require('child_process');
const { createRequire } = require('module');

const repo = path.resolve(__dirname, '..');
const toolchain = path.join(execSync('npm root -g').toString().trim(), 'powerbi-visuals-tools');
const ts = createRequire(path.join(toolchain, 'package.json'))('typescript');
const out = path.join(path.resolve(process.env.TB_OUT || '/tmp/tb-abc-harness'), 'pure-padding');
fs.mkdirSync(out, { recursive: true });
const source = fs.readFileSync(path.join(repo, 'src', 'padding.ts'), 'utf8');
fs.writeFileSync(path.join(out, 'padding.js'), ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 } }).outputText);
const fns = require(path.join(out, 'padding.js'));
const TAGS = { '@@undef': undefined, '@@Inf': Infinity, '@@-Inf': -Infinity, '@@NaN': NaN, '@@true': true };
const decode = v => Array.isArray(v) ? v.map(decode) : (typeof v === 'string' && v in TAGS ? TAGS[v] : v);
const calls = JSON.parse(fs.readFileSync(0, 'utf8'));
const results = calls.map(call => {
    try {
        return { ok: true, value: fns[call.fn](...decode(call.args)) };
    } catch (e) {
        return { ok: false, error: String(e) };
    }
});
process.stdout.write(JSON.stringify(results, (k, v) => (typeof v === 'number' && !Number.isFinite(v)) ? `@@${v}` : v));
