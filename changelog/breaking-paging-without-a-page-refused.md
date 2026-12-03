- `get_data` refuses `page_number` without `page_size`, and a `page_size` below 1, before
  sending, where FAOSTAT answered every row of the query as if unpaged. Give both, with
  `page_size` from 1, or neither. (https://github.com/xippios/sdk-faostat/issues/24,
  https://github.com/xippios/sdk-core/issues/657)
