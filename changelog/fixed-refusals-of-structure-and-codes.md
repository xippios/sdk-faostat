- `list_dimensions`, `list_codes` and the tasks that check a call against them, `get_data`,
  `get_series` and `count_data`, name a refusal of FAOSTAT's by its cause. An empty HTTP 500 to a
  dataset or a dimension that FAOSTAT's own lists name raises `UpstreamError`, no longer
  `NotFoundError`. A dataset's code or a dimension's id with a slash is sent once, no longer four
  times, and raises `NotFoundError`, and an HTTP 404 is raised as such, no longer reported as an
  HTTP 500. (https://github.com/xippios/sdk-faostat/issues/144)
