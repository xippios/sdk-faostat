- `get_data` and `get_series` take `filters`, any other dimension of a dataset by its id as
  `list_dimensions` names it, one code or several: `{"month": "7001"}` in PP or
  `{"survey": "024_2024"}` in MDDW. An id that `get_data` sends itself, such as `area` or
  `page_size`, is refused before sending.
  (https://github.com/xippios/sdk-faostat/issues/22)
