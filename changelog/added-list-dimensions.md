- `list_dimensions(domain_code, *, lang)` lists the dimensions of any dataset and their
  parts, over FAOSTAT's `get_dimensions`, each with the id that its data is filtered by
  and that `list_codes` takes. The answer is kept for a day, and `models.Lang` names the
  three languages. FAOSTAT's empty HTTP 500 to an unknown dataset raises `NotFoundError`,
  which names the closest where the list of domains lacks it.
  (https://github.com/xippios/sdk-faostat/issues/21,
  https://github.com/xippios/sdk-faostat/issues/120)
