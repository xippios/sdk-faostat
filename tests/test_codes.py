"""Replay tests of the check of a call's codes, dimensions and coding systems, in any dataset.

``get_data`` and ``get_series`` check every filter against the dataset's own lists, by one rule
in each of FAOSTAT's datasets (https://github.com/xippios/sdk-faostat/issues/25): a filter of
several codes against its list before the data, and with one code per filter the rows prove
the codes, so only an answer without rows has the list of each filter read. A wrong code, a
year or a dimension that the dataset lacks and a coding system that its dimension does not
name are ``InvalidRequestError``, and an answer without rows whose codes are right names each
code in ``meta.names`` (https://github.com/xippios/sdk-faostat/issues/86). ``area_cs`` and
``item_cs`` take the systems that the dataset's structure names
(https://github.com/xippios/sdk-faostat/issues/26).

The fixtures were recorded through the package's client, with the FAO account's token:
``tests/fixtures/get_code_list/`` holds the lists, QCL's ``area``, ``element`` and ``item``
recorded on 2026-10-29, and QCL's ``year``, PP's ``month``, FS's ``area``, ``element``,
``item`` and ``year3`` recorded on 2026-12-03; ``tests/fixtures/get_dimensions/`` the
structures, QCL's without a parameter and FS's, PP's, TM's and FA's with ``full=true``, and an
unknown dataset's empty HTTP 500, which one test serves at QCL's structure; and
``tests/fixtures/get_data/`` the data answers, among them three without rows:
``QCL_element_5510_empty``, the rows' element code sent as a filter,
``QCL_840_M49_15_2510_2020``, an M49 code sent with ``area_cs=M49``, and
``FS_2_21010_year3_20002002``, the code of a period that FS's rows print, sent as its
``year3`` filter; ``QCL_page_past_the_end``, an answer without rows to right codes; and
``XXX_unknown_domain_500``, the refusal of an unknown domain, which one test serves at a code
with a slash.
Every expected code and label is read from the recordings, never pinned beside them.
"""

import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx
from xippios.core import (
    InvalidRequestError,
    NotFoundError,
    UnknownCode,
    UpstreamError,
    closest,
)
from xippios.core.testing import (
    Fixture,
    ReplayFixture,
    load_fixture,
    recorded_query,
    sent_query,
)

from xippios.faostat import api, get_data, get_series, tasks
from xippios.faostat._client import BASE_URL, config
from xippios.faostat.mcp import server
from xippios.faostat.models import CodeResponse, DataResponse

pytestmark = pytest.mark.usefixtures("logged_in")

FIXTURES = Path(__file__).parent / "fixtures"
OBSERVED = Path(__file__).parents[1] / "docs" / "upstream" / "OBSERVED.md"
GET_DATA = "get_data"
DIMENSIONS = "get_dimensions"
CODES = "get_code_list"
DOMAINS = "get_groupsanddomains"
API = httpx.URL(BASE_URL).path
QCL_YEARS = list(range(2015, 2022))
LIST_ASKED = "Its structure and that list were asked for, and no data was asked for."
STRUCTURE_ASKED = "Its structure was asked for, and no data was asked for."


def recorded(endpoint: str, case: str) -> Fixture:
    return load_fixture(FIXTURES / endpoint / f"{case}.json")


def labels(case: str) -> dict[str, str]:
    """The recorded code list ``case``'s codes to their labels, a code's first, as a refusal
    shows them: runs of white space collapsed."""
    named: dict[str, str] = {}
    for code in CodeResponse.model_validate_json(recorded(CODES, case).response.body).data:
        named.setdefault(code.code, " ".join(code.label.split()))
    return named


def requests(router: respx.MockRouter) -> list[str]:
    """The path of every request sent but the login's, oldest first, below ``/api/v1``."""
    paths = [call.request.url.path.removeprefix(API) for call in router.calls]
    return [path for path in paths if path != "/auth/login"]


def full_structure(replay_fixture: ReplayFixture, dataset: str) -> respx.Route:
    """Mount the dataset's recorded structure at the path that ``list_dimensions`` asks.

    NOT RECORDED: the structure was recorded with ``full=true``, which the call does not
    send, and its ids, parts and coding systems are the same without it (conventions §10,
    kind 3).
    """
    return replay_fixture(DIMENSIONS, f"{dataset}_full")


# A right call


def test_one_code_per_filter_with_rows_sends_the_data_and_its_release_date_alone(
    replay_fixture: ReplayFixture, respx_mock: respx.MockRouter
) -> None:
    """The rows prove the codes: no structure and no list is read."""
    case = "PP_231_15_2020_month_7001"
    route = replay_fixture(GET_DATA, case)
    replay_fixture(DOMAINS, "all")
    result = get_data("PP", area="231", item="15", year=2020, filters={"month": "7001"})
    assert sent_query(route) == recorded_query(recorded(GET_DATA, case))
    assert result.data
    assert requests(respx_mock) == ["/en/data/PP", "/en/groupsanddomains"]
    assert result.meta.names == {}, "the rows name their codes, as FAOSTAT prints them"


def test_a_code_that_the_live_list_alone_holds_is_sent(
    replay_fixture: ReplayFixture, respx_mock: respx.MockRouter
) -> None:
    """PP's months by the list that FAOSTAT serves: it holds both codes, so both are sent,
    after the structure and that list.

    NOT RECORDED: PP's structure as ``full_structure`` serves it, and the recorded answer to
    January alone serves the query for two months, a test that asserts what was sent
    (conventions §10, kind 3).
    """
    months = labels("month_PP")
    assert {"7001", "7021"} <= set(months)
    full_structure(replay_fixture, "PP")
    replay_fixture(CODES, "month_PP")
    route = replay_fixture(GET_DATA, "PP_231_15_2020_month_7001")
    replay_fixture(DOMAINS, "all")
    get_data("PP", area="231", item="15", year=2020, filters={"month": ["7001", "7021"]})
    assert sent_query(route)["month"] == "7001,7021"
    assert requests(respx_mock) == [
        "/en/dimensions/PP",
        "/en/codes/month/PP",
        "/en/data/PP",
        "/en/groupsanddomains",
    ], "the structure and the list of the filter of several codes, then the data"


# A wrong code


def test_a_wrong_code_among_several_is_refused_before_the_data_naming_the_closest(
    replay_fixture: ReplayFixture, respx_mock: respx.MockRouter
) -> None:
    """FS's element list refuses the code that its rows print, ``6121``, naming the codes a
    filter takes (conventions §10, kind 3: FS's structure as ``full_structure`` serves it)."""
    elements = labels("element_FS")
    assert "6121" not in elements
    full_structure(replay_fixture, "FS")
    replay_fixture(CODES, "element_FS")
    with pytest.raises(InvalidRequestError) as raised:
        get_data("FS", area="2", element=["6120", "6121"])
    refusal = raised.value
    assert not isinstance(refusal, UnknownCode), "UnknownCode speaks of a packaged list"
    near = ", ".join(f"{code} ({label})" for code, label in closest("6121", elements))
    assert near.count("(") == len(elements) == 2, "both of FS's element codes named"
    assert str(refusal) == (
        f"'6121' is not a code of FS's element list. Did you mean {near}? A filter takes the "
        "element codes of this list, which are not the element_code the rows print. "
        f'{LIST_ASKED} list_codes("FS", "element") lists the codes (over MCP, the tool '
        "faostat_list_codes)."
    )
    assert requests(respx_mock) == ["/en/dimensions/FS", "/en/codes/element/FS"]


@pytest.mark.parametrize(
    ("given", "code"),
    [({"element": [2510, 5510]}, "5510"), ({"area": ("231", 99999)}, "99999")],
)
def test_codes_given_as_integers_are_checked_as_the_text_they_are_sent_as(
    replay_fixture: ReplayFixture, given: dict[str, Any], code: str
) -> None:
    """A list is checked in its order and refused for its first code that the list lacks."""
    replay_fixture(DIMENSIONS, "QCL")
    replay_fixture(CODES, "element_QCL")
    replay_fixture(CODES, "area_QCL")
    data = replay_fixture(GET_DATA, "QCL_231_2510_15_2015_2021")
    arguments: dict[str, Any] = {"area": "231", "year": 2020, **given}
    with pytest.raises(InvalidRequestError) as raised:
        get_data("QCL", **arguments)
    assert str(raised.value).startswith(f"{code!r} is not a code of QCL's ")
    assert not data.called


def test_a_label_given_for_a_code_names_the_code_whose_label_it_is(
    replay_fixture: ReplayFixture,
) -> None:
    areas = labels("area_QCL")
    (germany,) = [code for code, label in areas.items() if label == "Germany"]
    replay_fixture(DIMENSIONS, "QCL")
    replay_fixture(CODES, "area_QCL")
    with pytest.raises(InvalidRequestError, match=rf"Did you mean {germany} \(Germany\)"):
        get_data("QCL", area=["231", "germany"], year=2020)


def test_a_wrong_code_alone_is_refused_after_an_answer_without_rows(
    replay_fixture: ReplayFixture, respx_mock: respx.MockRouter
) -> None:
    """QCL's rows print ``5510`` for what a filter calls ``2510``, and FAOSTAT answers the
    rows' code with no rows: each filter's list is read in turn, and the element's refuses it.
    The seven years are checked against QCL's year list first, being several."""
    case = "QCL_element_5510_empty"
    route = replay_fixture(GET_DATA, case)
    replay_fixture(DIMENSIONS, "QCL")
    for dimension in ("year", "area", "item", "element"):
        replay_fixture(CODES, f"{dimension}_QCL")
    domains = replay_fixture(DOMAINS, "all")
    with pytest.raises(InvalidRequestError) as raised:
        get_data("QCL", area="231", item="15", element="5510", year=QCL_YEARS)
    assert sent_query(route) == recorded_query(recorded(GET_DATA, case))
    elements = labels("element_QCL")
    message = str(raised.value)
    assert message.startswith(
        f"'5510' is not a code of QCL's element list. Did you mean 2510 ({elements['2510']})?"
    )
    assert (
        "FAOSTAT answered GET /api/v1/en/data/QCL with no rows, as it answers a code it does "
        'not know, and the list was read next. list_codes("QCL", "element") lists the codes'
    ) in message
    assert requests(respx_mock) == [
        "/en/dimensions/QCL",
        "/en/codes/year/QCL",
        "/en/data/QCL",
        "/en/codes/area/QCL",
        "/en/codes/item/QCL",
        "/en/codes/element/QCL",
    ]
    assert not domains.called, "a refused answer reads no release date"


def test_a_wrong_code_of_a_dataset_outside_the_five_is_refused_after_its_empty_answer(
    replay_fixture: ReplayFixture, respx_mock: respx.MockRouter
) -> None:
    """FS's rows print the period 2000-2002 as ``20002002``, which its ``year3`` filter does
    not take: the refusal names first the code of the list whose label spells that period.
    The answer's columns name each filter's dimension, so the structure is not read."""
    case = "FS_2_21010_year3_20002002"
    route = replay_fixture(GET_DATA, case)
    for dimension in ("area", "item", "year3"):
        replay_fixture(CODES, f"{dimension}_FS")
    with pytest.raises(InvalidRequestError) as raised:
        get_data("FS", area="2", item="21010", filters={"year3": "20002002"})
    assert sent_query(route) == recorded_query(recorded(GET_DATA, case))
    periods = labels("year3_FS")
    (spelled,) = [code for code, label in periods.items() if "2000-2002" in label]
    assert str(raised.value).startswith(
        f"'20002002' is not a code of FS's year3 list. Did you mean {spelled} "
        f"({periods[spelled]}), "
    )
    assert requests(respx_mock) == [
        "/en/data/FS",
        "/en/codes/area/FS",
        "/en/codes/item/FS",
        "/en/codes/year3/FS",
    ]


# A year


def nearest_years(year: int, held: list[str]) -> list[str]:
    """The three years of ``held`` nearest to ``year``, the nearer and then the lower first."""
    return sorted(held, key=lambda known: (abs(int(known) - year), int(known)))[:3]


def test_a_year_the_dataset_lacks_is_refused_naming_the_nearest(
    replay_fixture: ReplayFixture,
) -> None:
    years = labels("year_QCL")
    assert "2099" not in years
    replay_fixture(DIMENSIONS, "QCL")
    replay_fixture(CODES, "year_QCL")
    with pytest.raises(InvalidRequestError) as raised:
        get_data("QCL", area="231", year=[2020, 2099])
    near = ", ".join(nearest_years(2099, list(years)))
    assert str(raised.value).startswith(
        f"'2099' is not a code of QCL's year list. Did you mean {near}? {LIST_ASKED}"
    )


def test_get_series_refuses_a_range_of_which_the_dataset_holds_no_year(
    replay_fixture: ReplayFixture, respx_mock: respx.MockRouter
) -> None:
    """NOT RECORDED: the recorded answer without rows to QCL's element ``5510`` serves the
    years 2098 and 2099, as FAOSTAT answers a year it does not hold with no rows, as any
    unknown code (conventions §10, kind 3)."""
    years = sorted(labels("year_QCL"), key=int)
    replay_fixture(GET_DATA, "QCL_element_5510_empty")
    replay_fixture(DIMENSIONS, "QCL")
    for dimension in ("area", "item", "element", "year"):
        replay_fixture(CODES, f"{dimension}_QCL")
    with pytest.raises(InvalidRequestError) as raised:
        get_series("QCL", area="231", item="15", element="2510", since=2098, until=2099)
    assert str(raised.value).startswith(
        f"QCL's year list holds none of the years from 2098 to 2099: it holds from {years[0]} "
        f"to {years[-1]}. FAOSTAT answered GET /api/v1/en/data/QCL with no rows"
    )
    assert requests(respx_mock)[:2] == ["/en/dimensions/QCL", "/en/data/QCL"], (
        "a range is no list of codes: nothing is checked before the data"
    )


# A dimension


@pytest.mark.parametrize(
    ("dataset", "given", "start"),
    [
        (
            "QCL",
            {"area": "231", "filters": {"month": ["7001", "7021"]}},
            "QCL has no dimension 'month' to filter by: its structure names area, element, item "
            "and year.",
        ),
        (
            "QCL",
            {"area": "231", "filters": {"countries": ["231", "79"]}},
            "QCL has no dimension 'countries' to filter by: its structure names area, element, "
            "item and year. countries is a part of the dimension area, which filters by its id.",
        ),
        (
            "FS",
            {"area": "2", "item": "21010", "year": [2000, 2001, 2002]},
            "FS has no dimension 'year' to filter by: its structure names area, element, item "
            "and year3. Did you mean year3?",
        ),
    ],
)
def test_a_dimension_the_dataset_lacks_is_refused_before_the_data(
    replay_fixture: ReplayFixture,
    respx_mock: respx.MockRouter,
    dataset: str,
    given: dict[str, Any],
    start: str,
) -> None:
    """A filter of several codes reads the structure first, which names every dimension
    (conventions §10, kind 3: FS's structure as ``full_structure`` serves it)."""
    if dataset == "QCL":
        replay_fixture(DIMENSIONS, "QCL")
    else:
        full_structure(replay_fixture, dataset)
    with pytest.raises(InvalidRequestError) as raised:
        get_data(dataset, **given)
    message = str(raised.value)
    assert message.startswith(start), message
    assert message.endswith(
        f'{STRUCTURE_ASKED} list_dimensions("{dataset}") lists them (over MCP, the tool '
        "faostat_list_dimensions)."
    )
    assert requests(respx_mock) == [f"/en/dimensions/{dataset}"]


@pytest.mark.parametrize(
    ("name", "given"),
    [
        ("get_data", {"item": ["15", "27"]}),
        ("get_series", {"item": "15", "since": 2015, "until": 2021}),
        ("count_data", {"item": "15"}),
    ],
)
def test_a_refused_structure_of_a_listed_dataset_is_a_failure_of_faostat_before_the_data(
    replay_fixture: ReplayFixture, respx_mock: respx.MockRouter, name: str, given: dict[str, Any]
) -> None:
    """The structure is read as ``list_dimensions`` reads it, so the call fails as that does.

    NOT RECORDED: the recorded empty HTTP 500 of an unknown dataset, served at QCL's structure,
    which FAOSTAT was not seen to refuse (conventions §10, kind 3)."""
    replay_fixture(DIMENSIONS, "XXX_unknown_domain_500", url=f"{BASE_URL}/en/dimensions/QCL")
    replay_fixture(DOMAINS, "all")
    with pytest.raises(UpstreamError) as raised:
        getattr(tasks, name)("QCL", **given)
    assert str(raised.value).startswith("500 from GET /api/v1/en/dimensions/QCL: ")
    assert requests(respx_mock) == ["/en/dimensions/QCL", "/en/groupsanddomains"]


@pytest.mark.parametrize("name", ["get_data", "get_series"])
def test_a_dataset_with_a_slash_is_asked_for_its_data_once_and_is_not_found(
    replay_fixture: ReplayFixture, respx_mock: respx.MockRouter, name: str
) -> None:
    """With one code per filter and no years to place, no structure is read first. The slash is
    sent quoted, so ``Q/CL`` is one code, which FAOSTAT lacks.

    NOT RECORDED: the recorded refusal of an unknown domain, served at the data of ``Q/CL``,
    which FAOSTAT was never asked for (conventions §10, kind 3)."""
    path = api.get_data.data_path("en", "Q/CL")
    assert path == "/en/data/Q%2FCL"
    replay_fixture(GET_DATA, "XXX_unknown_domain_500", url=f"{BASE_URL}{path}")
    with pytest.raises(NotFoundError) as raised:
        getattr(tasks, name)("Q/CL", item="15")
    assert str(raised.value).startswith("FAOSTAT has no domain 'Q/CL': ")
    assert len(requests(respx_mock)) == 1, "not tried again"


def test_a_dimension_the_dataset_lacks_is_refused_after_rows_that_ignore_it(
    replay_fixture: ReplayFixture, respx_mock: respx.MockRouter
) -> None:
    """FS ignores ``year`` and answers every period: the answer's columns name no ``year``,
    so the structure is read, which names none either, and the rows are withheld.

    NOT RECORDED: the recorded answer to the years 2000 to 2002 serves the year 2000, as FS
    ignores a ``year`` filter whatever its years; FS's structure as ``full_structure`` serves
    it (conventions §10, kind 3).
    """
    case = "FS_2_21010_year_2000_2001_2002"
    assert DataResponse.model_validate_json(recorded(GET_DATA, case).response.body).data
    replay_fixture(GET_DATA, case)
    full_structure(replay_fixture, "FS")
    domains = replay_fixture(DOMAINS, "all")
    with pytest.raises(InvalidRequestError) as raised:
        get_data("FS", area="2", item="21010", year=2000)
    message = str(raised.value)
    assert message.startswith("FS has no dimension 'year' to filter by: ")
    assert (
        "FAOSTAT ignores a filter by a dimension that the dataset lacks, so its answer to "
        "GET /api/v1/en/data/FS is withheld."
    ) in message
    assert requests(respx_mock) == ["/en/data/FS", "/en/dimensions/FS"]
    assert not domains.called


def test_a_dimension_whose_columns_the_answer_does_not_describe_is_read_from_the_structure(
    replay_fixture: ReplayFixture, respx_mock: respx.MockRouter
) -> None:
    """FA's ``metadata.dsd`` names no column of ``element``, which its rows print: the
    structure names it, and the rows come.

    NOT RECORDED: the recorded first page of FA's years serves a query by one element and
    one year, and the test asserts what was sent; FA's structure as ``full_structure``
    serves it (conventions §10, kind 3).
    """
    case = "FA_page_size_2"
    body = DataResponse.model_validate_json(recorded(GET_DATA, case).response.body)
    assert "element" not in {column.dimension_id for column in body.metadata.dsd}
    replay_fixture(GET_DATA, case)
    full_structure(replay_fixture, "FA")
    replay_fixture(DOMAINS, "all")
    element = body.data[0].element_code
    assert element is not None
    result = get_data("FA", element=element, year=2011, page_size=2, page_number=1)
    assert result.data == body.data
    assert requests(respx_mock) == ["/en/data/FA", "/en/dimensions/FA", "/en/groupsanddomains"]


# The coding systems


@pytest.mark.parametrize(
    ("case", "system", "header", "field"),
    [
        ("QCL_231_M49_15_2020", {"area_cs": "M49"}, "Area Code (M49)", "area_code"),
        ("QCL_231_ISO2_15_2020", {"area_cs": "ISO2"}, "Area Code (ISO2)", "area_code"),
        ("QCL_231_ISO3_15_2020", {"area_cs": "ISO3"}, "Area Code (ISO3)", "area_code"),
        ("QCL_231_15_CPC_2020", {"item_cs": "CPC"}, "Item Code (CPC)", "item_code"),
    ],
)
def test_a_coding_system_prints_the_codes_of_the_fao_codes_sent(
    replay_fixture: ReplayFixture,
    respx_mock: respx.MockRouter,
    case: str,
    system: dict[str, Any],
    header: str,
    field: str,
) -> None:
    """The filter takes FAO's codes, 231 and 15, and the rows print the system's under a
    header that names it, kept in ``columns``; the system is checked against the structure."""
    route = replay_fixture(GET_DATA, case)
    replay_fixture(DIMENSIONS, "QCL")
    replay_fixture(DOMAINS, "all")
    result = get_data("QCL", area="231", item="15", element="2510", year=2020, **system)
    assert sent_query(route) == recorded_query(recorded(GET_DATA, case))
    (row,) = result.data
    printed = DataResponse.model_validate_json(recorded(GET_DATA, case).response.body).data[0]
    assert row.columns[header] == printed.columns[header]
    assert row.columns[header] not in {"231", "15"}, "the system's code, not FAO's"
    assert getattr(row, field) is None
    assert requests(respx_mock) == ["/en/dimensions/QCL", "/en/data/QCL", "/en/groupsanddomains"]


@pytest.mark.parametrize(
    ("dataset", "system", "reason"),
    [
        (
            "QCL",
            {"area_cs": "XYZ"},
            "area_cs='XYZ' is no coding system of QCL: QCL's dimension area names the coding "
            "systems M49, FAO, ISO2 and ISO3.",
        ),
        (
            "QCL",
            {"area_cs": "m49"},
            "area_cs='m49' is no coding system of QCL: QCL's dimension area names the coding "
            "systems M49, FAO, ISO2 and ISO3. Did you mean M49?",
        ),
        (
            "QCL",
            {"item_cs": "FBS"},
            "item_cs='FBS' is no coding system of QCL: QCL's dimension item names the coding "
            "systems CPC and FAO.",
        ),
        (
            "FS",
            {"item_cs": "CPC"},
            "item_cs='CPC' is no coding system of FS: FS's dimension item names no coding system.",
        ),
        (
            "TM",
            {"area_cs": "CRS"},
            "area_cs='CRS' is no coding system of TM: TM's dimensions reporterarea and "
            "partnerarea name the coding systems M49, FAO, ISO2 and ISO3.",
        ),
        (
            "MDDW",
            {"area_cs": "M49"},
            "area_cs='M49' is no coding system of MDDW: MDDW has no dimension area, "
            "reporterarea, partnerarea or recipientarea, whose codes it would choose: its "
            "structure names survey, geolevel, foodgroup, indicator and element.",
        ),
    ],
)
def test_a_coding_system_that_the_dimension_does_not_name_is_refused_before_the_data(
    replay_fixture: ReplayFixture,
    respx_mock: respx.MockRouter,
    dataset: str,
    system: dict[str, Any],
    reason: str,
) -> None:
    """The systems are those that the parts of ``area`` and ``item`` name in the structure, or
    where a dataset has no ``area`` those of its countries' dimensions (conventions §10, kind
    3: FS's, TM's and MDDW's structures as ``full_structure`` serves them)."""
    if dataset == "QCL":
        replay_fixture(DIMENSIONS, "QCL")
    else:
        full_structure(replay_fixture, dataset)
    held = {"filters": {"survey": "024_2024"}} if dataset == "MDDW" else {"item": "15"}
    with pytest.raises(InvalidRequestError) as raised:
        get_data(dataset, **held, **system)
    message = str(raised.value)
    assert message.startswith(f"{reason} {STRUCTURE_ASKED}"), message
    assert requests(respx_mock) == [f"/en/dimensions/{dataset}"]


@pytest.mark.parametrize(
    ("case", "arguments"),
    [
        (
            "TM_231_110_15_2020",
            {
                "item": "15",
                "year": 2020,
                "filters": {"reporterarea": "231", "partnerarea": "110"},
                "area_cs": "M49",
            },
        ),
        (
            "EA_page_size_2",
            {
                "year": 2022,
                "filters": {"recipientarea": "2"},
                "page_size": 2,
                "page_number": 1,
                "area_cs": "CRS",
            },
        ),
    ],
)
def test_area_cs_takes_the_systems_of_the_countries_dimensions_where_no_area_is(
    replay_fixture: ReplayFixture,
    respx_mock: respx.MockRouter,
    case: str,
    arguments: dict[str, Any],
) -> None:
    """TM's ``reporterarea`` and ``partnerarea`` and EA's ``recipientarea`` name the systems
    that ``area_cs`` takes in a dataset without ``area``, EA's CRS among them.

    NOT RECORDED: the recorded answer to the query without ``area_cs`` serves it with
    ``area_cs``, which was not recorded on these dimensions, and the test asserts what was
    sent; the structure as ``full_structure`` serves it (conventions §10, kind 3).
    """
    route = replay_fixture(GET_DATA, case)
    dataset = case.partition("_")[0]
    full_structure(replay_fixture, dataset)
    replay_fixture(DOMAINS, "all")
    result = get_data(dataset, **arguments)
    assert sent_query(route)["area_cs"] == arguments["area_cs"]
    assert result.data
    assert requests(respx_mock) == [
        f"/en/dimensions/{dataset}",
        f"/en/data/{dataset}",
        "/en/groupsanddomains",
    ]


def test_an_area_code_of_another_system_is_refused_as_faos(
    replay_fixture: ReplayFixture, respx_mock: respx.MockRouter
) -> None:
    """``840`` is the United States of America's M49 code, and FAOSTAT filters by FAO's
    codes whatever ``area_cs`` says: no rows, and QCL's area list lacks it."""
    case = "QCL_840_M49_15_2510_2020"
    route = replay_fixture(GET_DATA, case)
    replay_fixture(DIMENSIONS, "QCL")
    replay_fixture(CODES, "area_QCL")
    assert "840" not in labels("area_QCL")
    with pytest.raises(InvalidRequestError) as raised:
        get_data("QCL", area="840", area_cs="M49", item="15", element="2510", year=2020)
    assert sent_query(route) == recorded_query(recorded(GET_DATA, case))
    message = str(raised.value)
    assert message.startswith("'840' is not a code of QCL's area list.")
    assert "The filter takes FAO's codes: area_cs='M49' chooses only the codes the rows print." in (
        message
    )
    assert requests(respx_mock) == ["/en/dimensions/QCL", "/en/data/QCL", "/en/codes/area/QCL"]


# The names of an answer without rows


def test_an_answer_without_rows_to_right_codes_names_each_code(
    replay_fixture: ReplayFixture, respx_mock: respx.MockRouter
) -> None:
    """A page past the last answers no rows: each code is one of QCL's, and named so.

    ``meta.retrieved_at`` is the oldest of the answer's reads, the lists that name the codes
    among them.
    """
    case = "QCL_page_past_the_end"
    route = replay_fixture(GET_DATA, case)
    replay_fixture(DIMENSIONS, "QCL")
    for dimension in ("year", "area", "item", "element"):
        replay_fixture(CODES, f"{dimension}_QCL")
    replay_fixture(DOMAINS, "all")
    result = get_data(
        "QCL", area="231", item="15", element="2510", year=QCL_YEARS, page_size=2, page_number=5
    )
    assert sent_query(route) == recorded_query(recorded(GET_DATA, case))
    assert result.data == []
    assert result.meta.names == {
        "area": {"231": labels("area_QCL")["231"]},
        "item": {"15": labels("item_QCL")["15"]},
        "element": {"2510": labels("element_QCL")["2510"]},
        "year": {str(year): labels("year_QCL")[str(year)] for year in QCL_YEARS},
    }
    assert len(requests(respx_mock)) == 7, "the structure, four lists, the data, the date"


def test_an_answer_without_rows_is_dated_by_the_oldest_list_that_names_its_codes(
    replay_fixture: ReplayFixture,
) -> None:
    """``list_codes`` keeps QCL's area list first, so the data answer and the other lists
    that ``get_data`` reads after it are newer, and the envelope states the time of the kept
    list (conventions §4)."""
    replay_fixture(GET_DATA, "QCL_page_past_the_end")
    replay_fixture(DIMENSIONS, "QCL")
    areas = replay_fixture(CODES, "area_QCL")
    for dimension in ("year", "item", "element"):
        replay_fixture(CODES, f"{dimension}_QCL")
    replay_fixture(DOMAINS, "all")
    kept = tasks.list_codes("QCL", "area")
    between = datetime.now(UTC)
    result = get_data(
        "QCL", area="231", item="15", element="2510", year=QCL_YEARS, page_size=2, page_number=5
    )
    assert result.data == []
    assert result.meta.names["area"] == {"231": labels("area_QCL")["231"]}
    assert areas.call_count == 1, "the area list is read from the kept answer"
    assert result.meta.retrieved_at == kept.meta.retrieved_at, "the oldest read's time"
    assert result.meta.retrieved_at <= between, "older than the data request"


def test_get_series_names_the_codes_of_an_answer_without_rows(
    replay_fixture: ReplayFixture,
) -> None:
    """NOT RECORDED: the recorded answer without rows to QCL's element ``5510`` serves the
    years 1961 and 1962 of element 2510, an answer FAOSTAT gives alike where it holds no row
    (conventions §10, kind 3)."""
    replay_fixture(GET_DATA, "QCL_element_5510_empty")
    replay_fixture(DIMENSIONS, "QCL")
    for dimension in ("area", "item", "element", "year"):
        replay_fixture(CODES, f"{dimension}_QCL")
    replay_fixture(DOMAINS, "all")
    result = get_series("QCL", area="231", item="15", element="2510", since=1961, until=1962)
    assert result.data == []
    assert result.meta.names["area"] == {"231": labels("area_QCL")["231"]}
    assert result.meta.names["year"] == {"1961": "1961", "1962": "1962"}


# The most a call sends


def most_dimensions() -> int:
    """The most dimensions of a dataset, as the table of ``OBSERVED.md`` names them."""
    text = OBSERVED.read_text(encoding="utf-8")
    table = text.split("### The 69 datasets by their dimensions", 1)[1].split("\n- ", 1)[0]
    rows = [line for line in table.splitlines() if line.startswith("| `")]
    return max(len(re.findall(r"`[a-z0-9]+`", row.split("|")[1])) for row in rows)


@pytest.mark.parametrize("name", ["get_data", "get_series", "count_data"])
@pytest.mark.anyio
async def test_a_call_sends_at_most_twelve_requests(name: str) -> None:
    """The structure, a list for each dimension that the call filters by, the data and the
    release date; ``get_series`` adds FS's ``year3`` list in English, read for its periods,
    and ``count_data`` sends the count in place of the data. A refused list adds the list of
    domains, which is the release date's read. The description states the most with retries
    counted too, each request tried as often as the client's policy allows (conventions §8,
    sdk-core ADR-0061 decision 8), as those of ``list_codes`` and ``list_dimensions`` do."""
    assert 1 + most_dimensions() + 1 + 1 + 1 <= 12
    tools = {tool.name: tool for tool in await server.list_tools()}
    described = " ".join((tools[f"faostat_{name}"].description or "").split())
    attempts = config.retry.max_attempts
    assert attempts == 4
    assert "at most twelve requests" in described
    assert f"each tried up to four times, {12 * attempts} requests at most," in described
    assert len(tools[f"faostat_{name}"].description or "") < 1000
    assert "twelve" in " ".join((tasks.__doc__ or "").split())
