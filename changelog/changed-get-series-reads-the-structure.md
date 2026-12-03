- `get_series` no longer requires `area`, `item` and `element`, since some datasets lack
  one, and where `since` and `until` are given it reads the dataset's structure first, one
  request more, kept for a day, to send the years under `year` or `year3`.
  (https://github.com/xippios/sdk-faostat/issues/22)
