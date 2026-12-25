- `list_dimensions`, `list_codes`, `get_data`, `get_series` and `count_data` raise
  `UpstreamError` for an empty HTTP 500 to a dataset or a dimension that FAOSTAT's own lists
  name, where `NotFoundError` came, so an `except NotFoundError` around them no longer catches
  it. A dataset's code with a slash, or a `dimension_id` of `list_codes` with one, raises
  `NotFoundError` at FAOSTAT's first HTTP 500, where `UpstreamError` came after four tries, so
  an `except UpstreamError` no longer catches it. An HTTP 404 to the structure or to a code
  list is raised as such, no longer reported as an HTTP 500 where the lists lack what was
  asked. (https://github.com/xippios/sdk-faostat/issues/144,
  https://github.com/xippios/sdk-core/issues/658)
