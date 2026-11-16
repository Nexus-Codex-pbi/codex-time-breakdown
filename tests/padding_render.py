#!/usr/bin/env python3
"""Content padding captures for inspection: every mode (Time breakdown three segments, many rows
with a title, empty state; ABC split, rows, twin, state) x light/dark/high contrast x padding default (object absent) / 0 / 32 x narrow/wide.

  python3 tests/padding_render.py [--out DIR]   (default $TB_OUT/padding-captures; needs node tests/build.cjs)
File names: <mode>__<theme>__<narrow|wide>__pad-<default|0|32>.png
"""
import argparse
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render  # noqa: E402
from abc_fixtures import abc_objects, pareto_rows  # noqa: E402

SIDES = ('top', 'right', 'bottom', 'left')


def modes():
    fx = render.load_fixtures()
    rows = pareto_rows()
    return {
        'tb-three': (fx['three-seg'], {}),
        'tb-many-title': (fx['many-rows'], {'titleSettings': {'showTitle': True, 'titleText': 'Hours by team'}}),
        'tb-empty': (fx['nodata'], {}),
        'abc-split': ({'rows': rows}, abc_objects('split')),
        'abc-rows': ({'rows': rows}, abc_objects('rows')),
        'abc-twin': ({'rows': rows}, abc_objects('twin')),
        'abc-state': ({'rows': [{'category': 'a', 'total': 5}, {'category': 'b', 'total': -2}]}, abc_objects('split')),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=str(render.OUT_ROOT / 'padding-captures'))
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    bundle = render.OUT_ROOT / 'bundle' / 'visual.js'
    paddings = {'default': {}, '0': {'contentPadding': {s: 0 for s in SIDES}}, '32': {'contentPadding': {s: 32 for s in SIDES}}}
    results = []
    with sync_playwright() as runner:
        browser = runner.chromium.launch(executable_path=render.CHROME, headless=True, args=['--no-sandbox'])
        for mode, (fixture, objects) in modes().items():
            for theme in ('light', 'dark', 'hc'):
                for vp in ('narrow', 'wide'):
                    for label, overlay in paddings.items():
                        name = f'{mode}__{theme}__{vp}__pad-{label}'
                        fx = dict(fixture, objects=render.deep_merge(fixture.get('objects', {}), objects))
                        results.append(render.render_case(browser, bundle, name, fx, theme, vp, overlay, out, png=True, dom_out=False))
        browser.close()
    bad = [r for r in results if r.get('exception') or r.get('pageErrors') or r.get('renderingFailed') or r.get('finished', 0) < 1]
    print(json.dumps({'captures': len(results), 'withFindings': len(bad), 'out': str(out)}))
    for r in bad:
        print('FINDING', json.dumps(r))
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
