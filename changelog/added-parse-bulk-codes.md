- `parse_bulk_codes(path)` in `xippios.faostat.parse`, from its own module
  `xippios.faostat.parse.bulk_codes`, reads the code lists beside the table of a ZIP that
  `download_dataset` wrote, its areas, items, elements and flags among them, so the codes that
  `parse_bulk_csv` reads have their meaning. Each row of each list is a `BulkCode`, which names
  its list, and nothing is joined.
  (ADR-0020, https://github.com/xippios/sdk-faostat/issues/23,
  https://github.com/xippios/sdk-faostat/issues/116)
