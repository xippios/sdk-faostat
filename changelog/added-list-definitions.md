- `list_definitions(type, *, domain_code, search, lang)` says what FAOSTAT's codes, groups,
  flags, units and terms stand for, one type of definitions at a time, and
  `list_definition_types(*, domain_code, lang)` lists the types, each for all of FAOSTAT's
  data or, with `domain_code`, for one dataset. A definition holds the columns that its type
  prints, under the same fields in English, French and Spanish, and an unknown type or dataset
  raises `NotFoundError`, which names the closest.
  (https://github.com/xippios/sdk-faostat/issues/42,
  https://github.com/xippios/sdk-faostat/issues/147)
