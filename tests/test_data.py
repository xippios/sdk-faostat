"""Replay tests of ``get_data``: its rows, meta, paging, refusals, tool and route.

The fixtures were recorded on 2026-10-29 through the package's client, with the FAO
account's token (``tests/test_client.py`` covers the login). ``get_data``'s are under
``tests/fixtures/get_data/``: ``QCL_231_2510_15_2015_2021``, wheat production in the
United States of America over seven years (7 rows); ``QCL_page_2``, the same query with
``page_size=2&page_number=2`` (rows 3 and 4); ``PP_231_2020_page_size_2``, the
first two producer prices of 2020, whose rows carry ``Months Code`` and ``Months`` and no
``Note``; ``XXX_unknown_domain_500``, an unknown domain; ``no_filter_500``, a query
without a filter, sent through the wrapper since the task refuses it before sending;
``QCL_840_M49_15_2510_2020``, the answer to ``area_cs=M49``: no rows, and a
``metadata.dsd`` naming ``Area Code (M49)``; and ``QCL_231_FAO_15_FAO_2510_2020``, the
answer to ``area_cs=FAO`` and ``item_cs=FAO``, one row whose code columns are ``Area Code
(FAO)`` and ``Item Code (FAO)``. The answers to the pagings that the task refuses are
``QCL_page_number_alone`` and ``QCL_page_size_0``, recorded on 2026-12-03, and
``QCL_page_number_0`` and ``QCL_page_number_minus_1``, recorded on 2026-12-25, without
``null_values``. The release date is read from
``tests/fixtures/get_groupsanddomains/all.json`` (78 rows).

A replay test sends the recorded query (``sent_query`` against ``recorded_query``) unless
it says ``NOT RECORDED``, as the MCP test does, which sends two years where the fixture
recorded seven and checks the years sent. A query of several years reads QCL's structure and
year list first (``tests/fixtures/get_dimensions/QCL``,
``tests/fixtures/get_code_list/year_QCL``, recorded on 2026-12-03), by the check that
``tests/test_codes.py`` tests, as a coding system reads the structure. The filters by any
other dimension are ``tests/test_filters.py``'s, and the rows of each recorded shape
``tests/test_rows.py``'s.
"""

import dataclasses
import importlib.util
import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from types import ModuleType
from typing import Any

import httpx
import pytest
import respx
from fastapi import FastAPI
from fastapi.testclient import TestClient
from xippios.core import (
    InvalidRequestError,
    MemoryCache,
    NotFoundError,
    UnknownCode,
    UpstreamError,
)
from xippios.core.mcp import ToolSet, build_server
from xippios.core.testing import (
    Fixture,
    ReplayFixture,
    assert_time_between,
    load_fixture,
    mcp_call,
    mcp_call_text,
    recorded_query,
    sent_query,
)

from xippios.faostat import api, get_data, list_domains, tasks
from xippios.faostat._client import BASE_URL, FILTER_REFUSAL, SOURCE, config
from xippios.faostat.http import router
from xippios.faostat.mcp import server
from xippios.faostat.models import (
    DataRecord,
    DataResponse,
    Domain,
    DsdColumn,
    GroupsAndDomainsResponse,
)

pytestmark = pytest.mark.usefixtures("logged_in")

FIXTURES = Path(__file__).parent / "fixtures"
GET_DATA = "get_data"
DOMAINS = "get_groupsanddomains"
DIMENSIONS = "get_dimensions"
QCL = "QCL_231_2510_15_2015_2021"
QCL_ARGUMENTS: dict[str, Any] = {
    "area": "231",
    "element": "2510",
    "item": "15",
    "year": list(range(2015, 2022)),
}
SENT_OPTIONS = {
    "show_codes": True,
    "show_unit": True,
    "show_flags": True,
    "show_notes": True,
    "null_values": False,
    "output_type": "objects",
}
NOTHING_SENT = "Nothing was sent."
"""The sentence of every refusal before a request (conventions §5)."""


def recorded(endpoint: str, case: str) -> Fixture:
    return load_fixture(FIXTURES / endpoint / f"{case}.json")


def recorded_rows(case: str) -> list[DataRecord]:
    return DataResponse.model_validate_json(recorded(GET_DATA, case).response.body).data


def recorded_dsd(case: str) -> list[DsdColumn]:
    return DataResponse.model_validate_json(recorded(GET_DATA, case).response.body).metadata.dsd


def recorded_domains() -> list[Domain]:
    return GroupsAndDomainsResponse.model_validate_json(recorded(DOMAINS, "all").response.body).data


def date_update(domain: str) -> str | None:
    """The domain's ``date_update`` in the recorded list, as ``meta.vintage`` must hold it.

    The recorded text itself, read from the answer's JSON, so the test holds that the date
    the model reads gives the text back as printed.
    """
    printed: list[dict[str, Any]] = json.loads(recorded(DOMAINS, "all").response.body)["data"]
    found: str | None = next(
        row.get("date_update") for row in printed if row["domain_code"] == domain
    )
    return found


@pytest.fixture
def qcl_years(replay_fixture: ReplayFixture) -> None:
    """QCL's structure and year list, which ``get_data`` reads before the data to check a
    filter of several years, ``QCL_ARGUMENTS``'s seven among them."""
    replay_fixture(DIMENSIONS, "QCL")
    replay_fixture("get_code_list", "year_QCL")


@pytest.mark.usefixtures("qcl_years")
def test_get_data_qcl(replay_fixture: ReplayFixture) -> None:
    route = replay_fixture(GET_DATA, QCL)
    domains = replay_fixture(DOMAINS, "all")
    before = datetime.now(UTC)
    result = get_data("QCL", **QCL_ARGUMENTS)
    after = datetime.now(UTC)
    assert sent_query(route) == recorded_query(recorded(GET_DATA, QCL))
    assert sent_query(domains) == {}
    assert result.data == recorded_rows(QCL)
    assert len(result.data) == 7
    assert all(isinstance(row, DataRecord) for row in result.data)
    printed = json.loads(recorded(GET_DATA, QCL).response.body)["data"]
    assert [row.value for row in result.data] == [row["Value"] for row in printed], "as printed"
    assert [row.value_number for row in result.data] == [Decimal(row["Value"]) for row in printed]
    assert [row.year for row in result.data] == [str(year) for year in range(2015, 2022)]
    assert {row.element_code for row in result.data} == {"5510"}, "the answer's code, not 2510"
    assert {row.item_code for row in result.data} == {"15"}
    assert {row.area_code for row in result.data} == {"231"}
    assert {row.note for row in result.data} == {""}
    assert {(row.months_code, row.months) for row in result.data} == {(None, None)}
    meta = result.meta
    assert meta.source == SOURCE
    assert meta.endpoint == "get_data"
    assert_time_between(meta.retrieved_at, before, after)
    assert meta.published_at is None, "a date is no release time: it is in vintage"
    assert meta.published_at_naive is False
    assert meta.vintage == date_update("QCL")
    assert meta.total is None
    assert meta.request == {
        "lang": "en",
        "domain_code": "QCL",
        "area": "231",
        "item": "15",
        "element": "2510",
        "year": "2015,2016,2017,2018,2019,2020,2021",
        **SENT_OPTIONS,
    }


@pytest.mark.usefixtures("qcl_years")
def test_get_data_dates_its_answer_by_the_older_of_its_two_reads(
    replay_fixture: ReplayFixture,
) -> None:
    """``meta.retrieved_at`` is the time of the older read, here the kept release date.

    ``list_domains`` keeps the ``groupsanddomains`` answer in the client's cache first, so
    the data answer that ``get_data`` reads after it is the newer of the two, and the
    envelope states the time of the kept one (conventions §4).
    """
    replay_fixture(GET_DATA, QCL)
    domains = replay_fixture(DOMAINS, "all")
    kept = list_domains()
    between = datetime.now(UTC)
    result = get_data("QCL", **QCL_ARGUMENTS)
    assert domains.call_count == 1, "the release date is read from the kept answer"
    assert result.meta.vintage == date_update("QCL")
    assert result.meta.retrieved_at == kept.meta.retrieved_at, "the older read's time"
    assert result.meta.retrieved_at <= between, "older than the data request"


@pytest.mark.usefixtures("qcl_years")
def test_a_later_data_call_is_dated_by_the_release_date_an_earlier_call_kept(
    replay_fixture: ReplayFixture,
) -> None:
    """The order of a live run: a first ``get_data`` keeps the domains' release dates, and a
    later one of another domain reads its data fresh and its release date from the cache.

    The later answer is dated by the kept read, before the later call's window began and
    within the cache's lifetime of it (conventions §4); a test that asserted the call's own
    window would fail once the window begins past its slack.
    """
    replay_fixture(GET_DATA, QCL)
    replay_fixture(GET_DATA, "PP_231_2020_page_size_2")
    domains = replay_fixture(DOMAINS, "all")
    get_data("QCL", **QCL_ARGUMENTS)
    before = datetime.now(UTC)
    later = get_data("PP", area=231, year=2020, page_size=2, page_number=1)
    after = datetime.now(UTC)
    kept = list_domains()
    assert domains.call_count == 1, "the release dates are read once and kept"
    assert later.meta.retrieved_at == kept.meta.retrieved_at, "dated by the kept read"
    assert later.meta.retrieved_at < before, "before the later call's window"
    cache = config.cache
    assert isinstance(cache, MemoryCache)
    seconds = cache.lifetimes["/"]
    assert seconds is not None, "the data's and the release dates' lifetime"
    lifetime = timedelta(seconds=seconds)
    assert before - lifetime <= later.meta.retrieved_at <= after, "within the cache's lifetime"


def load_live() -> ModuleType:
    """``tests/test_live.py`` as a module, for its helpers; none of its tests runs here."""
    spec = importlib.util.spec_from_file_location("live", Path(__file__).parent / "test_live.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.usefixtures("qcl_years")
@pytest.mark.anyio
async def test_the_live_assertion_refuses_an_answer_dated_by_its_data_read_alone(
    replay_fixture: ReplayFixture,
) -> None:
    """In the order of a live run, the live tests' assertion holds the answer to the older of
    its two reads, which the cache gives back without a request, and refuses the data read's
    own time, the fault of https://github.com/xippios/sdk-faostat/issues/68."""
    live = load_live()
    replay_fixture(GET_DATA, QCL)
    data_route = replay_fixture(GET_DATA, "PP_231_2020_page_size_2")
    domains = replay_fixture(DOMAINS, "all")
    await tasks.get_data_async("QCL", **QCL_ARGUMENTS)
    later = await tasks.get_data_async("PP", area="231", year=2020, page_size=2, page_number=1)
    data = await api.get_data.get_data(
        "en",
        "PP",
        area="231",
        year="2020",
        page_size=2,
        page_number=1,
        show_codes=True,
        show_unit=True,
        show_flags=True,
        show_notes=True,
        null_values=False,
        output_type="objects",
    )
    kept = await api.get_groupsanddomains.get_groupsanddomains("en")
    assert (data_route.call_count, domains.call_count) == (1, 1), "both read back from the cache"
    assert kept.retrieved_at < data.retrieved_at, "the release date is the older read"
    live.assert_dated_by_its_reads(later.meta.retrieved_at, data.retrieved_at, kept.retrieved_at)
    with pytest.raises(AssertionError):
        live.assert_dated_by_its_reads(data.retrieved_at, data.retrieved_at, kept.retrieved_at)


@pytest.mark.usefixtures("qcl_years")
def test_get_data_page(replay_fixture: ReplayFixture) -> None:
    case = "QCL_page_2"
    route = replay_fixture(GET_DATA, case)
    replay_fixture(DOMAINS, "all")
    result = get_data("QCL", **QCL_ARGUMENTS, page_size=2, page_number=2)
    assert sent_query(route) == recorded_query(recorded(GET_DATA, case))
    assert sent_query(route)["page_size"] == "2"
    assert sent_query(route)["page_number"] == "2"
    assert result.data == recorded_rows(case)
    assert [row.year for row in result.data] == ["2017", "2018"], "rows 3 and 4 of the 7"
    assert result.meta.request["page_size"] == 2
    assert result.meta.request["page_number"] == 2
    assert result.meta.total is None


@pytest.mark.parametrize(
    ("paging", "case"),
    [
        ({"page_number": 2}, "QCL_page_number_alone"),
        ({"page_size": 0, "page_number": 1}, "QCL_page_size_0"),
        ({"page_size": 2, "page_number": 0}, "QCL_page_number_0"),
    ],
)
def test_faostat_answers_a_paging_without_a_page_with_every_row(
    paging: dict[str, int], case: str
) -> None:
    """The recordings of three pagings that ``get_data`` refuses: FAOSTAT answered each with
    every row of the query, its seven years, as if it had been sent unpaged."""
    query = recorded_query(recorded(GET_DATA, case))
    assert {name: query[name] for name in paging} == {
        name: str(value) for name, value in paging.items()
    }
    assert "page_size" in paging or "page_size" not in query
    assert [row.year for row in recorded_rows(case)] == [str(year) for year in range(2015, 2022)]


@pytest.mark.anyio
async def test_the_wrapper_raises_faostats_refusal_of_a_negative_page_number(
    replay_fixture: ReplayFixture,
) -> None:
    """The recorded HTTP 500 to ``page_number=-1``, a fault of FAOSTAT's own query, reaches
    only a caller of the wrapper: core's client asks as often as after any 5xx, and
    ``classify`` leaves the last answer to it."""
    case = "QCL_page_number_minus_1"
    query = recorded_query(recorded(GET_DATA, case))
    route = replay_fixture(GET_DATA, case)
    with pytest.raises(UpstreamError) as raised:
        await api.get_data.get_data(
            "en",
            "QCL",
            area="231",
            element="2510",
            item="15",
            year=query["year"],
            page_size=2,
            page_number=-1,
            show_codes=True,
            show_unit=True,
            show_flags=True,
            show_notes=True,
            output_type="objects",
        )
    assert sent_query(route) == query
    assert raised.value.status == 500
    assert "Incorrect syntax near" in str(raised.value.body)
    assert route.call_count == config.retry.max_attempts


@pytest.mark.parametrize(
    ("paging", "start"),
    [
        ({"page_number": 2}, "page_number=2 pages nothing without page_size"),
        ({"page_size": 0, "page_number": 1}, "page_size=0 holds no row"),
        ({"page_size": 0}, "page_size=0 holds no row"),
        ({"page_size": -1, "page_number": 1}, "page_size=-1 holds no row"),
        ({"page_size": 2, "page_number": 0}, "page_number=0 names no page"),
        ({"page_size": 2, "page_number": -1}, "page_number=-1 names no page"),
        ({"page_number": 0}, "page_number=0 names no page"),
    ],
)
def test_get_data_refuses_a_paging_without_a_page_before_sending(
    respx_mock: respx.MockRouter, paging: dict[str, Any], start: str
) -> None:
    """``page_number`` without ``page_size``, and either of them below 1, are refused, since
    FAOSTAT answered the first, ``page_size=0`` and ``page_number=0`` with every row, and
    ``page_number=-1`` with HTTP 500 (https://github.com/xippios/sdk-faostat/issues/24,
    https://github.com/xippios/sdk-faostat/issues/115)."""
    with pytest.raises(InvalidRequestError) as raised:
        get_data("QCL", **QCL_ARGUMENTS, **paging)
    assert str(raised.value).startswith(start), str(raised.value)
    assert str(raised.value).endswith(NOTHING_SENT)
    assert not respx_mock.calls, "nothing sent, not even the login or the structure"


FS_ELEMENTS: dict[str, Any] = {"domain_code": "FS", "area": "2", "element": ["6120", "6121"]}
"""Two element codes of FS, the second the code that its rows print, which no filter takes."""
FS_REFUSAL = "InvalidRequestError: '6121' is not a code of FS's element list."
"""How the refusal of ``FS_ELEMENTS`` begins, its class named."""


def mount_fs_elements(replay_fixture: ReplayFixture) -> None:
    """FS's structure and element list, which ``get_data`` reads before the data to check two
    element codes.

    NOT RECORDED: FS's structure, recorded with ``full=true``, which the call does not
    send, serves the path without it, its ids the same (conventions §10, kind 3).
    """
    replay_fixture(DIMENSIONS, "FS_full")
    replay_fixture("get_code_list", "element_FS")


@pytest.mark.anyio
async def test_get_data_tool_answers_a_refusal_as_text(
    replay_fixture: ReplayFixture, respx_mock: respx.MockRouter
) -> None:
    mount_fs_elements(replay_fixture)
    text = await mcp_call_text(server, "faostat_get_data", FS_ELEMENTS)
    assert text.startswith(f"error: {FS_REFUSAL}"), text
    assert 'list_codes("FS", "element")' in text
    assert not [call for call in respx_mock.calls if "/data/" in call.request.url.path]


def test_get_data_route_answers_a_refusal_with_422(
    replay_fixture: ReplayFixture, respx_mock: respx.MockRouter
) -> None:
    mount_fs_elements(replay_fixture)
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as http:
        answered = http.post("/faostat/get_data", json=FS_ELEMENTS)
    assert answered.status_code == 422
    assert FS_REFUSAL.partition(": ")[2] in answered.json()["detail"]
    assert not [call for call in respx_mock.calls if "/data/" in call.request.url.path]


def test_get_data_pp_keeps_its_months_columns(replay_fixture: ReplayFixture) -> None:
    case = "PP_231_2020_page_size_2"
    route = replay_fixture(GET_DATA, case)
    replay_fixture(DOMAINS, "all")
    result = get_data("PP", area=231, year=2020, page_size=2, page_number=1)
    assert sent_query(route) == recorded_query(recorded(GET_DATA, case))
    assert result.data == recorded_rows(case)
    assert len(result.data) == 2
    assert all(row.months_code is not None and row.months is not None for row in result.data)
    assert {row.note for row in result.data} == {None}, "PP prints no Note"
    assert all(isinstance(row.value_number, Decimal) for row in result.data)
    assert result.meta.vintage == date_update("PP")


@pytest.mark.parametrize("case", [QCL, "PP_231_2020_page_size_2"])
def test_the_recorded_rows_print_no_column_beyond_the_named_ones(case: str) -> None:
    assert {row.columns == {} for row in recorded_rows(case)} == {True}


def test_get_data_with_fao_coding_systems_keeps_the_coded_columns(
    replay_fixture: ReplayFixture,
) -> None:
    """``area_cs=FAO`` and ``item_cs=FAO``: the recorded rows print both code columns renamed,
    the two systems checked against QCL's structure first."""
    case = "QCL_231_FAO_15_FAO_2510_2020"
    route = replay_fixture(GET_DATA, case)
    replay_fixture(DIMENSIONS, "QCL")
    replay_fixture(DOMAINS, "all")
    result = get_data(
        "QCL", area="231", area_cs="FAO", item="15", item_cs="FAO", element="2510", year=2020
    )
    assert sent_query(route) == recorded_query(recorded(GET_DATA, case))
    printed = json.loads(recorded(GET_DATA, case).response.body)["data"]
    assert len(result.data) == len(printed) == 1
    row, recorded_row = result.data[0], printed[0]
    assert row.area_code is None
    assert row.item_code is None
    assert row.columns == {
        "Area Code (FAO)": recorded_row["Area Code (FAO)"],
        "Item Code (FAO)": recorded_row["Item Code (FAO)"],
    }
    assert row.area == recorded_row["Area"]
    assert row.value == recorded_row["Value"]
    assert row.value_number == Decimal(recorded_row["Value"])
    assert result.meta.request["area_cs"] == "FAO"
    assert result.meta.request["item_cs"] == "FAO"


def test_a_coded_column_is_kept_in_columns_and_its_field_is_none() -> None:
    """QCL's first recorded row with its area code under the header the M49 answer prints.

    An in-memory mapping, no fixture: the value is the row's own, the test is about where
    the column lands.
    """
    printed = json.loads(recorded(GET_DATA, QCL).response.body)["data"][0]
    coded = next(
        column.key
        for column in recorded_dsd("QCL_840_M49_15_2510_2020")
        if column.key.startswith("Area Code")
    )
    renamed = {coded if header == "Area Code" else header: v for header, v in printed.items()}
    row = DataRecord.model_validate(renamed)
    assert row.area_code is None
    assert row.columns == {coded: printed["Area Code"]}
    assert row.item_code == printed["Item Code"], "the other columns as before"


def test_a_column_no_field_names_is_kept_in_columns() -> None:
    """A row as an in-memory mapping: QCL's first row and one column more.

    The row is an input of the test, not an answer from FAOSTAT.
    """
    printed = json.loads(recorded(GET_DATA, QCL).response.body)["data"][0]
    row = DataRecord.model_validate({**printed, "Extra Column": "x", "Other": None})
    assert row.columns == {"Extra Column": "x", "Other": None}
    assert row.area_code == printed["Area Code"]
    assert not set(row.columns) & set(printed), "no named column is in columns too"
    assert DataRecord.model_validate(row.model_dump()) == row, "a dump by name round-trips"
    assert row.model_dump(mode="json")["columns"] == {"Extra Column": "x", "Other": None}


@pytest.mark.parametrize(
    "arguments",
    [{}, {"area": None, "item": None, "element": None, "year": None}, {"page_size": 2}],
)
def test_get_data_without_a_filter_is_refused_before_sending(
    respx_mock: respx.MockRouter, arguments: dict[str, Any]
) -> None:
    with pytest.raises(InvalidRequestError) as raised:
        get_data("QCL", **arguments)
    assert f'"{FILTER_REFUSAL}"' in str(raised.value)
    assert str(raised.value).endswith(
        f"pass area, item, element, year or a dimension's id in filters. {NOTHING_SENT}"
    )
    assert not respx_mock.calls, "nothing sent, not even the login"


@pytest.mark.parametrize("empty", [[], "", ",", [" , "]])
def test_get_data_an_empty_filter_is_refused_before_sending(
    respx_mock: respx.MockRouter, empty: Any
) -> None:
    with pytest.raises(InvalidRequestError) as raised:
        get_data("QCL", area="231", year=empty)
    assert str(raised.value) == (
        f"year lists no code: give one code or several, or leave year out. {NOTHING_SENT}"
    )
    assert not respx_mock.calls


@pytest.mark.parametrize(
    ("domain_code", "arguments", "name", "listed"),
    [
        ("QCL", {"area": "231,79"}, "area", ["231", "79"]),
        ("QV", {"area": "231,79"}, "area", ["231", "79"]),
        ("QCL", {"area": "231", "year": "2019,2020"}, "year", ["2019", "2020"]),
        ("QV", {"area": ["231", "79,4"]}, "area", ["231", "79", "4"]),
        ("QCL", {"area": "231,"}, "area", ["231"]),
        ("QV", {"item": " 15 , 56 "}, "item", ["15", "56"]),
    ],
)
def test_a_comma_text_is_refused_for_every_domain_naming_the_list(
    respx_mock: respx.MockRouter,
    domain_code: str,
    arguments: dict[str, Any],
    name: str,
    listed: list[str],
) -> None:
    """Several codes are a list, whatever the domain and the filter (conventions §2)."""
    with pytest.raises(InvalidRequestError) as raised:
        get_data(domain_code, **arguments)
    assert not isinstance(raised.value, UnknownCode)
    assert str(raised.value).startswith(
        f"{name} takes several codes as a list, {json.dumps(listed)}"
    )
    assert str(raised.value).endswith(NOTHING_SENT)
    assert not respx_mock.calls, "nothing sent, not even the login"


def test_get_data_an_unknown_domain_is_not_found(replay_fixture: ReplayFixture) -> None:
    case = "XXX_unknown_domain_500"
    route = replay_fixture(GET_DATA, case)
    domains = replay_fixture(DOMAINS, "all")
    with pytest.raises(NotFoundError) as raised:
        get_data("XXX", area="231")
    assert sent_query(route) == recorded_query(recorded(GET_DATA, case))
    assert "no domain 'XXX'" in str(raised.value)
    assert domains.call_count == 0, "no release date looked up for a refused query"


@pytest.mark.anyio
async def test_the_wrapper_maps_upstream_refusal_of_a_query_without_a_filter(
    replay_fixture: ReplayFixture,
) -> None:
    route = replay_fixture(GET_DATA, "no_filter_500")
    with pytest.raises(InvalidRequestError) as raised:
        await api.get_data.get_data("en", "QCL")
    assert sent_query(route) == {}
    assert route.call_count == 1, "classify ends core's retries of the 500"
    assert FILTER_REFUSAL in str(raised.value)


def test_get_data_vintage_is_none_for_a_domain_the_list_lacks(
    replay_fixture: ReplayFixture,
) -> None:
    """The QCL rows served at an unlisted domain's path: the release date look-up finds none.

    NOT RECORDED: the recorded QCL answer served at QCX's path, as FAOSTAT answers the data
    of any domain alike, while the list of domains lacks QCX, and to one year, which reads no
    list first (conventions §10, kind 3).
    """
    domain = "QCX"
    assert domain not in {row.domain_code for row in recorded_domains()}
    fixture = recorded(GET_DATA, QCL)
    replay_fixture(GET_DATA, QCL, url=fixture.request.url.replace("/data/QCL?", f"/data/{domain}?"))
    replay_fixture(DOMAINS, "all")
    result = get_data(domain, **{**QCL_ARGUMENTS, "year": 2020})
    assert result.meta.vintage is None


@pytest.mark.usefixtures("qcl_years")
def test_get_data_vintage_is_the_date_update_as_faostat_sends_it(
    replay_fixture: ReplayFixture, respx_mock: respx.MockRouter
) -> None:
    """NOT RECORDED: the recorded list of domains with QCL's ``date_update`` changed in memory
    to a time, a form FAOSTAT was not seen to send (conventions §10, kind 4)."""
    replay_fixture(GET_DATA, QCL)
    body = json.loads(recorded(DOMAINS, "all").response.body)
    for row in body["data"]:
        if row["domain_code"] == "QCL":
            row["date_update"] = "2025-12-31T00:00:00"
    respx_mock.get(f"{BASE_URL}/en/groupsanddomains").mock(
        return_value=httpx.Response(200, json=body)
    )
    result = get_data("QCL", **QCL_ARGUMENTS)
    assert result.meta.vintage == "2025-12-31T00:00:00", "the text as sent, not re-printed"


@pytest.mark.usefixtures("qcl_years")
def test_get_data_names_no_code_in_meta_names(replay_fixture: ReplayFixture) -> None:
    replay_fixture(GET_DATA, QCL)
    replay_fixture(DOMAINS, "all")
    result = get_data("QCL", **QCL_ARGUMENTS)
    assert result.meta.names == {}, "the name stands on the row, as FAOSTAT sends it"
    assert {row.area for row in result.data} == {"United States of America"}


@pytest.mark.usefixtures("qcl_years")
@pytest.mark.anyio
async def test_get_data_tool_end_to_end(replay_fixture: ReplayFixture) -> None:
    # NOT RECORDED: the recorded answer serves two years where it recorded seven, and the test
    # asserts the years sent (conventions §10, kind 3).
    route = replay_fixture(GET_DATA, QCL)
    replay_fixture(DOMAINS, "all")
    payload = await mcp_call(
        server,
        "faostat_get_data",
        {
            "domain_code": "QCL",
            "area": "231",
            "element": "2510",
            "item": "15",
            "year": [2015, 2021],
        },
    )
    assert sent_query(route)["year"] == "2015,2021"
    assert len(payload["data"]) == 7, "the recorded answer, served whatever the years"
    assert payload["data"][0]["value"] == "55839540", "the text as FAOSTAT prints it"
    number = payload["data"][0]["value_number"]
    assert (number, type(number)) == (55839540, int), "a Decimal without a fraction is an integer"
    assert payload["data"][0]["element_code"] == "5510"
    assert payload["data"][0]["columns"] == {}
    assert "note" not in payload, "7 rows, under the cap"
    assert payload["meta"]["endpoint"] == "get_data"
    assert payload["meta"]["vintage"] == date_update("QCL")
    assert payload["meta"]["published_at"] is None


@pytest.mark.usefixtures("qcl_years")
@pytest.mark.anyio
async def test_get_data_tool_cap_note_names_paging(replay_fixture: ReplayFixture) -> None:
    """``MCP_CAPS``'s note, through a server built as ``mcp.py`` builds it, rows cut to 2."""
    replay_fixture(GET_DATA, QCL)
    replay_fixture(DOMAINS, "all")
    cap = tasks.MCP_CAPS["get_data"]
    assert cap.max_rows == 200
    narrow = build_server(
        ToolSet(SOURCE, [tasks.get_data], caps={"get_data": dataclasses.replace(cap, max_rows=2)})
    )
    payload = await mcp_call(narrow, "faostat_get_data", {"domain_code": "QCL", **QCL_ARGUMENTS})
    assert len(payload["data"]) == 2
    shown = f"showing 2 of 7 rows (cap: 2 rows or {cap.max_bytes} bytes)"
    assert payload["note"] == f"{shown}; {cap.note}"
    assert "page_size and page_number" in payload["note"]
    assert "offset" not in payload["note"], "FAOSTAT's own paging, no offset of the adapter's"


@pytest.mark.usefixtures("qcl_years")
def test_get_data_route_takes_a_json_body(replay_fixture: ReplayFixture) -> None:
    """The filters take lists, so the route is a POST (sdk-core ADR-0007)."""
    route = replay_fixture(GET_DATA, QCL)
    replay_fixture(DOMAINS, "all")
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as http:
        answered = http.post("/faostat/get_data", json={"domain_code": "QCL", **QCL_ARGUMENTS})
    assert answered.status_code == 200
    assert sent_query(route) == recorded_query(recorded(GET_DATA, QCL))
    assert len(answered.json()["data"]) == 7
