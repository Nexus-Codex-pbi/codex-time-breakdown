# Changelog

## Unreleased

- Time breakdown rows are drawn whole or not at all: on a card too short for every row, the rows that do not fit are left out and a muted "N more" line says how many (as the ABC rows fold does); the last row's label no longer shows with its bar below the card edge (certified 1.1.0.15 too: the rows scrolled, so the card edge could cut a row in two).
- ABC Rows on a narrow card with a long row limit updates faster: a layout already settled on is drawn again once instead of fitted again, and a list already compact by its width is not redrawn at the compact level (at 30,000 rows and a 500-row limit, 9 list draws per update became 7; what is drawn is unchanged).
