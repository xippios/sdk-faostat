- `docs/upstream/OBSERVED.md` says what FAOSTAT answers for each of the 69 datasets: its
  dimensions, their coding systems and the columns of its rows. It names what FAOSTAT does
  otherwise than documented: it filters by a dimension's id, and ignores `List1Codes` to
  `List9Codes` and a year in a dataset without one, such as FS. The refusal of a wrong
  password is recorded, and raises `AuthError` as before.
  (https://github.com/xippios/sdk-faostat/issues/95, https://github.com/xippios/sdk-faostat/issues/63,
  https://github.com/xippios/sdk-faostat/issues/85)
