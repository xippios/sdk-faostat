"""Task functions, the public API: the adapters serve ``__all__`` (conventions §2).

``/add-endpoint`` adds them.

``get_data`` sends one ``get_data`` request (``api.get_data``) for a domain and the codes
given and returns the answer's rows; every request of the package to the API carries the
FAO account's bearer token, ``_client.LoginAuth``'s. It filters by ``area``, ``item``,
``element`` and ``year``, the four that the OpenAPI document names, and by any other
dimension in ``filters``, each under the dimension's id as ``get_dimensions`` names it, the
parameter FAOSTAT filters by, where it ignores the ``List1Codes`` that the structure gives
with ``full`` (``docs/upstream/OBSERVED.md``); an id that ``get_data`` sends itself is
refused. It sends the language given, ``null_values`` as given, false by default, and the
output options the portal sends, fixed (``OUTPUT_OPTIONS``: ``show_codes``, ``show_unit``,
``show_flags`` and ``show_notes`` true, ``output_type`` objects; not in the OpenAPI
document, as ``docs/upstream/OBSERVED.md`` notes), and ``page_size`` and ``page_number``
only when given: the default is one request for every row the query matches. ``page_number``
without ``page_size``, and either of them below 1, are refused before any request, since
FAOSTAT answers ``page_number`` alone, ``page_size=0`` and ``page_number=0`` with every row,
as if unpaged, and ``page_number=-1`` with HTTP 500
(https://github.com/xippios/sdk-faostat/issues/24,
https://github.com/xippios/sdk-faostat/issues/115). In French or
Spanish the rows' headers are translated too, so ``models.DataResponse`` reads them by
their columns' descriptions in ``metadata.dsd``, and a row has the same fields in each
language. Release metadata: the data answer carries no
date, so ``meta.vintage`` is the domain's ``date_update`` as ``get_groupsanddomains``
prints it (``"2025-12-31"``), read in English after the data answer through the cache (one
request per process per five minutes), ``None`` for a domain the list lacks; ``meta.published_at``
stays ``None``, since a date is no release time (conventions §4). ``meta.retrieved_at`` is
the older of the two reads' times, the kept release date's where the cache served it.
Where that read fails, after the client's tries, the rows that came are returned, with
``meta.vintage`` ``None``, ``meta.retrieved_at`` the data's time and a note in
``meta.notes`` that names the error (https://github.com/xippios/sdk-faostat/issues/28).
``meta.total`` is ``None``: the answer counts no rows (sdk-core ADR-0034). The rows are the
dataset's own: a field of ``models.DataRecord`` whose column the dataset does not print is
``None``, and every column no field names stays in its ``columns``
(https://github.com/xippios/sdk-faostat/issues/27).

``get_data`` checks a call's filters against the dataset's own lists, by one rule in each of
FAOSTAT's datasets, since FAOSTAT answers a code it does not know with no rows, as it answers
a query without data (https://github.com/xippios/sdk-faostat/issues/25). A filter of several
codes is checked before the data is asked for, after the dataset's structure, since the rows
of its right codes would hide a wrong one; with one code per filter the rows prove the codes,
so a right call sends nothing more, FA's by ``element`` aside (below), and only an answer
without rows has the list of each filter read (``list_codes``, kept for a day). A code that
its list lacks is ``InvalidRequestError`` naming the closest codes and ``list_codes``, not
core's ``UnknownCode``, whose text speaks of a packaged list; where every code is right, the
answer without rows names each code in ``meta.names`` by its list's label (sdk-core
ADR-0067, decision 2; https://github.com/xippios/sdk-faostat/issues/86), and its
``meta.retrieved_at`` is the oldest of its reads, those lists' among them. A year is a code
of the list ``year``, and a filter by a dimension that the dataset lacks is refused
likewise, naming ``list_dimensions``: FAOSTAT ignores such a filter, as FS ignores ``year``,
so rows can come. The answer's ``metadata.dsd`` names the dimension of each column, and the
structure is read only where it names a filter's dimension nowhere, as FA's names no
``element``, which its rows print, so a right call of FA's by ``element`` reads FA's
structure too, kept for a day.
FAOSTAT filters by FAO's codes whatever ``area_cs`` and ``item_cs`` say, which choose only
the codes the rows print, so the codes are checked as FAO's, and each of the two is refused,
after the structure and before the data, where its dimensions name no such coding system:
``item`` for ``item_cs``, and for ``area_cs`` ``area`` or, in a dataset without it, the
countries' dimensions, ``reporterarea`` and ``partnerarea`` or ``recipientarea``
(https://github.com/xippios/sdk-faostat/issues/26). A
call sends at most twelve requests before the client's retries: the structure, one list for
each dimension it filters, which ``docs/upstream/OBSERVED.md`` counts at eight at most in a
dataset, the data and the release date, a refused list adding the list of domains, which the
release date reads too.

``get_series`` is one ``get_data`` request over a year range, filtered as ``get_data``
filters, an area, an item and an element where the dataset has them: ``since`` and
``until`` become the years ``since..until`` as upstream's comma list, or no year filter
when both are ``None``, which answers every year the domain holds; one without the other
is refused before any request (https://github.com/xippios/sdk-faostat/pull/5; sdk-core
ADR-0028: upstream's own filter, nothing cut on the client). With both, it reads the
dataset's structure first (``list_dimensions``, kept for a day): the years go to ``year``
where the dataset has it, and to ``year3`` where it has that instead, FS, which ignores
``year`` and answers ``year3`` by the codes of its own list alone, one per middle year of
three, ``"20013"`` for ``2001 / 2000-2002``. Those codes come from that list
(``list_codes``, kept for a day), each whose label opens with a year from ``since`` to
``until``; a range that none opens with is refused. A dataset with neither has its
``since`` and ``until`` refused, after its structure is read and before any data is asked
for. It composes ``get_data``'s request and its checks, not the wrapper, as sdk-eurostat's
slices compose theirs (conventions §2), so the filter refusal, ``classify`` and the meta
rules are ``get_data``'s, the refusals of a malformed filter checked before the structure is
read, and the codes checked as ``get_data`` checks them but the years: a range is no list of
codes, so a year that the dataset lacks has no row, and only a range of which its list holds
no year is refused, after an answer without rows. Its ``meta`` is ``get_data``'s,
``meta.request`` the year list or the ``year3`` codes sent plus ``since`` and ``until`` as
given. One data request, so no ceiling in conventions §4's sense; the rows keep upstream's
order, area, item, year ascending in every recorded answer.

``count_data`` sends ``get_data``'s request with ``no_records=true``
(``api.get_data.get_data_no_records``), which FAOSTAT answers with one row, the number of
rows that the query has, printed with a fraction part when it is large
(``docs/upstream/OBSERVED.md``); the task returns it as a whole number in ``data`` and
repeats it in ``meta.total``, upstream's count of the whole query (sdk-core ADR-0034;
https://github.com/xippios/sdk-faostat/issues/24). It takes ``get_data``'s filters and
``null_values``, which decide the rows, and not ``area_cs``, ``item_cs``, the paging or
``lang``, which choose the codes printed, a page and the labels; it sends the output
options that ``get_data`` sends, in English. Its codes are checked by ``get_data``'s rule,
but the structure is read before the count in every call: the count prints no
``metadata.dsd``, so no column shows that a filter's dimension is the dataset's, and
FAOSTAT ignores a filter by a dimension that the dataset lacks, so its count would count rows
that the filter does not hold. A count of 0 is checked as ``get_data``'s answer without rows
is, each filter's list read, a wrong code refused and right ones named in ``meta.names``.
Its ``meta`` is ``get_data``'s, the domain's release date in ``meta.vintage`` and
``no_records`` in ``meta.request``, and a call sends at most twelve requests, as
``get_data``'s does.

Every task of one dataset takes it by FAOSTAT's name for it, ``domain_code``, positional,
``list_codes`` the dimension after it by ``getCodeList``'s ``dimension_id``, and
``download_dataset`` the catalogue's ``dataset_code``; ``list_definitions`` takes the
definitions' ``type`` so, and every other argument is keyword-only, the ``domain_code`` that
narrows the definitions among them (conventions §2; sdk-core ADR-0061, decision 5). The
tasks that send ``domain_code`` in a path, ``get_data``, ``get_series``, ``count_data``,
``list_dimensions``, ``list_codes``, ``list_definition_types``, ``list_definitions``,
``get_metadata`` and ``list_bulk_downloads``, refuse an empty text, ``.`` and ``..`` before
any request, since the request would ask for another path than the operation's
(https://github.com/xippios/sdk-faostat/issues/108), and ``list_definitions`` refuses such a
``type`` likewise. Every refusal before a request says that nothing was sent (conventions
§5).

``list_domains`` answers from ``get_groupsanddomains``, every domain and subgroup with its
group and release dates, in the language given, filtered by ``search`` in Python
(``xippios.core.matches``); ``section`` sends the portal's section (``models.Section``),
whose three lists differ, and nothing without it.

``list_dimensions`` answers a dataset's structure from ``get_dimensions``
(``api.get_dimensions``), and ``list_codes`` the codes of any of its dimensions, or of a
part of one, from ``getCodeList`` (``api.get_code_list``), both in the language given
(``models.Lang``) and kept by the client's cache for a day; ``list_codes`` filters by
``search`` in Python, as ``list_domains`` does, and sends ``show_lists=false`` only where
the caller leaves the lists out. ``list_dimensions`` sends ``full=true`` only where the
caller asks for it, and that answer is kept beside the one without it: it adds the names of
FAOSTAT's procedure and the settings of the portal's form, which no query of this package
takes (https://github.com/xippios/sdk-faostat/issues/114). FAOSTAT answers an unknown
dataset, an unknown dimension and a dimension that the dataset lacks alike, with HTTP 500
and no body, which ``_client.classify`` maps to ``NotFoundError`` without a second try, the
one place that maps it (conventions §6), since each answer recorded so is such a refusal.
The task then reads the
list of domains, whose datasets are its rows but the subgroups, and, for a code list, the
dataset's structure in English, both through the cache, to tell which it refused. A dataset
or a dimension that they lack, one with a slash among them, which is sent quoted as one
segment, is ``NotFoundError`` naming the closest and the task that lists them. One that they
name is right, so the empty HTTP 500 is ``UpstreamError``, a failure of FAOSTAT's, whose text
says that the list names it, as ``list_definitions`` raises it for a type
(https://github.com/xippios/sdk-faostat/issues/144); FAOSTAT was not seen to refuse so what
its lists name. A structure refused after its dataset's code list is judged so too, and its
``UpstreamError`` raised, since no dimension can be told without it. An HTTP 404, which
FAOSTAT was not seen to answer there, is core's ``NotFoundError``, raised as it came, with no
list read. ``meta.vintage`` is ``None``, as neither answer carries a release.

``list_definitions`` answers what the codes, the groups, the units, the flags and the terms
of FAOSTAT stand for, one type at a time, and ``list_definition_types`` the types, each of all
of FAOSTAT's data, or of one dataset with ``domain_code``
(https://github.com/xippios/sdk-faostat/issues/134). Each covers two operations that differ by
the dataset in their paths: ``get_definitions_types`` and ``get_definitions_domain``, and
``get_definitions_by_type`` and ``get_definitions_domain_by_type``; ``meta.endpoint`` names the
one sent. A dataset's list of types is its own: QCL's names types that the list of all data
lacks. FAOSTAT answers a type that the list lacks with HTTP 500 and no body, which
``_client.classify`` maps to ``NotFoundError`` without a second try, and the list of types of
an unknown dataset with an empty list (``docs/upstream/OBSERVED.md``). After such an answer to
a type's definitions, or an empty list, ``list_definitions`` reads the list of types, and with
``domain_code``, where that is empty, the list of domains, each through the cache, to name what
was refused: the type with the closest, or the dataset. A right call sends one request alone. A
dataset or a type that the list names keeps its empty list (sdk-core ADR-0061, decision 6), and
an empty HTTP 500 to such a type is ``UpstreamError``, since the type is right and the failure
FAOSTAT's, as it refuses the history of updates of datasets that it has
(``docs/upstream/OBSERVED.md``). An HTTP 404, which FAOSTAT was not seen to answer there, is
core's ``NotFoundError``, raised as it came, with no list read. ``search`` filters in Python
over every column that a row prints, since each type prints others. In French or Spanish the
headers of a type's definitions are translated, as a data row's are, but no ``metadata.dsd``
describes them, so ``models.definitions_in`` reads a row by the places of its columns, those of
the type's English answer, and a row has the same fields in each language. An answer with other
columns than those, or with a header that reads the same in both languages at another place, or
of a type that was not recorded, stays in ``columns`` whole, under FAOSTAT's headers. The keys
of the list of types are the same in French as in English. ``meta.vintage`` is ``None``, as no
answer carries a release.

``get_metadata`` answers what FAOSTAT says of one dataset as a whole, from ``get_metadata``
(``api.get_metadata``), in the language given and cached for five minutes: the numbered
entries of its metadata in FAOSTAT's order, each text as printed
(https://github.com/xippios/sdk-faostat/issues/135). Two of the entries hold the days on
which the metadata was posted and updated. They date the metadata and no release of the
data, and stay entries, so ``meta.vintage`` is ``None``. FAOSTAT answers an unknown dataset
with an empty list, which the task refuses as ``list_bulk_downloads`` does.

The package ships no code list: ``list_codes`` reads the codes of every dataset live, in
place of the copies of five datasets' area, element and item lists that it carried up to
0.3.0 (ADR-0001). An element list holds the filter codes, and nothing is translated into
the codes the rows print, which ``docs/upstream/OBSERVED.md`` notes as the two element code
systems (sdk-core ADR-0028; https://github.com/xippios/sdk-faostat/pull/3).

``list_bulk_datasets`` answers from the bulk downloads' catalogue, ``datasets_E.json`` on
``bulks-faostat.fao.org`` (``api.datasets_e``), fetched without the account and cached for
five minutes, filtered by ``search`` over ``dataset_code`` and ``dataset_name``
(https://github.com/xippios/sdk-faostat/pull/6); ``meta.endpoint`` is the catalogue's path
``production/datasets_E.json``, ``meta.vintage`` ``None``, since the catalogue carries no
version, and ``meta.total`` ``None``.

``list_bulk_downloads`` answers every bulk file of one dataset from ``get_bulkdownloads``
(``api.get_bulkdownloads``), an operation of the API, sent with the account, in the language
given and cached for five minutes. Of a dataset's files the catalogue names the normalized
ZIP alone; this list adds the other ZIP of all its data, the area groups' and each region's,
and the time that each was created, and it prints no release date, so ``meta.vintage`` is
``None`` (https://github.com/xippios/sdk-faostat/issues/43). FAOSTAT answers an unknown
dataset with an empty list, no error, so the task then reads the list of domains, as
``list_dimensions`` does after its refusal, and raises ``NotFoundError`` for a dataset that
the list lacks; one that it names keeps the empty list (sdk-core ADR-0061, decision 6).

``download_dataset`` is the bulk task, named in ``BULK_TASKS`` and so Python-only: the
adapters skip it, and no tool or route returns a file path (sdk-core ADR-0040, decision
4). It checks ``dest`` by core's ``check_dest``, looks the dataset up in the catalogue
and streams the ZIP its ``FileLocation`` names to the file the caller gives, through
core's ``download`` with ``auth=None``, so the account's token never goes to the bulk host
(conventions §6);
``parse.parse_bulk_csv`` reads the file's table and ``parse.parse_bulk_codes`` its code
lists. Its release metadata is the catalogue's:
``meta.vintage`` the dataset's ``DateUpdate`` as printed (``"2026-10-02T00:00:00"``) and
``meta.published_at`` that time, which the model reads without a zone, as the catalogue
prints it, ``published_at_naive`` set (conventions §4, sdk-core ADR-0041, decision 2). That is a
time, unlike the API's date-only ``date_update``, which ``get_data`` keeps in
``meta.vintage`` alone (conventions §4). ``meta.endpoint`` is the file kind as upstream
names the member it holds, ``All_Data_(Normalized).csv`` (sdk-core ADR-0020, decision
5), ``meta.request`` the dataset's code and the file's URL.
"""

import json
import os
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any, Final, NamedTuple

import httpx
from xippios.core import (
    Answer,
    Downloaded,
    InvalidRequestError,
    NotFoundError,
    Result,
    ResultCap,
    ResultMeta,
    UpstreamError,
    XippiosError,
    check_dest,
    closest,
    matches,
    nearest,
    sync,
    tool_name,
)

from xippios.faostat import api
from xippios.faostat._client import BASE_URL, FILTER_REFUSAL, SOURCE, client, refused_empty
from xippios.faostat.models import (
    BulkDataset,
    BulkDownload,
    CodeItem,
    DataRecord,
    DataResponse,
    Definition,
    DefinitionType,
    DefinitionTypesResponse,
    Dimension,
    Domain,
    Lang,
    MetadataEntry,
    Section,
)
from xippios.faostat.parse.bulk_csv import MEMBER_SUFFIX

NOTHING_SENT: Final = "Nothing was sent."
"""The sentence of every refusal before a request, after its first (conventions §5)."""

__all__ = [
    "count_data",
    "download_dataset",
    "get_data",
    "get_metadata",
    "get_series",
    "list_bulk_datasets",
    "list_bulk_downloads",
    "list_codes",
    "list_definition_types",
    "list_definitions",
    "list_dimensions",
    "list_domains",
]

BULK_TASKS: frozenset[str] = frozenset({"download_dataset"})
"""Tasks the adapters skip (sdk-core ADR-0040, decision 4): ``download_dataset``, which
writes a file and is Python-only. Core's ``tool_functions`` reads it from this module and
leaves its names out, so ``mcp.py``'s ``ToolSet.from_tasks(SOURCE, tasks, ...)`` serves no
tool of it and ``http.py``'s ``router_from_tasks(SOURCE, tool_functions(tasks))`` no route."""

MCP_INSTRUCTIONS: Final = (
    "FAOSTAT via xippios. "
    "Tools are read-only. "
    "Where list tools (faostat_list_*) exist, call them first to find valid values, "
    "then query."
)
"""The server's instructions, which core's ``ToolSet.from_tasks`` reads (conventions §8)."""

MCP_CAPS: Mapping[str, ResultCap] = {
    "get_data": ResultCap(
        max_rows=200,
        note=(
            "rows run area, item, year ascending; pass page_size and page_number, or "
            "narrower filters, to see the rest"
        ),
    ),
    "get_series": ResultCap(
        max_rows=200,
        note=(
            "rows run area, item, year ascending; narrow since and until, or one code per "
            "dimension, to see the rest"
        ),
    ),
    "list_domains": ResultCap(
        paged=True,
        note=(
            "pass search, a part of a domain's code or name or of its group's name "
            "(QCL, crops, production), to see the rest"
        ),
    ),
    "list_codes": ResultCap(
        max_rows=1000,
        paged=True,
        note=(
            "pass search, a part of the code or of the label (231, united, 2001), to see the rest"
        ),
    ),
    "list_dimensions": ResultCap(paged=True),
    "list_definition_types": ResultCap(paged=True),
    "list_definitions": ResultCap(
        max_rows=1000,
        paged=True,
        note=(
            "pass search, a part of any column's text (231, wheat, tonnes), or domain_code for "
            "one dataset's definitions, to see the rest"
        ),
    ),
    "get_metadata": ResultCap(paged=True),
    "list_bulk_datasets": ResultCap(
        max_rows=100,
        paged=True,
        max_bytes=160 * 1024,
        note=(
            "pass search, a part of a dataset's code or name (QCL, trade, prices), to see the rest"
        ),
    ),
    "list_bulk_downloads": ResultCap(paged=True),
}
"""MCP result caps of their own, by task function name (conventions §8, sdk-core ADR-0038).

``get_data`` keeps the family's 200 rows and 64 KB and adds a note naming its paging and
its filters; a row of the recorded answers is served as 380 (QCL) to 407 (PP) bytes of
compact JSON, ``value_number`` among them, so the bytes cut a page at about 160 rows.
``get_series`` keeps the same cap, its note naming ``since`` and ``until`` and one code
per dimension, since it does not page.
``list_domains`` keeps the family's cap too: the 78 rows of its recording fit; the note
names ``search``.

``list_codes`` takes up to 1,000 rows within the family's 64 KB (sdk-core ADR-0038,
decision 4), as sdk-eurostat's ``list_codes`` does, so a list an agent needs whole comes
whole up to the byte bound: QCL's item list as recorded
(``tests/fixtures/get_code_list/item_QCL.json``) holds 338 codes of 76 to 202 bytes each
as compact JSON, 32,872 bytes together, and comes whole. A list past the bound is cut with
the note naming ``search``; ``list_dimensions`` keeps the family's, a dataset having a
handful of dimensions, and so does ``list_definition_types``, whose recorded lists name 13
types and 10. ``list_definitions`` takes ``list_codes``'s cap for the same reason: QCL's 244
areas come whole, and its note names ``domain_code`` too, since a type of all data can hold
thousands of rows (``docs/upstream/OBSERVED.md``). ``get_metadata`` keeps the family's: the
recorded metadata of QCL, 60 entries, comes whole.

``list_bulk_datasets`` takes a cap of its own, 100 rows and 160 KiB (163,840 bytes), so
the whole catalogue, which an agent needs to choose a dataset, comes uncut (sdk-core
ADR-0038): its recording measures 69 datasets and 107,481 bytes as compact JSON, a
dataset 399 to 4,104 bytes, its description the most of it, where the family's 64 KB
would cut it at 39 rows. The note names ``search`` for a catalogue grown past the bound.
``list_bulk_downloads`` keeps the family's, a dataset having a handful of files.

Eight caps are paged, ``ResultCap(paged=True)``, so their tools take ``offset`` and a cut
answer's note names the offset to continue with: the next page runs the task again and
sends nothing new, since ``list_domains``, ``list_definition_types``, ``list_definitions``,
``get_metadata``, ``list_bulk_datasets`` and ``list_bulk_downloads`` read answers that the
client's cache keeps for five minutes, and ``list_codes`` and ``list_dimensions`` answers
that it keeps for a day, each far under its bound of 8 MiB (sdk-core ADR-0047, as amended).
``get_data`` takes none: it pages by FAOSTAT's own ``page_size`` and ``page_number``, which its
note names (https://github.com/xippios/sdk-faostat/issues/32).
``get_series`` takes none either: it takes any number of codes and years, so one answer
has no bound of its own and can pass the cache's 8 MiB, past which a continuation would
send its request again (conventions §8; https://github.com/xippios/sdk-faostat/issues/80).
"""

LANG: Final = Lang.EN.value
"""The language the tasks without ``lang`` ask for, and the one that ``get_data`` reads the
release date in, ``list_codes`` and ``get_series`` a dataset's structure, ``get_series``
its ``year3`` list and ``list_definitions`` the types after a refusal: ``en`` of the OpenAPI
document's ``lang``, ``en``, ``fr`` and ``es``."""

OUTPUT_OPTIONS: Mapping[str, bool | str] = {
    "show_codes": True,
    "show_unit": True,
    "show_flags": True,
    "show_notes": True,
    "output_type": "objects",
}
"""The output options ``get_data`` sends, fixed, those the portal sends, which
``docs/upstream/OBSERVED.md`` notes beside the same 15 columns of an answer without them;
not in the OpenAPI document. ``null_values``, which the portal sends false, is an argument."""

Codes = str | int | Sequence[str | int]
"""One code or several: ``"231"``, ``2020`` or ``["15", "27"]``."""

OWN_ARGUMENTS: Final = (
    "area",
    "item",
    "element",
    "year",
    "area_cs",
    "item_cs",
    "null_values",
    "page_size",
    "page_number",
)
"""The arguments of ``get_data`` that it sends under their own names."""

PATH_ARGUMENTS: Final = ("domain_code", "lang")
"""The arguments of ``get_data`` that it sends in the path, ``/<lang>/data/<domain_code>``."""

COUNT_OPTION: Final = "no_records"
"""The option that ``count_data`` sends ``true`` to ``get_data``'s endpoint, for the number of
rows that the query has in place of the rows (``docs/upstream/OBSERVED.md``)."""

SENT_ITSELF: frozenset[str] = frozenset(
    {*OWN_ARGUMENTS, *PATH_ARGUMENTS, *OUTPUT_OPTIONS, COUNT_OPTION}
)
"""The parameters ``get_data`` sends itself, which no id of ``filters`` may name, in any case:
the dimension's filter would stand beside the argument's, or name an option, ``count_data``'s
``no_records`` among them."""

SERIES_YEARS: Final = ("year", "year3")
"""The dimensions ``get_series`` fills from ``since`` and ``until``, the first that the
dataset's structure names, so that no id of its ``filters`` names them."""
SERIES_ARGUMENTS: Final = (*SERIES_YEARS, "since", "until")
"""What no id of ``get_series``'s ``filters`` names: its years' dimensions and arguments."""
YEAR3: Final = "year3"
"""FS's dimension of periods, which takes the codes of its own list, one per middle year."""
MIDDLE_YEAR: Final = re.compile(r"(\d{4})\b")
"""The year a ``year3`` code's label opens with, its middle year: ``2001 / 2000-2002``."""


def _member[Member: StrEnum](kind: type[Member], value: Member | str, name: str) -> Member:
    """``value`` as a member of ``kind``, ``Lang`` or ``Section``, a plain text taken.

    Raises:
        InvalidRequestError: ``value`` is none of the enum's values, ``lang="de"`` say.
    """
    try:
        return kind(value)
    except ValueError:
        allowed = ", ".join(repr(member.value) for member in kind)
        raise InvalidRequestError(
            f"{name}={value!r} is not one of {allowed}. {NOTHING_SENT}", source=SOURCE
        ) from None


def _joined(codes: Codes | None, name: str) -> str | None:
    """``codes`` as upstream's comma list, ``None`` when not given.

    Several codes are a list, ``["231", "79"]``, for every domain and filter alike: a code
    given as a text with a comma is refused, since a comma-separated text is no argument form
    (conventions §2).

    Raises:
        InvalidRequestError: ``codes`` is empty, a text or a list without a code, or a code
            holds a comma.
    """
    if codes is None:
        return None
    given = [codes] if isinstance(codes, str | int) else list(codes)
    if any("," in str(code) for code in given):
        listed = [part.strip() for code in given for part in str(code).split(",") if part.strip()]
        given = [] if not listed else given  # commas alone: no code, refused below
        if listed:
            raise InvalidRequestError(
                f"{name} takes several codes as a list, {json.dumps(listed)}, not a text with "
                f"commas, {codes!r}. {NOTHING_SENT}",
                source=SOURCE,
            )
    text = ",".join(str(code) for code in given)
    if not text:
        raise InvalidRequestError(
            f"{name} lists no code: give one code or several, or leave {name} out. {NOTHING_SENT}",
            source=SOURCE,
        )
    return text


def _filters(filters: Mapping[str, Codes | None] | None) -> dict[str, str]:
    """``filters`` as sent, each dimension's codes as upstream's comma list, under its id.

    A filter given ``None`` is left out, as an argument left ``None`` is.

    Raises:
        InvalidRequestError: An id is empty or names a parameter that ``get_data`` sends
            itself, or ``count_data`` its ``no_records`` (``SENT_ITSELF``), or its codes are
            none or a text with commas.
    """
    sent: dict[str, str] = {}
    for dimension, codes in (filters or {}).items():
        if not dimension.strip():
            raise InvalidRequestError(
                f"filters names a dimension without an id ({dimension!r}): give a "
                "dimension's id, as list_dimensions lists them (over MCP, the tool "
                f"{tool_name(SOURCE, 'list_dimensions')}). {NOTHING_SENT}",
                source=SOURCE,
            )
        own = dimension.lower()
        if own in SENT_ITSELF:
            if own == COUNT_OPTION:
                sender = (
                    f"count_data (over MCP, the tool {tool_name(SOURCE, 'count_data')}) sends "
                    f"{dimension} itself, and with it a data query answers a count in place of "
                    "the rows"
                )
            else:
                argument = (
                    f", by its argument {own}" if own in {*OWN_ARGUMENTS, *PATH_ARGUMENTS} else ""
                )
                sender = (
                    f"get_data (over MCP, the tool {tool_name(SOURCE, 'get_data')}) sends "
                    f"{dimension} itself{argument}"
                )
            raise InvalidRequestError(
                f"filters[{dimension!r}]: {sender}, so "
                "filters cannot; filters takes the ids of the other dimensions, as "
                f"list_dimensions lists them (over MCP, the tool "
                f"{tool_name(SOURCE, 'list_dimensions')}). {NOTHING_SENT}",
                source=SOURCE,
            )
        joined = _joined(codes, f"filters[{dimension!r}]")
        if joined is not None:
            sent[dimension] = joined
    return sent


PRINTED: Final = frozenset({"code", "label"})
"""The ``type`` of the columns of ``metadata.dsd`` that a dimension prints, its codes and its
labels; the columns of the unit, the value and the flags name a ``dimension_id`` too."""

YEAR: Final = "year"
"""The dimension of single years, whose codes are the years: a refusal names the nearest."""

PERIOD: Final = re.compile(r"(\d{4})(\d{4})")
"""A period's code as the rows print it, ``20002002``, which a ``year3`` label spells
``2000-2002``: a refusal of it names the list's code for that period first."""

CODING_SYSTEMS: Mapping[str, tuple[str, ...]] = {
    "area_cs": ("area", "reporterarea", "partnerarea", "recipientarea"),
    "item_cs": ("item",),
}
"""Each coding-system argument of ``get_data`` and the dimensions whose systems it takes:
``area``, and in a dataset without it its countries' dimensions, whose parts name the systems
that ``area``'s do, TM's ``reporterarea`` and ``partnerarea`` and FA's and EA's
``recipientarea`` (``docs/upstream/OBSERVED.md``)."""

STRUCTURE_ASKED: Final = "Its structure was asked for, and no data was asked for."
"""What a refusal after the structure alone says was sent (conventions §5)."""

LIST_ASKED: Final = "Its structure and that list were asked for, and no data was asked for."
"""What a refusal after the structure and a code list says was sent (conventions §5)."""

CLOSEST: Final = 3
"""The most codes a refusal names as the closest, as core's ``closest`` names them."""


@dataclass
class _Lookup:
    """What one call of ``get_data`` read of its dataset to check its filters.

    The structure in English and the code lists in the call's language, each read once per
    call through the client's cache, which keeps both for a day.

    Attributes:
        domain_code: The dataset's code.
        language: The call's language, the one its lists name the codes in.
        dimensions: The structure, ``None`` until it is read.
        lists: Each code list read, by its dimension's id.
    """

    domain_code: str
    language: Lang
    dimensions: list[Dimension] | None = None
    lists: dict[str, Result[list[CodeItem]]] = field(default_factory=dict)

    async def structure(self) -> list[Dimension]:
        """The dataset's dimensions, as ``list_dimensions`` reads them."""
        if self.dimensions is None:
            self.dimensions = (await list_dimensions_async(self.domain_code)).data
        return self.dimensions

    async def codes(self, dimension: str) -> dict[str, str]:
        """The codes of the dataset's ``dimension`` to their labels, as ``list_codes`` reads them.

        A code listed twice keeps its first label, and a label's runs of white space are
        collapsed, as a refusal shows them (sdk-core ADR-0067, decision 2).
        """
        if dimension not in self.lists:
            self.lists[dimension] = await list_codes_async(
                self.domain_code, dimension, lang=self.language
            )
        labels: dict[str, str] = {}
        for code in self.lists[dimension].data:
            labels.setdefault(code.code, " ".join(code.label.split()))
        return labels


def _printed(answer: DataResponse) -> set[str]:
    """The dimensions whose codes or labels the answer's ``metadata.dsd`` names a column of."""
    return {
        column.dimension_id
        for column in answer.metadata.dsd
        if column.dimension_id and column.type in PRINTED
    }


def _named(pairs: Sequence[tuple[str, str]]) -> str:
    """Codes with their labels in prose, ``2510 (Production Quantity)``, a year once: ``2024``."""
    return ", ".join(code if label == code else f"{code} ({label})" for code, label in pairs)


def _closest_codes(dimension: str, code: str, listed: Mapping[str, str]) -> list[tuple[str, str]]:
    """Up to ``CLOSEST`` codes of ``listed`` close to ``code``, the best first.

    A year by number, core's ``nearest``; a period as the rows print it, ``20002002``, by
    the label that spells it, ``2001 / 2000-2002``, before core's ``closest``, which compares
    the code with the codes and then with the labels.
    """
    if dimension == YEAR and code.isdigit():
        years = {known: label for known, label in listed.items() if known.isdigit()}
        return nearest(int(code), years, n=CLOSEST)
    found: list[tuple[str, str]] = []
    if (period := PERIOD.fullmatch(code)) is not None:
        spelled = f"{period[1]}-{period[2]}"
        found = [(known, label) for known, label in listed.items() if spelled in label]
    found += [pair for pair in closest(code, listed, n=CLOSEST) if pair not in found]
    return found[:CLOSEST]


def _check_dimensions(
    domain_code: str, names: Iterable[str], dimensions: Sequence[Dimension], asked: str
) -> None:
    """Refuse the first of ``names`` that no dimension of the dataset has as its id.

    ``asked`` says what was sent before the refusal. A part's id, ``countries`` say, names
    the dimension that holds it, whose id is the one the data is filtered by.

    Raises:
        InvalidRequestError: Naming the dataset's dimensions, the closest, ``list_dimensions``
            and what was sent.
    """
    ids = [dimension.id for dimension in dimensions]
    for name in names:
        if name in ids:
            continue
        holders = [
            dimension.id
            for dimension in dimensions
            if any(part.id == name for part in dimension.subdimensions)
        ]
        if holders:
            hint = f" {name} is a part of the dimension {holders[0]}, which filters by its id."
        else:
            near = closest(name, {known: known for known in ids}, n=CLOSEST)
            hint = f" Did you mean {_named(near)}?" if near else ""
        named = _listed(ids) if ids else "no dimension"
        raise InvalidRequestError(
            f"{domain_code} has no dimension {name!r} to filter by: its structure names "
            f'{named}.{hint} {asked} list_dimensions("{domain_code}") lists them (over MCP, '
            f"the tool {tool_name(SOURCE, 'list_dimensions')}).",
            source=SOURCE,
        )


def _check_systems(
    domain_code: str, dimensions: Sequence[Dimension], systems: Mapping[str, str | None]
) -> None:
    """Refuse a coding system that the dimensions it serves do not name, after the structure.

    ``systems`` holds ``area_cs`` and ``item_cs`` as given; each takes the systems that the
    parts of its ``CODING_SYSTEMS`` dimensions name in the dataset, ``area_cs`` those of
    ``area`` or of the countries' dimensions, ``item_cs`` those of ``item``.

    Raises:
        InvalidRequestError: The dataset lacks the dimensions, or their parts name no such
            system.
    """
    ids = [found.id for found in dimensions]
    for argument, system in systems.items():
        if system is None:
            continue
        served = [found for found in ids if found in CODING_SYSTEMS[argument]]
        if not served:
            *others, last = CODING_SYSTEMS[argument]
            either = f"{', '.join(others)} or {last}" if others else last
            reason = (
                f"{domain_code} has no dimension {either}, whose codes it would choose: "
                f"its structure names {_listed(ids) if ids else 'no dimension'}."
            )
        else:
            named = list(
                dict.fromkeys(
                    name
                    for found in dimensions
                    if found.id in served
                    for part in found.subdimensions
                    for name in part.coding_systems
                )
            )
            if system in named:
                continue
            near = closest(system, {name: name for name in named}, n=CLOSEST)
            hint = f" Did you mean {_named(near)}?" if near else ""
            names = f"the coding systems {_listed(named)}" if named else "no coding system"
            holder = (
                f"dimension {served[0]} names"
                if len(served) == 1
                else f"dimensions {_listed(served)} name"
            )
            reason = f"{domain_code}'s {holder} {names}.{hint}"
        raise InvalidRequestError(
            f"{argument}={system!r} is no coding system of {domain_code}: {reason} "
            f'{STRUCTURE_ASKED} list_dimensions("{domain_code}") lists each part\'s coding '
            f"systems (over MCP, the tool {tool_name(SOURCE, 'list_dimensions')}).",
            source=SOURCE,
        )


def _check_codes(
    domain_code: str,
    dimension: str,
    codes: Sequence[str],
    listed: Mapping[str, str],
    asked: str,
    *,
    system: tuple[str, str] | None = None,
) -> None:
    """Refuse the first of ``codes`` that the dataset's list of ``dimension`` lacks.

    ``asked`` says what was sent before the refusal, and ``system`` the coding-system
    argument given for the dimension, by its name and its value, whose codes the filter
    does not take.

    Raises:
        InvalidRequestError: Naming the code, the list, the closest codes, ``list_codes``
            and what was sent; not core's ``UnknownCode``, whose text speaks of a packaged
            list.
    """
    for code in codes:
        if code in listed:
            continue
        near = _closest_codes(dimension, code, listed)
        hint = f" Did you mean {_named(near)}?" if near else ""
        if dimension == "element":
            hint += (
                " A filter takes the element codes of this list, which are not the "
                "element_code the rows print."
            )
        if system is not None:
            hint += (
                f" The filter takes FAO's codes: {system[0]}={system[1]!r} chooses only the "
                "codes the rows print."
            )
        raise InvalidRequestError(
            f"{code!r} is not a code of {domain_code}'s {dimension} list.{hint} {asked} "
            f'list_codes("{domain_code}", "{dimension}") lists the codes (over MCP, the tool '
            f"{tool_name(SOURCE, 'list_codes')}).",
            source=SOURCE,
        )


def _check_range(
    domain_code: str, dimension: str, codes: Sequence[str], listed: Mapping[str, str], asked: str
) -> None:
    """Refuse ``get_series``'s years where the dataset's list holds none of them.

    Raises:
        InvalidRequestError: Naming the years the list holds, ``list_codes`` and what was
            sent.
    """
    if any(code in listed for code in codes):
        return
    held = sorted((known for known in listed if known.isdigit()), key=int)
    span = f"from {held[0]} to {held[-1]}" if held else "none"
    raise InvalidRequestError(
        f"{domain_code}'s {dimension} list holds none of the years from {codes[0]} to "
        f'{codes[-1]}: it holds {span}. {asked} list_codes("{domain_code}", "{dimension}") '
        f"lists them (over MCP, the tool {tool_name(SOURCE, 'list_codes')}).",
        source=SOURCE,
    )


class _ReleaseDate(NamedTuple):
    """What ``get_data`` read of a domain's release date, for its ``meta``.

    Attributes:
        vintage: The domain's ``date_update`` as FAOSTAT sent it; ``None`` for a domain the
            list lacks and where the list was not read.
        retrieved_at: The read's time; ``None`` where the list was not read.
        notes: Why the date is missing where the read failed, else none.
    """

    vintage: str | None
    retrieved_at: datetime | None
    notes: list[str]


RELEASE_DATE_UNREAD: Final = "The release date was not read, so meta.vintage is None"
"""The opening of the note of a ``get_data`` whose read of the release date failed."""


async def _release_date(domain_code: str) -> _ReleaseDate:
    """The domain's ``date_update`` as ``get_groupsanddomains`` prints it, and the read's time.

    The text as FAOSTAT sent it, which the wrapper hands beside the parsed answer, since
    the model reads the date into a ``date``; ``None`` for a domain the list lacks. The
    time is the answer's ``retrieved_at``, a kept answer's where the cache served it, so
    that the task can give the older of its two reads (conventions §4). The read comes after
    the data answer, so a refusal of it, after the client's tries, loses no rows: it becomes
    a note naming the error, and the date and its time are ``None``
    (https://github.com/xippios/sdk-faostat/issues/28).
    """
    try:
        answer = await api.get_groupsanddomains.get_groupsanddomains(LANG)
    except XippiosError as exc:
        note = (
            f"{RELEASE_DATE_UNREAD}: {api.get_groupsanddomains.ENDPOINT} raised "
            f"{type(exc).__name__}: {exc}"
        )
        return _ReleaseDate(vintage=None, retrieved_at=None, notes=[note])
    return _ReleaseDate(answer.payload.printed.get(domain_code), answer.retrieved_at, [])


def _checked(
    domain_code: str,
    *,
    area: Codes | None,
    item: Codes | None,
    element: Codes | None,
    year: Codes | None,
    filters: Mapping[str, Codes | None] | None,
) -> tuple[dict[str, str | None], dict[str, str]]:
    """The four filters and ``filters`` as sent, once every check before a request passed.

    Raises:
        InvalidRequestError: A filter is malformed, an id of ``filters`` names a parameter
            that ``get_data`` sends itself, or no filter is given.
    """
    given = {
        "area": _joined(area, "area"),
        "item": _joined(item, "item"),
        "element": _joined(element, "element"),
        "year": _joined(year, "year"),
    }
    others = _filters(filters)
    if all(value is None for value in given.values()) and not others:
        raise InvalidRequestError(
            f'FAOSTAT refuses a data query without a filter ("{FILTER_REFUSAL}"): pass '
            f"area, item, element, year or a dimension's id in filters. {NOTHING_SENT}",
            source=SOURCE,
        )
    return given, others


def _wanted(given: Mapping[str, str | None], others: Mapping[str, str]) -> dict[str, list[str]]:
    """Each filter's codes by its dimension, the four filters' and those of ``filters``.

    Each split from its comma list, since ``_joined`` refuses a code with a comma.
    """
    return {
        name: codes.split(",")
        for name, codes in [*given.items(), *others.items()]
        if codes is not None
    }


def _chosen(systems: Mapping[str, str | None]) -> dict[str, tuple[str, str]]:
    """Each coding system given, by each dimension it serves: ``{"area": ("area_cs", "M49")}``.

    ``area_cs`` serves the countries' dimensions too, as ``CODING_SYSTEMS`` names them.
    """
    return {
        dimension: (argument, value)
        for argument, value in systems.items()
        if value is not None
        for dimension in CODING_SYSTEMS[argument]
    }


async def _check_first(
    lookup: _Lookup,
    wanted: Mapping[str, Sequence[str]],
    systems: Mapping[str, str | None],
    *,
    ranged: str | None = None,
    structure: bool = False,
) -> None:
    """The checks before the data, where ``structure``, several codes or a system ask for them.

    The structure is read, every filter's dimension and each system checked against it, and
    the list of each filter of several codes read and its codes checked. ``ranged`` names the
    dimension whose codes ``get_series`` made of its years, which no list checks here.

    Raises:
        InvalidRequestError: A dimension or a coding system that the dataset lacks, or a
            code that its list lacks.
        NotFoundError: FAOSTAT has no such dataset.
    """
    domain_code = lookup.domain_code
    several = [name for name, codes in wanted.items() if len(codes) > 1 and name != ranged]
    chosen = _chosen(systems)
    if not (structure or several or chosen):
        return
    dimensions = await lookup.structure()
    _check_dimensions(domain_code, wanted, dimensions, STRUCTURE_ASKED)
    _check_systems(domain_code, dimensions, systems)
    for name in several:
        listed = await lookup.codes(name)
        _check_codes(domain_code, name, wanted[name], listed, LIST_ASKED, system=chosen.get(name))


async def _names_of_none(
    lookup: _Lookup,
    wanted: Mapping[str, Sequence[str]],
    systems: Mapping[str, str | None],
    empty: str,
    *,
    ranged: str | None = None,
) -> dict[str, dict[str, str]]:
    """Each filter's codes checked and named after an answer without rows or a count of none.

    Each filter's list is read, and each code named by its label, for ``meta.names``.
    ``empty`` says what FAOSTAT answered, for a refusal to name. The years of ``ranged`` are
    refused only where the list holds none of them.

    Raises:
        InvalidRequestError: A code that its list lacks.
    """
    chosen = _chosen(systems)
    names: dict[str, dict[str, str]] = {}
    for name, codes in wanted.items():
        listed = await lookup.codes(name)
        if name == ranged:
            _check_range(lookup.domain_code, name, codes, listed, empty)
        else:
            _check_codes(lookup.domain_code, name, codes, listed, empty, system=chosen.get(name))
        names[name] = {code: listed[code] for code in codes if code in listed}
    return names


async def _data_meta(
    lookup: _Lookup,
    retrieved_at: datetime,
    request: dict[str, Any],
    names: dict[str, dict[str, str]],
    *,
    total: int | None = None,
) -> ResultMeta:
    """The ``meta`` of an answer of ``get_data``'s endpoint, its rows or its count.

    The release date is read here, after the answer, so its failure loses no answer.
    ``retrieved_at`` is the oldest of the answer's reads: its own, the release date's and,
    where they name its codes, the lists' (conventions §4).
    """
    released = await _release_date(lookup.domain_code)
    reads = [retrieved_at, released.retrieved_at]
    if names:
        reads += [listed.meta.retrieved_at for listed in lookup.lists.values()]
    return ResultMeta(
        source=SOURCE,
        endpoint=api.get_data.ENDPOINT,
        retrieved_at=min(read for read in reads if read is not None),
        published_at=None,
        vintage=released.vintage,
        request=request,
        total=total,
        names=names,
        notes=released.notes,
    )


async def _get_data(
    domain_code: str,
    *,
    language: Lang,
    given: Mapping[str, str | None],
    others: Mapping[str, str],
    area_cs: str | None = None,
    item_cs: str | None = None,
    null_values: bool = False,
    page_size: int | None = None,
    page_number: int | None = None,
    ranged: str | None = None,
) -> Result[list[DataRecord]]:
    """``get_data``'s request with its checks, which ``get_data`` and ``get_series`` share.

    ``given`` holds the four filters as sent and ``others`` the ids of ``filters``, each a
    comma list, since ``_joined`` refuses a code with a comma. Before the data, where a
    filter has several codes or a coding system is given, the structure is read, every
    filter's dimension and each system checked, and each list of a filter of several codes;
    after it, a filter whose dimension ``metadata.dsd`` prints nowhere is checked against
    the structure, and an answer without rows has the list of each filter read, its codes
    checked and named in ``meta.names``. ``ranged`` names the dimension whose codes
    ``get_series`` made of its years: no list checks them before the data, and after an
    answer without rows they are refused only where the list holds none of them.

    Raises:
        InvalidRequestError: A dimension or a coding system that the dataset lacks, or a
            code that its list lacks.
        NotFoundError: FAOSTAT has no such dataset.
    """
    wanted = _wanted(given, others)
    systems = {"area_cs": area_cs, "item_cs": item_cs}
    lookup = _Lookup(domain_code, language)
    await _check_first(lookup, wanted, systems, ranged=ranged)
    sent: dict[str, Any] = {
        **given,
        "area_cs": area_cs,
        "item_cs": item_cs,
        "page_size": page_size,
        "page_number": page_number,
        **OUTPUT_OPTIONS,
        "null_values": null_values,
    }
    answer = await api.get_data.get_data(language.value, domain_code, filters=others, **sent)
    asked = _sent(api.get_data.data_path(language.value, domain_code))
    if lookup.dimensions is None:
        printed = _printed(answer.payload)
        unprinted = [name for name in wanted if name not in printed]
        if unprinted:
            ignored = (
                "FAOSTAT ignores a filter by a dimension that the dataset lacks, so its answer "
                f"to {asked} is withheld."
            )
            _check_dimensions(domain_code, unprinted, await lookup.structure(), ignored)
    names: dict[str, dict[str, str]] = {}
    if not answer.payload.data:
        empty = (
            f"FAOSTAT answered {asked} with no rows, as it answers a code it does not know, "
            "and the list was read next."
        )
        names = await _names_of_none(lookup, wanted, systems, empty, ranged=ranged)
    request = {
        "lang": language.value,
        "domain_code": domain_code,
        **given,
        "filters": dict(others) or None,
        **{name: value for name, value in sent.items() if name not in given},
    }
    meta = await _data_meta(lookup, answer.retrieved_at, request, names)
    return Result(data=answer.payload.data, meta=meta)


def _check_paging(page_size: int | None, page_number: int | None) -> None:
    """Refuse a paging that names no page, before any request.

    FAOSTAT answers ``page_number`` without ``page_size``, ``page_size=0`` and
    ``page_number=0`` with every row of the query, as if neither were sent, and
    ``page_number=-1`` with HTTP 500, which the client would try again
    (``docs/upstream/OBSERVED.md``), so no such call would get the page it names
    (https://github.com/xippios/sdk-faostat/issues/24,
    https://github.com/xippios/sdk-faostat/issues/115). A number below 1 is refused before a
    missing size, whose refusal names the number to send with it.

    Raises:
        InvalidRequestError: ``page_size`` or ``page_number`` is below 1, or ``page_number``
            comes without ``page_size``.
    """
    if page_size is not None and page_size < 1:
        raise InvalidRequestError(
            f"page_size={page_size} holds no row: a page holds one row or more, so give "
            "page_size from 1, or leave page_size and page_number out for every row. "
            f"{NOTHING_SENT}",
            source=SOURCE,
        )
    if page_number is not None and page_number < 1:
        raise InvalidRequestError(
            f"page_number={page_number} names no page: the first page is 1, so give "
            "page_number from 1 with page_size, or leave both out for every row. "
            f"{NOTHING_SENT}",
            source=SOURCE,
        )
    if page_number is not None and page_size is None:
        raise InvalidRequestError(
            f"page_number={page_number} pages nothing without page_size, the rows per page: "
            f"give both, page_size=100 and page_number={page_number} say, or neither, for "
            f"every row. {NOTHING_SENT}",
            source=SOURCE,
        )


async def get_data_async(
    domain_code: str,
    *,
    area: Codes | None = None,
    item: Codes | None = None,
    element: Codes | None = None,
    year: Codes | None = None,
    filters: Mapping[str, Codes | None] | None = None,
    area_cs: str | None = None,
    item_cs: str | None = None,
    null_values: bool = False,
    page_size: int | None = None,
    page_number: int | None = None,
    lang: Lang = Lang.EN,
) -> Result[list[DataRecord]]:
    """Get one FAOSTAT dataset's rows, filtered by any of its dimensions.

    Each row has the dataset's columns. Filter by area, item, element and year, and by
    any other dimension's id in filters (list_dimensions names them); with no filter it
    refuses before any request. Without page_size all matching rows come at once: keep
    filters narrow, or page. Name a country for TM, EA and FT, whose whole years time out
    (HTTP 504). Codes are FAO's whatever area_cs and item_cs print. A filter of several
    codes is checked against its list first, an empty answer after: a wrong code, year,
    dimension or system raises InvalidRequestError naming the closest; else meta.names
    names each code. meta.vintage is the domain's last update, else None with a note. A
    call sends at most twelve requests (structure, code lists, data, release date), each
    tried up to four times, 48 requests at most, a login where the process holds no token,
    and a login and the request again where FAOSTAT refuses with 401 or 403.

    Args:
        domain_code: The domain's code, as ``list_domains`` lists it, e.g. ``"QCL"`` (Crops
            and livestock products), ``"TCL"`` (trade in crops and livestock products),
            ``"FBS"`` (Food Balances, 2010-), ``"PP"`` (Producer Prices) or ``"RL"``
            (Land Use); one FAOSTAT does not have raises ``NotFoundError``, and an empty
            text, ``"."`` or ``".."`` is refused before sending.
        area: One area code or several, FAO's whatever ``area_cs`` says, as
            ``list_codes(domain_code, "area")`` lists them, e.g. ``"231"`` (United States
            of America) or ``["231", "79"]``.
        item: One item code or several, FAO's whatever ``item_cs`` says, as
            ``list_codes(domain_code, "item")`` lists them, e.g. ``"15"`` (Wheat) or
            ``["15", "27"]``.
        element: One element code or several, the filter codes that
            ``list_codes(domain_code, "element")`` lists, e.g. ``"2510"`` (Production
            Quantity in QCL), which answers rows whose ``element_code`` is ``"5510"``
            (Production); ``5510`` as a filter matches nothing and is refused naming
            ``2510``.
        year: One year or several, each one that ``list_codes(domain_code, "year")``
            lists, e.g. ``2020`` or ``[2015, 2016, 2017]``; a year the dataset lacks is
            refused, and ``get_series`` takes a range instead. FS has no ``year``, which is
            refused there: its periods are ``year3``, in ``filters`` or through
            ``get_series``.
        filters: Any other dimension's codes by its id, as ``list_dimensions`` names it,
            one code or several, as ``list_codes`` lists them, e.g. ``{"month": "7001"}``
            (January) for PP, ``{"survey": "024_2024"}`` for MDDW or ``{"reporterarea":
            "231", "partnerarea": "110"}`` for TM; each sent under its id and checked as the
            four filters are, an id that the dataset's structure lacks refused. An id that
            ``get_data`` sends itself (``area``, ``lang``, ``page_size``) is refused before
            sending.
        area_cs: The coding system in which the rows print the area codes, one that the
            dataset's dimension ``area`` names (``"M49"``, ``"FAO"``, ``"ISO2"`` or
            ``"ISO3"`` in QCL), or in a dataset without it its countries' dimensions
            (``reporterarea`` and ``partnerarea`` in TM, ``recipientarea`` in FA and EA,
            ``"CRS"`` too in EA), checked against its structure before the data; another,
            or one in a dataset with none of them, is refused. ``None`` prints FAO's codes
            under ``area_code``; given, the rows print them under a header naming the
            system, kept in ``columns``, and ``area_code`` is ``None``: ``area="231"`` with
            ``area_cs="M49"`` prints ``840`` under ``Area Code (M49)``. The filter takes
            FAO's codes whatever the system, so ``area="840"`` is refused in QCL, whose
            area list lacks it.
        item_cs: The coding system in which the rows print the item codes, one that the
            dataset's dimension ``item`` names, ``"CPC"`` or ``"FAO"`` in QCL, ``"FBS"`` or
            ``"FAO"`` in FBS, checked likewise. ``None`` prints FAO's codes under
            ``item_code``; given, the rows print them under a header naming the system,
            kept in ``columns``, and ``item_code`` is ``None``: ``item="15"`` with
            ``item_cs="CPC"`` prints ``0111`` under ``Item Code (CPC)``.
        null_values: ``True`` adds the rows of which FAOSTAT holds nothing, without a
            unit, a value or flags; ``False``, the default, leaves them out. A row whose
            value is missing comes either way, flagged ``O``, its ``value`` ``None``.
        page_size: Rows per page, e.g. ``100``; with ``page_number``, one page of the
            answer. ``None`` returns every row, and ``count_data`` counts them first. One
            below 1 is refused before sending, since FAOSTAT answers ``0`` with every row.
        page_number: The page to return, from 1, e.g. ``2`` (rows 101 to 200 with
            ``page_size=100``). One below 1, and one without ``page_size``, are refused
            before sending, since FAOSTAT answers ``0``, and a page without its size, with
            every row, and ``-1`` with HTTP 500.
        lang: Language of the labels and the headers: ``"en"`` (the default), ``"fr"`` or
            ``"es"``. The rows are read by their columns' descriptions, so a row has the
            same fields in each.
    """
    _check_dataset(domain_code)
    language = _member(Lang, lang, "lang")
    _check_paging(page_size, page_number)
    given, others = _checked(
        domain_code, area=area, item=item, element=element, year=year, filters=filters
    )
    return await _get_data(
        domain_code,
        language=language,
        given=given,
        others=others,
        area_cs=area_cs,
        item_cs=item_cs,
        null_values=null_values,
        page_size=page_size,
        page_number=page_number,
    )


get_data = sync(get_data_async)


def _series_years(since: int | None, until: int | None) -> list[int] | None:
    """The years ``since`` to ``until``, both included, ``None`` when both are ``None``.

    Raises:
        InvalidRequestError: One of the pair is given without the other, or ``since``
            is after ``until``.
    """
    if since is None and until is None:
        return None
    if since is None or until is None:
        alone = "until" if since is None else "since"
        raise InvalidRequestError(
            "since and until go together: give both, the first and the last year of the "
            "series (since=2015, until=2021), or neither, for every year the domain holds; "
            f"{alone} came alone. {NOTHING_SENT}",
            source=SOURCE,
        )
    if since > until:
        raise InvalidRequestError(
            f"since {since} is after until {until}: since is the first year of the series "
            f"and until the last. {NOTHING_SENT}",
            source=SOURCE,
        )
    return list(range(since, until + 1))


async def _years_dimension(domain_code: str) -> str:
    """The dimension ``get_series`` sends its years under: ``year``, else ``year3``.

    Read from the dataset's structure in English, which the client's cache keeps for a day.

    Raises:
        InvalidRequestError: The dataset has neither, so ``since`` and ``until`` cannot
            filter it.
        NotFoundError: FAOSTAT has no such dataset, as ``list_dimensions`` tells it.
    """
    structure = await list_dimensions_async(domain_code)
    ids = [dimension.id for dimension in structure.data]
    for dimension in SERIES_YEARS:
        if dimension in ids:
            return dimension
    raise InvalidRequestError(
        f"{domain_code} has no dimension year or year3, so since and until cannot filter "
        f"it: its structure names {_listed(ids) if ids else 'no dimension'}. Leave since and "
        "until out and pass the codes of those dimensions in filters, as list_codes lists "
        f"them (over MCP, the tool {tool_name(SOURCE, 'list_codes')}). Its structure was "
        "asked for, and no data was asked for.",
        source=SOURCE,
    )


async def _middle_years(domain_code: str, since: int, until: int) -> list[str]:
    """The codes of the dataset's ``year3`` list whose label opens with a year of the range.

    Oldest first, ``["20013", "20023"]`` for 2001 to 2002 in FS. Read in English, from the
    list that the client's cache keeps for a day.

    Raises:
        InvalidRequestError: No label of the list opens with a year of the range.
    """
    listed = (await list_codes_async(domain_code, YEAR3)).data
    middle = {
        code.code: int(opened[1]) for code in listed if (opened := MIDDLE_YEAR.match(code.label))
    }
    chosen = sorted((year, code) for code, year in middle.items() if since <= year <= until)
    if chosen:
        return [code for _, code in chosen]
    held = sorted(middle.values())
    span = f"from {held[0]} to {held[-1]}" if held else "none"
    raise InvalidRequestError(
        f"{domain_code}'s year3 list has no period whose middle year is from {since} to "
        f"{until}: its periods are named by their middle years, {span} "
        f'(list_codes("{domain_code}", "year3"), over MCP the tool '
        f"{tool_name(SOURCE, 'list_codes')}). Its structure and that list were asked for, "
        "and no data was asked for.",
        source=SOURCE,
    )


async def get_series_async(
    domain_code: str,
    *,
    area: Codes | None = None,
    item: Codes | None = None,
    element: Codes | None = None,
    filters: Mapping[str, Codes | None] | None = None,
    since: int | None = None,
    until: int | None = None,
    lang: Lang = Lang.EN,
) -> Result[list[DataRecord]]:
    """Get a FAOSTAT dataset's yearly series over a year range, filtered as get_data filters.

    One get_data request with the years since to until as its filter: year, or for FS,
    which has year3, the codes of its year3 list whose middle year is in the range. With
    since and until it reads the dataset's structure first, and FS's year3 list, each kept
    for a day; a dataset with neither year nor year3 refuses them. Without either, every
    year comes. Give both or neither: one alone, or since after until, is refused before
    any request. Rows keep upstream's order, area, item, year ascending. Codes are checked
    and meta is built as get_data does, with since and until in meta.request; a range
    without a year of the dataset is refused. A call sends at most twelve requests
    (structure, year3 list, code lists, data, release date), each tried up to four times,
    48 requests at most, a login where the process holds no token, and a login and the
    request again where FAOSTAT refuses with 401 or 403.

    Args:
        domain_code: The domain's code, as ``list_domains`` lists it, e.g. ``"QCL"`` (Crops
            and livestock products), ``"PP"`` (Producer Prices) or ``"FS"`` (Suite of Food
            Security Indicators); one FAOSTAT does not have raises ``NotFoundError``, and an
            empty text, ``"."`` or ``".."`` is refused before sending.
        area: The area's code, FAO's, as ``list_codes(domain_code, "area")`` lists it,
            e.g. ``"231"`` (United States of America), or several, ``["231", "79"]``;
            ``None`` where the dataset has no area or every area is wanted.
        item: The item's code, as ``list_codes(domain_code, "item")`` lists it, e.g.
            ``"15"`` (Wheat), or several, ``["15", "56"]``; ``None`` likewise.
        element: The element's filter code, as ``list_codes(domain_code, "element")``
            lists it, e.g. ``"2510"`` (Production Quantity in QCL), which answers rows whose
            ``element_code`` is ``"5510"`` (Production); ``5510`` is refused naming
            ``2510``. Or several, ``["2510", "2312"]``; ``None`` likewise.
        filters: Any other dimension's codes by its id, as ``get_data`` takes them, e.g.
            ``{"reporterarea": "231", "partnerarea": "110"}`` for TM; ``year``, ``year3``,
            ``since`` and ``until`` are refused, the years being ``since`` and ``until``'s.
        since: The first year, included, e.g. ``2015``; with ``until``. ``None`` with
            ``until`` ``None`` asks for every year the domain holds.
        until: The last year, included, e.g. ``2021``; with ``since``. ``list_domains``
            prints each domain's latest year as ``year_current`` (``"2024"`` for QCL in
            its recording).
        lang: Language of the labels and the headers: ``"en"`` (the default), ``"fr"`` or
            ``"es"``.
    """
    _check_dataset(domain_code)
    years = _series_years(since, until)
    for dimension in filters or {}:
        if dimension.lower() in SERIES_ARGUMENTS:
            raise InvalidRequestError(
                f"filters[{dimension!r}]: the years of a series are since and until's, sent as "
                f"year or as year3, whichever the dataset has; leave {dimension} out of "
                f"filters. {NOTHING_SENT}",
                source=SOURCE,
            )
    language = _member(Lang, lang, "lang")
    given, others = _checked(
        domain_code, area=area, item=item, element=element, year=years, filters=filters
    )
    ranged: str | None = None
    if years is not None:
        ranged = await _years_dimension(domain_code)
        if ranged == YEAR3:
            middle = await _middle_years(domain_code, years[0], years[-1])
            given = {**given, YEAR: None}
            others = {**others, YEAR3: ",".join(middle)}
    answer = await _get_data(
        domain_code, language=language, given=given, others=others, ranged=ranged
    )
    meta = ResultMeta(
        **answer.meta.model_dump(exclude={"request"}),
        request={**answer.meta.request, "since": since, "until": until},
    )
    return Result(data=answer.data, meta=meta)


get_series = sync(get_series_async)


async def count_data_async(
    domain_code: str,
    *,
    area: Codes | None = None,
    item: Codes | None = None,
    element: Codes | None = None,
    year: Codes | None = None,
    filters: Mapping[str, Codes | None] | None = None,
    null_values: bool = False,
) -> Result[int]:
    """Count the rows of a FAOSTAT query before fetching them, filtered as get_data filters.

    One get_data request with no_records=true, which FAOSTAT answers with the query's number
    of rows: data is that whole number, as is meta.total. It takes get_data's filters and
    null_values, which decide the rows, and refuses before any request where get_data does.
    The structure is read first, kept for a day, since a count prints no column to prove a
    filter's dimension; a filter of several codes is checked against its list before the
    count, and a count of 0 has each filter's list read: a wrong code, year or dimension
    raises InvalidRequestError naming the closest, else meta.names names each code.
    meta.vintage is the domain's last update. A call sends at most twelve requests
    (structure, code lists, count, release date), each tried up to four times, 48 requests
    at most, a login where the process holds no token, and a login and the request again
    where FAOSTAT refuses with 401 or 403.

    Args:
        domain_code: The domain's code, as ``list_domains`` lists it, e.g. ``"QCL"`` (Crops
            and livestock products) or ``"FS"`` (Suite of Food Security Indicators); one
            FAOSTAT does not have raises ``NotFoundError``, and an empty text, ``"."`` or
            ``".."`` is refused before sending.
        area: One area code or several, FAO's, as ``list_codes(domain_code, "area")``
            lists them, e.g. ``"231"`` (United States of America) or ``["231", "79"]``.
        item: One item code or several, as ``list_codes(domain_code, "item")`` lists them,
            e.g. ``"15"`` (Wheat).
        element: One element code or several, the filter codes that
            ``list_codes(domain_code, "element")`` lists, e.g. ``"2510"`` (Production
            Quantity in QCL); ``5510``, the code its rows print, is refused naming ``2510``.
        year: One year or several, each one that ``list_codes(domain_code, "year")`` lists,
            e.g. ``2020`` or ``[2015, 2016, 2017]``.
        filters: Any other dimension's codes by its id, as ``get_data`` takes them, e.g.
            ``{"month": "7001"}`` for PP; an id that the dataset's structure lacks is
            refused before the count, and one that ``get_data`` sends itself (``area``,
            ``page_size``, ``no_records``) before sending.
        null_values: ``True`` counts the rows of which FAOSTAT holds nothing too, as
            ``get_data`` with ``null_values=True`` returns them; ``False``, the default,
            leaves them out.
    """
    _check_dataset(domain_code)
    given, others = _checked(
        domain_code, area=area, item=item, element=element, year=year, filters=filters
    )
    wanted = _wanted(given, others)
    lookup = _Lookup(domain_code, Lang.EN)
    await _check_first(lookup, wanted, {}, structure=True)
    sent: dict[str, Any] = {**given, **OUTPUT_OPTIONS, "null_values": null_values}
    answer = await api.get_data.get_data_no_records(LANG, domain_code, filters=others, **sent)
    count = answer.payload.data[0].no_records
    names: dict[str, dict[str, str]] = {}
    if count == 0:
        asked = _sent(api.get_data.data_path(LANG, domain_code))
        empty = (
            f"FAOSTAT counted no rows for {asked}, as a code it does not know has none, and "
            "the list was read next."
        )
        names = await _names_of_none(lookup, wanted, {}, empty)
    request = {
        "lang": LANG,
        "domain_code": domain_code,
        **given,
        "filters": dict(others) or None,
        **{name: value for name, value in sent.items() if name not in given},
        COUNT_OPTION: True,
    }
    meta = await _data_meta(lookup, answer.retrieved_at, request, names, total=count)
    return Result(data=count, meta=meta)


count_data = sync(count_data_async)


async def list_domains_async(
    *,
    search: str | None = None,
    section: Section | None = None,
    lang: Lang = Lang.EN,
) -> Result[list[Domain]]:
    """List FAOSTAT's domains, the datasets ``get_data`` reads, with their groups and release dates.

    One request to ``groupsanddomains``, cached for five minutes. Each row is a domain
    (``domain_level`` 2 or 3) or a subgroup of domains (``domain_level`` 1,
    ``subgroup_flag`` ``"1"``, no dates), with its group, its last update, a date
    (``date_update``, ``2025-12-31``), its current and next release as printed
    (``release_current``, ``release_next``) and its contact. A section of the portal
    lists other rows: ``browse`` leaves the subgroups out, and ``compare`` some
    datasets too.

    Args:
        search: Text to look for, ignoring case, in a row's ``domain_code``,
            ``domain_name`` or ``group_name``, e.g. ``"QCL"``, ``"crops"`` or
            ``"prices"``; ``None`` lists every row.
        section: The portal's section the list serves: ``"download"``, every domain and
            subgroup, as ``None`` lists them, ``"browse"`` or ``"compare"``.
        lang: Language of the names: ``"en"`` (the default), ``"fr"`` or ``"es"``.
    """
    language = _member(Lang, lang, "lang")
    chosen = None if section is None else _member(Section, section, "section")
    answer = await api.get_groupsanddomains.get_groupsanddomains(
        language.value, section=None if chosen is None else chosen.value
    )
    rows = [
        row
        for row in answer.payload.response.data
        if matches(search, row.domain_code, row.domain_name, row.group_name)
    ]
    meta = ResultMeta(
        source=SOURCE,
        endpoint=api.get_groupsanddomains.ENDPOINT,
        retrieved_at=answer.retrieved_at,
        published_at=None,
        vintage=None,
        request={
            "lang": language.value,
            "section": None if chosen is None else chosen.value,
            "search": search,
        },
        total=None,
    )
    return Result(data=rows, meta=meta)


list_domains = sync(list_domains_async)


EMPTY_500: Final = "with HTTP 500 and no body"
"""FAOSTAT's answer to an unknown dataset or dimension and to a type of definitions that its
list lacks, as a refusal names it."""
EMPTY_LIST: Final = "with an empty list"
"""FAOSTAT's answer to the bulk files, the types of definitions and the metadata of an unknown
dataset, as a refusal names it."""
API_PATH: Final = httpx.URL(BASE_URL).path
"""The base URL's path, ``/api/v1``, which a refusal names before a wrapper's path."""
LISTED: Final = 20
"""The most values of one list a refusal names before how many more (conventions §5)."""
NO_SEGMENT: Final = frozenset({"", ".", ".."})
"""Path parameters that name no segment: an empty one leaves ``//``, and a URL resolves the
dot segments away, so the request would ask for another path than the operation's."""


def _check_dataset(domain_code: str) -> None:
    """Refuse a ``domain_code`` that names no path segment, before any request.

    Raises:
        InvalidRequestError: ``domain_code`` is empty, ``"."`` or ``".."``.
    """
    if domain_code in NO_SEGMENT:
        raise InvalidRequestError(
            f"domain_code={domain_code!r} names no dataset: give the code of one, as "
            f"list_domains lists them (over MCP, the tool {tool_name(SOURCE, 'list_domains')}), "
            f"e.g. 'QCL' or 'FS'. {NOTHING_SENT}",
            source=SOURCE,
        )


def _sent(path: str) -> str:
    """A request as a refusal names it, ``GET /api/v1/en/codes/area/QCL``: no host, no query."""
    return f"GET {API_PATH}{path}"


def _listed(values: Sequence[str]) -> str:
    """``values`` in prose, ``a, b and c``, at most ``LISTED`` of them, then how many more."""
    if len(values) > LISTED:
        return f"{', '.join(values[:LISTED])} and {len(values) - LISTED} more"
    return values[0] if len(values) == 1 else f"{', '.join(values[:-1])} and {values[-1]}"


def _dataset_listed(domain_code: str) -> str:
    """What the list of domains, read after an empty HTTP 500, said of a dataset it lists."""
    return f"its list of domains, read next, lists the dataset {domain_code}"


async def _no_dataset(
    domain_code: str, asked: str, answered: str = EMPTY_500
) -> NotFoundError | None:
    """``NotFoundError`` where FAOSTAT's list of domains has no dataset ``domain_code``.

    Read after FAOSTAT answered ``asked``, a request named by ``_sent``, as ``answered``
    says, with an empty HTTP 500 or an empty list, through the client's cache. The datasets
    are the list's rows but the subgroups of domains (``subgroup_flag`` ``"1"``), which no
    data query reads. ``None`` where the list has the dataset.
    """
    answer = await api.get_groupsanddomains.get_groupsanddomains(LANG)
    datasets = {
        row.domain_code: row.domain_name
        for row in answer.payload.response.data
        if row.subgroup_flag != "1"
    }
    if domain_code in datasets:
        return None
    near = closest(domain_code, datasets)
    hint = f" Did you mean {', '.join(code for code, _ in near)}?" if near else ""
    return NotFoundError(
        f"FAOSTAT has no dataset {domain_code!r}: it answered {asked} {answered}, and its "
        f"list of domains, read next, lists no such dataset.{hint} list_domains lists the "
        f"datasets (over MCP, the tool {tool_name(SOURCE, 'list_domains')}).",
        source=SOURCE,
    )


def _refused_though_listed(asked: str, lacking: str, listed: str, right: str) -> UpstreamError:
    """``UpstreamError`` for an empty HTTP 500 to what FAOSTAT's own lists name.

    FAOSTAT answers so what it lacks, but what its list names is right, and the failure
    FAOSTAT's. The message is worded for ``classify``'s refusal alone, which core's client does
    not try again, though it can have tried another 5xx before it.

    Args:
        asked: The request, as ``_sent`` names it.
        lacking: What FAOSTAT answers with an empty HTTP 500, ``a type that it lacks`` say.
        listed: What the lists read after the answer name, as a clause.
        right: What is right by them, with its verb, ``the type is`` say.
    """
    return UpstreamError(
        f"500 from {asked}: FAOSTAT answered with no body, as it answers {lacking}, but "
        f"{listed}, so {right} right and the failure is FAOSTAT's. This HTTP 500 was not tried "
        "again; ask again later.",
        status=500,
        body="",
        source=SOURCE,
    )


async def list_dimensions_async(
    domain_code: str, *, full: bool = False, lang: Lang = Lang.EN
) -> Result[list[Dimension]]:
    """List a FAOSTAT dataset's dimensions, the names its data is filtered by, and their parts.

    One request to get_dimensions, kept for a day. Each dimension's id is the name to
    filter the data by and the dimension_id list_codes takes: QCL's area, element, item and
    year, PP's month, FS's year3 in place of year. Its parts are code lists of their own,
    which list_codes takes too, each with its coding systems. full=True about doubles the
    answer: it adds parameter, FAOSTAT's internal name (List1Codes), which filters nothing,
    and options, the portal's form settings. FAOSTAT answers an unknown dataset with HTTP
    500 and no body; the list of domains is then read: a dataset it lacks raises
    NotFoundError naming the closest, one it names UpstreamError, FAOSTAT's failure. A call
    sends the structure and, after that answer, the list, each tried up to four times, eight
    requests at most, a login where the process holds no token, and a login and the request
    again where FAOSTAT refuses with 401 or 403.

    Args:
        domain_code: The dataset's code, as ``list_domains`` lists it, e.g. ``"QCL"``
            (Crops and livestock products), ``"PP"`` (Producer Prices), ``"MDDW"``
            (Minimum Dietary Diversity for Women) or ``"FS"`` (Suite of Food Security
            Indicators). One with a slash is asked for once, as one code, and raises
            ``NotFoundError``. An empty text, ``"."`` or ``".."`` is refused before sending.
        full: ``True`` adds to each dimension and each part its ``parameter``, the
            ``List1Codes`` that FAOSTAT ignores as a filter, and to each part its
            ``options``, how the portal's form shows it. ``False``, FAOSTAT's default,
            leaves both out, and what filters the data is the ``id`` either way.
        lang: Language of the parts' labels: ``"en"`` (the default), ``"fr"`` or ``"es"``.
    """
    _check_dataset(domain_code)
    language = _member(Lang, lang, "lang")
    try:
        answer = await api.get_dimensions.get_dimensions(
            language.value, domain_code, full=True if full else None
        )
    except NotFoundError as error:
        if not refused_empty(error):
            raise
        asked = _sent(api.get_dimensions.dimensions_path(language.value, domain_code))
        unknown = await _no_dataset(domain_code, asked)
        if unknown is not None:
            raise unknown from error
        raise _refused_though_listed(
            asked, "a dataset that it lacks", _dataset_listed(domain_code), "the dataset is"
        ) from error
    meta = ResultMeta(
        source=SOURCE,
        endpoint=api.get_dimensions.ENDPOINT,
        retrieved_at=answer.retrieved_at,
        published_at=None,
        vintage=None,
        request={"lang": language.value, "domain_code": domain_code, "full": full},
        total=None,
    )
    return Result(data=answer.payload.data, meta=meta)


list_dimensions = sync(list_dimensions_async)


def _no_dimension(
    domain_code: str, dimension_id: str, asked: str, dimensions: Sequence[Dimension]
) -> NotFoundError:
    """``NotFoundError`` for a dimension that the dataset's structure does not name."""
    ids = [dimension.id for dimension in dimensions]
    parts = [part.id for dimension in dimensions for part in dimension.subdimensions]
    named = f"the dimensions {_listed(ids)}" if ids else "no dimension"
    if parts:
        named += f", and their parts {_listed(parts)}"
    near = closest(dimension_id, {known: known for known in [*ids, *parts]})
    hint = f" Did you mean {', '.join(code for code, _ in near)}?" if near else ""
    return NotFoundError(
        f"{domain_code} has no dimension {dimension_id!r}: FAOSTAT answered {asked} "
        f"{EMPTY_500}; {_dataset_listed(domain_code)}, and the structure of {domain_code} "
        f'names {named}.{hint} list_dimensions("{domain_code}") lists them (over MCP, the '
        f"tool {tool_name(SOURCE, 'list_dimensions')}).",
        source=SOURCE,
    )


async def _refused_code_list(
    domain_code: str, dimension_id: str, lang: Lang
) -> NotFoundError | UpstreamError:
    """What FAOSTAT's empty HTTP 500 to a code list means, as its own lists tell.

    The list of domains first, then the dataset's structure in English, both through the
    client's cache: a dataset that the list lacks, or a dimension that the structure names
    neither as a dimension nor as a part, is ``NotFoundError`` naming the closest. Where both
    name what was asked for, it is ``UpstreamError``, a failure of FAOSTAT's.

    Raises:
        UpstreamError: FAOSTAT refused the structure too, as ``list_dimensions`` raises it for
            a dataset that the list of domains names.
        NotFoundError: The structure answered an HTTP 404, core's error, as it came.
    """
    asked = _sent(api.get_code_list.code_list_path(lang.value, dimension_id, domain_code))
    unknown = await _no_dataset(domain_code, asked)
    if unknown is not None:
        return unknown
    dimensions = (await list_dimensions_async(domain_code)).data
    known = {dimension.id for dimension in dimensions} | {
        part.id for dimension in dimensions for part in dimension.subdimensions
    }
    if dimension_id not in known:
        return _no_dimension(domain_code, dimension_id, asked, dimensions)
    return _refused_though_listed(
        asked,
        "a dataset that it lacks or a dimension that the dataset lacks",
        f"{_dataset_listed(domain_code)}, and the structure of {domain_code} names "
        f"{dimension_id!r}",
        "both are",
    )


async def list_codes_async(
    domain_code: str,
    dimension_id: str,
    *,
    search: str | None = None,
    show_lists: bool = True,
    lang: Lang = Lang.EN,
) -> Result[list[CodeItem]]:
    """List the codes of one dimension of any FAOSTAT dataset, the values its filter takes.

    One request to getCodeList, kept for a day, filtered by search over code and label.
    dimension_id is a dimension's or a part's id as list_dimensions names it; FS's year3
    codes are one per middle year ("20013", 2001 / 2000-2002), not those the rows print.
    A code ending ">" lists others (5000> World > (List)); show_lists=False leaves those
    out. FAOSTAT answers an unknown dataset, an unknown dimension and one the dataset
    lacks alike, with HTTP 500 and no body; the list of domains and the dataset's structure
    are then read: a dataset or dimension they lack raises NotFoundError naming the closest,
    one they name UpstreamError, FAOSTAT's failure. A call sends the code list and, after
    that answer, those two, each tried up to four times, twelve requests at most, a login
    where the process holds no token, and a login and the request again where FAOSTAT
    refuses with 401 or 403.

    Args:
        domain_code: The dataset's code, as ``list_domains`` lists it, e.g. ``"QCL"``
            (Crops and livestock products), ``"MDDW"`` (Minimum Dietary Diversity for
            Women) or ``"FS"`` (Suite of Food Security Indicators). One with a slash is
            asked for once, as one code, and raises ``NotFoundError``. An empty text,
            ``"."`` or ``".."`` is refused before sending.
        dimension_id: A dimension's id or a part's, as ``list_dimensions`` lists them,
            e.g. ``"area"``, ``"countries"``, ``"year"``, ``"month"`` in PP,
            ``"survey"`` in MDDW or ``"year3"`` in FS. One with a slash is asked for once,
            as one id, and raises ``NotFoundError``. An empty text, ``"."`` or ``".."`` is
            refused before sending.
        search: Text to look for in the code or the label, ignoring case, e.g.
            ``"united"``, ``"231"`` or ``"2001"``; ``None`` lists every code.
        show_lists: ``True``, upstream's default, lists the codes that stand for a list of
            others too, those ending ``>``; ``False`` sends ``show_lists=false``, which
            leaves them out.
        lang: Language of the labels: ``"en"`` (the default), ``"fr"`` or ``"es"``.
    """
    _check_dataset(domain_code)
    if dimension_id in NO_SEGMENT:
        raise InvalidRequestError(
            f"dimension_id={dimension_id!r} names no dimension: give the id of one, as "
            "list_dimensions lists them (over MCP, the tool "
            f"{tool_name(SOURCE, 'list_dimensions')}), e.g. 'area' or 'countries'. "
            f"{NOTHING_SENT}",
            source=SOURCE,
        )
    language = _member(Lang, lang, "lang")
    try:
        answer = await api.get_code_list.get_code_list(
            language.value, dimension_id, domain_code, show_lists=None if show_lists else False
        )
    except NotFoundError as error:
        if not refused_empty(error):
            raise
        raise await _refused_code_list(domain_code, dimension_id, language) from error
    found = [code for code in answer.payload.data if matches(search, code.code, code.label)]
    meta = ResultMeta(
        source=SOURCE,
        endpoint=api.get_code_list.ENDPOINT,
        retrieved_at=answer.retrieved_at,
        published_at=None,
        vintage=None,
        request={
            "lang": language.value,
            "domain_code": domain_code,
            "dimension_id": dimension_id,
            "search": search,
            "show_lists": show_lists,
        },
        total=None,
    )
    return Result(data=found, meta=meta)


list_codes = sync(list_codes_async)


async def _definition_types(
    language: Lang, domain_code: str | None
) -> tuple[Answer[DefinitionTypesResponse], str, str]:
    """The types of definitions, a dataset's own with ``domain_code``.

    Returns:
        The answer, the operation sent and its path.
    """
    if domain_code is None:
        everywhere = api.get_definitions_types
        path = everywhere.definitions_types_path(language.value)
        return await everywhere.get_definitions_types(language.value), everywhere.ENDPOINT, path
    own = api.get_definitions_domain
    path = own.definitions_domain_path(language.value, domain_code)
    return await own.get_definitions_domain(language.value, domain_code), own.ENDPOINT, path


async def list_definition_types_async(
    *, domain_code: str | None = None, lang: Lang = Lang.EN
) -> Result[list[DefinitionType]]:
    """List the types of definitions FAOSTAT has, the values list_definitions takes as type.

    One request, kept for five minutes. Without domain_code, get_definitions_types: the types
    of all data (area, element, flag, item, unit and others). With it, get_definitions_domain:
    the types of that dataset, whose list can name more, QCL's glossary, year and itemfactor.
    A type explains codes and filters no data: list_dimensions lists the dimensions. FAOSTAT
    answers an unknown dataset with an empty list; the list of domains is then read, and a
    dataset it lacks raises NotFoundError naming the closest. A call sends the types and,
    after an empty list, the list of domains, each tried up to four times, eight requests at
    most, a login where the process holds no token, and a login and the request again where
    FAOSTAT refuses with 401 or 403.

    Args:
        domain_code: A dataset's code, as ``list_domains`` lists it, e.g. ``"QCL"`` (Crops
            and livestock products), for that dataset's types; ``None`` for those of all
            data. An empty text, ``"."`` or ``".."`` is refused before sending.
        lang: Language of the labels: ``"en"`` (the default), ``"fr"`` or ``"es"``.
    """
    if domain_code is not None:
        _check_dataset(domain_code)
    language = _member(Lang, lang, "lang")
    answer, endpoint, path = await _definition_types(language, domain_code)
    if domain_code is not None and not answer.payload.data:
        refused = await _no_dataset(domain_code, _sent(path), EMPTY_LIST)
        if refused is not None:
            raise refused
    meta = ResultMeta(
        source=SOURCE,
        endpoint=endpoint,
        retrieved_at=answer.retrieved_at,
        published_at=None,
        vintage=None,
        request={"lang": language.value, "domain_code": domain_code},
        total=None,
    )
    return Result(data=answer.payload.data, meta=meta)


list_definition_types = sync(list_definition_types_async)


async def _refused_definitions(
    type: str, domain_code: str | None, asked: str, answered: str
) -> NotFoundError | UpstreamError | None:
    """What an answer without definitions means, as FAOSTAT's list of types tells.

    Read in English through the client's cache after FAOSTAT answered ``asked``, a request
    named by ``_sent``, as ``answered`` says, with an empty HTTP 500 or an empty list. A type
    that the list lacks is ``NotFoundError``. The list of a dataset that FAOSTAT does not have
    is empty, so the list of domains then says whether it is unknown. A type that the list
    names is right, so its empty HTTP 500 is ``UpstreamError``, a failure of FAOSTAT's, and its
    empty list ``None``, the answer. ``None`` too where the list is empty for a dataset that
    the list of domains has: it says no more than the answer did.
    """
    answer, _, _ = await _definition_types(Lang.EN, domain_code)
    types = {row.code: row.label for row in answer.payload.data}
    if domain_code is not None and not types:
        return await _no_dataset(domain_code, asked, answered)
    read = "its list of types" if domain_code is None else "the dataset's list of types"
    if type in types and answered == EMPTY_500:
        return _refused_though_listed(
            asked, "a type that it lacks", f"{read}, read next, names {type!r}", "the type is"
        )
    if type in types or not types:
        return None
    near = closest(type, {code: code for code in types}) or closest(type, types)
    hint = f" Did you mean {', '.join(code for code, _ in near)}?" if near else ""
    if domain_code is None:
        refused = f"FAOSTAT has no definitions of the type {type!r}: it answered"
        lists = (
            "list_definition_types lists them, and with domain_code a dataset's own, which can "
            "name others"
        )
    else:
        refused = f"{domain_code} has no definitions of the type {type!r}: FAOSTAT answered"
        lists = f'list_definition_types(domain_code="{domain_code}") lists them'
    return NotFoundError(
        f"{refused} {asked} {answered}, and {read}, read next, names {_listed(list(types))}."
        f"{hint} {lists} (over MCP, the tool {tool_name(SOURCE, 'list_definition_types')}).",
        source=SOURCE,
    )


def _texts(row: Definition) -> list[str]:
    """The text of every column that a definition prints, for ``search``."""
    printed = row.model_dump(exclude={"columns"})
    return [str(value) for value in [*printed.values(), *row.columns.values()]]


async def list_definitions_async(
    type: str,
    *,
    domain_code: str | None = None,
    search: str | None = None,
    lang: Lang = Lang.EN,
) -> Result[list[Definition]]:
    """List what FAOSTAT's codes, units, flags or terms mean, the definitions of one type.

    One request, kept for five minutes, filtered by search. A row holds its type's columns
    alone, in French and Spanish the same fields: an item's description with its CPC and HS
    codes, a country group's members, a unit's meaning. domain_code narrows a type to one
    dataset (get_definitions_domain_by_type, else get_definitions_by_type). list_codes lists
    the codes a query filters by instead, bare: an element's definition has the code the rows
    print (5510), not the filter's (2510). An unknown type raises NotFoundError: FAOSTAT
    answers it with HTTP 500, and the list of types (list_definition_types) and, for a dataset
    without one, the list of domains are then read to name the closest. A call sends those
    three at most, each tried up to four times, twelve requests at most, a login where the
    process holds no token, and a login and the request again where FAOSTAT refuses with 401
    or 403.

    Args:
        type: The type's code, as ``list_definition_types`` lists it, e.g. ``"item"``,
            ``"areagroup"`` (the countries of each group), ``"flag"`` or ``"unit"``. An empty
            text, ``"."`` or ``".."`` is refused before sending.
        domain_code: A dataset's code, as ``list_domains`` lists it, e.g. ``"QCL"`` (Crops
            and livestock products), for the definitions of that dataset, of a type that
            ``list_definition_types`` lists with the same ``domain_code``; ``None`` for those
            of all data. An empty text, ``"."`` or ``".."`` is refused before sending.
        search: Text to look for, ignoring case, in every column of a row, e.g. ``"wheat"``,
            ``"231"`` or ``"tonnes"``; ``None`` lists every row.
        lang: Language of the texts: ``"en"`` (the default), ``"fr"`` or ``"es"``. A French
            or Spanish answer whose columns are not those of the type's English one, or not in
            their order as far as a header shows it, stands in ``columns`` whole, under the
            headers that FAOSTAT printed.
    """
    if type in NO_SEGMENT:
        raise InvalidRequestError(
            f"type={type!r} names no type of definition: give the code of one, as "
            "list_definition_types lists them (over MCP, the tool "
            f"{tool_name(SOURCE, 'list_definition_types')}), e.g. 'item' or 'unit'. "
            f"{NOTHING_SENT}",
            source=SOURCE,
        )
    if domain_code is not None:
        _check_dataset(domain_code)
    language = _member(Lang, lang, "lang")
    if domain_code is None:
        everywhere = api.get_definitions_by_type
        endpoint = everywhere.ENDPOINT
        path = everywhere.definitions_by_type_path(language.value, type)
        definitions = everywhere.get_definitions_by_type(language.value, type)
    else:
        own = api.get_definitions_domain_by_type
        endpoint = own.ENDPOINT
        path = own.definitions_domain_by_type_path(language.value, domain_code, type)
        definitions = own.get_definitions_domain_by_type(language.value, domain_code, type)
    try:
        answer = await definitions
    except NotFoundError as error:
        if not refused_empty(error):
            raise
        refused = await _refused_definitions(type, domain_code, _sent(path), EMPTY_500)
        if refused is None:
            raise
        raise refused from error
    if not answer.payload.data:
        refused = await _refused_definitions(type, domain_code, _sent(path), EMPTY_LIST)
        if refused is not None:
            raise refused
    found = [row for row in answer.payload.data if matches(search, *_texts(row))]
    meta = ResultMeta(
        source=SOURCE,
        endpoint=endpoint,
        retrieved_at=answer.retrieved_at,
        published_at=None,
        vintage=None,
        request={
            "lang": language.value,
            "domain_code": domain_code,
            "type": type,
            "search": search,
        },
        total=None,
    )
    return Result(data=found, meta=meta)


list_definitions = sync(list_definitions_async)


async def get_metadata_async(
    domain_code: str, *, lang: Lang = Lang.EN
) -> Result[list[MetadataEntry]]:
    """Get a FAOSTAT dataset's metadata: what it covers, its sources, methods and quality.

    One request to get_metadata, kept for five minutes. Each row is a numbered entry
    (metadata_code) with its group, label and text: contacts, description, coverage, concepts,
    units, licence, data collection, validation, imputation, revisions. A text can hold HTML,
    and metadata_text is null in an entry without a text. It explains the dataset as a
    whole: list_domains lists the datasets with their release dates, and list_definitions
    says what a single code, unit or flag means. FAOSTAT answers an unknown dataset with an
    empty list; the list of domains is then read, and a dataset it lacks raises NotFoundError
    naming the closest. A call sends the metadata and, after an empty list, the list of
    domains, each tried up to four times, eight requests at most, a login where the process
    holds no token, and a login and the request again where FAOSTAT refuses with 401 or 403.

    Args:
        domain_code: The dataset's code, as ``list_domains`` lists it, e.g. ``"QCL"``
            (Crops and livestock products) or ``"FS"`` (Suite of Food Security Indicators).
            An empty text, ``"."`` or ``".."`` is refused before sending.
        lang: Language of the labels: ``"en"`` (the default), ``"fr"`` or ``"es"``. FAOSTAT
            can leave a text in English.
    """
    _check_dataset(domain_code)
    language = _member(Lang, lang, "lang")
    answer = await api.get_metadata.get_metadata(language.value, domain_code)
    if not answer.payload.data:
        asked = _sent(api.get_metadata.metadata_path(language.value, domain_code))
        refused = await _no_dataset(domain_code, asked, EMPTY_LIST)
        if refused is not None:
            raise refused
    meta = ResultMeta(
        source=SOURCE,
        endpoint=api.get_metadata.ENDPOINT,
        retrieved_at=answer.retrieved_at,
        published_at=None,
        vintage=None,
        request={"lang": language.value, "domain_code": domain_code},
        total=None,
    )
    return Result(data=answer.payload.data, meta=meta)


get_metadata = sync(get_metadata_async)


async def list_bulk_datasets_async(*, search: str | None = None) -> Result[list[BulkDataset]]:
    """List FAOSTAT's bulk downloads, one ZIP per dataset, with its size, rows and last update.

    One request, without the account, to the bulk downloads' catalogue
    (``https://bulks-faostat.fao.org/production/datasets_E.json``), cached for five
    minutes: every dataset FAOSTAT publishes as a file, each with its
    code (``dataset_code``, the domain code ``get_data`` takes), name, topic and
    description, contact, last update, a time without a zone, since the catalogue prints
    none (``date_update``, ``2026-10-02T00:00:00``), the ZIP's size as printed
    (``file_size``, ``"2902KB"``), the normalized table's rows (``file_rows``) and the
    ZIP's URL (``file_location``). ``list_bulk_downloads`` lists one dataset's other ZIPs
    too, by region. The files run from MDDW's, the smallest, to TM's, the detailed trade
    matrix, the largest, and are downloaded in Python only, with ``download_dataset``; no
    tool returns a file. ``meta.vintage`` is empty, as the catalogue carries no version.

    Args:
        search: Text to look for, ignoring case, in a dataset's ``dataset_code`` or
            ``dataset_name``, e.g. ``"QCL"``, ``"trade"`` or ``"prices"``; ``None`` lists
            every dataset.
    """
    answer = await api.datasets_e.datasets_e()
    rows = [
        dataset
        for dataset in answer.payload.catalogue.datasets.dataset
        if matches(search, dataset.dataset_code, dataset.dataset_name)
    ]
    meta = ResultMeta(
        source=SOURCE,
        endpoint=api.datasets_e.ENDPOINT,
        retrieved_at=answer.retrieved_at,
        published_at=None,
        vintage=None,
        request={"search": search},
        total=None,
    )
    return Result(data=rows, meta=meta)


list_bulk_datasets = sync(list_bulk_datasets_async)


async def list_bulk_downloads_async(
    domain_code: str, *, lang: Lang = Lang.EN
) -> Result[list[BulkDownload]]:
    """List every bulk file of one FAOSTAT dataset: all its data, its area groups, each region.

    One request to get_bulkdownloads, kept for five minutes. Each row is a ZIP: its content
    (All Data, All Data Normalized, All Area Groups or a region, Africa), type, size, URL and
    creation time, without a zone. list_bulk_datasets lists every dataset instead, each with
    its normalized ZIP alone and its last update, which this list lacks. No tool returns a
    file. FAOSTAT answers an unknown dataset with an empty list; the list of domains is then
    read, and a dataset it lacks raises NotFoundError naming the closest. A call sends the
    files and, after an empty list, the list of domains, each tried up to four times, eight
    requests at most, a login where the process holds no token, and a login and the request
    again where FAOSTAT refuses with 401 or 403.

    Args:
        domain_code: The dataset's code, as ``list_domains`` lists it, e.g. ``"QCL"``
            (Crops and livestock products) or ``"RL"`` (Land Use). An empty text, ``"."`` or
            ``".."`` is refused before sending.
        lang: Language the list is asked for in: ``"en"`` (the default), ``"fr"`` or
            ``"es"``.
    """
    _check_dataset(domain_code)
    language = _member(Lang, lang, "lang")
    answer = await api.get_bulkdownloads.get_bulkdownloads(language.value, domain_code)
    if not answer.payload.data:
        asked = _sent(api.get_bulkdownloads.bulkdownloads_path(language.value, domain_code))
        refused = await _no_dataset(domain_code, asked, EMPTY_LIST)
        if refused is not None:
            raise refused
    meta = ResultMeta(
        source=SOURCE,
        endpoint=api.get_bulkdownloads.ENDPOINT,
        retrieved_at=answer.retrieved_at,
        published_at=None,
        vintage=None,
        request={"lang": language.value, "domain_code": domain_code},
        total=None,
    )
    return Result(data=answer.payload.data, meta=meta)


list_bulk_downloads = sync(list_bulk_downloads_async)


async def download_dataset_async(
    dataset_code: str, *, dest: str | os.PathLike[str]
) -> Result[Downloaded]:
    """Download a FAOSTAT dataset's bulk file, a ZIP holding its normalized table as CSV.

    Python only, no MCP tool or HTTP route (a bulk task). Two requests, neither with the
    account, each tried up to four times: the bulk catalogue, as ``list_bulk_datasets``
    reads it (cached for five minutes), for the dataset's ``FileLocation``, and the ZIP
    there, streamed to ``dest`` by core's ``download``, never held in memory or cached;
    nothing in it is read. ``parse_bulk_csv(result.data.path)`` from
    ``xippios.faostat.parse`` reads its normalized table, the member
    ``<Name>_E_All_Data_(Normalized).csv``, row by row, and ``parse_bulk_codes`` the code
    lists beside it, the flags among them. The files can be large, TM's (the
    detailed trade matrix) the largest and TCL's (trade in crops and livestock products)
    next, MDDW's the smallest, and the table inside is larger still;
    ``list_bulk_datasets`` prints each ``file_size`` and ``file_rows``.
    ``result.data`` is core's ``Downloaded``: the path, its size, the content type,
    ``ETag`` and ``Last-Modified``. ``meta.vintage`` is the catalogue's ``DateUpdate`` for
    the dataset as printed (``"2026-10-02T00:00:00"``) and ``meta.published_at`` that
    time, which the catalogue prints without a zone (``meta.published_at_naive``): a time,
    unlike ``get_data``'s ``meta.vintage``, the API's ``date_update``, a date, which stays
    out of ``published_at``. ``meta.retrieved_at`` is the older of the two reads' times,
    the kept catalogue's where the cache served it, and ``result.data.retrieved_at`` the
    file's. ``meta.endpoint`` is ``"All_Data_(Normalized).csv"``, the
    file kind as upstream names its member; ``meta.request`` the dataset's code and the
    file's URL. A code the catalogue does not list raises ``NotFoundError`` naming the
    closest, once the catalogue is read and before the file is requested; ``dest`` must
    name a file in a directory that exists, and a directory, or a missing one, is refused
    with ``InvalidRequestError`` before any request.

    Args:
        dataset_code: The dataset's code, as ``list_bulk_datasets`` lists it, upstream's
            ``DatasetCode``, the domain code ``get_data`` takes, e.g. ``"RL"`` (Land Use),
            ``"QCL"`` (Crops and livestock products), ``"MDDW"`` (Minimum Dietary
            Diversity for Women) or ``"TCL"`` (trade in crops and livestock products).
        dest: The file to write, e.g. ``"RL.zip"`` or ``Path("data") / "QCL.zip"``, in a
            directory that exists; a file there is replaced once the download is
            complete.
    """
    target = check_dest(dest, source=SOURCE)
    answer = await api.datasets_e.datasets_e()
    datasets = answer.payload.catalogue.datasets.dataset
    listed = {dataset.dataset_code: dataset for dataset in datasets}
    dataset = listed.get(dataset_code)
    if dataset is None:
        near = closest(dataset_code, {code: entry.dataset_name for code, entry in listed.items()})
        hint = f" Did you mean {', '.join(code for code, _ in near)}?" if near else ""
        raise NotFoundError(
            f"FAOSTAT's bulk catalogue lists no dataset {dataset_code!r}. The catalogue was "
            f"requested and no file was.{hint} list_bulk_datasets lists them.",
            source=SOURCE,
        )
    released = dataset.date_update
    downloaded = await client.download(dataset.file_location, target, auth=None)
    meta = ResultMeta(
        source=SOURCE,
        endpoint=MEMBER_SUFFIX.removeprefix("_"),
        retrieved_at=min(answer.retrieved_at, downloaded.retrieved_at),
        published_at=released,
        published_at_naive=released.tzinfo is None,
        vintage=answer.payload.printed[dataset_code],
        request={"dataset_code": dataset_code, "url": dataset.file_location},
        total=None,
    )
    return Result(data=downloaded, meta=meta)


download_dataset = sync(download_dataset_async)
