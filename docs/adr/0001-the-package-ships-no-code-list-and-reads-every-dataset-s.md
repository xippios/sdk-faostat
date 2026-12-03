# ADR-0001: The package ships no code list and reads every dataset's codes live

Status: Accepted · Date: 2026-12-03 · Decided by https://github.com/xippios/sdk-faostat/issues/93

## Context

Up to 0.3.0 the package shipped fifteen code tables under `src/xippios/faostat/reference/`,
`getCodeList`'s answers for the dimensions `area`, `element` and `item` of five of FAOSTAT's
69 datasets, QCL, TCL, FBS, PP and RL (https://github.com/xippios/sdk-faostat/pull/4).
`list_areas`, `list_elements` and `list_items` answered from them without a request, and
`get_data` refused a code that a table lacked. `scripts/refresh_reference.py` fetched them
again before a release, and the nightly live run compared each table with the list FAOSTAT
served that night (sdk-core ADR-0055).

0.4.0 reads the codes of every dataset live. `list_codes` lists the codes of any dimension of
any dataset through `getCodeList`, kept by the client's cache for a day
(https://github.com/xippios/sdk-faostat/issues/20), and `get_data`, `get_series` and
`count_data` check a call's codes against those lists in all 69 datasets, the five included
(https://github.com/xippios/sdk-faostat/issues/25). The tables then served nothing that the
live lists do not, and they were a second way to answer the same question for five datasets
out of 69. A table is as old as its last refresh, so a code that FAO added since was missing
from it until the next release.

## Decision

1. **No code list ships with the package.** The fifteen tables, `params.py`, which read them,
   `scripts/refresh_reference.py` with its tests, and the nightly comparison in
   `tests/test_live.py` leave. The repository answers sdk-template's question
   `has_reference_data` with `false`, so no template update brings the scaffold back.
2. **`list_codes` takes the place of the three tasks.** `list_areas`, `list_elements` and
   `list_items` and their MCP tools leave without an alias: a caller asks
   `list_codes(domain_code, "area")`, `"element"` or `"item"`, which answers for any dataset
   and in English, French or Spanish. The removal is a breaking change of 0.4.0, which the
   changelog names with its replacement (https://github.com/xippios/sdk-core/issues/657).
3. **A code is checked against the dataset's live list.** The check that `get_data`,
   `get_series` and `count_data` make stays as 0.4.0 wrote it, one rule in every dataset,
   and reads no packaged copy.

## Consequences

- A look-up of codes needs the FAO account and one request to `getCodeList`, the first time
  a process asks for a list in a day; the data needs the account already.
- The MCP server serves seven tools where ten would stand, and an agent finds the codes of
  every dataset by one of them.
- No refresh of the tables precedes a release, and the nightly live run sends fifteen
  requests fewer.
- A list that the package would ship again, one that no endpoint serves among them, needs the
  answer `has_reference_data: true` back and a record that supersedes this one.
