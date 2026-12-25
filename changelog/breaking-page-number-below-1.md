- `get_data` refuses a `page_number` below 1 before sending, as it refuses a `page_size`
  below 1. FAOSTAT answered `page_number=0` with every row of the query, as if unpaged, and
  `-1` with HTTP 500. Count pages from 1, or leave `page_number` and `page_size` out for
  every row. (https://github.com/xippios/sdk-faostat/issues/115,
  https://github.com/xippios/sdk-core/issues/657)
