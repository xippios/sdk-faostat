- `get_data` and `get_series` refuse a wrong code, and a year or a dimension that the
  dataset lacks, in every dataset, with `InvalidRequestError` naming the closest codes and
  `list_codes`, where a dataset without a packaged table answered no rows, or rows that
  ignored the filter, as FS's to `year`. A filter of several codes is checked against the
  dataset's list before the data, and an answer without rows has the list of each filter
  read after it. `area_cs` and `item_cs` take only the systems that the dataset's dimension
  names, and the filter takes FAO's codes whatever the system, so an M49 code such as
  `area="840"` is refused in QCL.
  (https://github.com/xippios/sdk-faostat/issues/25, https://github.com/xippios/sdk-faostat/issues/26,
  https://github.com/xippios/sdk-core/issues/657)
