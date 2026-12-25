# What FAOSTAT does but never documents

Notes, written by hand, on what FAOSTAT's API and its bulk downloads do that no page of
this snapshot states (sdk-core's conventions §3). The OpenAPI document,
`openapi/faostat_openapi.yaml`, is the reference for names and parameters; of
the data endpoint's parameters below it lists only `List1Codes` to `List9Codes` for
`get_data`, and it names `no_records` and `null_values` only under `post_datasize` and
`limit` only under `post_rankings`. Where the
live API answers differently, the wire wins, and `models.py` and `tests/fixtures/` follow
it. `scripts/refresh_upstream.py` neither writes nor checks this file, and `FETCHED.md`
lists it in a row of its own.

Each note ends with its probe: the date, the operation and the sample. A sample recorded
as a fixture is named by its path under `tests/fixtures/`, a sample file of the bulk
downloads by its path under `tests/fixtures/files/`, whose `README.md` gives its
provenance, and a file of this snapshot by its path under `docs/upstream/`, as the capture
of 2026-11-25 wrote it, an earlier capture by the commit that holds it. The first probes
of 2026-10-29, sent before the recordings, kept no answer: their notes name the request.
On 2026-12-03 each of the 69 datasets was asked for its structure and for rows, and one
answer of each shape is a fixture. Where a note of that day names a request without a file,
its answer was read and is not in the repository.

## The data endpoint

### Paging

`page_size` with `page_number`, and `limit` with `offset`, page the data answer:
`page_size=2&page_number=2` answered rows 3 and 4 of a seven-row query (2017 and 2018 of
2015 to 2021), and `limit=2&offset=0` rows 1 and 2. Without them the whole answer comes in
one body: a query of 30,942 rows answered 9.3 MB at once. No maximum page size was found:
`page_size=60000` answered 60,000 rows, 19 MB in 32 s.

Most pagings that make no sense are not refused. `page_number=2` without `page_size`, and
`page_size=0&page_number=1`, each answered all seven rows of that query, and a page past
the end, `page_size=2&page_number=5`, answered HTTP 200 without a row. The next note has a
`page_number` below 1.

Probe: 2026-10-29 and 2026-12-03, `get_data`; samples
`tests/fixtures/get_data/QCL_page_2.json` (QCL, area 231, item 15, element 2510, 2015 to
2021, `page_size=2&page_number=2`) and `tests/fixtures/get_data/PP_231_2020_page_size_2.json`
of the first day, and `tests/fixtures/get_data/QCL_page_number_alone.json`,
`tests/fixtures/get_data/QCL_page_size_0.json` and
`tests/fixtures/get_data/QCL_page_past_the_end.json` of the second; the requests with
`limit=2&offset=0`, without paging and with `page_size=60000` kept no answer.

### A `page_number` below 1

On the same query, `page_size=2&page_number=0` answered HTTP 200 with all seven rows, as
`page_size=0` did, and `page_size=2&page_number=-1` answered HTTP 500 with the text
`Incorrect syntax near '-'.`, which reads as a fault of the database query that FAOSTAT
builds. No other number below 1 was asked for, nor a `page_size` below 0.

Probe: 2026-12-25, `get_data`, two requests; samples
`tests/fixtures/get_data/QCL_page_number_0.json` and
`tests/fixtures/get_data/QCL_page_number_minus_1.json`.

### `no_records`

`no_records=true` answers one row, `{"NoRecords": N}`, `N` the number of rows that the
query has. It is a JSON number, whole for a small count (`7`) and with a fraction part for
a large one (`1643610.0`, the rows of QCL's element 2510). The metadata has no `dsd` then.

Probe: 2026-10-29 and 2026-12-03, `get_data` with `no_records=true`; samples
`tests/fixtures/get_data/QCL_231_2510_15_no_records.json` and
`tests/fixtures/get_data/QCL_2510_no_records.json`, both of the second day.

### The output options

The data endpoint takes the options `show_codes`, `show_unit`, `show_flags`, `show_notes`
and `null_values`, which the portal sends; an answer without them carried the same 15
columns.

Probe: 2026-10-29, `get_data`; sample
`tests/fixtures/get_data/QCL_231_2510_15_2015_2021.json`, whose request sends the five
options, as every recording of `get_data` does; the request without them kept no answer.

### The coding systems `area_cs` and `item_cs`

`area_cs` and `item_cs` name the coding system in which the answer prints the codes. The
filter keeps FAO's codes. `area=231`, FAO's code of the United States of America, with
`item=15`, FAO's code of wheat, answered the country's row in each of these systems:

| Query | Column | Code |
| --- | --- | --- |
| `area_cs=M49` | `Area Code (M49)` | `840` |
| `area_cs=ISO2` | `Area Code (ISO2)` | `US` |
| `area_cs=ISO3` | `Area Code (ISO3)` | `USA` |
| `item_cs=CPC` | `Item Code (CPC)` | `0111` |
| `area_cs=FAO&item_cs=FAO` | `Area Code (FAO)`, `Item Code (FAO)` | `231`, `15` |
| neither | `Area Code`, `Item Code` | `231`, `15` |

`area=840&area_cs=M49`, the country's M49 code in the filter, answered no row: QCL's area
list has no code `840`. The answers print the M49 and the CPC codes without the leading
apostrophe that the bulk files put before them (`'004`). The codes of the other systems
were not tried in a filter.

Probe: 2026-10-29 and 2026-12-03, `get_data`; samples
`tests/fixtures/get_data/QCL_231_FAO_15_FAO_2510_2020.json` and
`tests/fixtures/get_data/QCL_840_M49_15_2510_2020.json` (no rows) of the first day, and
`tests/fixtures/get_data/QCL_231_M49_15_2020.json`,
`tests/fixtures/get_data/QCL_231_ISO2_15_2020.json`,
`tests/fixtures/get_data/QCL_231_ISO3_15_2020.json` and
`tests/fixtures/get_data/QCL_231_15_CPC_2020.json` of the second; the codes without a system
in `tests/fixtures/get_data/QCL_231_2510_15_2015_2021.json`.

### The filter is the dimension's id, and `List1Codes` to `List9Codes` are ignored

The data endpoint filters by the parameter that is named like the dimension, its `id` in
`get_dimensions`: `month=7001` on PP answered January alone, `survey=024_2024` on MDDW the
rows of that survey, `reporterarea=231&partnerarea=110` on TM the trade of the United States
of America with Japan, and `recipientarea=2` on EA the flows to Afghanistan. The document
lists `area`, `element`, `item` and `year` alone by name, and `List1Codes` to `List9Codes`
for the dimensions by their number, the names that `get_dimensions` gives with `full=true`.

FAOSTAT ignores those where another filter stands beside them: RFM with
`year=2023&List1Codes=231` answered the rows of Afghanistan, code 2, first, and PP with
`List5Codes=7001,7021` every month. MDDW with `List1Codes=024_2024` alone was refused as a
query without a filter, as nine other datasets were with theirs. FAOSTAT ignored `year` in
FS too, which has no dimension `year`: `year=2000,2001,2002` beside an area and an item
answered every period. No other dimension's id was tried in a dataset that lacks it.

Probe: 2026-12-03, `get_data`; samples
`tests/fixtures/get_data/PP_231_15_2020_month_7001.json`,
`tests/fixtures/get_data/MDDW_page_size_2.json`,
`tests/fixtures/get_data/TM_231_110_15_2020.json`,
`tests/fixtures/get_data/EA_page_size_2.json`,
`tests/fixtures/get_data/RFM_page_size_2.json`,
`tests/fixtures/get_data/FS_2_21010_year_2000_2001_2002.json` and
`tests/fixtures/get_data/MDDW_list1codes_500.json`, and `List5Codes=7001,7021` on PP.

### The periods of FS span several years

FS has no dimension `year`. Its dimension is `year3`, and its rows print averages of three
years beside single years: `Year Code` `20002002` with `Year` `2000-2002`, and `2000` with
`2000`. Periods of two years occur too (`20062007`). Three queries for Afghanistan and item
21010, which has averages of three years alone, show what a list of years finds there:

| Filter | Answer |
| --- | --- |
| `year=2000,2001,2002` | all 24 periods, from `2000-2002` to `2023-2025`: the filter is ignored |
| `year3=2000,2001,2002` | no row |
| `year3=20002002`, the code that the rows print | no row |

The code list `codes/year3/FS` has codes of its own, 26 of them, one for the year in the
middle of three: `20013` is "2001 / 2000-2002". As with the elements, the codes of the list
are not the codes of the rows, and the codes of the list are those that filter:
`year3=20013` answers one row, the period `2000-2002`, which prints `Year Code` `20002002`.

Probe: 2026-12-03, `get_dimensions`, `getCodeList` and `get_data`, the query by `20013` sent
later that day, once; samples
`tests/fixtures/get_dimensions/FS_full.json`,
`tests/fixtures/get_code_list/year3_FS.json`,
`tests/fixtures/get_data/FS_2_21010_year3_20013.json`,
`tests/fixtures/get_data/FS_2_21010_year_2000_2001_2002.json`,
`tests/fixtures/get_data/FS_2_21010_year3_2000_2001_2002.json`,
`tests/fixtures/get_data/FS_2_21010_year3_20002002.json` and, with single years,
`tests/fixtures/get_data/FS_6_null_values.json`.

### A missing value is a missing key

A row without a value has no key `Value`. No row printed `null` or an empty text there.
Such rows come with `null_values=false` too, flagged `O`, "Missing value": both rows of
RY's page, and 35 of the first 60 rows of FS for area 6. `null_values=true` adds the cells
of which FAOSTAT holds nothing: the first 60 rows of the same slice had no `Unit`, `Value`,
`Flag` or `Flag Description`.

Probe: 2026-12-03, `get_data`; samples `tests/fixtures/get_data/RY_page_size_2.json` and
`tests/fixtures/get_data/FS_6_null_values.json` (`null_values=true`), and the same request
with `null_values=false`.

### The language translates the headers

With `fr` in the path a data row's headers are French, as its labels are: `Code zone`,
`Zone`, `Valeur`, `Symbole`, where `en` prints `Area Code`, `Area`, `Value`, `Flag`.
`metadata.dsd` describes the columns under the same headers, and gives each column's `type`
(`code`, `label`, `unit`, `value`, `flag`, `flag_label`) and, but for the domain's two and
the note, its `dimension_id` (`area`, `unit`), which no language changes. A code list's
labels are French and its keys are not: `code`, `label`, `aggregate_type`. `es` was not
tried.

Probe: 2026-12-03, `get_data` and `getCodeList`; samples
`tests/fixtures/get_data/QCL_231_2510_15_2020_fr.json` and
`tests/fixtures/get_code_list/element_QCL_fr.json`.

### Two element code systems

The element codes a query filters by are not the answer's `Element Code`: `element=2510`
(Production Quantity, as `codes/element/QCL` lists it) answers rows with `Element Code`
`5510`, and `element=5510` answers no rows, as any unknown code does.

Probe: 2026-10-29, `getCodeList` and `get_data`; samples
`tests/fixtures/get_code_list/element_QCL.json`,
`tests/fixtures/get_data/QCL_231_2510_15_2015_2021.json` and
`tests/fixtures/get_data/QCL_element_5510_empty.json`.

### Refusals with HTTP 500

A data query with no filter is refused with HTTP 500 and the plain text body `Please add
at least one filter.`; a domain code FAOSTAT does not have with HTTP 500 and `Index: 0,
Size: 0`.

The structure and the code lists say less: HTTP 500 with an empty body, and the same for an
unknown dataset (`dimensions/XXX`, `codes/area/XXX`), an unknown dimension (`codes/xxx/QCL`)
and a dimension that the dataset lacks (`codes/item/MDDW`, `codes/year/FS`). The answer does
not tell which of the three it was. Neither the structure nor a code list was seen to refuse
so a dataset or a dimension that FAOSTAT's own lists name, as the update history does below.

No dataset's code with a slash, which a path carries as `%2F`, was asked of the data endpoint,
the structure or the code lists, nor a dimension's id with one. No code of the list of domains
and no id of a recorded structure holds a slash.

Probe: 2026-10-29, `get_data`; samples `tests/fixtures/get_data/no_filter_500.json` and
`tests/fixtures/get_data/XXX_unknown_domain_500.json`; and 2026-12-03, `get_dimensions` and
`getCodeList`; samples `tests/fixtures/get_dimensions/XXX_unknown_domain_500.json`,
`tests/fixtures/get_code_list/area_XXX_unknown_domain_500.json`,
`tests/fixtures/get_code_list/xxx_QCL_unknown_dimension_500.json`,
`tests/fixtures/get_code_list/item_MDDW_lacking_dimension_500.json` and
`tests/fixtures/get_code_list/year_FS_lacking_dimension_500.json`. The codes are read from
`tests/fixtures/get_groupsanddomains/all.json`, the ids from the structures in
`tests/fixtures/get_dimensions/`.

### A type of definitions that the list lacks is refused, and an unknown dataset is not

`definitions/types/xxx`, a type that `definitions/types` does not list, answered HTTP 500 with
an empty body. So did `definitions/domain/QCL/<type>` for each of the six types that
`definitions/types` lists and `definitions/domain/QCL` does not: `abbreviation`, `donor`,
`donorgroup`, `indicator`, `purpose` and `purposegroup`. The list of types of an unknown
dataset, `definitions/domain/XXX`, answered HTTP 200 with an empty `data`. No type of an
unknown dataset was asked, nor `glossary`, `itemfactor` or `year`, which QCL's list names, of
all data, nor a type with a slash, which a path carries as `%2F`.

Probe: 2026-12-25, `get_definitions_by_type`, one request, `get_definitions_domain_by_type`,
six, and `get_definitions_domain`, one; samples
`tests/fixtures/get_definitions_by_type/xxx_unknown_type_500.json`,
`tests/fixtures/get_definitions_domain_by_type/QCL_purpose_lacking_type_500.json` and
`tests/fixtures/get_definitions_domain/XXX_unknown_domain.json`. The other five answers were
read and are not in the repository.

### The update history of a dataset is refused

`updates/QCL/` answered HTTP 500 with an empty body, in `en` and in `fr`. So did
`updates/QCL` without the document's closing slash, `updates/QCL/?domain_code=QCL` with the
query parameter that the document requires beside the path's, and `updates/FS/` and
`updates/PP/`. An unknown dataset, `updates/XXX/`, answered HTTP 200 with an empty `data`,
where the structure and the code lists refuse one with the empty HTTP 500. No other dataset
was asked, nor `es` or `datasource`.

No row was seen, so whether FAOSTAT prints the document's `Date_Update`, `DomainCode`,
`Note` and `Update_Type` is open. The document types the answer's `metadata` as text, and
the empty list came with the object of the other answers, `processing_time`, `datasource`
and `output_type`.

Probe: 2026-12-25, `get_updates`, seven requests; samples
`tests/fixtures/get_updates/QCL_500.json` (`updates/QCL/` in `en`) and
`tests/fixtures/get_updates/XXX_unknown_domain.json`. The other five answers were read and
are not in the repository.

### Three requests by the year alone timed out

A page of two rows is no small request where the years are the only filter: TM with
`year=2023`, its `List1Codes` ignored, EA with `year=2022` and FT with the six years 2012 to
2017 each answered HTTP 504 after 96 to 97 seconds, with CloudFront's HTML page. Their rows
were not counted: the catalogue counts 52,410,630 rows in the whole of TM, 13,020,275 in EA
and 2,829,802 in FT (`docs/upstream/bulk/datasets_E.json`). FT and EA with one country
beside the year, and TM with both countries, an item and the year, answered in about two
seconds. SUA's six years took 14 seconds, and one survey of FDIQ 27.

Probe: 2026-12-03, `get_data` with `page_size=2&page_number=1`; samples
`tests/fixtures/get_data/TM_2023_504.json` (the year 2023, its `List1Codes` ignored) and
`tests/fixtures/get_data/EA_page_size_2.json`, and EA with `year=2022`, FT with
`year=2012,2013,2014,2015,2016,2017` and with `reporterarea=231&year=2017`, SUA and FDIQ.

### No rate-limit headers

No answer carried an `X-RateLimit-*`, `RateLimit-*` or `Retry-After` header, neither the
API's nor the bulk host's.

Probe: 2026-10-29, `get_data`, `get_groupsanddomains`, `getCodeList`, `auth_login` and
`GET production/datasets_E.json`; the response headers of every recording under
`tests/fixtures/`, among them `tests/fixtures/get_data/QCL_231_2510_15_2015_2021.json` and
`tests/fixtures/datasets_e/all.json`.

## The answers' shapes

### Field names beside the document's schemas

The answers' field names differ from the document's schemas: `groupsanddomains` answers
`group_code`, `domain_code` and their like, the fields of the document's
`DomainMetadata`, not `GroupCode` and `DomainaCode`; the data answer `Area Code` and
`Item Code`, not `Area Code (M49)` and `Item Code (CPC)`.

Probe: 2026-10-29, `get_groupsanddomains` and `get_data`; samples
`tests/fixtures/get_groupsanddomains/all.json` and
`tests/fixtures/get_data/QCL_231_2510_15_2015_2021.json`.

### The code lists carry `parent` beyond the document's schema

The document's `CodeItem` names `code`, `label` and `aggregate_type`. QCL's and TCL's item
lists, RL's on 51 of its 57 records, and TCL's and RL's element lists carry `parent` as
well, the code above a record in the list's tree; every area list, the element lists of
QCL, FBS and PP and the item lists of FBS and PP carry none. On 2026-11-25 FBS's element
list, grown from 21 records to 28, carried `parent` on every one, and the other fourteen
lists carried it as before.

Probe: 2026-10-29 and 2026-11-25, `getCodeList` for the dimensions `area`, `element` and
`item` of QCL, TCL, FBS, PP and RL; samples `tests/fixtures/get_code_list/item_QCL.json`
and `tests/fixtures/get_code_list/area_QCL.json`, and the fifteen tables of the reference
refresh of 2026-11-25 in https://github.com/xippios/sdk-faostat/pull/76, RL's item table
and TCL's element table among them, which the package no longer ships (ADR-0001).

### The area list holds the countries and the aggregates

`codes/area/QCL` lists 278 codes: the 210 countries that `codes/countries/QCL` lists,
with the same labels, and 68 aggregates beside them, the totals and lists of regions and
special groups, such as `5000` World + (Total) and `5000>` World > (List). The OpenAPI
document's examples of `dimension_id` name the subdimension ids alone. On 2026-11-25 the
area list still held 278 codes.

Probe: 2026-10-29, `getCodeList` for `codes/area/QCL` and `codes/countries/QCL`, and
2026-11-25 for `codes/area/QCL` alone; samples
`tests/fixtures/get_code_list/area_QCL.json` and
`tests/fixtures/get_code_list/countries_QCL.json`, and the table of the reference
refresh of 2026-11-25 in https://github.com/xippios/sdk-faostat/pull/76.

### The 69 datasets by their dimensions

`get_dimensions` gives a dataset's dimensions with their ids, and the 69 datasets of the
bulk catalogue have 23 different sets of them, here in the answer's order. A data row prints
two columns for a dimension, its code and its label: `Area Code` and `Area` for `area`, and
`Element`, `Item` and `Year` likewise. The third column of the table names the columns that
other dimensions print, and a row lacks the columns of a dimension that its dataset lacks.

| Dimensions | Datasets | Columns of their own | Samples |
| --- | --- | --- | --- |
| `area`, `element`, `item`, `year` | BE, CB, CBH, CS, EI, EK, EM, EMN, ESB, FBS, FBSH, FDI, FO, FOP, GPP, IC, IG, LC, MK, OA, PA, PD, QCL, QI, QV, RA, RFB, RFN, RL, RM, RP, RT, RY, SCL, SDGB, TCL, TI | none | `tests/fixtures/get_data/FBS_page_size_2.json`, `tests/fixtures/get_data/RL_page_size_2.json`, `tests/fixtures/get_data/RY_page_size_2.json`, `tests/fixtures/get_data/TCL_page_size_2.json` |
| `area`, `element`, `item`, `year`, `source` | GCE, GF, GI, GLE, GN, GT, GV | `Source Code`, `Source` | `tests/fixtures/get_data/GCE_page_size_2.json` |
| `reporterarea`, `partnerarea`, `element`, `item`, `year` | FT, RFM, TM | `Reporter Country Code`, `Reporter Countries`, `Partner Country Code`, `Partner Countries` | `tests/fixtures/get_data/RFM_page_size_2.json`, `tests/fixtures/get_data/TM_231_110_15_2020.json` |
| `area`, `indicator`, `sex`, `year`, `element`, `source` | OEA, OER | `Indicator Code`, `Indicator`, `Sex Code`, `Sex`, `Source Code`, `Source` | `tests/fixtures/get_data/OEA_page_size_2.json` |
| `survey`, `geolevel`, `foodgroup`, `indicator`, `element` | HCES, MDDW | `Survey Code`, `Survey`, `Geographic Level Code`, `Geographic Level`, `Food Group Code`, `Food Group`, `Indicator Code`, `Indicator` | `tests/fixtures/get_data/MDDW_page_size_2.json` |
| `area`, `category`, `industry`, `factor`, `element`, `year` | GFDI | `Food Value Code`, `Food Value`, `Industry Code`, `Industry`, `Factor Code`, `Factor` | `tests/fixtures/get_data/GFDI_page_size_2.json` |
| `area`, `currency`, `element`, `year`, `month` | PE | `ISO Currency Code`, `Currency`, `Months Code`, `Months` | `tests/fixtures/get_data/PE_page_size_2.json` |
| `area`, `element`, `item`, `year`, `month` | PP | `Months Code`, `Months` | `tests/fixtures/get_data/PP_231_2020_page_size_2.json` |
| `area`, `element`, `item`, `year`, `release` | CAHD | `Release` | `tests/fixtures/get_data/CAHD_page_size_2.json` |
| `area`, `element`, `item`, `year3` | FS | `Year Code`, `Year`, which `year3` prints | `tests/fixtures/get_data/FS_2_21010_year_2000_2001_2002.json` |
| `area`, `element`, `item`, `yearwca`, `censusyear` | WCAD | `WCA Round`, `Census Year` | `tests/fixtures/get_data/WCAD_page_size_2.json` |
| `area`, `element`, `month`, `year` | ET | `Months Code`, `Months` | `tests/fixtures/get_data/ET_page_size_2.json` |
| `area`, `foodgroup`, `indicator`, `year`, `element` | SUA | `Food Group Code`, `Food Group`, `Indicator Code`, `Indicator` | `tests/fixtures/get_data/SUA_page_size_2.json` |
| `area`, `indicator`, `cost`, `institution`, `year` | AE | `Indicator Code`, `Indicator`, `Cost Category Code`, `Cost Category`, `Institution Code`, `Institution` | `tests/fixtures/get_data/AE_page_size_2.json` |
| `area`, `indicator`, `degree`, `sex`, `institution`, `year` | AF | `Indicator Code`, `Indicator`, `Degree Code`, `Degree`, `Sex Code`, `Sex`, `Institution Code`, `Institution` | `tests/fixtures/get_data/AF_page_size_2.json` |
| `area`, `indicator`, `item`, `year` | TCLI | `Indicator Code`, `Indicator` | `tests/fixtures/get_data/TCLI_page_size_2.json` |
| `area`, `item`, `sex`, `year`, `geolevel`, `popgroup`, `activity`, `element` | SXS | `Sex Code`, `Sex`, `Geographic Level`, `Population Age Group Code`, `Population Age Group`, `Activity Code`, `Activity` | `tests/fixtures/get_data/SXS_page_size_2.json` |
| `area`, `year`, `item`, `month`, `element` | CP | `Months Code`, `Months` | `tests/fixtures/get_data/CP_page_size_2.json` |
| `recipientarea`, `donor`, `element`, `item`, `purpose`, `year` | EA | `Recipient Country Code`, `Recipient Country`, `Donor Code`, `Donor`, `Purpose Code`, `Purpose` | `tests/fixtures/get_data/EA_page_size_2.json` |
| `recipientarea`, `element`, `item`, `year` | FA | `Recipient Country Code`, `Recipient Country` | `tests/fixtures/get_data/FA_page_size_2.json` |
| `survey`, `breakdownvar`, `breakdownsex`, `indicator`, `element` | HS | `Survey Code`, `Survey`, `Breakdown Variable Code`, `Breakdown Variable`, `Breadown by Sex of the Household Head Code`, `Breadown by Sex of the Household Head`, `Indicator Code`, `Indicator` | `tests/fixtures/get_data/HS_page_size_2.json` |
| `survey`, `geolevel`, `popgroup`, `sex`, `foodgroup`, `indicator`, `element` | FDIQ | `Survey Code`, `Survey`, `Geographic Level Code`, `Geographic Level`, `Population Age Group Code`, `Population Age Group`, `Sex Code`, `Sex`, `Food Group Code`, `Food Group`, `Indicator Code`, `Indicator` | `tests/fixtures/get_data/FDIQ_page_size_2.json` |
| `survey`, `indicator`, `qualifier`, `source`, `element` | RLIS | `Survey Code`, `Survey`, `Indicator Code`, `Indicator`, `Qualifier Code`, `Qualifier`, `Source Code`, `Source` | `tests/fixtures/get_data/RLIS_page_size_2.json` |

- With `null_values=false` every row has `Domain Code`, `Domain`, `Unit`, `Flag` and
  `Flag Description`, and `Value` where it has a value. 40 datasets print `Note`. BE, CAHD, CBH, EI, EK, EM, ET, FBSH, FOP,
  GFDI, GN, GPP, HS, IC, LC, MDDW, PA, PD, PE, PP, QI, QV, RA, RFB, RFM, RT, RY, TI and TM do
  not.
- `Release`, `WCA Round`, `Census Year` and SXS's `Geographic Level` come without a code.
- `Breadown` is FAOSTAT's spelling in HS.
- `metadata.dsd` names the columns in another order than the rows print them in 18 datasets,
  PP among them, and FA's leaves out `Element Code` and `Element`, which its rows print.

Probe: 2026-10-29, `get_data`, for QCL and PP; and 2026-12-03, `get_dimensions` with
`full=true` and `get_data` for each of the 69 datasets, with `page_size=2&page_number=1` for
all but TM; samples: the files of the table,
`tests/fixtures/get_data/QCL_231_2510_15_2015_2021.json`,
`tests/fixtures/get_dimensions/PP_full.json` and
`tests/fixtures/get_dimensions/MDDW_full.json`.

### The coding systems of the dimensions

`get_dimensions` names the coding systems of a dimension in each of its parts, the same in
all of them. A dimension that this table does not name has none.

| Dimension | Coding systems | Datasets |
| --- | --- | --- |
| `area` | M49, FAO, ISO2, ISO3 | the 59 datasets that have it |
| `reporterarea`, `partnerarea` | M49, FAO, ISO2, ISO3 | FT, RFM, TM |
| `recipientarea` | M49, FAO, ISO2, ISO3 | FA |
| `recipientarea` | M49, FAO, CRS, ISO2, ISO3 | EA |
| `donor` | M49, FAO, CRS | EA |
| `item` | CPC, FAO | CB, CBH, EI, EK, EMN, GCE, GLE, PA, PP, QCL, QI, QV, RFM, SCL, TCL, TCLI, TI, TM |
| `item` | FBS, FAO | FBS, FBSH |
| `item` | SDG, FAO | SDGB, SXS |
| `sex` | SDG, FAO | AF, SXS |
| `activity` | SDG, FAO | SXS |
| `indicator` | FAO, RULIS | RLIS |
| `currency` | FAO, ISONumeric | PE |

Probe: 2026-12-03, `get_dimensions` with `full=true` for each of the 69 datasets; samples
`tests/fixtures/get_dimensions/QCL_full.json`,
`tests/fixtures/get_dimensions/PP_full.json` and
`tests/fixtures/get_dimensions/EA_full.json`.

### What `full` adds to the structure

Without `full` a dimension has `id`, `href` and `subdimensions`, its parts, and each part
`id`, `label`, `href` and `coding_systems`. `full=true` adds `parameter` to both
(`List1Codes`) and `options` to a part: `selectType`, `type` (`list` or `tree`), `visible`
and `selectDefault`, what the portal's form shows. The document's `Options` names the
first three and not `selectDefault`. QCL's body has 1,868 bytes with `full` and 1,005
without.

On 2026-12-03 the structure of each of the 69 datasets was read with `full`, 314
dimensions with 494 parts, and the counts below are of these answers, seven of which the
repository holds, the samples below. FAOSTAT numbers `parameter` in the order of the
dimensions, `List1Codes` to `List8Codes` in SXS, the longest, and a part has the one of
its dimension. Each part prints the four `options`:

- `selectType` is `multi` in every part.
- `type` is `tree` in 28 parts of 20 datasets, QCL's `items` and `itemsagg` among them, and
  `list` in the others.
- `visible` is `false` in 16 parts of ten datasets: `elements` in CP, FDIQ, MDDW, OEA, OER,
  RLIS, SUA and SXS, `surveys` in OEA and OER, `sources` and `sourcesagg` in GN,
  `geolevel`, `popgroup` and `activities` in SXS, and `censusyear` in WCAD.
- `selectDefault` is `true` in nine parts of three datasets: `costs` and `institutions` in
  AE, `degrees`, `sex` and `institutions` in AF, and `sex`, `geolevel`, `popgroup` and
  `activities` in SXS.

Probe: 2026-12-03, `get_dimensions` with `full=true` for each of the 69 datasets, and for
QCL without it; samples
`tests/fixtures/get_dimensions/QCL.json` and, with `full`,
`tests/fixtures/get_dimensions/EA_full.json`, `tests/fixtures/get_dimensions/FA_full.json`,
`tests/fixtures/get_dimensions/FS_full.json`, `tests/fixtures/get_dimensions/MDDW_full.json`,
`tests/fixtures/get_dimensions/PP_full.json`, `tests/fixtures/get_dimensions/QCL_full.json`
and `tests/fixtures/get_dimensions/TM_full.json`.

### `section` and `show_lists` leave rows out

`groupsanddomains` answered 78 rows with `section=download`, 69 datasets and 9 subgroups,
the codes that it answered without `section` on 2026-10-29. `section=browse` leaves the 9
subgroups out, and `section=compare` also CP, HS and WCAD. The rows that remain are the
same.
`show_lists=false` leaves the codes with the `aggregate_type` `>` out of a code list, the 34
lists of regions and groups in QCL's 278 areas, such as `5000>` World > (List). The
document speaks of the lists "the codes belong to" there.

Probe: 2026-12-03, `get_groupsanddomains` with each `section`, and `getCodeList` for
`codes/area/QCL?show_lists=false`; sample
`tests/fixtures/get_code_list/area_QCL_no_lists.json`, and the answers without the
parameters in `tests/fixtures/get_groupsanddomains/all.json` and
`tests/fixtures/get_code_list/area_QCL.json`, of 2026-10-29.

### The code lists of the other dimensions

`codes/<id>/<dataset>` answers for each dimension id that a dataset has, not for `area`,
`element` and `item` alone: PP's 13 months, QCL's 64 years and MDDW's 48 surveys. A month's
code is its own (`7001` January, `7021` Annual value), a year's is the year and a survey's
its country and year (`024_2024` Angola - 2024).

Probe: 2026-12-03, `getCodeList`; samples `tests/fixtures/get_code_list/month_PP.json`,
`tests/fixtures/get_code_list/year_QCL.json` and
`tests/fixtures/get_code_list/survey_MDDW.json`.

### `codes/area/QCL/` answers what `codes/area/QCL` does

The document's `get_codes` has `getCodeList`'s path with a closing slash. For QCL's `area` it
answered 278 records, each with the code, the label and the `aggregate_type` that `getCodeList`
answered on 2026-10-29, in the same order. It adds no record and no key. The request carried
no query, where the document requires `id` and `domain_code` beside the path's. No other list
was asked, nor `report_code`, `whitelist` or `blacklist`, which the document gives `get_codes`,
without a description, and not `getCodeList`.

Probe: 2026-12-25, `get_codes`, one request, whose answer was read and is not in the
repository; `getCodeList`'s in `tests/fixtures/get_code_list/area_QCL.json`.

### `groups/` answers the groups of `groupsanddomains`

`groups/` answered 20 records of `code` and `label`. They are the 20 pairs of `group_code` and
`group_name` on the 78 rows that `groupsanddomains` answered on 2026-10-29, in the order in
which the rows first name them. The document types a record as text. Neither `whitelist` nor
`blacklist` was asked, which the document does not describe.

Probe: 2026-12-25, `get_groups`, one request, whose answer was read and is not in the
repository; `groupsanddomains`'s in `tests/fixtures/get_groupsanddomains/all.json`.

### `domains/<group>/` answers a group's rows of `groupsanddomains`, cut

`domains/Q/` answered 3 records, QCL, QI and QV, the three domains that `groupsanddomains`
lists under the group `Q`. Each has ten keys, where the document names the first two: `code`
and `label`, the `domain_code` and `domain_name` there, and `date_update`, `note_update`,
`release_current`, `state_current`, `year_current`, `release_next`, `state_next` and
`year_next`, under the same names there. All thirty values are those that `groupsanddomains`
answered on 2026-10-29. The group, the release note, the flags, the level and the contact stand
there alone. An unknown group, `domains/XXX/`, answered HTTP 200 with an empty `data`. No
group with a subgroup was asked, nor `whitelist` or `blacklist`.

Probe: 2026-12-25, `get_domains`, two requests, whose answers were read and are not in the
repository; `groupsanddomains`'s in `tests/fixtures/get_groupsanddomains/all.json`.

### Each type of definitions prints columns of its own

`definitions/types` answered 13 types, each with a `code` and a `label`, and
`definitions/types/<type>` answered each of them. Within one answer every row has the same
columns, each a text, `""` where there is none, but `Factor`, a JSON number:

- `abbreviation`, 100 rows: `Abbreviation`, `Definition`.
- `area`, 374: `Country Code`, `Country`, `M49 Code`, `ISO2 Code`, `ISO3 Code`, `Start Year`,
  `End Year`.
- `areagroup`, 2,551, one for each member of a group: `Country Group Code`, `Country Group`,
  `Group M49 Code`, `Country Code`, `Country`, `M49 Code`, `ISO2 Code`, `ISO3 Code`.
- `donor`, 192: `Donor Code`, `Donor`, `M49 Code`, `ISO2 Code`, `ISO3 Code`.
- `donorgroup`, 376: `Donor Group Code`, `Donor Group` and the five of `donor`.
- `element`, 510 in 66 datasets: `Domain Code`, `Domain`, `Element Code`, `Element`, `Unit`,
  `Description`.
- `flag`, 14: `Flag`, `Flags`.
- `indicator`, 290 in 11 datasets: `Domain Code`, `Domain`, `Indicator Code`, `Indicator`,
  `Description`.
- `item`, 4,741 in 56 datasets: `Domain Code`, `Domain`, `Item Code`, `Item`, `Description`,
  `CPC Code`, `HS Code`, `HS07 Code`, `HS12 Code`.
- `itemgroup`, 9,612 in 35 datasets: `Domain Code`, `Domain`, `Item Group Code`, `Item Group`,
  `Item Code`, `Item`, `Factor`, `CPC Code`, `HS Code`, `HS07 Code`, `HS12 Code`.
- `purpose`, 56: `Purpose Code`, `Purpose`, `Description`.
- `purposegroup`, 51: `Purpose Group Code`, `Purpose Group`, `Purpose Code`, `Purpose`.
- `unit`, 65: `Unit Name`, `Description`.

The document describes the four answers of the definitions as bare objects. The largest were
`itemgroup`'s with 2,542,748 bytes and `item`'s with 1,837,618, and `definitions/types` held
610. In French the list names the same 13 codes with translated labels, in the order of those
labels. No request carried a query.

Probe: 2026-12-25, `get_definitions_types`, two requests, and `get_definitions_by_type`,
thirteen; samples `tests/fixtures/get_definitions_types/all.json` and `all_fr.json` there, and
under `tests/fixtures/get_definitions_by_type/` those of `abbreviation`, `donor`, `flag`,
`purpose`, `purposegroup` and `unit`. The other seven answers were read and are not in the
repository.

### A dataset's types of definitions are its own

`definitions/domain/QCL` answered ten types, each with an `id` and a `subdimension_id`, the
same text twice, beside its `code` and `label`. Seven stand in `definitions/types` too:
`area`, `areagroup`, `element`, `item`, `itemgroup`, `flag` and `unit`. Three do not:
`itemfactor`, `year` and `glossary`.

`definitions/domain/QCL/<type>` answered each of the ten. The seven print the columns that
they print for all data, without `Domain Code` and `Domain`. `itemfactor` prints `Item Group
Code`, `Item Group`, `Item Code`, `Item`, `Element Code`, `Element` and `Factor` (49 rows),
`year` prints `Year Code` and `Year` (64), and `glossary` `Glossary Code`, `Glossary` and
`Description` (21). The largest was `areagroup`'s with 167,908 bytes.

QCL's rows of `element` (19), `item` (302) and `itemgroup` (746) are those that the
definitions of all data print for the dataset QCL, and its rows of `area` (244), `flag` (5)
and `unit` (11) stand among theirs. Of its 905 rows of `areagroup`, 898 do. The other seven
are five members of the group 5815 and two of the group 5817, which the answer for all data
does not name in those groups.

The definitions of `element` hold the codes that the rows print, `5510` for one, and none of
the codes that `codes/element/QCL` lists (`2510`). The codes of `area` and `item` are the
filter's, but not all of them: the definitions hold 244 of the 278 codes that `codes/area/QCL`
listed on 2026-10-29, and 302 of the 333 of `codes/item/QCL`. Each of the 34 and the 31 that
they lack ends in `>` and stands for a list of others (`5000>` World > (List)).

Probe: 2026-12-25, `get_definitions_domain`, one request, and
`get_definitions_domain_by_type`, ten; samples
`tests/fixtures/get_definitions_domain/QCL.json` and, under
`tests/fixtures/get_definitions_domain_by_type/`, `QCL_area.json`, `QCL_element.json`,
`QCL_glossary.json`, `QCL_itemfactor.json` and `QCL_year.json`. The other five answers were
read and are not in the repository. The code lists beside them are
`tests/fixtures/get_code_list/area_QCL.json`, `item_QCL.json` and `element_QCL.json` there.

### The language translates the definitions' headers and keeps their places

`fr/definitions/types/<type>` and `es/definitions/types/<type>` answered each of the 13 types,
`fr/definitions/domain/QCL/<type>` each of QCL's ten, and `es/definitions/domain/QCL/<type>`
`glossary`, `itemfactor` and `year`. Each answer has the columns of the English one, in the same
number and order, under translated headers: `Symbole` and `Símbolo` for `Flag`, `Code Produit`
and `Código del producto` for `Item Code`, `Coefficient` and `Coeficiente` for `Factor`. The
French `Description` alone reads as in English, and no Spanish header does. The codes, the
flags, the factors and the years of each column are those of the English column at its place.
The answers' `metadata` holds no `dsd`, so nothing in them describes a column but its header.

A header's words do not tell its column. `area` prints a year's header in the wrong language and
with the wrong meaning in both. Its places keep the English order, the start years sixth and the
end years seventh:

| English | French | Spanish |
| --- | --- | --- |
| `Start Year` | `Année de début`, "start year" | `Année de fin`, French for "end year" |
| `End Year` | `Año de inicio`, Spanish for "start year" | `Año final`, "end year" |

The number of rows differs by language in one type: `unit` holds 68 in French and in Spanish and
65 in English. Its names are translated, such as `tonnes` for `t`, as are the abbreviations.
Every other answer has as many rows as its English one, but many stand in another order:
`purpose` in Spanish in that of its translated names.

The list of a dataset's types keeps its keys, as the list of all types does:
`fr/definitions/domain/QCL` answered the ten types under `code`, `label`, `id` and
`subdimension_id`, the labels alone in French. Neither list was asked in Spanish, nor were QCL's
other seven types, and no other dataset was asked in either language.

Probe: 2026-12-25, `get_definitions_by_type`, 26 requests, `get_definitions_domain_by_type`, 13,
and `get_definitions_domain`, one; samples `tests/fixtures/get_definitions_domain/QCL_fr.json`,
and the files that end in `_fr` or `_es` under `tests/fixtures/get_definitions_by_type/` and
`tests/fixtures/get_definitions_domain_by_type/`. The other 19 answers were read and are not in
the repository.

### A dataset's metadata is a numbered list of texts

`metadata/QCL` and `metadata/FS` each answered 60 entries in 20 groups, numbered `1` to `20`,
with the same numbers, labels and order in both. An entry prints `domain_code`,
`metadata_group_code`, `metadata_group_label`, `metadata_code` (`1.0` to `20.0`),
`metadata_label`, `metadata_text` and `ord`, a JSON number that rises from entry to entry.
The entries `19.0`, "Recommended uses and limitations", and `20.0`, "Comment", had no key
`metadata_text` in either. The document describes the answer as a bare object.

Some texts hold HTML, links (`<a href=…>`) and line breaks (`<br>`). The quotes of most links
are printed with a backslash before them, `<a href=\"https://…\">`, as a part of the text. The
entries `4.1`, "Metadata last posted", and `4.2`, "Metadata last update", print a day in
another form than `groupsanddomains` does. QCL's was `15/12/2025` in both, where
`groupsanddomains` answered the `date_update` `2025-12-31` on 2026-10-29. FS's was
`21/07/2026` in both, the day of its `date_update` there.

In French, `metadata/QCL` answered the same 60 entries under the same English keys, where a
data row's headers are translated. The labels were translated. 56 of the 58 texts were the
English ones: the title `1.0` and the link `2.2` alone differed. An unknown dataset,
`metadata/XXX`, answered HTTP 200 with an empty `data`. No other dataset was asked, nor `es`
or `datasource`.

Probe: 2026-12-25, `get_metadata`, four requests; samples
`tests/fixtures/get_metadata/QCL.json`, `tests/fixtures/get_metadata/FS.json`,
`tests/fixtures/get_metadata/QCL_fr.json` and
`tests/fixtures/get_metadata/XXX_unknown_domain.json`.

## Access

### A login that is refused

`auth_login` refuses the credentials with HTTP 400 and the JSON body of Amazon Cognito,
whose `__type` is `UserNotFoundException` for a user that does not exist and
`NotAuthorizedException` for a wrong password, with the message "Incorrect username or
password.".

Probe: 2026-10-29, `auth_login` with a made-up user, and 2026-12-03 with the account's user
name and a made-up password; samples `tests/fixtures/auth_login/user_not_found.json` and
`tests/fixtures/auth_login/wrong_password.json`.

### The portal's guest token

The developer portal reads the API with a guest token from `GET /api/v1/auth/guest`, a
path the OpenAPI document does not name, which refuses a plain client with HTTP 403; the
document's way in is the account's login, `auth_login`.

Probe: 2026-10-29, `GET https://faostatservices.fao.org/api/v1/auth/guest` without a
token, as a plain client; the request kept no answer.

## The bulk downloads

### The catalogue and its files are open

The bulk host, which the OpenAPI document does not name, serves its catalogue,
`production/datasets_E.json`, and the ZIPs that its `FileLocation` names to a client
without the account. The catalogue listed 69 datasets, each code a domain that
`get_groupsanddomains` lists, every one a `zip` of `csv`, its `DateUpdate` a time without
a zone (`2026-10-02T00:00:00` for RL) and its `FileSize` text in kilobytes (`2902KB`).
Its `Topic` was `null` for 12 datasets and its `DatasetDescription` for 3. The ZIPs ran
from `12KB`, MDDW's, to `410792KB`, TM's, with TCL's `267104KB`, QCL's `33127KB` and
RL's `2902KB`; on 2026-11-25 MDDW's, still the smallest, printed `19KB` after its
release of 2026-11-23, and TM's was still the largest.

Probe: 2026-10-29 and 2026-11-25, `GET production/datasets_E.json` without the account,
and `get_groupsanddomains` on 2026-10-29; samples `tests/fixtures/datasets_e/all.json`,
`tests/fixtures/get_groupsanddomains/all.json` and `docs/upstream/bulk/datasets_E.json`
as the capture of 2026-11-25 wrote it.

### The API lists every ZIP of a dataset, and the catalogue one

`bulkdownloads/QCL/` answered eight files, each a ZIP under
`https://bulks-faostat.fao.org/production/`, by their `Type`:

- `All` (`All Data`) and `AllNorm` (`All Data Normalized`), one each.
- `Group` (`All Area Groups`), one.
- `Region`, five: `Africa`, `Americas`, `Asia`, `Europe` and `Oceania`.

The catalogue names the `AllNorm` file alone, with the same URL and the same size, `33127KB`
there and a `FileSize` of `33127` with the `FileSizeUnit` `KB` here. The other seven stand in
none of its rows, nor does a file's `CreatedDate`, a time without a zone: QCL's run from
`2025-12-23 17:22:07.38` to `2025-12-23 18:19:28.97`, before the `DateUpdate` of
`2025-12-31T00:00:00` that the catalogue prints. The list in turn prints no last update and no
count of rows.

A row holds `DomainCode`, `Source`, `FileName`, `FileContent`, `CreatedDate`, `FileSize`,
`FileSizeUnit`, `Type` and `URL`, where the document names `code`, `content`, `date`,
`filename` and `label`. An unknown dataset, `bulkdownloads/XXX/`, answered HTTP 200 with an
empty `data`. Neither request carried the query's `domain_code`, which the document requires.
QCL's answer came from CloudFront's cache, which had held it since 2026-12-01, so a list can be
weeks older than its request. No other dataset was asked, neither `fr` nor `es`, and none of
the seven files was requested.

Probe: 2026-12-25, `get_bulkdownloads`, two requests; samples
`tests/fixtures/get_bulkdownloads/QCL.json` and
`tests/fixtures/get_bulkdownloads/XXX_unknown_domain.json`, and the catalogue of 2026-10-29 in
`tests/fixtures/datasets_e/all.json`.

### A ZIP holds one normalized table and its code lists

A dataset's ZIP holds one table whose name ends in `_E_All_Data_(Normalized).csv` and
small code lists beside it, RL's `_AreaCodes.csv`, `_Elements.csv`, `_Flags.csv` and
`_ItemCodes.csv`, MDDW's `_Elements.csv`, `_Flags.csv`, `_Indicators.csv` and
`_Surveys.csv`, and TCLI's `_AreaCodes.csv`, `_Flags.csv`, `_Indicators.csv` and
`_ItemCodes.csv`. The table and the lists are UTF-8 without a byte order mark, and their
lines end in CRLF.

A list is written in another way than its table:

- The table quotes its cells, its header apart, and the lists quote none. Where the table
  prints a comma in a name, the list prints a semicolon: `China, mainland` is
  `China; mainland` in TCLI's `_AreaCodes.csv`. Each row of TCLI's four lists and of MDDW's
  has as many cells as its header.
- Some headers open with a space: each one of MDDW's lists (` Survey Code`), and the second
  of TCLI's `_Flags.csv` (`Flag, Description`).
- The M49 and the CPC code have other headers: `M49 Code` in `_AreaCodes.csv` and `CPC Code`
  in `_ItemCodes.csv`, where the table prints `Area Code (M49)` and `Item Code (CPC)`. Both
  print them with the leading apostrophe.
- A list can hold more than the table: TCLI's names 249 areas and its table 186.

Probe: 2026-10-29, the ZIPs that the catalogue's `FileLocation` names for RL and MDDW, of
which RL's lists were not read, and 2026-12-03 TCLI's, its table and lists read whole; samples
`tests/fixtures/files/bulk-csv/MDDW.zip`, whole,
`tests/fixtures/files/bulk-csv/RL_first_rows.zip`, RL's table cut to its first rows, and
`tests/fixtures/files/bulk-csv/TCLI_first_rows.zip`, TCLI's table cut likewise with its four
lists whole, each with its URL, bytes and sha256 in `tests/fixtures/files/README.md`, and the
copies of MDDW's and TCLI's under `tests/fixtures/files/bulk-codes/`, the samples of the
lists.

### The tables' columns are the dataset's own

A ZIP's normalized table prints the dataset's own columns: RL's header is `Area Code`,
`Area Code (M49)`, `Area`, `Item Code`, `Item`, `Element Code`, `Element`, `Year Code`,
`Year`, `Unit`, `Value`, `Flag` and `Note`, its M49 code printed with a leading apostrophe
(`'004`) and its `Value` with six decimals, and MDDW's prints no area, item or year.
RL's `Value` was empty for its 85 values flagged `L`, "Missing value", and its `Note`
empty on every row. TCLI's prints `Item Code (CPC)`, which the OpenAPI document's
`DataResponse` names, after `Item Code`, with a leading apostrophe (`'01341`), and
`Indicator Code` and `Indicator` in place of the element's columns.

Probe: 2026-10-29, `GET production/datasets_E.json` and the ZIPs its `FileLocation` names
for RL and MDDW, RL's whole table read at the recording, and 2026-12-03 TCLI's ZIP; samples
`tests/fixtures/files/bulk-csv/RL_first_rows.zip` and
`tests/fixtures/files/bulk-csv/TCLI_first_rows.zip`, each table cut to its first 20 rows,
and `tests/fixtures/files/bulk-csv/MDDW.zip`.

### `FileRows` and `FileSize` move without a new release

The catalogue's `FileRows` is its own count of a table's rows, which changes while the
dataset's `DateUpdate` and `FileSize` stay as they were, and its `FileSize` moves while
the other two stay. On 2026-10-29 it counted RL's
table, 421,850 rows, but not MDDW's: it printed 2,035 where the table held 1,223 rows. On
2026-11-20 it printed 1,223 for MDDW, and the `FileRows` of eight datasets, CB, EA, FBS,
FO, HCES, MDDW, SCL and SUA, had changed with their `DateUpdate` and `FileSize` unchanged
(FBS from 5,878,736 to 4,820,497). On 2026-11-25 FBSH's `FileSize` had moved from
`70769KB` to `70486KB` with its `DateUpdate` and `FileRows` unchanged. Only RL's and
MDDW's tables were read.

Probe: 2026-10-29, 2026-11-20 and 2026-11-25, `GET production/datasets_E.json`, and
MDDW's ZIP on 2026-10-29; samples `tests/fixtures/datasets_e/all.json`,
`docs/upstream/bulk/datasets_E.json` as the capture of 2026-11-25 wrote it, the capture
of 2026-11-20 in
[3df2999](https://github.com/xippios/sdk-faostat/commit/3df299939b1b7a91facd3474725fd4ac879caec6),
and `tests/fixtures/files/bulk-csv/MDDW.zip`.
