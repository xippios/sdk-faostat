- `get_metadata(domain_code, *, lang)` answers what FAOSTAT says of one dataset as a whole: its
  coverage, concepts, units, sources, methods, revisions and licence, entry by entry under
  FAOSTAT's own names. An unknown dataset raises `NotFoundError`, which names the closest.
  (https://github.com/xippios/sdk-faostat/issues/42)
