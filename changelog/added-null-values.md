- `get_data` takes `null_values`: `True` adds the rows of which FAOSTAT holds nothing,
  without a unit, a value or flags, where `False`, the default, leaves them out as before.
  (https://github.com/xippios/sdk-faostat/issues/22)
