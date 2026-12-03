- `list_codes(domain_code, dimension_id, *, search, show_lists, lang)` lists the codes of
  any dimension of any dataset as FAOSTAT serves them, FS's `year3` among them, kept for a
  day. FAOSTAT's empty HTTP 500 to an unknown dataset or dimension raises `NotFoundError`,
  which names the closest where the list of domains or the structure lacks what was asked.
  (https://github.com/xippios/sdk-faostat/issues/20,
  https://github.com/xippios/sdk-faostat/issues/120)
