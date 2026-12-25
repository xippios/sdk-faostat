"""Replay tests of ``get_series``, one ``get_data`` request for a yearly series.

``get_series`` replays ``tests/fixtures/get_data/QCL_231_2510_15_2015_2021``, wheat
production in the United States of America over seven years (7 rows), recorded on 2026-10-29
through the package's client with the FAO account's token. It reads QCL's structure
(``tests/fixtures/get_dimensions/QCL``) first, which tells it that QCL has ``year``, the
recorded query being the year list ``since=2015, until=2021`` sends: the route matches the
recorded ``area``, ``item``, ``element`` and ``year`` (``match_params``), so a request with
other years finds no route. Without ``since`` and ``until`` the same answer is served at its
path, whatever the query, and the test checks that no ``year`` filter was sent; the refusals
of the arguments send nothing. The check of the codes replays ``QCL_element_5510_empty``, an
answer without rows, and QCL's lists (``tests/fixtures/get_code_list/``). FS's periods, by its
``year3`` codes, are ``tests/test_filters.py``'s.
"""

import dataclasses
import json
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import respx
from xippios.core import InvalidRequestError, UnknownCode
from xippios.core.mcp import ToolSet, build_server
from xippios.core.testing import (
    Fixture,
    ReplayFixture,
    assert_time_between,
    load_fixture,
    mcp_call,
    recorded_query,
    sent_query,
)

from xippios.faostat import get_series, tasks
from xippios.faostat._client import SOURCE
from xippios.faostat.mcp import server
from xippios.faostat.models import DataRecord, DataResponse

pytestmark = pytest.mark.usefixtures("logged_in")

FIXTURES = Path(__file__).parent / "fixtures"
GET_DATA = "get_data"
DOMAINS = "get_groupsanddomains"
DIMENSIONS = "get_dimensions"
QCL = "QCL_231_2510_15_2015_2021"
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
SERIES: dict[str, Any] = {"domain_code": "QCL", "area": "231", "item": "15", "element": "2510"}
"""``get_series``'s domain, area, item and element: wheat production in the United States."""
SERIES_FILTERS = ["area", "item", "element", "year"]
"""The recorded query parameters a ``get_series`` replay must send as recorded."""


def recorded(endpoint: str, case: str) -> Fixture:
    return load_fixture(FIXTURES / endpoint / f"{case}.json")


def recorded_rows(case: str) -> list[DataRecord]:
    return DataResponse.model_validate_json(recorded(GET_DATA, case).response.body).data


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


def test_get_series_qcl(replay_fixture: ReplayFixture) -> None:
    route = replay_fixture(GET_DATA, QCL, match_params=SERIES_FILTERS)
    domains = replay_fixture(DOMAINS, "all")
    structure = replay_fixture(DIMENSIONS, "QCL")
    before = datetime.now(UTC)
    result = get_series(**SERIES, since=2015, until=2021)
    after = datetime.now(UTC)
    assert route.call_count == 1
    assert sent_query(route) == recorded_query(recorded(GET_DATA, QCL))
    assert domains.call_count == 1, "the release date, as get_data looks it up"
    assert structure.call_count == 1, "QCL's dimensions, which name year"
    assert result.data == recorded_rows(QCL)
    assert [row.year for row in result.data] == [str(year) for year in range(2015, 2022)]
    assert {(row.area_code, row.item_code, row.element_code) for row in result.data} == {
        ("231", "15", "5510")
    }, "the answer's element code, not the 2510 sent"
    assert all(isinstance(row.value, str) for row in result.data), "the text as printed"
    assert all(isinstance(row.value_number, Decimal) for row in result.data)
    meta = result.meta
    assert meta.source == SOURCE
    assert meta.endpoint == "get_data"
    assert_time_between(meta.retrieved_at, before, after)
    assert meta.published_at is None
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
        "since": 2015,
        "until": 2021,
    }


def test_get_series_without_since_and_until_sends_no_year_filter(
    replay_fixture: ReplayFixture,
) -> None:
    # NOT RECORDED: the recorded answer serves the query without a year filter, and the test asserts
    # what was sent (conventions §10, kind 3).
    """Every year the domain holds: no ``year`` filter; the recorded answer served at its path."""
    route = replay_fixture(GET_DATA, QCL)
    replay_fixture(DOMAINS, "all")
    result = get_series(**SERIES)
    recorded_filters = recorded_query(recorded(GET_DATA, QCL))
    assert "year" not in sent_query(route)
    assert sent_query(route) == {
        name: value for name, value in recorded_filters.items() if name != "year"
    }
    assert result.data == recorded_rows(QCL)
    assert "year" not in result.meta.request
    assert "since" not in result.meta.request
    assert "until" not in result.meta.request
    assert result.meta.vintage == date_update("QCL")


@pytest.mark.parametrize(
    ("since", "until", "alone"), [(2015, None, "since"), (None, 2021, "until")]
)
def test_get_series_refuses_one_of_since_and_until(
    respx_mock: respx.MockRouter, since: int | None, until: int | None, alone: str
) -> None:
    with pytest.raises(InvalidRequestError) as raised:
        get_series(**SERIES, since=since, until=until)
    message = str(raised.value)
    assert message.startswith("since and until go together: give both"), message
    assert message.endswith(f"{alone} came alone. {NOTHING_SENT}")
    assert not isinstance(raised.value, UnknownCode)
    assert not respx_mock.calls, "nothing sent, not even the login"


def test_get_series_refuses_since_after_until(respx_mock: respx.MockRouter) -> None:
    with pytest.raises(InvalidRequestError) as raised:
        get_series(**SERIES, since=2021, until=2015)
    assert str(raised.value) == (
        "since 2021 is after until 2015: since is the first year of the series and until the "
        f"last. {NOTHING_SENT}"
    )
    assert not respx_mock.calls


def test_get_series_takes_its_codes_by_keyword(respx_mock: respx.MockRouter) -> None:
    with pytest.raises(TypeError):
        get_series("QCL", "231", "15", "2510")  # type: ignore[call-arg]
    assert not respx_mock.calls


def test_get_series_one_year(replay_fixture: ReplayFixture) -> None:
    # NOT RECORDED: the recorded answer serves one year, and the test asserts what was sent
    # (conventions §10, kind 3).
    """``since`` equal to ``until``: one year in the filter."""
    route = replay_fixture(GET_DATA, QCL)
    replay_fixture(DOMAINS, "all")
    replay_fixture(DIMENSIONS, "QCL")
    result = get_series(**SERIES, since=2020, until=2020)
    assert sent_query(route)["year"] == "2020"
    assert result.meta.request["year"] == "2020"
    assert (result.meta.request["since"], result.meta.request["until"]) == (2020, 2020)


def test_get_series_checks_codes_as_get_data_does(replay_fixture: ReplayFixture) -> None:
    """The rows' element code answers no rows, and ``get_data``'s own check refuses it then.

    NOT RECORDED: the recorded answer to ``element=5510`` over seven years serves the series
    from 2015 to 2021 (conventions §10, kind 3).
    """
    replay_fixture(DIMENSIONS, "QCL")
    replay_fixture(GET_DATA, "QCL_element_5510_empty")
    for name in ("area_QCL", "item_QCL", "element_QCL", "year_QCL"):
        replay_fixture("get_code_list", name)
    with pytest.raises(InvalidRequestError) as raised:
        get_series("QCL", area="231", item="15", element="5510", since=2015, until=2021)
    message = str(raised.value)
    assert message.startswith("'5510' is not a code of QCL's element list. Did you mean 2510 ("), (
        message
    )
    assert not isinstance(raised.value, UnknownCode)
    assert "FAOSTAT answered GET /api/v1/en/data/QCL with no rows" in message


@pytest.mark.anyio
async def test_get_series_tool_end_to_end(replay_fixture: ReplayFixture) -> None:
    route = replay_fixture(GET_DATA, QCL, match_params=SERIES_FILTERS)
    replay_fixture(DOMAINS, "all")
    replay_fixture(DIMENSIONS, "QCL")
    payload = await mcp_call(server, "faostat_get_series", {**SERIES, "since": 2015, "until": 2021})
    assert sent_query(route) == recorded_query(recorded(GET_DATA, QCL))
    assert [row["year"] for row in payload["data"]] == [str(year) for year in range(2015, 2022)]
    assert "note" not in payload, "7 rows, under the cap"
    assert payload["meta"]["endpoint"] == "get_data"
    assert payload["meta"]["vintage"] == date_update("QCL")
    assert (payload["meta"]["request"]["since"], payload["meta"]["request"]["until"]) == (
        2015,
        2021,
    )


@pytest.mark.anyio
async def test_get_series_tool_cap_note_names_since_and_until(
    replay_fixture: ReplayFixture,
) -> None:
    """``MCP_CAPS``'s note, through a server built as ``mcp.py`` builds it, rows cut to 2."""
    replay_fixture(GET_DATA, QCL, match_params=SERIES_FILTERS)
    replay_fixture(DOMAINS, "all")
    replay_fixture(DIMENSIONS, "QCL")
    cap = tasks.MCP_CAPS["get_series"]
    assert cap.max_rows == 200
    narrow = build_server(
        ToolSet(
            SOURCE, [tasks.get_series], caps={"get_series": dataclasses.replace(cap, max_rows=2)}
        )
    )
    payload = await mcp_call(narrow, "faostat_get_series", {**SERIES, "since": 2015, "until": 2021})
    assert [row["year"] for row in payload["data"]] == ["2015", "2016"]
    shown = f"showing 2 of 7 rows (cap: 2 rows or {cap.max_bytes} bytes)"
    assert payload["note"] == f"{shown}; {cap.note}"
    assert "narrow since and until, or one code per dimension" in payload["note"]
    assert "offset" not in payload["note"], "unpaged: its answer can pass the cache's bound"


def test_get_series_is_unpaged_since_one_answer_can_pass_the_caches_bound() -> None:
    """A continuation reads the cache only under ``cache_max_bytes`` (conventions §8).

    The task takes any number of codes and years, so one answer has no bound of its own: a
    recorded row takes more than 300 bytes, and 50 areas of QCL by ten items over its 64
    years already pass 8 MiB.
    """
    printed = json.loads(recorded(GET_DATA, QCL).response.body)["data"]
    smallest_row = min(len(json.dumps(row, separators=(",", ":"))) for row in printed)
    rows = 50 * 10 * 64
    assert rows * smallest_row > 8 * 1024 * 1024
    assert not tasks.MCP_CAPS["get_series"].paged
