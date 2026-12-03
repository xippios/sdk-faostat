# Layout

The files that every source of the family holds are laid out once, in the tree of
sdk-template's README,
[What gets generated](https://github.com/xippios/sdk-template/blob/main/README.md#what-gets-generated).
This file holds what `xippios-faostat` adds to that tree, a module, a task file, a
script or a test of its own, each with what it holds, and the change that adds one updates it.

The import path is `xippios.faostat` (sdk-core ADR-0006); `src/xippios/` is a
namespace package.
Where the API's operation ids repeat across its services, `api/` keeps one module per service
instead, named after the service, and this file says so (conventions §2).

```
src/xippios/faostat/
  _client.py       also LoginAuth, the account's login on core's RenewingBearerAuth with
                   USERNAME_ENV and PASSWORD_ENV, the refusals classify maps,
                   CREDENTIAL_REFUSALS, FILTER_REFUSAL, UNKNOWN_DOMAIN and the empty
                   HTTP 500 of the structure and the code lists, and CACHE_LIFETIMES,
                   a day for those two and five minutes for the rest
  api/             one module per operation of the OpenAPI document, named after its
                   operationId in snake case: auth_login, get_code_list (getCodeList),
                   get_data, which also holds get_data_no_records, the same request with
                   no_records=true, get_dimensions and get_groupsanddomains; and datasets_e,
                   the bulk downloads' catalogue on bulks-faostat.fao.org, named from its path
  parse/bulk_csv.py  parse_bulk_csv, a bulk ZIP's normalized table read row by row, and
                   parse_bulk_codes, the code lists beside it, each a generator
  tasks.py         also the check of get_data's, get_series's and count_data's filters
                   against the dataset's structure and code lists, one rule in every
                   dataset; count_data, the rows of a query counted by no_records, after
                   the structure; get_data's refusal of a paging that names no page;
                   get_series, which composes get_data, one request with a year list
                   or FS's year3 codes, after the dataset's structure and its year3 list,
                   list_dimensions and list_codes, any dataset's structure and codes,
                   which read the list of domains and the structure after an empty
                   HTTP 500, and list_bulk_datasets and download_dataset over the bulk
                   catalogue
  params.py        also DIMENSIONS and DOMAINS, the axes of the fifteen tables, and table,
                   each table's declaration, which core's check reads; the package holds
                   no errors.py and no enums.py, since it refuses with core's errors and no
                   table makes an enum
  reference/       fifteen code tables, <dimension>_<domain>.json: the dimensions area,
                   element and item of QCL, TCL, FBS, PP and RL
tests/
  fixtures/        recorded exchanges, one directory per wrapper or task: auth_login,
                   datasets_e, download_dataset, get_code_list, get_data,
                   get_dimensions and get_groupsanddomains
  fixtures/files/bulk-csv/  MDDW's whole ZIP, RL's table cut to 20 rows, and TCLI's cut
                   likewise beside its four code lists
  test_api.py      the endpoint wrappers on their recordings: get_code_list,
                   get_dimensions and datasets_e
  test_client.py   the login and classify on the recorded exchanges
  test_parse.py    parse_bulk_csv and parse_bulk_codes on the samples under
                   tests/fixtures/files/bulk-csv/
  test_filters.py  get_data and get_series by any dimension's id in filters, null_values,
                   the rows of a French answer read by metadata.dsd, get_series on FS by
                   its year3 codes and its refusals, list_domains by section and lang, and
                   Section against the OpenAPI document
  test_codes.py    the check of a call's codes, years, dimensions and coding systems in
                   any dataset: each refusal before the data and after an answer without
                   rows, a code that only the live list holds, the four systems, the
                   names of an answer without rows and the bound of twelve requests
  test_count.py    count_data on the recorded small and large counts, the structure read
                   first, a count of none checked as an answer without rows, and its
                   refusals before the count
  test_rows.py     get_data's rows of each recorded shape, read as printed, through the
                   task where it sends the recorded query and through the client where it
                   does not, and the rows of get_data and get_series kept where the read of
                   the release date fails
  test_structure.py  list_dimensions and list_codes on their recordings, each path after
                   an empty HTTP 500 with the requests it sends, and Lang against the
                   OpenAPI document
  test_refresh_reference.py  the reference script's declaration on the recorded code
                   lists, the logins it names among core's count, and the committed tables
                   and provenance rows against each other
  test_refresh_upstream.py   the snapshot script's declaration and hooks, offline: its
                   pages, the keyed samples, the attribution and vocabulary, the fields
                   of the document's info, the terms page's converter, the pages' notes,
                   the ReDoc page's check against the document in sections and the form
                   in which --check compares a sample; and that no docstring or comment
                   of src/, tests/ or scripts/, and no line of README.md or CLAUDE.md,
                   dates an observation or states a size of upstream's, which
                   OBSERVED.md holds
docs/
  upstream/        also OBSERVED.md, the notes by hand on what FAOSTAT does but never
                   documents; openapi/, the OpenAPI document; pages/, the terms of use in
                   Markdown; bulk/, the bulk catalogue; samples/, four answers of the API
```
