- `list_dimensions`, `list_codes`, `get_data`, `get_series` and `count_data` raise
  `UpstreamError` for an empty HTTP 500 to a dataset or a dimension that FAOSTAT's own lists
  name, where `NotFoundError` came, so an `except NotFoundError` around them no longer catches
  it, and their routes answer HTTP 502 where they answered 404. A `domain_code` with a slash,
  in these tasks and in the wrappers `api.get_dimensions`, `api.get_code_list` and
  `api.get_data`, or a `dimension_id` with one, in `list_codes` and `api.get_code_list`, is
  refused at FAOSTAT's first HTTP 500 as one without a slash is, with `NotFoundError`, or with
  `InvalidRequestError` for an `api.get_data` without a filter, where `UpstreamError` came
  after four tries, so an `except UpstreamError` around them no longer catches it, and the
  tasks' routes answer HTTP 404 where they answered 502. An HTTP 404 to the structure or to a
  code list is raised as such, no longer reported as an HTTP 500 where the lists lack what was
  asked. (https://github.com/xippios/sdk-faostat/issues/144,
  https://github.com/xippios/sdk-core/issues/658)
