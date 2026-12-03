- The wrapper `api.get_code_list` raises `NotFoundError` at FAOSTAT's first HTTP 500
  without a body, its answer to an unknown dataset or dimension, where it raised
  `UpstreamError` after four tries, so an `except UpstreamError` around it no longer
  catches it. (https://github.com/xippios/sdk-faostat/issues/20,
  https://github.com/xippios/sdk-core/issues/658)
