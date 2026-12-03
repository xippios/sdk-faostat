- `get_data`, `get_series` and `list_domains` take `lang`, `en`, `fr` or `es`, `en` the
  default. FAOSTAT translates a row's headers as it translates its labels, so the rows are
  read by their columns' types and dimensions and have the same fields in each language.
  (https://github.com/xippios/sdk-faostat/issues/64)
