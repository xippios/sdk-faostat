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
The package holds no `errors.py`, since it refuses with core's errors, and none of the
reference scaffold, `params.py`, `enums.py`, `reference/` and `scripts/refresh_reference.py`,
since it ships no code list (ADR-0001).

```
src/xippios/faostat/
  _client.py       also LoginAuth, the account's login on core's RenewingBearerAuth with
                   USERNAME_ENV and PASSWORD_ENV, the refusals classify maps,
                   CREDENTIAL_REFUSALS, FILTER_REFUSAL, UNKNOWN_DOMAIN and the empty
                   HTTP 500 of the structure, the code lists and the definitions of a type,
                   refused_empty, which tells the error of such a 500 from core's of a 404,
                   and CACHE_LIFETIMES, a day for the structure and the code lists and five
                   minutes for the rest
  api/             one module per operation of the OpenAPI document, named after its
                   operationId in snake case: auth_login, get_bulkdownloads, get_code_list
                   (getCodeList), get_data, which also holds get_data_no_records, the same
                   request with no_records=true, the four definitions,
                   get_definitions_types, get_definitions_by_type, get_definitions_domain and
                   get_definitions_domain_by_type, get_dimensions, get_groupsanddomains,
                   get_metadata and get_updates, which no task calls; and datasets_e, the
                   bulk downloads' catalogue on bulks-faostat.fao.org, named from its path
  parse/bulk_csv.py  parse_bulk_csv, a bulk ZIP's normalized table read row by row, a
                   generator, and the readers of the archive and its members
  parse/bulk_codes.py  parse_bulk_codes, the code lists beside the table, the file kind
                   bulk-codes, read row by row through bulk_csv's readers, a generator
  tasks.py         also the check of get_data's, get_series's and count_data's filters
                   against the dataset's structure and code lists, one rule in every
                   dataset; count_data, the rows of a query counted by no_records, after
                   the structure; get_data's refusal of a paging that names no page,
                   either number below 1 or a page without its size;
                   get_series, which composes get_data, one request with a year list
                   or FS's year3 codes, after the dataset's structure and its year3 list,
                   list_dimensions and list_codes, any dataset's structure and codes,
                   which read the list of domains and the structure after an empty
                   HTTP 500, to tell what FAOSTAT lacks from a failure of its own,
                   list_definition_types and list_definitions, each over two
                   operations, all data's and, with domain_code, one dataset's, which read
                   the list of types and the list of domains after an empty HTTP 500 or an
                   empty list, get_metadata, one dataset's metadata, list_bulk_datasets and
                   download_dataset over the bulk catalogue, and list_bulk_downloads, the
                   bulk files of one dataset, which reads the list of domains after an empty
                   list, as get_metadata does
tests/
  conftest.py      also logged_in, the recorded login mounted and the process's token
                   forgotten around a test, which a module asks for by its pytestmark;
                   test_client.py mounts its logins itself
  fixtures/        recorded exchanges, one directory per wrapper or task: auth_login,
                   datasets_e, download_dataset, get_bulkdownloads, get_code_list,
                   get_data, get_definitions_by_type, get_definitions_domain,
                   get_definitions_domain_by_type, get_definitions_types, get_dimensions,
                   get_groupsanddomains, get_metadata and get_updates
  fixtures/files/bulk-csv/  MDDW's whole ZIP, RL's table cut to 20 rows, and TCLI's cut
                   likewise beside its four code lists, the samples of the table
  fixtures/files/bulk-codes/  copies of MDDW's and TCLI's ZIPs, byte for byte, the
                   samples of the code lists, since one ZIP holds both file kinds
  test_api.py      the endpoint wrappers on their recordings: get_code_list,
                   get_dimensions, get_updates, its rows against the OpenAPI document,
                   get_bulkdownloads, the four definitions, get_metadata and datasets_e; and
                   that the operations that repeat a wrapped one have no wrapper and are
                   named where they are left out
  test_client.py   the login and classify on the recorded exchanges
  test_parse.py    parse_bulk_csv and parse_bulk_codes, each on the samples of its file
                   kind under tests/fixtures/files/, the copies against their originals,
                   and one parser per module of parse/
  test_tasks.py    what holds for several tasks at once: the tools served and those with
                   offset, the arguments' names and order, the refusals before a request and
                   the tools that they name, no trace of a packaged code list, and no task
                   over get_updates
  test_data.py     get_data on its recordings: the rows and their columns, meta with its
                   vintage and the older of its two reads' times, a page, the refusals, the
                   tool and the route
  test_series.py   get_series on QCL's recorded years: the years sent, since and until, the
                   codes checked as get_data checks them, and the tool
  test_domains.py  list_domains, its search, its dates and its tool
  test_bulk.py     list_bulk_datasets and download_dataset on the recorded catalogue and
                   MDDW's recorded ZIP, sent without the account, and that no adapter serves
                   the download; list_bulk_downloads on QCL's recorded files, beside the
                   catalogue's one, and its refusal of an unknown dataset
  test_filters.py  get_data and get_series by any dimension's id in filters, null_values,
                   the rows of a French answer read by metadata.dsd, get_series on FS by
                   its year3 codes and its refusals, list_domains by section and lang, and
                   Section against the OpenAPI document
  test_codes.py    the check of a call's codes, years, dimensions and coding systems in
                   any dataset: each refusal before the data and after an answer without
                   rows, a structure that FAOSTAT refuses, a dataset with a slash, a code
                   that only the live list holds, the four systems, the names of an answer
                   without rows and the bound of twelve requests
  test_count.py    count_data on the recorded small and large counts, the structure read
                   first, a count of none checked as an answer without rows, and its
                   refusals before the count
  test_rows.py     get_data's rows of each recorded shape, read as printed, through the
                   task where it sends the recorded query and through the client where it
                   does not, and the rows of get_data and get_series kept where the read of
                   the release date fails
  test_structure.py  list_dimensions and list_codes on their recordings and as tools, full
                   on the seven structures recorded with it, each path after an empty HTTP
                   500 with the requests it sends, a 404 left to core, Lang against the
                   OpenAPI document and every task that takes it, and the parameters that
                   the README's Scope leaves out
  test_definitions.py  list_definition_types and list_definitions on their recordings: the
                   columns of each type, a dataset's own types, search, the French and
                   Spanish rows read by their columns' places beside their English twins,
                   each refusal with the requests it sends, the tools, a cut answer
                   continued from the cache and the route
  test_metadata.py  get_metadata on its recordings: every entry as printed, the French
                   labels under the same keys, its refusal of an unknown dataset, the tool, a
                   cut answer continued from the cache and the route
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
