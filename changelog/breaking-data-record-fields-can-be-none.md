- The fields of `DataRecord` that some dataset does not print can be `None`: `area`,
  `element_code`, `element`, `item`, `year_code`, `year`, `unit`, `value`, `flag` and
  `flag_description`, of which all but `value` were text. A row that was read before has the
  same values, and code that reads these fields as text checks for `None`.
  (https://github.com/xippios/sdk-faostat/issues/27, https://github.com/xippios/sdk-core/issues/659)
