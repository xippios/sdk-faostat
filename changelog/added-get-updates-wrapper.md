- The endpoint wrapper `api.get_updates` asks FAOSTAT for a dataset's history of updates.
  FAOSTAT refuses it with HTTP 500 for the datasets asked, which raises `UpstreamError`, and
  answers an unknown dataset with an empty list, so no task and no tool stands over it yet.
  (https://github.com/xippios/sdk-faostat/issues/132)
