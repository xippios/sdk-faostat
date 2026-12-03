- `count_data(domain_code, *, area, item, element, year, filters, null_values)` counts the
  rows of a query before they are fetched, by FAOSTAT's `no_records`, and returns the count
  as a whole number, which `meta.total` repeats. It takes the filters of `get_data` and
  checks their codes as `get_data` does, a count of none as an answer without rows.
  (https://github.com/xippios/sdk-faostat/issues/24)
