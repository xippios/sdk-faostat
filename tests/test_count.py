"""Replay tests of ``count_data``, the number of rows a query has, before they are fetched.

``count_data`` sends ``get_data``'s request with ``no_records=true``, which FAOSTAT answers
with one row, ``{"NoRecords": N}``, and no ``metadata.dsd``
(https://github.com/xippios/sdk-faostat/issues/24). The fixtures were recorded on 2026-12-03
through the package's client, with the FAO account's token:
``tests/fixtures/get_data/QCL_231_2510_15_no_records``, the small count, wheat production in
the United States of America from 2015 to 2021, and ``QCL_2510_no_records``, the large count,
every row of QCL's element 2510, which FAOSTAT prints with a fraction part. The structure
(``tests/fixtures/get_dimensions/QCL``), QCL's lists (``tests/fixtures/get_code_list/``) and
the list of domains (``tests/fixtures/get_groupsanddomains/all``) are those that
``get_data``'s tests replay. Every expected count, code and label is read from the
recordings, never pinned beside them.
"""

import inspect
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx
from xippios.core import InvalidRequestError
from xippios.core.testing import (
    Fixture,
    ReplayFixture,
    load_fixture,
    mcp_call,
    recorded_query,
    sent_query,
)

from xippios.faostat import count_data, tasks
from xippios.faostat._client import BASE_URL, FILTER_REFUSAL, auth
from xippios.faostat.mcp import server
from xippios.faostat.models import CodeResponse, NoRecordsResponse

FIXTURES = Path(__file__).parent / "fixtures"
GET_DATA = "get_data"
DIMENSIONS = "get_dimensions"
CODES = "get_code_list"
DOMAINS = "get_groupsanddomains"
API = httpx.URL(BASE_URL).path
SMALL = "QCL_231_2510_15_no_records"
LARGE = "QCL_2510_no_records"
QCL_YEARS = list(range(2015, 2022))
SMALL_ARGUMENTS: dict[str, Any] = {
    "area": "231",
    "item": "15",
    "element": "2510",
    "year": QCL_YEARS,
}
SENT_OPTIONS = {
    "show_codes": True,
    "show_unit": True,
    "show_flags": True,
    "show_notes": True,
    "output_type": "objects",
    "null_values": False,
}
NOTHING_SENT = "Nothing was sent."
STRUCTURE_ASKED = "Its structure was asked for, and no data was asked for."


def recorded(endpoint: str, case: str) -> Fixture:
    return load_fixture(FIXTURES / endpoint / f"{case}.json")


def printed_count(case: str) -> Any:
    """The count as the recorded answer prints it, a JSON number, ``7`` or ``1643610.0``."""
    return json.loads(recorded(GET_DATA, case).response.body)["data"][0]["NoRecords"]


def labels(case: str) -> dict[str, str]:
    """The recorded code list ``case``'s codes to their labels, a code's first, as a refusal
    shows them: runs of white space collapsed."""
    named: dict[str, str] = {}
    for code in CodeResponse.model_validate_json(recorded(CODES, case).response.body).data:
        named.setdefault(code.code, " ".join(code.label.split()))
    return named


def date_update(domain: str) -> str | None:
    """The domain's ``date_update`` as the recorded list of domains prints it."""
    printed = json.loads(recorded(DOMAINS, "all").response.body)["data"]
    found: str | None = next(
        row.get("date_update") for row in printed if row["domain_code"] == domain
    )
    return found


def requests(router: respx.MockRouter) -> list[str]:
    """The path of every request sent but the login's, oldest first, below ``/api/v1``."""
    paths = [call.request.url.path.removeprefix(API) for call in router.calls]
    return [path for path in paths if path != "/auth/login"]


def counted(router: respx.MockRouter, count: int) -> respx.Route:
    """Mount the recorded small count at ``get_data``'s path of QCL, whatever the query, with
    ``NoRecords`` changed to ``count``.

    NOT RECORDED: the recorded small count changed in memory to another count, which FAOSTAT
    was not seen to send for QCL (conventions §10, kind 4).
    """
    fixture = recorded(GET_DATA, SMALL)
    body = json.loads(fixture.response.body)
    body["data"][0]["NoRecords"] = count
    url = httpx.URL(fixture.request.url)
    return router.route(method="GET", host=url.host, path=url.path).mock(
        return_value=httpx.Response(200, headers=fixture.response.headers, json=body)
    )


@pytest.fixture(autouse=True)
def logged_in(replay_fixture: ReplayFixture) -> Iterator[None]:
    """Every test logs in through the recorded login, the process's token forgotten around it."""
    auth.reset()
    replay_fixture("auth_login", "login")
    yield
    auth.reset()


# The recorded counts


def test_count_data_counts_a_small_query(
    replay_fixture: ReplayFixture, respx_mock: respx.MockRouter
) -> None:
    """Seven years of one area, item and element: the structure and the year list first, as
    ``get_data`` checks a filter of several years, then the count and the release date."""
    replay_fixture(DIMENSIONS, "QCL")
    replay_fixture(CODES, "year_QCL")
    route = replay_fixture(GET_DATA, SMALL)
    replay_fixture(DOMAINS, "all")
    result = count_data("QCL", **SMALL_ARGUMENTS)
    assert sent_query(route) == recorded_query(recorded(GET_DATA, SMALL))
    assert sent_query(route)["no_records"] == "true"
    assert result.data == printed_count(SMALL)
    assert type(result.data) is int
    assert result.meta.total == result.data, "meta.total repeats the count"
    assert requests(respx_mock) == [
        "/en/dimensions/QCL",
        "/en/codes/year/QCL",
        "/en/data/QCL",
        "/en/groupsanddomains",
    ]
    meta = result.meta
    assert meta.endpoint == "get_data"
    assert meta.vintage == date_update("QCL")
    assert meta.published_at is None
    assert meta.names == {}, "a count of rows names no code"
    assert meta.request == {
        "lang": "en",
        "domain_code": "QCL",
        "area": "231",
        "item": "15",
        "element": "2510",
        "year": ",".join(str(year) for year in QCL_YEARS),
        **SENT_OPTIONS,
        "no_records": True,
    }


def test_count_data_reads_a_large_count_printed_with_a_fraction_as_a_whole_number(
    replay_fixture: ReplayFixture, respx_mock: respx.MockRouter
) -> None:
    """Every row of QCL's element 2510: FAOSTAT prints ``1643610.0``, the task returns the
    whole number. One code per filter, and the structure read first, since a count prints no
    column that would name a filter's dimension."""
    replay_fixture(DIMENSIONS, "QCL")
    route = replay_fixture(GET_DATA, LARGE)
    replay_fixture(DOMAINS, "all")
    printed = printed_count(LARGE)
    assert isinstance(printed, float), "the recording prints a fraction part"
    result = count_data("QCL", element="2510")
    assert sent_query(route) == recorded_query(recorded(GET_DATA, LARGE))
    assert result.data == int(printed)
    assert type(result.data) is int
    assert result.meta.total == result.data
    assert requests(respx_mock) == ["/en/dimensions/QCL", "/en/data/QCL", "/en/groupsanddomains"]


def test_the_count_answer_holds_one_row_and_no_dsd() -> None:
    """The model reads the recorded answers' one row; their metadata has no ``dsd``."""
    for case in (SMALL, LARGE):
        body = recorded(GET_DATA, case).response.body
        assert "dsd" not in json.loads(body)["metadata"]
        answer = NoRecordsResponse.model_validate_json(body)
        assert [row.no_records for row in answer.data] == [int(printed_count(case))]


@pytest.mark.anyio
async def test_count_data_tool_end_to_end(replay_fixture: ReplayFixture) -> None:
    replay_fixture(DIMENSIONS, "QCL")
    replay_fixture(GET_DATA, LARGE)
    replay_fixture(DOMAINS, "all")
    payload = await mcp_call(
        server, "faostat_count_data", {"domain_code": "QCL", "element": "2510"}
    )
    assert payload["data"] == int(printed_count(LARGE))
    assert payload["meta"]["total"] == payload["data"]
    assert payload["meta"]["endpoint"] == "get_data"


# A count of none


def test_a_count_of_none_to_right_codes_names_each_code(
    replay_fixture: ReplayFixture, respx_mock: respx.MockRouter
) -> None:
    """As ``get_data``'s answer without rows: each filter's list is read after the count, and
    every code, being right, is named in ``meta.names``."""
    replay_fixture(DIMENSIONS, "QCL")
    for dimension in ("year", "area", "item", "element"):
        replay_fixture(CODES, f"{dimension}_QCL")
    counted(respx_mock, 0)
    replay_fixture(DOMAINS, "all")
    result = count_data("QCL", **SMALL_ARGUMENTS)
    assert (result.data, result.meta.total) == (0, 0)
    assert result.meta.names == {
        "area": {"231": labels("area_QCL")["231"]},
        "item": {"15": labels("item_QCL")["15"]},
        "element": {"2510": labels("element_QCL")["2510"]},
        "year": {str(year): labels("year_QCL")[str(year)] for year in QCL_YEARS},
    }
    assert len(requests(respx_mock)) == 7, "the structure, four lists, the count, the date"


def test_a_count_of_none_to_a_wrong_code_is_refused_naming_the_closest(
    replay_fixture: ReplayFixture, respx_mock: respx.MockRouter
) -> None:
    """The element code that QCL's rows print is no filter code: a count of none has each
    filter's list read, and the refusal names the count it follows."""
    replay_fixture(DIMENSIONS, "QCL")
    for dimension in ("area", "item", "element"):
        replay_fixture(CODES, f"{dimension}_QCL")
    counted(respx_mock, 0)
    domains = replay_fixture(DOMAINS, "all")
    with pytest.raises(InvalidRequestError) as raised:
        count_data("QCL", area="231", item="15", element="5510")
    message = str(raised.value)
    assert message.startswith("'5510' is not a code of QCL's element list. Did you mean ")
    assert f"FAOSTAT counted no rows for GET {API}/en/data/QCL" in message
    assert 'list_codes("QCL", "element")' in message
    assert domains.call_count == 0, "no release date for a refused count"
    assert requests(respx_mock) == [
        "/en/dimensions/QCL",
        "/en/data/QCL",
        "/en/codes/area/QCL",
        "/en/codes/item/QCL",
        "/en/codes/element/QCL",
    ]


# Refusals before the count


def test_a_dimension_the_dataset_lacks_is_refused_before_the_count(
    replay_fixture: ReplayFixture, respx_mock: respx.MockRouter
) -> None:
    """FAOSTAT ignores a filter by a dimension that the dataset lacks, so its count would count
    rows the filter does not hold: the structure refuses it first."""
    replay_fixture(DIMENSIONS, "QCL")
    with pytest.raises(InvalidRequestError) as raised:
        count_data("QCL", area="231", filters={"month": "7001"})
    message = str(raised.value)
    assert message.startswith("QCL has no dimension 'month' to filter by")
    assert STRUCTURE_ASKED in message
    assert requests(respx_mock) == ["/en/dimensions/QCL"]


@pytest.mark.parametrize(
    "arguments", [{}, {"area": None, "item": None, "element": None, "year": None}]
)
def test_count_data_without_a_filter_is_refused_before_sending(
    respx_mock: respx.MockRouter, arguments: dict[str, Any]
) -> None:
    with pytest.raises(InvalidRequestError) as raised:
        count_data("QCL", **arguments)
    assert f'"{FILTER_REFUSAL}"' in str(raised.value)
    assert str(raised.value).endswith(NOTHING_SENT)
    assert not respx_mock.calls, "nothing sent, not even the login"


@pytest.mark.parametrize(
    ("option", "sender"),
    [
        ("no_records", "count_data"),
        ("page_size", "get_data"),
        ("show_codes", "get_data"),
        ("area", "get_data"),
    ],
)
def test_count_data_refuses_a_filter_of_a_parameter_the_package_sends(
    respx_mock: respx.MockRouter, option: str, sender: str
) -> None:
    """``no_records`` above all, which ``count_data`` sends ``true`` for the count itself, and
    the parameters of ``get_data``'s request, which the refusal names as ``get_data``'s."""
    with pytest.raises(InvalidRequestError) as raised:
        count_data("QCL", item="15", filters={option: "false"})
    assert str(raised.value).startswith(
        f"filters[{option!r}]: {sender} (over MCP, the tool faostat_{sender}) sends {option} itself"
    )
    assert str(raised.value).endswith(NOTHING_SENT)
    assert not respx_mock.calls


def test_count_data_takes_the_arguments_that_decide_which_rows_come() -> None:
    """The filters and ``null_values``; not ``area_cs`` and ``item_cs``, which choose only the
    codes the rows print, nor the paging or ``lang``, which choose a page and the labels."""
    parameters = inspect.signature(tasks.count_data).parameters
    assert list(parameters) == [
        "domain_code",
        "area",
        "item",
        "element",
        "year",
        "filters",
        "null_values",
    ]
    assert all(
        parameter.kind is inspect.Parameter.KEYWORD_ONLY
        for name, parameter in parameters.items()
        if name != "domain_code"
    )
