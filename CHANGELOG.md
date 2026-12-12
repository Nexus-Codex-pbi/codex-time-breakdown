# Changelog

## 1.1.0.20 (local pre-fix, not submitted)
- 1180.2.4 Many Rows: draw at most the first 1,000 rows in display order; the shared scale covers the drawn rows and a notice states "Showing the first N of M rows." 30,000 rows: first frame 7.6 s (1.1.0.19: >240 s).

## Unreleased

- Time breakdown: when the rows scroll, the card lays out inside the scrollbar, so the legend no longer runs under it ("At scen…" at 400x250) and the card no longer scrolls sideways (as in the certified release, which scrolled the same way); a card whose rows fit is unchanged.
- Time breakdown rows taller than the card scroll, the last row in view partly cut as in Power BI's own table, so every row can be reached (Dev build 92833f2 left the rows that did not fit out behind a muted "1 more" line that could not be clicked).
- Bookmarks: restoring a bookmark with a selection dims the same marks again.
- Under a forced Light, Dark or Neon theme mode, a title, category or total text colour you set is kept while it reads on the card and switches to the mode's own text colour when it would be dark on dark or light on light (as in the certified release; a pre-release build drew it as set even when it could not be read). Bar, segment and ABC class colours always stay as set.
- A number used as the Category prints as Power BI prints it, in the report's language: through the column's format string ("#,0" reads "1,234,567", "1.234.567" in a German report), or with no format as General (1234.56789 reads "1234.568"), in Time breakdown row labels, tooltips and screen-reader text and in ABC Classification under both bindings (Total or segments); it printed the raw digits and ignored the format.
- ABC Rows on a narrow card with a long row limit updates faster: a layout already settled on is drawn again once instead of fitted again, and a list already compact by its width is not redrawn at the compact level (at 30,000 rows and a 500-row limit, 9 list draws per update became 7; what is drawn is unchanged).
