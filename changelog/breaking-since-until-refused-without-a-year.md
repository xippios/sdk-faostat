- `get_series` refuses `since` and `until` where they cannot filter, in a dataset with
  neither `year` nor `year3`, such as MDDW, and in FS for a range that no period of its
  `year3` list is centred in, where it sent a year filter that FAOSTAT ignored or refused.
  Leave them out, and filter by the dataset's own dimensions in `filters`.
  (https://github.com/xippios/sdk-faostat/issues/22, https://github.com/xippios/sdk-core/issues/657)
