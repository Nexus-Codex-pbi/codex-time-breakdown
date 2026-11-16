"""ABC Classification fixtures shared by abc_render.py, overlap_check.py and abc_tests.py.

Deterministic synthetic data (no external source): a long-tailed distribution of 40 named
categories, so every class is populated and Class-Marked Rows folds in more than one class.
"""

NAMES = [
    "Northwind Analytics", "Contoso Retail Group", "Fabrikam Insights", "Adventure Works Cycles",
    "Tailspin Toys", "Wide World Importers", "Litware Labs", "Proseware Data", "Woodgrove Bank",
    "Alpine Ski House", "Coho Winery", "Fourth Coffee", "Margie's Travel", "Lucerne Publishing",
    "Graphic Design Institute", "Humongous Insurance", "Blue Yonder Airlines", "City Power & Light",
    "Trey Research", "Consolidated Messenger", "Southridge Video", "VanArsdel Ltd", "Relecloud",
    "Bellows College", "Best For You Organics", "Datum Corporation", "First Up Consultants",
    "Lamna Healthcare", "Nod Publishers", "Fincher Architects", "Liberty's Delightful Sinful Bakery & Cafe",
    "Munson's Pickles and Preserves Farm", "Olympia Fitness", "Parnell Aerospace", "Rhodes Freight",
    "School of Fine Art", "Tasmanian Traders", "The Phone Company", "Wingtip Toys", "Woodbridge Partners",
]


def pareto_rows(n=40):
    rows = []
    for i in range(n):
        value = round(9000 * (0.8 ** i) + 40 - i)   # long tail, all positive, strictly decreasing
        rows.append({"category": NAMES[i % len(NAMES)] if i < len(NAMES) else f"Item {i + 1}", "total": value})
    # shuffle deterministically so the visual's own ranking is exercised (not pre-sorted input)
    order = sorted(range(n), key=lambda k: (k * 17) % n)
    return [rows[k] for k in order]


def with_tb_fields(rows):
    """The same rows with Segment 1..3 and Sort Order bound beside the Total (as a Time breakdown
    report would carry them): the Total ranks, so none of these may change a class."""
    out = []
    for i, r in enumerate(rows):
        out.append(dict(r, s1=1000 + i, s2=(i * 7) % 5, s3=3, sortOrder=(i * 7) % 5))
    return out


def segment_rows(rows):
    """The same ranking values carried by segments only (no Total bound): s1 + s2 + s3 == total."""
    out = []
    for r in rows:
        t = r["total"]
        a = t // 2
        b = t // 3
        out.append({"category": r["category"], "s1": a, "s2": b, "s3": t - a - b})
    return out


def abc_objects(style="split", **extra):
    objects = {"displayMode": {"mode": "abc"}, "abcSettings": {"style": style}}
    for key, value in extra.items():
        objects.setdefault(key, {})
        objects[key].update(value)
    return objects
