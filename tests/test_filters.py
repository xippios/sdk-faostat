"""Replay tests of the filters by any dimension, ``null_values``, the languages and ``section``.

The fixtures were recorded on 2026-12-03 through the package's client, with the FAO account's
token. ``get_data`` takes ``filters``, a dimension's id to its codes, sent under the id, and
``null_values`` and ``lang``: ``tests/fixtures/get_data/PP_231_15_2020_month_7001`` is PP's
wheat price in the United States of America filtered by its ``month``, January alone;
``FS_6_null_values`` FS's first 60 rows of area 6 with ``null_values=true``, rows without a
value among them; ``QCL_231_2510_15_2020_fr`` QCL's wheat in French, whose headers are French
as its labels are, so the rows are read by the type and the dimension that ``metadata.dsd``
gives each column. ``get_series`` reads a dataset's structure first where ``since`` and
``until`` are given (``tests/fixtures/get_dimensions/``: QCL's, and FS's, MDDW's and TM's
recorded with ``full=true``, whose ids are the same without it), and for FS, which has
``year3`` in place of ``year``, the codes of ``codes/year3/FS``
(``tests/fixtures/get_code_list/year3_FS``). ``list_domains`` takes ``section``:
``tests/fixtures/get_groupsanddomains/section_download``, ``section_browse`` and
``section_compare``. Every expected value is read from the recordings, never pinned beside
them.
"""

import inspect
import json
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import respx
from fastapi import FastAPI
from fastapi.testclient import TestClient
from xippios.core import InvalidRequestError, NotFoundError
from xippios.core.testing import (
    Fixture,
    ReplayFixture,
    load_fixture,
    mcp_call,
    recorded_query,
    sent_query,
)

from xippios.faostat import get_data, get_series, list_domains, tasks
from xippios.faostat._client import auth
from xippios.faostat.http import router
from xippios.faostat.mcp import server
from xippios.faostat.models import (
    CodeResponse,
    DataRecord,
    DataResponse,
    DimensionsResponse,
    GroupsAndDomainsResponse,
    Lang,
    Section,
)

FIXTURES = Path(__file__).parent / "fixtures"
OPENAPI = Path(__file__).parents[1] / "docs" / "upstream" / "openapi" / "faostat_openapi.yaml"
GET_DATA = "get_data"
DIMENSIONS = "get_dimensions"
CODES = "get_code_list"
DOMAINS = "get_groupsanddomains"
MONTH = "PP_231_15_2020_month_7001"
FRENCH = "QCL_231_2510_15_2020_fr"
NULL_VALUES = "FS_6_null_values"
FS_YEAR3 = "FS_2_21010_year3_20013"
NOTHING_SENT = "Nothing was sent."


def recorded(endpoint: str, case: str) -> Fixture:
    return load_fixture(FIXTURES / endpoint / f"{case}.json")


def printed_rows(case: str) -> list[dict[str, Any]]:
    """The rows of the recorded data answer ``case`` as FAOSTAT printed them."""
    rows: list[dict[str, Any]] = json.loads(recorded(GET_DATA, case).response.body)["data"]
    return rows


def recorded_dimension_ids(case: str) -> list[str]:
    body = recorded(DIMENSIONS, case).response.body
    return [dimension.id for dimension in DimensionsResponse.model_validate_json(body).data]


@pytest.fixture(autouse=True)
def logged_in(replay_fixture: ReplayFixture) -> Iterator[None]:
    """Every test logs in through the recorded login, the process's token forgotten around it."""
    auth.reset()
    replay_fixture("auth_login", "login")
    yield
    auth.reset()


# get_data: filters


def test_get_data_filters_pp_by_its_month(replay_fixture: ReplayFixture) -> None:
    """The dimension's id is the parameter, ``month=7001``, and January alone comes."""
    route = replay_fixture(GET_DATA, MONTH)
    replay_fixture(DOMAINS, "all")
    result = get_data("PP", area="231", item="15", year="2020", filters={"month": "7001"})
    assert sent_query(route) == recorded_query(recorded(GET_DATA, MONTH))
    assert result.data
    assert {(row.months_code, row.months) for row in result.data} == {
        (row["Months Code"], row["Months"]) for row in printed_rows(MONTH)
    }
    assert {row.months_code for row in result.data} == {"7001"}
    assert result.meta.request["filters"] == {"month": "7001"}


def test_get_data_sends_several_codes_of_a_filter_as_a_comma_list(
    replay_fixture: ReplayFixture,
) -> None:
    """Two months are checked against PP's month list before the data is asked for.

    NOT RECORDED: the recorded answer to January alone serves a query for two months, and
    the test asserts what was sent; PP's structure, recorded with ``full=true``, which the
    package does not send, serves the path without it, its ids the same (conventions §10,
    kind 3).
    """
    route = replay_fixture(GET_DATA, MONTH)
    replay_fixture(DIMENSIONS, "PP_full")
    replay_fixture(CODES, "month_PP")
    replay_fixture(DOMAINS, "all")
    result = get_data("PP", area="231", item="15", year=2020, filters={"month": [7001, "7021"]})
    assert sent_query(route)["month"] == "7001,7021"
    assert result.meta.request["filters"] == {"month": "7001,7021"}


def test_a_filter_alone_is_a_filter(replay_fixture: ReplayFixture) -> None:
    """MDDW has no area, item or year: its survey is the query's one filter."""
    case = "MDDW_page_size_2"
    route = replay_fixture(GET_DATA, case)
    replay_fixture(DOMAINS, "all")
    result = get_data("MDDW", filters={"survey": "024_2024"}, page_size=2, page_number=1)
    assert sent_query(route) == recorded_query(recorded(GET_DATA, case))
    assert [row.columns["Survey Code"] for row in result.data] == [
        row["Survey Code"] for row in printed_rows(case)
    ]


OWN_PARAMETERS = [
    "domain_code",
    "lang",
    "Lang",
    "area",
    "item",
    "element",
    "year",
    "Area",
    "area_cs",
    "item_cs",
    "null_values",
    "page_size",
    "page_number",
    "show_codes",
    "show_unit",
    "show_flags",
    "show_notes",
    "output_type",
]
"""The parameters ``get_data`` sends itself, which a filter's id may not name, in any case."""


@pytest.mark.parametrize("dimension", OWN_PARAMETERS)
def test_get_data_refuses_a_filter_that_get_data_sends_itself(
    respx_mock: respx.MockRouter, dimension: str
) -> None:
    with pytest.raises(InvalidRequestError) as raised:
        get_data("QCL", item="15", filters={dimension: "231"})
    message = str(raised.value)
    assert message.startswith(f"filters[{dimension!r}]: get_data sends {dimension} itself"), message
    assert "list_dimensions" in message
    assert message.endswith(NOTHING_SENT)
    assert not respx_mock.calls, "nothing sent, not even the login"


def test_get_data_refuses_the_filter_no_records_naming_count_data(
    respx_mock: respx.MockRouter,
) -> None:
    """``count_data`` sends ``no_records`` itself, and in ``get_data`` it would ask for a count
    in place of the rows."""
    with pytest.raises(InvalidRequestError) as raised:
        get_data("QCL", item="15", filters={"no_records": "true"})
    message = str(raised.value)
    assert message.startswith(
        "filters['no_records']: count_data sends no_records itself, and in get_data it would "
        "ask for a count in place of the rows, so filters cannot"
    ), message
    assert "list_dimensions" in message
    assert message.endswith(NOTHING_SENT)
    assert not respx_mock.calls, "nothing sent, not even the login"


def test_get_data_names_the_argument_of_a_filter_it_takes_as_its_own(
    respx_mock: respx.MockRouter,
) -> None:
    with pytest.raises(InvalidRequestError) as raised:
        get_data("QCL", filters={"area": "231"})
    assert "by its argument area" in str(raised.value)
    for argument in ("lang", "domain_code"):
        with pytest.raises(InvalidRequestError) as raised:
            get_data("QCL", item="15", filters={argument: "fr"})
        assert f"by its argument {argument}" in str(raised.value)
    with pytest.raises(InvalidRequestError) as raised:
        get_data("QCL", item="15", filters={"show_codes": "false"})
    assert "by its argument" not in str(raised.value)
    assert not respx_mock.calls


@pytest.mark.parametrize(
    ("filters", "start"),
    [
        ({"month": []}, "filters['month'] lists no code"),
        (
            {"month": "7001,7021"},
            'filters[\'month\'] takes several codes as a list, ["7001", "7021"]',
        ),
        ({"": "7001"}, "filters names a dimension without an id"),
        ({" ": "7001"}, "filters names a dimension without an id"),
    ],
)
def test_get_data_refuses_a_filter_without_a_code_or_an_id(
    respx_mock: respx.MockRouter, filters: dict[str, Any], start: str
) -> None:
    with pytest.raises(InvalidRequestError) as raised:
        get_data("PP", area="231", filters=filters)
    assert str(raised.value).startswith(start), str(raised.value)
    assert str(raised.value).endswith(NOTHING_SENT)
    assert not respx_mock.calls


def test_get_data_refuses_a_query_whose_one_filter_is_empty(respx_mock: respx.MockRouter) -> None:
    """An empty mapping filters nothing: FAOSTAT's refusal, before sending."""
    with pytest.raises(InvalidRequestError) as raised:
        get_data("MDDW", filters={})
    assert "pass area, item, element, year or a dimension's id in filters" in str(raised.value)
    assert not respx_mock.calls


# get_data: null_values


def test_get_data_with_null_values_answers_rows_without_a_value(
    replay_fixture: ReplayFixture,
) -> None:
    """``null_values=true`` adds the cells of which FAOSTAT holds nothing, without a unit, a
    value or flags: a row whose value is ``None``."""
    route = replay_fixture(GET_DATA, NULL_VALUES)
    replay_fixture(DOMAINS, "all")
    result = get_data("FS", area="6", null_values=True, page_size=60, page_number=1)
    assert sent_query(route) == recorded_query(recorded(GET_DATA, NULL_VALUES))
    assert sent_query(route)["null_values"] == "true"
    empty = [row for row in result.data if row.value is None]
    assert empty, "the recorded page holds rows without a value"
    assert all(row.value_number is None for row in empty)
    printed = printed_rows(NULL_VALUES)
    assert len(empty) == sum("Value" not in row for row in printed)
    assert any(row.unit is None and row.flag is None for row in empty)
    assert result.meta.request["null_values"] is True


def test_get_data_sends_null_values_false_by_default(replay_fixture: ReplayFixture) -> None:
    route = replay_fixture(GET_DATA, MONTH)
    replay_fixture(DOMAINS, "all")
    result = get_data("PP", area="231", item="15", year="2020", filters={"month": "7001"})
    assert sent_query(route)["null_values"] == "false"
    assert result.meta.request["null_values"] is False


# get_data: lang


def test_get_data_in_french_reads_the_rows_by_their_columns_type_and_dimension(
    replay_fixture: ReplayFixture,
) -> None:
    """The headers are French, ``Code zone`` and ``Valeur``; each is read under the field of
    its column's ``type`` and ``dimension_id``, the domain's two and the note by their place."""
    route = replay_fixture(GET_DATA, FRENCH)
    domains = replay_fixture(DOMAINS, "all")
    result = get_data("QCL", area="231", element="2510", item="15", year=2020, lang=Lang.FR)
    assert sent_query(route) == recorded_query(recorded(GET_DATA, FRENCH))
    assert sent_query(domains) == {}, "the release date is read in English, as it is kept"
    (row,) = result.data
    (printed,) = printed_rows(FRENCH)
    assert (row.domain_code, row.domain) == (printed["Code Domaine"], printed["Domaine"])
    assert (row.area_code, row.area) == (printed["Code zone"], printed["Zone"])
    assert (row.element_code, row.element) == (printed["Code Élément"], printed["Élément"])
    assert (row.item_code, row.item) == (printed["Code Produit"], printed["Produit"])
    assert (row.year_code, row.year) == (printed["Code année"], printed["Année"])
    assert (row.unit, row.value) == (printed["Unité"], printed["Valeur"])
    assert (row.flag, row.flag_description) == (
        printed["Symbole"],
        printed["Description du Symbole"],
    )
    assert row.note == printed["Note"]
    assert row.columns == {}, "every French header read under its field"
    assert row.item != "Wheat", "the label as FAOSTAT prints it in French"
    assert result.meta.request["lang"] == "fr"


def test_a_french_answer_keeps_what_its_columns_do_not_describe() -> None:
    """A code column that names a coding system keeps its header, as in English; a header
    that ``metadata.dsd`` does not list stays as printed.

    The recorded French answer, with its area code's header given the system that ``area_cs``
    names and a column added that the structure does not describe, is an input of the test,
    not an answer from FAOSTAT.
    """
    body = json.loads(recorded(GET_DATA, FRENCH).response.body)
    for column in body["metadata"]["dsd"]:
        if column["key"] == "Code zone":
            column["key"] = column["label"] = "Code zone (M49)"
    (row,) = body["data"]
    body["data"] = [
        {
            ("Code zone (M49)" if header == "Code zone" else header): value
            for header, value in row.items()
        }
        | {"Code Élément bis": "5510"}
    ]
    (parsed,) = DataResponse.model_validate(body).data
    assert parsed.area_code is None
    assert parsed.columns == {"Code zone (M49)": row["Code zone"], "Code Élément bis": "5510"}
    assert parsed.area == row["Zone"]


def test_an_english_answer_reads_as_printed_by_its_columns_too() -> None:
    """The headers of an English answer are the fields' own: reading them by ``metadata.dsd``
    renames nothing (``tests/test_rows.py`` replays every shape)."""
    body = json.loads(recorded(GET_DATA, MONTH).response.body)
    (row,) = DataResponse.model_validate(body).data
    assert row == DataRecord.model_validate(printed_rows(MONTH)[0])


def test_get_data_refuses_an_unknown_lang_before_sending(respx_mock: respx.MockRouter) -> None:
    with pytest.raises(InvalidRequestError) as raised:
        get_data("QCL", area="231", lang="de")  # type: ignore[arg-type]
    assert str(raised.value) == f"lang='de' is not one of 'en', 'fr', 'es'. {NOTHING_SENT}"
    assert not respx_mock.calls


def test_get_data_says_to_name_a_country_for_the_largest_trade_and_aid_datasets() -> None:
    """A whole year of TM, EA or FT ends in HTTP 504 (``docs/upstream/OBSERVED.md``)."""
    described = " ".join((tasks.get_data_async.__doc__ or "").split("Args:")[0].split())
    assert "TM, EA and FT" in described
    assert "country" in described


# get_series


def test_get_series_reads_the_structure_and_sends_the_years_where_the_dataset_has_year(
    replay_fixture: ReplayFixture,
) -> None:
    case = "QCL_231_2510_15_2015_2021"
    route = replay_fixture(GET_DATA, case, match_params=["area", "item", "element", "year"])
    structure = replay_fixture(DIMENSIONS, "QCL")
    replay_fixture(DOMAINS, "all")
    result = get_series("QCL", area="231", item="15", element="2510", since=2015, until=2021)
    assert structure.call_count == 1
    assert sent_query(route) == recorded_query(recorded(GET_DATA, case))
    assert result.meta.request["year"] == ",".join(str(year) for year in range(2015, 2022))
    assert "filters" not in result.meta.request


def test_get_series_on_fs_answers_the_period_of_the_middle_year(
    replay_fixture: ReplayFixture,
) -> None:
    """FS has ``year3`` in place of ``year``: 2001 sends the code of its own list whose label
    opens with that year, ``20013`` for ``2001 / 2000-2002``, and FAOSTAT answers the row of
    that period, which prints the code ``20002002``.

    NOT RECORDED: FS's structure was recorded with ``full=true``, which the package does not
    send, and its ids are the same without it (conventions §10, kind 3). The data answer is
    the one recorded for the query sent.
    """
    replay_fixture(DIMENSIONS, "FS_full")
    replay_fixture(CODES, "year3_FS")
    route = replay_fixture(GET_DATA, FS_YEAR3)
    replay_fixture(DOMAINS, "all")
    result = get_series("FS", area="2", item="21010", since=2001, until=2001)
    assert sent_query(route) == recorded_query(recorded(GET_DATA, FS_YEAR3))
    (row,) = result.data
    (printed,) = printed_rows(FS_YEAR3)
    assert (row.year_code, row.year) == (printed["Year Code"], printed["Year"])
    assert row.year == "2000-2002", "the period whose middle year is 2001"
    assert result.meta.request["filters"] == {"year3": "20013"}


def test_get_series_on_fs_sends_the_year3_codes_of_the_middle_years(
    replay_fixture: ReplayFixture,
) -> None:
    """From ``since`` to ``until``, one code of FS's ``year3`` list for each middle year, the
    oldest first.

    NOT RECORDED: FS's structure was recorded with ``full=true``, which the package does not
    send, and its ids are the same without it; the recorded answer to ``year3=20013`` serves
    the query with two codes, and the test asserts what was sent (conventions §10, kind 3).
    """
    replay_fixture(DIMENSIONS, "FS_full")
    year3 = replay_fixture(CODES, "year3_FS")
    route = replay_fixture(GET_DATA, FS_YEAR3)
    replay_fixture(DOMAINS, "all")
    result = get_series("FS", area="2", item="21010", since=2001, until=2002)
    listed = CodeResponse.model_validate_json(recorded(CODES, "year3_FS").response.body).data
    middle = {code.label[:4]: code.code for code in listed}
    assert year3.call_count == 1
    sent = sent_query(route)
    assert sent["year3"] == f"{middle['2001']},{middle['2002']}"
    assert "year" not in sent
    assert (sent["area"], sent["item"]) == ("2", "21010")
    assert result.meta.request["filters"] == {"year3": sent["year3"]}
    assert (result.meta.request["since"], result.meta.request["until"]) == (2001, 2002)
    assert "year" not in result.meta.request


def test_get_series_refuses_a_period_that_the_year3_list_lacks(
    replay_fixture: ReplayFixture, respx_mock: respx.MockRouter
) -> None:
    """NOT RECORDED: FS's structure was recorded with ``full=true``, which the package does not
    send; its ids are the same without it (conventions §10, kind 3)."""
    replay_fixture(DIMENSIONS, "FS_full")
    replay_fixture(CODES, "year3_FS")
    data = respx_mock.get(url__regex=r"/data/")
    with pytest.raises(InvalidRequestError) as raised:
        get_series("FS", area="2", item="21010", since=1990, until=1995)
    listed = CodeResponse.model_validate_json(recorded(CODES, "year3_FS").response.body).data
    years = sorted(code.label[:4] for code in listed)
    message = str(raised.value)
    assert message.startswith(
        "FS's year3 list has no period whose middle year is from 1990 to 1995"
    )
    assert f"from {years[0]} to {years[-1]}" in message
    assert 'list_codes("FS", "year3")' in message
    assert message.endswith("no data was asked for.")
    assert not data.called


def test_get_series_refuses_since_and_until_where_a_dataset_has_neither_year_nor_year3(
    replay_fixture: ReplayFixture, respx_mock: respx.MockRouter
) -> None:
    """MDDW's dimensions are its surveys' (conventions §10, kind 3: MDDW's structure was
    recorded with ``full=true``, which the package does not send; its ids are the same)."""
    replay_fixture(DIMENSIONS, "MDDW_full")
    data = respx_mock.get(url__regex=r"/data/")
    with pytest.raises(InvalidRequestError) as raised:
        get_series("MDDW", filters={"survey": "024_2024"}, since=2015, until=2021)
    message = str(raised.value)
    assert message.startswith("MDDW has no dimension year or year3, so since and until cannot")
    ids = recorded_dimension_ids("MDDW_full")
    assert f"{', '.join(ids[:-1])} and {ids[-1]}" in message
    assert message.endswith("no data was asked for.")
    assert not data.called


def test_get_series_takes_a_dataset_without_an_area_by_its_filters(
    replay_fixture: ReplayFixture,
) -> None:
    """TM's countries are its reporter and partner: no ``area``, and the recorded query sent
    as recorded. NOT RECORDED: TM's structure was recorded with ``full=true``, which the
    package does not send; its ids are the same without it (conventions §10, kind 3)."""
    case = "TM_231_110_15_2020"
    route = replay_fixture(GET_DATA, case)
    replay_fixture(DIMENSIONS, "TM_full")
    replay_fixture(DOMAINS, "all")
    result = get_series(
        "TM",
        item="15",
        filters={"reporterarea": "231", "partnerarea": "110"},
        since=2020,
        until=2020,
    )
    assert sent_query(route) == recorded_query(recorded(GET_DATA, case))
    assert len(result.data) == len(printed_rows(case))
    assert all(row.area_code is None for row in result.data)


@pytest.mark.parametrize("dimension", ["year", "year3", "Year3", "since", "until"])
def test_get_series_refuses_the_years_in_filters(
    respx_mock: respx.MockRouter, dimension: str
) -> None:
    with pytest.raises(InvalidRequestError) as raised:
        get_series("FS", area="2", filters={dimension: "20013"}, since=2001, until=2001)
    message = str(raised.value)
    assert message.startswith(
        f"filters[{dimension!r}]: the years of a series are since and until's"
    )
    assert message.endswith(NOTHING_SENT)
    assert not respx_mock.calls


def test_get_series_checks_its_arguments_before_reading_the_structure(
    respx_mock: respx.MockRouter,
) -> None:
    with pytest.raises(InvalidRequestError) as raised:
        get_series("PP", area="231", filters={"area": "79"}, since=2015, until=2021)
    assert str(raised.value).endswith(NOTHING_SENT)
    assert not respx_mock.calls, "nothing sent, not even the structure"


def test_get_series_refuses_an_unknown_dataset_by_the_list_of_domains(
    replay_fixture: ReplayFixture,
) -> None:
    replay_fixture(DIMENSIONS, "XXX_unknown_domain_500")
    replay_fixture(DOMAINS, "all")
    with pytest.raises(NotFoundError) as raised:
        get_series("XXX", area="231", since=2015, until=2021)
    assert str(raised.value).startswith("FAOSTAT has no dataset 'XXX'")


def test_get_series_without_since_and_until_reads_no_structure(
    replay_fixture: ReplayFixture, respx_mock: respx.MockRouter
) -> None:
    """NOT RECORDED: the recorded answer to the first two rows serves the query without
    paging, and the test asserts what was sent (conventions §10, kind 3)."""
    route = replay_fixture(GET_DATA, "MDDW_page_size_2")
    replay_fixture(DOMAINS, "all")
    structure = respx_mock.get(url__regex=r"/dimensions/")
    get_series("MDDW", filters={"survey": "024_2024"})
    assert sent_query(route)["survey"] == "024_2024"
    assert not structure.called


def test_get_series_in_french_sends_fr(replay_fixture: ReplayFixture) -> None:
    """A series of one year in French sends the query of QCL's French answer for 2020, and
    its row is read under the fields."""
    route = replay_fixture(GET_DATA, FRENCH)
    replay_fixture(DIMENSIONS, "QCL")
    replay_fixture(DOMAINS, "all")
    result = get_series(
        "QCL", area="231", item="15", element="2510", since=2020, until=2020, lang=Lang.FR
    )
    assert sent_query(route) == recorded_query(recorded(GET_DATA, FRENCH))
    assert result.meta.request["lang"] == "fr"
    assert result.data[0].columns == {}


# list_domains


@pytest.mark.parametrize("section", list(Section))
def test_list_domains_by_section(replay_fixture: ReplayFixture, section: Section) -> None:
    case = f"section_{section.value}"
    route = replay_fixture(DOMAINS, case, match_params=["section"])
    result = list_domains(section=section.value)  # type: ignore[arg-type]
    assert sent_query(route) == {"section": section.value}
    expected = GroupsAndDomainsResponse.model_validate_json(recorded(DOMAINS, case).response.body)
    assert result.data == expected.data
    assert result.meta.request == {"lang": "en", "section": section.value}


def test_the_three_sections_answer_different_rows() -> None:
    """``browse`` leaves the subgroups out of ``download``, and ``compare`` some datasets too."""
    codes = {
        section: {
            row.domain_code
            for row in GroupsAndDomainsResponse.model_validate_json(
                recorded(DOMAINS, f"section_{section.value}").response.body
            ).data
        }
        for section in Section
    }
    assert codes[Section.COMPARE] < codes[Section.BROWSE] < codes[Section.DOWNLOAD]


def test_list_domains_without_section_sends_none(replay_fixture: ReplayFixture) -> None:
    route = replay_fixture(DOMAINS, "all")
    result = list_domains()
    assert sent_query(route) == {}
    assert "section" not in result.meta.request


def test_list_domains_in_french_sends_fr(replay_fixture: ReplayFixture) -> None:
    """NOT RECORDED: the recorded English list served at the French path, and the test
    asserts what was sent (conventions §10, kind 3)."""
    fixture = recorded(DOMAINS, "all")
    route = replay_fixture(DOMAINS, "all", url=fixture.request.url.replace("/en/", "/fr/"))
    result = list_domains(lang=Lang.FR)
    assert route.called
    assert result.meta.request == {"lang": "fr"}


@pytest.mark.parametrize(("name", "value"), [("section", "search"), ("lang", "de")])
def test_list_domains_refuses_an_unknown_value_before_sending(
    respx_mock: respx.MockRouter, name: str, value: str
) -> None:
    with pytest.raises(InvalidRequestError) as raised:
        list_domains(**{name: value})  # type: ignore[arg-type]
    assert str(raised.value).startswith(f"{name}={value!r} is not one of ")
    assert str(raised.value).endswith(NOTHING_SENT)
    assert not respx_mock.calls


def openapi_enum(schema: str) -> list[str]:
    """The values of the document's schema ``schema``, read by its indentation, as written."""
    text = OPENAPI.read_text(encoding="utf-8")
    block = re.search(rf"^    {schema}:\n((?:      .*\n)+)", text, re.MULTILINE)
    assert block is not None
    values = re.search(r"^      enum:\n((?:      - \w+\n)+)", block[1], re.MULTILINE)
    assert values is not None
    return re.findall(r"- (\w+)", values[1])


def test_section_holds_the_values_of_the_openapi_document() -> None:
    """``Section``, written by hand, holds the ``section`` schema's values in its order."""
    assert [member.value for member in Section] == openapi_enum("section")


# The adapters


@pytest.mark.anyio
async def test_the_data_tools_take_filters_null_values_and_lang() -> None:
    schemas = {tool.name: tool.input_schema for tool in await server.list_tools()}
    for name in ("faostat_get_data", "faostat_get_series"):
        assert {"filters", "lang"} <= set(schemas[name]["properties"]), name
    assert "null_values" in schemas["faostat_get_data"]["properties"]
    assert {"section", "lang"} <= set(schemas["faostat_list_domains"]["properties"])
    assert '"compare"' in json.dumps(schemas["faostat_list_domains"])


@pytest.mark.anyio
async def test_get_data_tool_filters_by_month(replay_fixture: ReplayFixture) -> None:
    route = replay_fixture(GET_DATA, MONTH)
    replay_fixture(DOMAINS, "all")
    payload = await mcp_call(
        server,
        "faostat_get_data",
        {
            "domain_code": "PP",
            "area": "231",
            "item": "15",
            "year": "2020",
            "filters": {"month": "7001"},
        },
    )
    assert sent_query(route) == recorded_query(recorded(GET_DATA, MONTH))
    assert {row["months_code"] for row in payload["data"]} == {"7001"}


def test_get_data_route_takes_filters_in_its_body(replay_fixture: ReplayFixture) -> None:
    route = replay_fixture(GET_DATA, MONTH)
    replay_fixture(DOMAINS, "all")
    app = FastAPI()
    app.include_router(router)
    body = {
        "domain_code": "PP",
        "area": "231",
        "item": "15",
        "year": "2020",
        "filters": {"month": "7001"},
    }
    with TestClient(app) as http:
        answered = http.post("/faostat/get_data", json=body)
    assert answered.status_code == 200
    assert sent_query(route) == recorded_query(recorded(GET_DATA, MONTH))


@pytest.mark.parametrize("name", ["list_areas", "list_elements", "list_items"])
def test_the_packaged_lists_say_that_their_labels_are_english(name: str) -> None:
    """The packaged tables hold the English labels, so the three tasks take no ``lang``."""
    task = getattr(tasks, name)
    assert "English" in (task.__doc__ or "")
    assert "lang" not in inspect.signature(task).parameters
