# Changelog

## Unreleased

- ABC Rows on a narrow card with a long row limit updates faster: a layout already settled on is drawn again once instead of fitted again, and a list already compact by its width is not redrawn at the compact level (at 30,000 rows and a 500-row limit, 9 list draws per update became 7; what is drawn is unchanged).
