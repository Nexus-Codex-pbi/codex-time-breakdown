"""Independent reference for ABC classification and folding (#1140), written from the scope rules,
not from src/abc.ts: exact rational arithmetic (fractions.Fraction), no tolerance, no scaling.
Each reading and each cut-off is the DECIMAL the author typed (the shortest repr of the float that
carries it: 0.8 is 8/10, not the binary double nearest it), so 0.8 + 0.15 + 0.05 totals exactly 1.

Rendered and fold cases take their EXPECTED values from here, never from the production function
they are testing (Y2: an oracle computed by the code under test passes whatever that code does).
Production classifyAbc / foldRows are cross-checked against this reference on every use.

Rules (scope doc section 3 / 9):
  rank: value descending, then identity key (UTF-16 code-unit order, as JavaScript `<`), then original index; the label never
        breaks a tie.
  before: class from the running share BEFORE the item: A when < aCut, B when < bCut, else C.
  after:  class from the running share INCLUDING the item: A when <= aCut, B when <= bCut, else C.
  zero-valued items are C under either rule. Shares are exact; floats only on output.
  fold: the first N ranked rows individually (a global count), then one fold per class, in A,B,C
        order, for that class's remaining members; empty folds omitted.
"""
from fractions import Fraction

MAX = 1.7976931348623157e308
TAGS = {'@@MAX': MAX}


def _out(x):
    """An exact sum as production JSON carries it: an integer when it is one (45813, not 45813.0),
    else the nearest float; None when it is not representable (overflow)."""
    if x > MAX:
        return None
    return int(x) if x.denominator == 1 and abs(x) <= 2 ** 53 else float(x)


def utf16_units(key):
    """A key as UTF-16 code units: the order JavaScript's `<` on strings uses (production rankRows,
    src/abc.ts `ka < kb`). Python compares code points, which disagrees for astral characters
    (U+10000 is D800 DC00, so it sorts BEFORE U+E000 in JavaScript and after it in Python)."""
    b = key.encode('utf-16-be', 'surrogatepass')
    return tuple(int.from_bytes(b[i:i + 2], 'big') for i in range(0, len(b), 2))


def _num(v):
    return TAGS.get(v, v) if isinstance(v, str) else v


def _dec(v):
    """A reading as the exact decimal it denotes: an int as itself, a float as its shortest repr
    (Fraction(repr(0.8)) == 4/5). Fix round 1: Fraction(0.8) was the binary double, which disagreed
    with exact decimal arithmetic (and production) at boundaries such as [0.8, 0.15, 0.05] at 80/95."""
    v = _num(v)
    if isinstance(v, bool):
        raise ValueError('reference: boolean reading')
    return Fraction(v) if isinstance(v, int) else Fraction(repr(float(v)))


def classify(values, labels=None, keys=None, aCut=80, bCut=95, rule='before', **_):
    """values in original index order; keys: identity key per original index (None: index only)."""
    rows = [{'index': i, 'label': (labels[i] if labels else f'r{i}'), 'value': _num(v)} for i, v in enumerate(values)]
    if not rows:
        raise ValueError('reference: empty input')
    if any(r['value'] < 0 for r in rows):
        raise ValueError('reference: negative input')

    def order(r):
        return (-_dec(r['value']), utf16_units(keys[r['index']]) if keys else (), r['index'])
    ranked = sorted(rows, key=order)
    exact = [_dec(r['value']) for r in ranked]
    total = sum(exact)
    if total <= 0:
        raise ValueError('reference: no positive total')
    a, b = _dec(aCut), _dec(bCut)
    out, run = [], Fraction(0)
    for i, (r, x) in enumerate(zip(ranked, exact)):
        before, run = run, run + x
        if x == 0:
            cls = 'C'
        elif rule == 'after':
            cls = 'A' if run * 100 <= a * total else 'B' if run * 100 <= b * total else 'C'
        else:
            cls = 'A' if before * 100 < a * total else 'B' if before * 100 < b * total else 'C'
        out.append(dict(r, rank=i + 1, cls=cls, share=float(x / total), cumBefore=float(before / total),
                        cumAfter=float(run / total), _exact=x))
    classes = {}
    for c in 'ABC':
        mem = [r for r in out if r['cls'] == c]
        vs = sum((r['_exact'] for r in mem), Fraction(0))
        item_share = Fraction(len(mem), len(out))
        value_share = vs / total
        classes[c] = {'cls': c, 'count': len(mem), 'valueSum': _out(vs),
                      'itemShare': float(item_share), 'valueShare': float(value_share),
                      'concentration': float(value_share / item_share) if mem else None,
                      'members': [r['index'] for r in mem]}
    for r in out:
        del r['_exact']
    return {'status': 'ok', 'rows': out, 'classes': classes, 'itemCount': len(out),
            'valueTotal': _out(total)}


def fold(ranked_rows, limit):
    """ranked_rows: a model's rows in rank order (only each row's value, class and index are read).
    Returns the view in the production shape; fold sums, shares and cumulative start/end are
    recomputed EXACTLY from the values, never copied from the rows' (production) float fields."""
    n = max(0, int(limit // 1))
    exact = [_dec(r['value']) for r in ranked_rows]
    total = sum(exact, Fraction(0))
    pos = {id(r): i for i, r in enumerate(ranked_rows)}
    view = [{'kind': 'item', 'row': r} for r in ranked_rows[:n]]
    rest = ranked_rows[n:]
    for c in 'ABC':
        mem = [r for r in rest if r['cls'] == c]
        if not mem:
            continue
        vs = sum((exact[pos[id(r)]] for r in mem), Fraction(0))
        first, last = pos[id(mem[0])], pos[id(mem[-1])]
        view.append({'kind': 'fold', 'fold': {
            'cls': c, 'count': len(mem), 'valueSum': _out(vs), 'share': float(vs / total),
            'cumBefore': float(sum(exact[:first], Fraction(0)) / total),
            'cumAfter': float(sum(exact[:last + 1], Fraction(0)) / total), 'members': [r['index'] for r in mem]}})
    return view
