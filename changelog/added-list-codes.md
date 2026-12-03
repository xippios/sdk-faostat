- `list_codes(domain_code, dimension_id, *, search, show_lists, lang)` lists the codes of
  any dimension of any dataset as FAOSTAT serves them, FS's `year3` among them, kept for a
  day. An unknown dataset or dimension raises `NotFoundError` naming the closest.
  (https://github.com/xippios/sdk-faostat/issues/20)
