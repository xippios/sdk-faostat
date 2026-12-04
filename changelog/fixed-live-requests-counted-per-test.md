- The docstring of `tests/test_live.py` gives each live test the requests it sends: four for
  the first, `get_series` on FS by its `year3` codes, the release date's read of the list of
  domains among them, and two new ones for `count_data`. Its 17 requests and the account's
  login make the 18 that the nightly `live.yml` log counts.
  (https://github.com/xippios/sdk-faostat/issues/124)
