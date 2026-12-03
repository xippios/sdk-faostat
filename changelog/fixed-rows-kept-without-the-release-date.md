- `get_data` and `get_series` return the rows that came when the read of the domain's release
  date fails, with `meta.vintage` `None` and a note in `meta.notes` that names the error, where
  the call raised that error and the rows were lost.
  (https://github.com/xippios/sdk-faostat/issues/28)
