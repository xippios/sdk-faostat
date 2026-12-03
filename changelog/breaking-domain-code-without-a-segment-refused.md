- `get_data` and `get_series` refuse an empty text, `.` and `..` as `domain_code` before
  sending, as `list_dimensions` and `list_codes` do, where the request left the data
  operation's path. (https://github.com/xippios/sdk-faostat/issues/108,
  https://github.com/xippios/sdk-core/issues/657)
