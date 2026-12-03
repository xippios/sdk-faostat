- `parse_bulk_csv` refuses a ZIP whose table is encrypted, or compressed by a method that
  Python's `zipfile` does not read, with `ValidationError`, where `zipfile`'s `RuntimeError`
  or `NotImplementedError` came, so an `except RuntimeError` around it no longer catches it.
  `parse_bulk_codes` refuses such a code list alike.
  (https://github.com/xippios/sdk-faostat/issues/98, https://github.com/xippios/sdk-core/issues/658)
