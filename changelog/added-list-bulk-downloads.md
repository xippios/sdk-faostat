- `list_bulk_downloads(domain_code, *, lang)` lists every bulk ZIP of one dataset, those of
  its area groups and of each region among them, each with its content, type, size, URL and
  creation time. `list_bulk_datasets` lists every dataset with its normalized ZIP alone. An
  unknown dataset raises `NotFoundError`, which names the closest.
  (https://github.com/xippios/sdk-faostat/issues/43)
