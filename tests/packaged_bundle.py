#!/usr/bin/env python3
"""Render suites against the PACKAGED build, not the harness bundle (fix round 3).

Reads the HEAD .pbiviz that tests/package_check.sh produced ($TB_OUT/pkg/head/dist), takes content.js
and content.css out of it unchanged, and writes $TB_OUT/packaged/bundle/visual.js:
  a window.powerbi plugin-registry stub, the packaged script byte for byte, then a shim that exposes
  the registered plugin as window.ReviewVisual.Visual (what tests/host.js constructs) and appends
  content.css as one <style> tag (what Power BI does with content.css).
No stylesheet from the repo is involved: a package without css renders unstyled here.

  bash tests/package_check.sh && python3 tests/packaged_bundle.py
  TB_PACKAGED=1 bash tests/control.sh                       (control + PANE on the packaged bundle)
  TB_OUT=$TB_OUT/packaged python3 tests/overlap_check.py    (any render suite that does not rebuild)
  python3 tests/packaged_bundle.py --copy main --allow-no-css
      main's package rebuilt by package_check.sh, into $TB_OUT/packaged-main
  python3 tests/packaged_bundle.py --copy shipped --allow-no-css
      the certified dist/*.1.1.0.15.pbiviz (read only) as customers run it today (no css), into $TB_OUT/packaged-shipped
Exit 1 if there is no package, or the package has no content.css (unless --allow-no-css).
"""
import glob
import json
import os
import sys
import argparse
import zipfile
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument('--copy', default='head', choices=('head', 'main', 'shipped'))
ap.add_argument('--allow-no-css', action='store_true')
args = ap.parse_args()
out_root = Path(os.environ.get('TB_OUT', '/tmp/tb-abc-harness'))
if args.copy == 'shipped':  # the certified package in the working tree's dist/, read only
    files = sorted(glob.glob(str(Path(__file__).resolve().parent.parent / 'dist' / '*.1.1.0.15.pbiviz')))
else:
    files = sorted(glob.glob(str(out_root / 'pkg' / args.copy / 'dist' / '*.pbiviz')), key=os.path.getmtime)
if not files:
    sys.exit('PACKAGED_BUNDLE FAIL no packaged .pbiviz: run bash tests/package_check.sh first')
z = zipfile.ZipFile(files[-1])
name = next(n for n in z.namelist() if n.endswith('.pbiviz.json'))
viz = json.loads(z.read(name))
guid = viz['visual']['guid']
content = viz['content']
js, css = content['js'], content.get('css') or ''
print(f'PACKAGED_BUNDLE package {Path(files[-1]).name}: content keys {sorted(content)}, content.js {len(js)} bytes, content.css {len(css)} bytes')
if not css.strip() and not args.allow_no_css:
    sys.exit('PACKAGED_BUNDLE FAIL content.css missing or empty: the package ships no stylesheet')
shim = ("\n;(function () {\n"
        f"  var p = window.powerbi.visuals.plugins[{json.dumps(guid)}];\n"
        "  if (!p) throw new Error('packaged plugin did not register');\n"
        "  window.ReviewVisual = { Visual: function (o) { return p.create(o); } };\n"
        + ("  var st = document.createElement('style');\n"
           f"  st.textContent = {json.dumps(css)};\n"
           "  (document.head || document.documentElement).appendChild(st);\n" if css else "")
        + "})();\n")
dest = out_root / ('packaged' if args.copy == 'head' else f'packaged-{args.copy}') / 'bundle'
dest.mkdir(parents=True, exist_ok=True)
(dest / 'visual.js').write_text("window.powerbi = window.powerbi || { visuals: { plugins: {} } };\n" + js + shim)
(dest / 'identity.json').write_text(json.dumps({'packaged': Path(files[-1]).name, 'guid': guid, 'version': viz['visual']['version'],
                                                'jsBytes': len(js), 'cssBytes': len(css)}, indent=2))
print(f'PACKAGED_BUNDLE wrote {dest / "visual.js"}')
