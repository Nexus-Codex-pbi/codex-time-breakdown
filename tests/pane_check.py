#!/usr/bin/env python3
"""Time-breakdown-mode format pane vs main. Builds main's source (git archive main) into $TB_OUT/main-out with
this harness's build.cjs, mounts every legacy fixture in both bundles with the displayMode object absent,
"timeBreakdown" and "bogus", and compares the full getFormattingModel() JSON. The intended differences
(EXCLUDED below: the Display Mode card and, from the padding commits on, the Content padding card) are
removed before comparing; nothing else may differ. The removed cards are reported ("PANE delta") so the
exclusion is shown to take away exactly those cards and no other.

  python3 tests/pane_check.py        (needs node tests/build.cjs first; builds main on first run)
Prints "PANE timeBreakdown: N/M formatting models identical to main (excluded: ...)"
and "PANE delta: ..." (cards present here and absent on main, per model).
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render  # noqa: E402

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
MAIN_REF = os.environ.get('TB_MAIN_REF', 'main')
# The cards this branch adds on purpose. Nothing else is excluded.
EXCLUDED = ['displayMode-card', 'contentPadding-card']
MODEL_JS = """(excluded) => {
  const m = TBH.instances.host.visual.getFormattingModel();
  const all = (m.cards || []).map(c => c.uid);
  const removed = (m.cards || []).filter(c => excluded.includes(c.uid))
    .map(c => ({ uid: c.uid, slices: c.groups.flatMap(g => g.slices.map(s => s.control.properties.descriptor.objectName + '.' + s.control.properties.descriptor.propertyName)) }));
  if (!window.PANE_KEEP_DISPLAY) m.cards = (m.cards || []).filter(c => !excluded.includes(c.uid));
  return JSON.stringify({ model: m, all, removed });
}"""


def main_bundle():
    src = render.OUT_ROOT / 'main-src'
    out = render.OUT_ROOT / 'main-out'
    sha = subprocess.run(['git', '-C', str(REPO), 'rev-parse', MAIN_REF], capture_output=True, text=True, check=True).stdout.strip()
    stamp = out / 'source-sha.txt'
    bundle = out / 'bundle' / 'visual.js'
    if bundle.exists() and stamp.exists() and stamp.read_text().strip() == sha:
        return bundle, sha
    shutil.rmtree(src, ignore_errors=True)
    src.mkdir(parents=True)
    archive = subprocess.run(['git', '-C', str(REPO), 'archive', sha], capture_output=True, check=True).stdout
    subprocess.run(['tar', '-x', '-C', str(src)], input=archive, check=True)
    (src / 'tests').mkdir(exist_ok=True)
    for name in ('build.cjs', 'source-loader.cjs', 'style-loader.cjs'):
        shutil.copy(HERE / name, src / 'tests' / name)
    os.symlink(REPO / 'node_modules', src / 'node_modules')
    env = dict(os.environ, TB_OUT=str(out))
    subprocess.run(['node', str(src / 'tests' / 'build.cjs')], env=env, check=True, capture_output=True)
    stamp.write_text(sha + '\n')
    return bundle, sha


def models(browser, bundle, fixtures):
    out = {}
    for name, fx in fixtures.items():
        for variant, overlay in (('absent', {}), ('default', {'displayMode': {'mode': 'timeBreakdown'}}), ('bogus', {'displayMode': {'mode': 'bogus'}})):
            config = render.deep_merge({'width': 360, 'height': 520, 'rows': fx['rows'], 'objects': render.deep_merge(fx.get('objects', {}), overlay), 'strings': render.strings()}, render.THEMES['light'])
            for key in ('segment', 'formats', 'names', 'noDataView'):
                if key in fx:
                    config[key] = fx[key]
            ctx, page, errors = render.make_page(browser, 360, 520, bundle)
            try:
                if os.environ.get('PANE_KEEP_DISPLAY'):  # sensitivity proof: keep the one intended difference
                    page.evaluate('window.PANE_KEEP_DISPLAY = true')
                page.evaluate('c => TBH.mountVisual(c)', config)
                page.evaluate('TBH.settle()')
                out[f'{name}/{variant}'] = json.loads(page.evaluate(MODEL_JS, EXCLUDED))
            finally:
                ctx.close()
    return out


def compare(browser):
    mb, sha = main_bundle()
    fixtures = render.load_fixtures()
    a = models(browser, mb, fixtures)
    b = models(browser, render.OUT_ROOT / 'bundle' / 'visual.js', fixtures)
    diffs = [k for k in a if a[k]['model'] != b[k]['model']]
    # the delta: card uids present here and not on main, with what each removed card carries
    delta = {}
    for k in a:
        extra = tuple(u for u in b[k]['all'] if u not in a[k]['all'])
        missing = tuple(u for u in a[k]['all'] if u not in b[k]['all'])
        removed = tuple((r['uid'], tuple(r['slices'])) for r in b[k]['removed'])
        delta.setdefault((extra, missing, removed), []).append(k)
    return len(a) - len(diffs), len(a), diffs, sha, delta


def main():
    with sync_playwright() as runner:
        browser = runner.chromium.launch(executable_path=render.CHROME, headless=True, args=['--no-sandbox'])
        same, total, diffs, sha, delta = compare(browser)
        browser.close()
    print(f'PANE timeBreakdown: {same}/{total} formatting models identical to main {sha[:7]} (excluded: {", ".join(EXCLUDED)})')
    for (extra, missing, removed), keys in sorted(delta.items(), key=lambda kv: -len(kv[1])):
        excluded = ['%s(%d: %s)' % (u, len(s), ','.join(x.split('.')[1] for x in s)) for u, s in removed]
        print(f'PANE delta: {len(keys)}/{total} models: cards only here {list(extra)}, only on main {list(missing)}; excluded {excluded}')
    for d in diffs[:10]:
        print('PANE DIFF', d)
    sys.exit(0 if not diffs else 1)


if __name__ == '__main__':
    main()
