# Reference data for FAOSTAT

Lists and tables the upstream publishes for every caller alike, shipped with the package
(conventions §3): each `reference/<name>.json` holds `{"param", "endpoint", "fetched",
"records"}` and an optional `"note"`, upstream's records under upstream's field names,
written by `/refresh-reference-data`'s script with `PackagedList.write`, never by hand,
and read with `PackagedList.load`. One row per file: Origin is the endpoint or URL it was
fetched from, or the `docs/upstream/` file it was rebuilt from; Fetched is the UTC time
of that fetch, or the snapshot's `Fetched` time for a rebuilt file.

```python
from xippios.core import PackagedList

elements = PackagedList.load("xippios.faostat", "element_QCL")
elements.records[2]  # {"code": "2510", "label": "Production Quantity", "aggregate_type": "0"}
```

Fifteen tables, one per dimension and domain: the codes of the dimensions `area`,
`element` and `item` of the domains QCL (Crops and livestock products), TCL (their
trade), FBS (Food Balances, 2010-), PP (Producer Prices) and RL (Land Use), each
`getCodeList`'s answer for `GET /en/codes/<dimension>/<domain>` under
`https://faostatservices.fao.org/api/v1`, fetched with the FAO account's token, in
English, `show_lists` left to upstream's default (true). A file is named
`<dimension>_<domain>.json`, the domain's code as upstream writes it; its `param` is the
dimension, the data endpoint's filter that takes the codes, and its records carry `code`,
`label` and `aggregate_type`, and `parent` where upstream sends it, in upstream's order
and as upstream sends them: a list that names a code twice, as QCL's item list names its
five top groups (`QC>`, "Crops, primary > (List)", and four more), is packaged so.
`list_areas`, `list_elements` and `list_items` answer from them; `get_data` checks a
call's codes against the dataset's own lists, which FAOSTAT serves for any dataset. An
element table holds the codes a data query filters by, and nothing is translated to the
codes the data rows print (sdk-core ADR-0028).

The tables come from the dimension ids, which the data endpoint filters by, not from the
subdimension ids that the OpenAPI document's examples of `dimension_id` name
(`countries`, `items`, `elements`): `codes/area/QCL` lists the regions and special groups
beside the countries that `codes/countries/QCL` lists, so the dimension's list is
packaged, and `list_areas` lists a region's code that the data endpoint's filter takes.
The recorded answers of both are under `tests/fixtures/get_code_list/`, and
`tests/test_refresh_reference.py` checks the one against the other.

What FAOSTAT was seen to answer, the two element code systems among it, is noted with its
probe in `docs/upstream/OBSERVED.md`.

| File | Origin | Fetched |
| --- | --- | --- |
| `area_QCL.json` | `getCodeList`, `GET /en/codes/area/QCL` | 2026-11-25T06:09:40Z |
| `element_QCL.json` | `getCodeList`, `GET /en/codes/element/QCL` | 2026-11-25T06:09:41Z |
| `item_QCL.json` | `getCodeList`, `GET /en/codes/item/QCL` | 2026-11-25T06:09:44Z |
| `area_TCL.json` | `getCodeList`, `GET /en/codes/area/TCL` | 2026-11-25T06:09:46Z |
| `element_TCL.json` | `getCodeList`, `GET /en/codes/element/TCL` | 2026-11-25T06:09:48Z |
| `item_TCL.json` | `getCodeList`, `GET /en/codes/item/TCL` | 2026-11-25T06:09:50Z |
| `area_FBS.json` | `getCodeList`, `GET /en/codes/area/FBS` | 2026-11-25T06:09:52Z |
| `element_FBS.json` | `getCodeList`, `GET /en/codes/element/FBS` | 2026-11-25T06:09:54Z |
| `item_FBS.json` | `getCodeList`, `GET /en/codes/item/FBS` | 2026-11-25T06:09:56Z |
| `area_PP.json` | `getCodeList`, `GET /en/codes/area/PP` | 2026-11-25T06:09:58Z |
| `element_PP.json` | `getCodeList`, `GET /en/codes/element/PP` | 2026-11-25T06:10:03Z |
| `item_PP.json` | `getCodeList`, `GET /en/codes/item/PP` | 2026-11-25T06:10:05Z |
| `area_RL.json` | `getCodeList`, `GET /en/codes/area/RL` | 2026-11-25T06:10:07Z |
| `element_RL.json` | `getCodeList`, `GET /en/codes/element/RL` | 2026-11-25T06:10:09Z |
| `item_RL.json` | `getCodeList`, `GET /en/codes/item/RL` | 2026-11-25T06:10:11Z |
