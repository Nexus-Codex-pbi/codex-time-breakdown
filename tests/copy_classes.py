"""Fix round 8 (T1): the named classes by which a legacy render may differ after src/shared/numberFormat.ts was copied
from _shared (9109c824). Used by format_check.py (Part A), shipped_check.sh and control.sh; never a re-baseline.

  NO_GROUPING_COMMA   a format with no grouping comma ('0', '0.00') prints no thousands separator: the head text is
                      the reference text with the separators between digits removed (or, shortened with an ellipsis
                      on a small card, a prefix of it)
  SIGNIFICANT_DIGITS  a value past 15 significant digits (the legacy "extreme" fixture's 1.7976931348623157e308): the
                      head prints the copy's 16 significant digits and zeros after them where the reference printed 17;
                      the two texts agree in every non-digit character and in their first 15 digits

  AUTHOR_COLOUR       (fix round 8 T3) a fixture that sets a Background, title, category or total colour under a forced
                      Codex mode (the legacy "codex-dark": Dark with a #f4f1ea Background): the author's colour is painted
                      verbatim and the default inks adapt to it; the DOM is the same line for line except colour values

A case differs "by named classes only" when every head-only text pairs with a reference-only text under one of these
rules (or both), and nothing is left over on either side.
"""
import json
import re
from collections import Counter
from pathlib import Path

GROUP_COMMA = re.compile(r'(?<=\d),(?=\d{3})')
DIGITS = re.compile(r'\d+')


def texts_of(dom):
    return [line.strip()[1:-1] for line in dom.splitlines() if line.strip().startswith('"')]


def _ungrouped(text):
    return GROUP_COMMA.sub('', text)


def _same_15(h, r):
    """same skeleton (non-digits) and the same first 15 digits; digit runs of the same length"""
    if re.sub(r'\d', '9', h) != re.sub(r'\d', '9', r):
        return False
    hd, rd = ''.join(DIGITS.findall(h)), ''.join(DIGITS.findall(r))
    return hd[:15] == rd[:15] and len(hd) == len(rd) and hd != rd and set(hd[16:]) <= {'0'}


def pair_class(head, ref):
    """the classes that turn the reference text into the head text, or None"""
    classes = set()
    h, r = head, ref
    if _ungrouped(r) != r and _ungrouped(h) == h:
        classes.add('NO_GROUPING_COMMA')
        r = _ungrouped(r)
    elif _ungrouped(h) != h and _ungrouped(r) != r:
        h, r = _ungrouped(h), _ungrouped(r)
    if h.endswith('…') or r.endswith('…'):
        # shortened with an ellipsis on a small card (the widths differ with the text): compare the shorter visible prefix
        h, r = h.rstrip('…'), r.rstrip('…')
        if 'NO_GROUPING_COMMA' in classes:
            r = re.sub(r'(?<=\d),(?=\d)', '', r)   # the partial last group before the ellipsis ("000,0")
        n = min(len(h), len(r))
        h, r = h[:n], r[:n]
    if h == r:
        return classes or None
    if _same_15(h, r):
        classes.add('SIGNIFICANT_DIGITS')
        return classes
    return None


def copy_classes(ref_dom, head_dom):
    """sorted class names when the two DOMs differ only by the named classes (texts paired one to one), else None"""
    ta, tb = Counter(texts_of(ref_dom)), Counter(texts_of(head_dom))
    head_only, ref_only = sorted((tb - ta).elements()), sorted((ta - tb).elements())
    if not head_only or len(head_only) != len(ref_only):
        return None
    found = set()
    left = list(ref_only)
    for h in head_only:
        for i, r in enumerate(left):
            c = pair_class(h, r)
            if c:
                found |= c
                del left[i]
                break
        else:
            return None
    return sorted(found) if not left else None


COLOUR = re.compile(r'#[0-9a-fA-F]{3,8}\b|rgba?\([^)]*\)')
_COLOUR_KEYS = (('background', 'backgroundColor'), ('titleSettings', 'titleColor'),
                ('timeBreakdownStyle', 'categoryColor'), ('timeBreakdownStyle', 'totalColor'))


def author_colour_fixtures():
    """fixtures with an author colour under a forced Codex mode (Dark, Light, Neon)"""
    out = set()
    for name, fx in json.loads((Path(__file__).resolve().parent / 'fixtures.json').read_text()).items():
        o = fx.get('objects') or {}
        if (o.get('codexTheme') or {}).get('mode', 'auto') != 'auto' and any((o.get(a) or {}).get(b) is not None for a, b in _COLOUR_KEYS):
            out.add(name)
    return out


def author_colour_only(case, ref_dom, head_dom):
    """AUTHOR_COLOUR: the case's fixture is one of author_colour_fixtures() and the DOMs differ only in colour values"""
    if case.split('__')[0] not in author_colour_fixtures() or ref_dom == head_dom:
        return False
    ra, hb = ref_dom.splitlines(), head_dom.splitlines()
    return len(ra) == len(hb) and all(COLOUR.sub('C', x) == COLOUR.sub('C', y) for x, y in zip(ra, hb))


def legacy_classes(case, ref_dom, head_dom):
    """the named classes for a legacy case (text classes, or AUTHOR_COLOUR), else None"""
    if author_colour_only(case, ref_dom, head_dom):
        return ['AUTHOR_COLOUR']
    return copy_classes(ref_dom, head_dom)
