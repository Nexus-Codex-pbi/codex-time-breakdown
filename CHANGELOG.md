# Changelog

## Unreleased

- Bookmarks: restoring a bookmark with a selection dims the same marks again.
- Under a forced Light, Dark or Neon theme mode, a title, category or total text colour you set is kept while it reads on the card and switches to the mode's own text colour when it would be dark on dark or light on light (as in the certified release; a pre-release build drew it as set even when it could not be read). Bar, segment and ABC class colours always stay as set.
- A number used as the Category prints as Power BI prints it, in the report's language: through the column's format string ("#,0" reads "1,234,567", "1.234.567" in a German report), or with no format as General (1234.56789 reads "1234.568"), in Time breakdown row labels, tooltips and screen-reader text and in ABC Classification under both bindings (Total or segments); it printed the raw digits and ignored the format.
- Time breakdown rows are drawn whole or not at all: on a card too short for every row, the rows that do not fit are left out and a muted "N more" line says how many (as the ABC rows fold does); the last row's label no longer shows with its bar below the card edge (certified 1.1.0.15 too: the rows scrolled, so the card edge could cut a row in two).
- ABC Rows on a narrow card with a long row limit updates faster: a layout already settled on is drawn again once instead of fitted again, and a list already compact by its width is not redrawn at the compact level (at 30,000 rows and a 500-row limit, 9 list draws per update became 7; what is drawn is unchanged).
