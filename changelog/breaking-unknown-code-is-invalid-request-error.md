- In QCL, TCL, FBS, PP and RL, `get_data` and `get_series` refuse a wrong code with
  `InvalidRequestError` in place of `UnknownCode`, its subclass, read from the dataset's
  lists rather than its packaged table, so an `except UnknownCode` around them no longer
  catches it. A call of one code per filter is sent first and checked only where it answers
  no rows, and the refusal names `list_codes` in place of `list_areas`, `list_elements` or
  `list_items`.
  (https://github.com/xippios/sdk-faostat/issues/25, https://github.com/xippios/sdk-core/issues/658)
