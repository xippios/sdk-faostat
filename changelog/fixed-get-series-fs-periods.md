- `get_series` on FS filters by `since` and `until`, where FS ignored the `year` filter
  and answered every period: it sends the codes of FS's `year3` list whose middle year is
  in the range, `20013` for `2001 / 2000-2002`.
  (https://github.com/xippios/sdk-faostat/issues/22)
