- `get_data` and `get_series` read the rows of every dataset as FAOSTAT prints them, where a
  dataset without an area, an element, an item or a year, and a row without a value, raised
  `ValidationError`. Each column that no field names stays under FAOSTAT's header in
  `columns`, as TM's reporter and partner countries do.
  (https://github.com/xippios/sdk-faostat/issues/27)
