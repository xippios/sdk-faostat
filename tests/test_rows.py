"""The rows of every dataset: each committed shape of FAOSTAT's data answer, replayed.

FAOSTAT's datasets print the columns of their own dimensions (``docs/upstream/OBSERVED.md``,
"The 69 datasets by their dimensions"), and ``tests/fixtures/get_data/`` holds an answer of
each shape, each recorded through the package's client with the FAO account's token: QCL's
wheat, a page of two rows of each dataset whose columns differ (``<D>_page_size_2``; TCL, FBS
and RL print QCL's columns), TM's two rows for one reporter, partner, item and year
(``TM_231_110_15_2020``), FS by its periods, QCL by the coding systems FAO, M49, ISO2, ISO3
and CPC, and FS's first 60 rows with ``null_values=true`` (``FS_6_null_values``). ``SHAPES``
names them, and a test holds that every set of columns that a committed answer in English
prints is among theirs.

Each row must read as printed: a header that ``DataRecord`` names under its field, every
other header under its own name in ``columns``, and each named field whose column the row
lacks ``None``, nothing renamed or dropped (sdk-core ADR-0028). ``get_data`` sends the
recorded query where its arguments say it all with one code per filter, a filter by another
dimension (``survey``, ``recipientarea``, ``reporterarea``) in ``filters``, ``null_values=true``
and a coding system, which it checks against QCL's recorded structure first, among them. An
answer that ``get_data`` does not ask for this way is replayed through the package's client
with its recorded query and parsed as ``get_data``'s wrapper parses it: to ``List1Codes``,
which it does not send; to several years, which it checks against the dataset's year list
first, a list recorded for QCL alone; and to FS's ``year``, a dimension that FS lacks, which
it refuses.

The release date: where ``get_groupsanddomains`` fails, ``get_data`` and ``get_series`` keep
the rows that came, with ``meta.vintage`` ``None`` and a note
(https://github.com/xippios/sdk-faostat/issues/28).
"""

import json
import re
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx
from xippios.core import parse_decimal
from xippios.core.testing import (
    Fixture,
    ReplayFixture,
    assert_time_between,
    load_fixture,
    recorded_query,
    response_from_fixture,
    sent_query,
)

from xippios.faostat import api, get_data, get_series, tasks
from xippios.faostat._client import BASE_URL, auth, client
from xippios.faostat.models import DataRecord, DataResponse

FIXTURES = Path(__file__).parent / "fixtures"
GET_DATA = "get_data"
DOMAINS = "get_groupsanddomains"
QCL = "QCL_231_2510_15_2015_2021"

SHAPES = [
    QCL,
    "AE_page_size_2",
    "AF_page_size_2",
    "CAHD_page_size_2",
    "CP_page_size_2",
    "EA_page_size_2",
    "ET_page_size_2",
    "FA_page_size_2",
    "FBS_page_size_2",
    "FDIQ_page_size_2",
    "FS_2_21010_year_2000_2001_2002",
    "FS_6_null_values",
    "GCE_page_size_2",
    "GFDI_page_size_2",
    "HS_page_size_2",
    "MDDW_page_size_2",
    "OEA_page_size_2",
    "PE_page_size_2",
    "PP_231_2020_page_size_2",
    "QCL_231_FAO_15_FAO_2510_2020",
    "QCL_231_M49_15_2020",
    "QCL_231_ISO2_15_2020",
    "QCL_231_ISO3_15_2020",
    "QCL_231_15_CPC_2020",
    "RFM_page_size_2",
    "RLIS_page_size_2",
    "RL_page_size_2",
    "RY_page_size_2",
    "SUA_page_size_2",
    "SXS_page_size_2",
    "TCLI_page_size_2",
    "TCL_page_size_2",
    "TM_231_110_15_2020",
    "WCAD_page_size_2",
]
"""The committed answer of each shape of a data answer's rows, by its case under ``get_data``."""

NAMED = {
    field.validation_alias: name
    for name, field in DataRecord.model_fields.items()
    if isinstance(field.validation_alias, str)
}
"""The headers ``DataRecord`` names, each to its field."""

TAKEN = frozenset({"area", "item", "element", "year", "area_cs", "item_cs"})
"""The filters of ``get_data``, whose recorded values it sends as given."""

PAGING = frozenset({"page_size", "page_number"})
"""The paging arguments of ``get_data``, whole numbers."""

IGNORED = re.compile(r"List\dCodes")
"""The names of FAOSTAT's procedure, ``List1Codes`` to ``List9Codes``, which it ignores as
filters (``docs/upstream/OBSERVED.md``): ``get_data`` sends a dimension's id instead, so a
recorded query with one is not ``get_data``'s."""


@pytest.fixture(autouse=True)
def logged_in(replay_fixture: ReplayFixture) -> Iterator[None]:
    """Every test logs in through the recorded login, the process's token forgotten around it."""
    auth.reset()
    replay_fixture("auth_login", "login")
    yield
    auth.reset()


def recorded(endpoint: str, case: str) -> Fixture:
    return load_fixture(FIXTURES / endpoint / f"{case}.json")


def printed_rows(case: str) -> list[dict[str, Any]]:
    """The rows of the recorded data answer ``case`` as FAOSTAT printed them."""
    rows: list[dict[str, Any]] = json.loads(recorded(GET_DATA, case).response.body)["data"]
    return rows


def domain_of(case: str) -> str:
    """The dataset of the recorded data answer ``case``, the last part of its path."""
    return httpx.URL(recorded(GET_DATA, case).request.url).path.rpartition("/")[2]


def date_update(domain: str) -> str | None:
    """The domain's ``date_update`` as the recorded list of domains prints it."""
    printed = json.loads(recorded(DOMAINS, "all").response.body)["data"]
    found: str | None = next(
        row.get("date_update") for row in printed if row["domain_code"] == domain
    )
    return found


def arguments(case: str) -> dict[str, Any] | None:
    """``get_data``'s arguments that send the recorded query of ``case`` and nothing before it;
    ``None`` where none do.

    The query must hold the output options ``get_data`` sends and, beside them, its filters,
    ``null_values``, its paging and the ids of other dimensions, which go in ``filters``:
    ``List1Codes`` is no argument of it. Each filter holds one code, since ``get_data`` reads
    the list of a filter of several before the data, and FS's ``year``, which FS lacks, is
    refused.
    """
    query = recorded_query(recorded(GET_DATA, case))
    options = {name: str(value).lower() for name, value in tasks.OUTPUT_OPTIONS.items()}
    if any(query.get(name) != value for name, value in options.items()):
        return None
    given = {name: value for name, value in query.items() if name not in options}
    if any(IGNORED.fullmatch(name) for name in given):
        return None
    taken: dict[str, Any] = {
        "null_values": given.pop("null_values") == "true",
        **{name: int(given.pop(name)) for name in PAGING & set(given)},
    }
    if any("," in value for value in given.values()):
        return None
    if domain_of(case) == "FS" and "year" in given:
        return None
    listed = dict(given)
    filters = {name: value for name, value in listed.items() if name not in TAKEN}
    taken |= {name: value for name, value in listed.items() if name in TAKEN}
    return taken | ({"filters": filters} if filters else {})


ASKED = [case for case in SHAPES if arguments(case) is not None]
"""The shapes whose recorded query ``get_data`` sends."""

NOT_ASKED = [case for case in SHAPES if arguments(case) is None]
"""The shapes whose recorded query ``get_data`` does not send."""


def assert_read_as_printed(case: str, rows: list[DataRecord]) -> None:
    """Each row of ``rows`` reads the recorded row of ``case`` as printed, nothing dropped."""
    printed = printed_rows(case)
    assert len(rows) == len(printed)
    for row, sent in zip(rows, printed, strict=True):
        for header, value in sent.items():
            if header in NAMED:
                assert getattr(row, NAMED[header]) == value, header
            else:
                assert row.columns[header] == value, header
        assert set(row.columns) == set(sent) - set(NAMED), "every other column, and no named one"
        absent = {name for header, name in NAMED.items() if header not in sent}
        assert {name for name in absent if getattr(row, name) is not None} == set()
        assert row.value_number == (None if row.value is None else parse_decimal(row.value))


def test_every_set_of_columns_a_committed_answer_prints_is_replayed() -> None:
    """The answers of ``SHAPES`` print every set of columns that the committed answers of rows
    in English print: those of a count or in French are another form."""
    replayed = {tuple(row) for case in SHAPES for row in printed_rows(case)}
    for path in sorted((FIXTURES / GET_DATA).glob("*.json")):
        fixture = load_fixture(path)
        query = recorded_query(fixture)
        if fixture.response.status != 200 or "no_records" in query:
            continue
        if not httpx.URL(fixture.request.url).path.startswith("/api/v1/en/"):
            continue
        for row in printed_rows(path.stem):
            assert tuple(row) in replayed, path.stem


async def read_through_the_client(replay_fixture: ReplayFixture, case: str) -> list[DataRecord]:
    """The rows of ``case``, its recorded query sent by the client that ``get_data``'s wrapper
    calls and the answer parsed as the wrapper parses it."""
    route = replay_fixture(GET_DATA, case)
    fixture = recorded(GET_DATA, case)
    path = httpx.URL(fixture.request.url).path.removeprefix(httpx.URL(BASE_URL).path)
    answer = await client.get_answer(
        path,
        params=recorded_query(fixture),
        parse=DataResponse,
        endpoint=api.get_data.ENDPOINT,
    )
    assert sent_query(route) == recorded_query(fixture)
    return answer.payload.data


@pytest.mark.parametrize("case", ASKED)
def test_get_data_reads_the_rows_of_each_shape_as_printed(
    replay_fixture: ReplayFixture, case: str
) -> None:
    route = replay_fixture(GET_DATA, case)
    replay_fixture(DOMAINS, "all")
    domain = domain_of(case)
    given = arguments(case)
    assert given is not None
    if {"area_cs", "item_cs"} & set(given):
        assert domain == "QCL"
        replay_fixture("get_dimensions", "QCL")
    result = get_data(domain, **given)
    assert sent_query(route) == recorded_query(recorded(GET_DATA, case))
    assert_read_as_printed(case, result.data)
    assert result.meta.vintage == date_update(domain)
    assert result.meta.notes == []


@pytest.mark.parametrize("case", NOT_ASKED)
@pytest.mark.anyio
async def test_the_rows_of_each_shape_get_data_does_not_ask_for_read_as_printed(
    replay_fixture: ReplayFixture, case: str
) -> None:
    """The recorded query sent by the client that ``get_data``'s wrapper calls, and the answer
    parsed as the wrapper parses it."""
    assert_read_as_printed(case, await read_through_the_client(replay_fixture, case))


@pytest.mark.anyio
async def test_a_row_without_a_value_has_none_for_it_and_its_number(
    replay_fixture: ReplayFixture,
) -> None:
    """RY's rows print no ``Value``, their value missing, flag ``O``: its six years, read
    through the client, since ``get_data`` would read RY's year list first."""
    case = "RY_page_size_2"
    rows = await read_through_the_client(replay_fixture, case)
    assert rows
    assert all("Value" not in row for row in printed_rows(case))
    assert {(row.value, row.value_number) for row in rows} == {(None, None)}
    assert {row.flag for row in rows} == {"O"}


@pytest.mark.anyio
async def test_a_dataset_without_an_area_keeps_its_countries_in_columns(
    replay_fixture: ReplayFixture,
) -> None:
    """FA prints the recipient country where other datasets print an area: no field takes it,
    and it stays under FAOSTAT's headers in ``columns``. Its six years are read through the
    client, since ``get_data`` would read FA's year list first."""
    case = "FA_page_size_2"
    rows = await read_through_the_client(replay_fixture, case)
    assert rows
    countries = ("Recipient Country Code", "Recipient Country")
    for row, sent in zip(rows, printed_rows(case), strict=True):
        assert (row.area_code, row.area) == (None, None)
        assert row.columns == {header: sent[header] for header in countries}
        assert row.item_code == sent["Item Code"]


def domains_refused(router: respx.MockRouter) -> respx.Route:
    """A route that answers the list of domains with HTTP 500, each time it is asked.

    NOT RECORDED: the recorded list of domains served at HTTP 500, its headers and its body
    kept, a status that FAOSTAT was not seen to answer it with (conventions §10, kind 4).
    """
    fixture = recorded(DOMAINS, "all")
    kept = response_from_fixture(fixture)
    return router.get(fixture.request.url).mock(
        side_effect=lambda request: httpx.Response(500, headers=kept.headers, content=kept.content)
    )


def test_get_data_keeps_its_rows_when_the_release_date_is_not_read(
    replay_fixture: ReplayFixture, respx_mock: respx.MockRouter
) -> None:
    route = replay_fixture(GET_DATA, QCL)
    replay_fixture("get_dimensions", "QCL")
    replay_fixture("get_code_list", "year_QCL")
    domains = domains_refused(respx_mock)
    before = datetime.now(UTC)
    result = get_data("QCL", area="231", element="2510", item="15", year=list(range(2015, 2022)))
    after = datetime.now(UTC)
    assert route.call_count == 1
    assert domains.call_count == 4, "tried four times, as every read"
    assert_read_as_printed(QCL, result.data)
    assert result.meta.vintage is None
    assert_time_between(result.meta.retrieved_at, before, after)
    (note,) = result.meta.notes
    assert note.startswith(
        "The release date was not read, so meta.vintage is None: get_groupsanddomains raised "
        "UpstreamError: 500 from GET /api/v1/en/groupsanddomains: "
    )


def test_get_series_keeps_its_rows_when_the_release_date_is_not_read(
    replay_fixture: ReplayFixture, respx_mock: respx.MockRouter
) -> None:
    replay_fixture(GET_DATA, QCL)
    replay_fixture("get_dimensions", "QCL")
    domains_refused(respx_mock)
    result = get_series("QCL", area="231", item="15", element="2510", since=2015, until=2021)
    assert_read_as_printed(QCL, result.data)
    assert result.meta.vintage is None
    (note,) = result.meta.notes
    assert note.startswith("The release date was not read, so meta.vintage is None: ")
    assert (result.meta.request["since"], result.meta.request["until"]) == (2015, 2021)
