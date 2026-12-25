"""Replay tests of ``list_dimensions`` and ``list_codes``, any dataset's structure and codes.

The fixtures were recorded on 2026-12-03 through the package's client, with the FAO
account's token. ``tests/fixtures/get_dimensions/`` holds ``get_dimensions``'s answers:
``QCL``, without a parameter, QCL's four dimensions; the seven of ``FULL``, recorded with
``full=true``, so a test that serves one to a call without ``full`` names the third kind of
conventions §10; and ``XXX_unknown_domain_500``, an unknown dataset's empty HTTP 500.
``tests/fixtures/get_code_list/`` holds ``getCodeList``'s: QCL's ``countries`` (210
codes), ``year`` and ``element`` in French (``element_QCL_fr``), MDDW's ``survey``, FS's
``year3``, ``area_QCL_no_lists``, recorded with ``show_lists=false``, and the empty HTTP
500s of an unknown dataset (``area_XXX_unknown_domain_500``), an unknown dimension
(``xxx_QCL_unknown_dimension_500``) and dimensions that the dataset lacks
(``item_MDDW_lacking_dimension_500``, ``year_FS_lacking_dimension_500``). The list of
domains is ``tests/fixtures/get_groupsanddomains/all.json``. Every expected value is read
from the recordings, never pinned beside them.

No recording holds an empty HTTP 500 to a dataset or a dimension that FAOSTAT's own lists
name or to one with a slash, nor a 404 or a 503 of the two operations: each test that serves
one builds it, from those recordings or by hand, and says so.
"""

import dataclasses
import inspect
import json
import re
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx
import pytest
import respx
from fastapi import FastAPI
from fastapi.testclient import TestClient
from xippios.core import InvalidRequestError, NotFoundError, UpstreamError, matches
from xippios.core.mcp import ToolSet, build_server
from xippios.core.testing import (
    Fixture,
    ReplayFixture,
    load_fixture,
    mcp_call,
    recorded_query,
    sent_query,
)

from xippios.faostat import list_codes, list_dimensions, tasks
from xippios.faostat._client import BASE_URL, SOURCE
from xippios.faostat.http import router
from xippios.faostat.mcp import server
from xippios.faostat.models import (
    CodeItem,
    CodeResponse,
    Dimension,
    DimensionsResponse,
    GroupsAndDomainsResponse,
    Lang,
    Section,
)

pytestmark = pytest.mark.usefixtures("logged_in")

FIXTURES = Path(__file__).parent / "fixtures"
OPENAPI = Path(__file__).parents[1] / "docs" / "upstream" / "openapi" / "faostat_openapi.yaml"
README = Path(__file__).parents[1] / "README.md"
FETCHED = Path(__file__).parents[1] / "docs" / "upstream" / "FETCHED.md"
MAINTAINERS_FILE = re.compile(r"\b(?:docs|tests|src|scripts)/\S*|\b[A-Z]+\.md\b")
"""A file of the repository, which a maintainer reads and an agent over MCP cannot open."""
ISSUE = re.compile(r"https://github\.com/xippios/sdk-faostat/issues/(\d+)")
"""A public issue of the package, as the README cites it."""
DIMENSIONS = "get_dimensions"
CODES = "get_code_list"
DOMAINS = "get_groupsanddomains"
FULL = ("EA", "FA", "FS", "MDDW", "PP", "QCL", "TM")
"""The datasets whose structure was recorded with ``full=true``, ``<dataset>_full``."""
NOTHING_SENT = "Nothing was sent."
EMPTY_500 = "with HTTP 500 and no body"
NOT_AGAIN = "This HTTP 500 was not tried again; ask again later."
"""The end of an ``UpstreamError`` for what FAOSTAT's own lists name."""


def recorded(endpoint: str, case: str) -> Fixture:
    return load_fixture(FIXTURES / endpoint / f"{case}.json")


def recorded_codes(case: str) -> list[CodeItem]:
    return CodeResponse.model_validate_json(recorded(CODES, case).response.body).data


def recorded_dimensions(case: str) -> list[Dimension]:
    return DimensionsResponse.model_validate_json(recorded(DIMENSIONS, case).response.body).data


def dataset_codes() -> set[str]:
    """The datasets of the recorded list of domains: every row but a subgroup's."""
    body = recorded(DOMAINS, "all").response.body
    rows = GroupsAndDomainsResponse.model_validate_json(body).data
    return {row.domain_code for row in rows if row.subgroup_flag != "1"}


def path_of(endpoint: str, case: str) -> str:
    """The recorded request's path, as an error message names it."""
    return f"GET {httpx.URL(recorded(endpoint, case).request.url).path}"


def refused_after_a_503(endpoint: str, case: str) -> list[httpx.Response]:
    """NOT RECORDED: a 503 of no shape FAOSTAT sends, which core's client tries again
    (conventions §10, kind 5), then the recorded empty HTTP 500 of ``case``, which its test
    serves at what the lists name (kind 3)."""
    refused = recorded(endpoint, case).response
    return [
        httpx.Response(503, text="Service Unavailable"),
        httpx.Response(refused.status, headers=refused.headers, content=refused.content),
    ]


def not_found() -> httpx.Response:
    """NOT RECORDED: a 404 of no shape FAOSTAT sends, to show that a task leaves it to core,
    whose error is a ``NotFoundError`` as ``classify``'s of the empty HTTP 500 is (conventions
    §10, kind 5)."""
    return httpx.Response(404, text="No such page")


# list_dimensions


def test_list_dimensions_qcl_answers_its_four_dimensions(replay_fixture: ReplayFixture) -> None:
    route = replay_fixture(DIMENSIONS, "QCL")
    result = list_dimensions("QCL")
    assert route.call_count == 1
    assert sent_query(route) == recorded_query(recorded(DIMENSIONS, "QCL")) == {}
    assert result.data == recorded_dimensions("QCL")
    assert [dimension.id for dimension in result.data] == ["area", "element", "item", "year"]
    area = result.data[0]
    assert [part.id for part in area.subdimensions] == ["countries", "regions", "specialgroups"]
    assert area.subdimensions[0].coding_systems == ["M49", "FAO", "ISO2", "ISO3"]
    assert result.meta.endpoint == "get_dimensions"
    assert result.meta.vintage is None
    assert result.meta.published_at is None
    assert result.meta.total is None
    assert result.meta.request == {"lang": "en", "domain_code": "QCL", "full": False}


def test_list_dimensions_without_full_has_neither_parameter_nor_options(
    replay_fixture: ReplayFixture,
) -> None:
    """The default leads a caller to the id, which filters, never to ``List1Codes``: the two
    are ``None`` in Python and left out of the dump, which holds the keys that FAOSTAT
    printed."""
    replay_fixture(DIMENSIONS, "QCL")
    result = list_dimensions("QCL")
    parts = [part for dimension in result.data for part in dimension.subdimensions]
    assert {dimension.parameter for dimension in result.data} == {None}
    assert {(part.parameter, part.options) for part in parts} == {(None, None)}
    printed = json.loads(recorded(DIMENSIONS, "QCL").response.body)["data"]
    assert [dimension.model_dump(mode="json") for dimension in result.data] == printed


@pytest.mark.parametrize("dataset", FULL)
def test_list_dimensions_with_full_answers_every_recorded_structure_as_printed(
    replay_fixture: ReplayFixture, dataset: str
) -> None:
    """Every key of the seven recordings has its field: nothing is dropped or added."""
    case = f"{dataset}_full"
    route = replay_fixture(DIMENSIONS, case)
    result = list_dimensions(dataset, full=True)
    assert route.call_count == 1
    assert sent_query(route) == recorded_query(recorded(DIMENSIONS, case)) == {"full": "true"}
    printed = json.loads(recorded(DIMENSIONS, case).response.body)["data"]
    assert [dimension.dump_upstream() for dimension in result.data] == printed
    assert result.meta.endpoint == DIMENSIONS
    assert result.meta.request == {"lang": "en", "domain_code": dataset, "full": True}


def test_list_dimensions_with_full_names_each_parameter_and_each_parts_options(
    replay_fixture: ReplayFixture,
) -> None:
    """What a caller reads: FAOSTAT numbers the dimensions, and a part takes its number."""
    replay_fixture(DIMENSIONS, "QCL_full")
    result = list_dimensions("QCL", full=True)
    named = {dimension.id: dimension.parameter for dimension in result.data}
    assert named == {
        "area": "List1Codes",
        "element": "List2Codes",
        "item": "List3Codes",
        "year": "List4Codes",
    }
    for dimension in result.data:
        for part in dimension.subdimensions:
            assert part.parameter == dimension.parameter
    items = result.data[2].subdimensions[0].options
    assert items is not None
    assert (items.select_type, items.type) == ("multi", "tree")
    assert (items.visible, items.select_default) == (True, False)


def test_the_structure_with_full_is_kept_beside_the_one_without(
    replay_fixture: ReplayFixture,
) -> None:
    """Two answers, each sent for once and then read from the client's cache."""
    full = replay_fixture(DIMENSIONS, "QCL_full", match_params=["full"])
    plain = replay_fixture(DIMENSIONS, "QCL")
    for _ in range(2):
        assert list_dimensions("QCL", full=True).data[0].parameter == "List1Codes"
        assert list_dimensions("QCL").data[0].parameter is None
    assert (full.call_count, plain.call_count) == (1, 1)


def test_list_dimensions_refuses_an_unknown_dataset_by_the_list_of_domains(
    replay_fixture: ReplayFixture,
) -> None:
    structure = replay_fixture(DIMENSIONS, "XXX_unknown_domain_500")
    domains = replay_fixture(DOMAINS, "all")
    assert "XXX" not in dataset_codes()
    with pytest.raises(NotFoundError) as raised:
        list_dimensions("XXX")
    assert structure.call_count == 1, "the empty 500 is not tried again"
    assert domains.call_count == 1
    message = str(raised.value)
    assert message.startswith("FAOSTAT has no dataset 'XXX': it answered ")
    assert f"{path_of(DIMENSIONS, 'XXX_unknown_domain_500')} {EMPTY_500}" in message
    assert "list of domains, read next, lists no such dataset" in message
    assert "list_domains lists the datasets (over MCP, the tool faostat_list_domains)" in message
    assert NOTHING_SENT not in message


@pytest.mark.parametrize("lang", [Lang.EN, Lang.FR])
def test_a_refused_structure_of_a_dataset_that_the_list_names_is_a_failure_of_faostat(
    replay_fixture: ReplayFixture, lang: Lang
) -> None:
    """NOT RECORDED: the recorded empty HTTP 500 of an unknown dataset, served at QCL's
    structure in each language (conventions §10, kind 3). The list of domains, read in English,
    names QCL, so the dataset is right and the error is no ``NotFoundError``; it names the
    request in the call's language, which is not sent again."""
    path = f"/{lang.value}/dimensions/QCL"
    structure = replay_fixture(DIMENSIONS, "XXX_unknown_domain_500", url=f"{BASE_URL}{path}")
    domains = replay_fixture(DOMAINS, "all")
    with pytest.raises(UpstreamError) as raised:
        list_dimensions("QCL", lang=lang)
    assert (structure.call_count, domains.call_count) == (1, 1)
    assert (raised.value.status, raised.value.body) == (500, "")
    assert raised.value.source == SOURCE
    assert str(raised.value) == (
        f"500 from GET /api/v1{path}: FAOSTAT answered with no body, as it answers a "
        "dataset that it lacks, but its list of domains, read next, lists the dataset QCL, so "
        f"the dataset is right and the failure is FAOSTAT's. {NOT_AGAIN}"
    )


def test_a_refused_structure_after_a_503_says_what_was_not_tried_again(
    respx_mock: respx.MockRouter, replay_fixture: ReplayFixture
) -> None:
    """The structure was asked for twice, and its empty HTTP 500 once."""
    structure = respx_mock.get(f"{BASE_URL}/en/dimensions/QCL").mock(
        side_effect=refused_after_a_503(DIMENSIONS, "XXX_unknown_domain_500")
    )
    replay_fixture(DOMAINS, "all")
    with pytest.raises(UpstreamError) as raised:
        list_dimensions("QCL")
    assert structure.call_count == 2
    assert raised.value.status == 500
    assert str(raised.value).endswith(NOT_AGAIN)


def test_a_dataset_with_a_slash_is_asked_for_once_and_named_with_the_closest(
    replay_fixture: ReplayFixture,
) -> None:
    """The slash is sent quoted, so ``Q/CL`` is one code, which FAOSTAT lacks.

    NOT RECORDED: the recorded empty HTTP 500s of an unknown dataset, served at the structure
    and at a code list of ``Q/CL``, as FAOSTAT answers every unknown dataset alike (conventions
    §10, kind 3)."""
    slashed = quote("Q/CL", safe="")
    structure = replay_fixture(
        DIMENSIONS, "XXX_unknown_domain_500", url=f"{BASE_URL}/en/dimensions/{slashed}"
    )
    codes = replay_fixture(
        CODES, "area_XXX_unknown_domain_500", url=f"{BASE_URL}/en/codes/area/{slashed}"
    )
    domains = replay_fixture(DOMAINS, "all")
    for call, path in (
        (lambda: list_dimensions("Q/CL"), "dimensions/Q%2FCL"),
        (lambda: list_codes("Q/CL", "area"), "codes/area/Q%2FCL"),
    ):
        with pytest.raises(NotFoundError) as raised:
            call()
        message = str(raised.value)
        assert message.startswith(
            f"FAOSTAT has no dataset 'Q/CL': it answered GET /api/v1/en/{path} {EMPTY_500}, "
        )
        assert "Did you mean QCL?" in message
    assert (structure.call_count, codes.call_count) == (1, 1), "neither is tried again"
    assert domains.call_count == 1, "kept by the client's cache"


@pytest.mark.parametrize("domain", ["QCL", "XXX"])
def test_a_404_at_a_structure_is_raised_as_core_raised_it(
    respx_mock: respx.MockRouter, domain: str
) -> None:
    """No list is read after it, whether it names the dataset or not: the test mounts none."""
    path = f"/en/dimensions/{domain}"
    structure = respx_mock.get(f"{BASE_URL}{path}").mock(return_value=not_found())
    with pytest.raises(NotFoundError) as raised:
        list_dimensions(domain)
    assert structure.call_count == 1
    assert str(raised.value) == f"404 from GET /api/v1{path}: No such page"
    assert raised.value.source == SOURCE


# list_codes


def test_list_codes_qcl_countries_answers_its_210_codes(replay_fixture: ReplayFixture) -> None:
    route = replay_fixture(CODES, "countries_QCL")
    result = list_codes("QCL", "countries")
    assert route.call_count == 1
    assert sent_query(route) == recorded_query(recorded(CODES, "countries_QCL")) == {}
    assert result.data == recorded_codes("countries_QCL")
    assert len(result.data) == 210
    assert all(isinstance(code, CodeItem) for code in result.data)
    assert result.meta.endpoint == "getCodeList"
    assert result.meta.vintage is None
    assert result.meta.published_at is None
    assert result.meta.total is None
    assert result.meta.request == {
        "lang": "en",
        "domain_code": "QCL",
        "dimension_id": "countries",
        "show_lists": True,
    }


@pytest.mark.parametrize(
    ("domain", "dimension", "case"),
    [
        ("MDDW", "survey", "survey_MDDW"),
        ("FS", "year3", "year3_FS"),
        ("PP", "month", "month_PP"),
        ("QCL", "year", "year_QCL"),
    ],
)
def test_list_codes_answers_any_dataset_as_printed(
    replay_fixture: ReplayFixture, domain: str, dimension: str, case: str
) -> None:
    """FS's ``year3`` codes are one per middle year, ``"20013"`` for ``2001 / 2000-2002``."""
    replay_fixture(CODES, case)
    result = list_codes(domain, dimension)
    printed = json.loads(recorded(CODES, case).response.body)["data"]
    assert [code.dump_upstream() for code in result.data] == printed


def test_list_codes_in_french(replay_fixture: ReplayFixture) -> None:
    route = replay_fixture(CODES, "element_QCL_fr")
    result = list_codes("QCL", "element", lang=Lang.FR)
    assert route.call_count == 1
    assert result.data == recorded_codes("element_QCL_fr")
    assert result.meta.request["lang"] == "fr"


def test_list_codes_takes_lang_as_text(replay_fixture: ReplayFixture) -> None:
    replay_fixture(CODES, "element_QCL_fr")
    result = list_codes("QCL", "element", lang="fr")  # type: ignore[arg-type]
    assert result.data == recorded_codes("element_QCL_fr")


def test_list_codes_without_the_lists_sends_show_lists_false(
    replay_fixture: ReplayFixture,
) -> None:
    route = replay_fixture(CODES, "area_QCL_no_lists", match_params=["show_lists"])
    result = list_codes("QCL", "area", show_lists=False)
    assert sent_query(route) == recorded_query(recorded(CODES, "area_QCL_no_lists"))
    assert result.data == recorded_codes("area_QCL_no_lists")
    assert all(code.aggregate_type != ">" for code in result.data)
    with_lists = recorded_codes("area_QCL")
    assert len(result.data) < len(with_lists)
    assert result.meta.request["show_lists"] is False


def test_list_codes_search_matches_code_and_label(replay_fixture: ReplayFixture) -> None:
    route = replay_fixture(CODES, "countries_QCL")
    found = list_codes("QCL", "countries", search="united")
    expected = [
        code for code in recorded_codes("countries_QCL") if matches("united", code.code, code.label)
    ]
    assert found.data == expected
    assert found.data
    assert list_codes("QCL", "countries", search="231").data[0].code == "231"
    assert route.call_count == 1, "the second search reads the kept list"
    assert found.meta.request["search"] == "united"


def test_list_codes_takes_the_dataset_and_the_dimension_first_and_positional() -> None:
    """``getCodeList``'s two path parameters identify the list, under upstream's names."""
    parameters = list(inspect.signature(tasks.list_codes).parameters.values())
    assert [(p.name, p.kind) for p in parameters[:2]] == [
        ("domain_code", inspect.Parameter.POSITIONAL_OR_KEYWORD),
        ("dimension_id", inspect.Parameter.POSITIONAL_OR_KEYWORD),
    ]
    assert all(p.kind is inspect.Parameter.KEYWORD_ONLY for p in parameters[2:])


def test_list_codes_refuses_an_unknown_lang_before_sending(respx_mock: respx.MockRouter) -> None:
    with pytest.raises(InvalidRequestError) as raised:
        list_codes("QCL", "area", lang="de")  # type: ignore[arg-type]
    assert str(raised.value) == f"lang='de' is not one of 'en', 'fr', 'es'. {NOTHING_SENT}"
    with pytest.raises(InvalidRequestError, match=NOTHING_SENT):
        list_dimensions("QCL", lang="EN")  # type: ignore[arg-type]
    assert not respx_mock.calls


NO_SEGMENT = ["", ".", ".."]
"""Texts that name no path segment: an empty one leaves ``//``, and a URL resolves the dot
segments away, so the request would ask for another path than the operation's."""


@pytest.mark.parametrize("value", NO_SEGMENT)
def test_list_codes_refuses_a_dimension_that_names_no_segment(
    respx_mock: respx.MockRouter, value: str
) -> None:
    with pytest.raises(InvalidRequestError) as raised:
        list_codes("QCL", value)
    assert str(raised.value) == (
        f"dimension_id={value!r} names no dimension: give the id of one, as list_dimensions "
        "lists them (over MCP, the tool faostat_list_dimensions), e.g. 'area' or 'countries'. "
        f"{NOTHING_SENT}"
    )
    assert not respx_mock.calls


@pytest.mark.parametrize("value", NO_SEGMENT)
def test_list_codes_and_list_dimensions_refuse_a_dataset_that_names_no_segment(
    respx_mock: respx.MockRouter, value: str
) -> None:
    refusal = (
        f"domain_code={value!r} names no dataset: give the code of one, as list_domains lists "
        f"them (over MCP, the tool faostat_list_domains), e.g. 'QCL' or 'FS'. {NOTHING_SENT}"
    )
    with pytest.raises(InvalidRequestError) as codes:
        list_codes(value, "area")
    with pytest.raises(InvalidRequestError) as dimensions:
        list_dimensions(value)
    assert str(codes.value) == str(dimensions.value) == refusal
    assert not respx_mock.calls


def test_list_codes_refuses_an_unknown_dataset_by_the_list_of_domains(
    replay_fixture: ReplayFixture,
) -> None:
    codes = replay_fixture(CODES, "area_XXX_unknown_domain_500")
    domains = replay_fixture(DOMAINS, "all")
    structure = replay_fixture(DIMENSIONS, "XXX_unknown_domain_500")
    with pytest.raises(NotFoundError) as raised:
        list_codes("XXX", "area")
    assert (codes.call_count, domains.call_count, structure.call_count) == (1, 1, 0)
    message = str(raised.value)
    assert message.startswith("FAOSTAT has no dataset 'XXX': it answered ")
    assert f"{path_of(CODES, 'area_XXX_unknown_domain_500')} {EMPTY_500}" in message
    assert "list_domains lists the datasets (over MCP, the tool faostat_list_domains)" in message


def test_an_unknown_dataset_is_named_with_the_closest_datasets(
    replay_fixture: ReplayFixture,
) -> None:
    """NOT RECORDED: the recorded empty HTTP 500 of an unknown dataset, served at the code
    list of ``QCK``, a code one letter off QCL, as FAOSTAT answers every unknown dataset
    alike (conventions §10, kind 3)."""
    replay_fixture(CODES, "area_XXX_unknown_domain_500", url=f"{BASE_URL}/en/codes/area/QCK")
    replay_fixture(DOMAINS, "all")
    with pytest.raises(NotFoundError, match=r"Did you mean QCL\b"):
        list_codes("QCK", "area")


@pytest.mark.anyio
async def test_a_subgroup_of_domains_is_no_dataset(replay_fixture: ReplayFixture) -> None:
    """RN (Land) stands in the list of domains as a subgroup, which no data query reads."""
    replay_fixture(DOMAINS, "all")
    assert "RN" not in dataset_codes()
    refused = await tasks._no_dataset("RN", "GET /api/v1/en/dimensions/RN")
    assert isinstance(refused, NotFoundError)
    assert await tasks._no_dataset("QCL", "GET /api/v1/en/dimensions/QCL") is None


def test_list_codes_refuses_an_unknown_dimension_by_the_structure(
    replay_fixture: ReplayFixture,
) -> None:
    codes = replay_fixture(CODES, "xxx_QCL_unknown_dimension_500")
    domains = replay_fixture(DOMAINS, "all")
    structure = replay_fixture(DIMENSIONS, "QCL")
    with pytest.raises(NotFoundError) as raised:
        list_codes("QCL", "xxx")
    assert (codes.call_count, domains.call_count, structure.call_count) == (1, 1, 1)
    assert str(raised.value) == (
        "QCL has no dimension 'xxx': FAOSTAT answered "
        f"{path_of(CODES, 'xxx_QCL_unknown_dimension_500')} {EMPTY_500}; its list of "
        "domains, read next, lists the dataset QCL, and the structure of QCL names the "
        "dimensions area, element, item and year, and their parts countries, regions, "
        "specialgroups, elements, items, itemsagg and years. "
        'list_dimensions("QCL") lists them (over MCP, the tool faostat_list_dimensions).'
    )


def test_list_codes_refuses_a_dimension_that_the_dataset_lacks(
    replay_fixture: ReplayFixture,
) -> None:
    """NOT RECORDED: MDDW's structure was recorded with ``full=true``, which the call does
    not send; the ids are the same without it (conventions §10, kind 3)."""
    codes = replay_fixture(CODES, "item_MDDW_lacking_dimension_500")
    replay_fixture(DOMAINS, "all")
    structure = replay_fixture(DIMENSIONS, "MDDW_full")
    with pytest.raises(NotFoundError) as raised:
        list_codes("MDDW", "item")
    assert (codes.call_count, structure.call_count) == (1, 1)
    assert sent_query(structure) == {}
    message = str(raised.value)
    assert message.startswith("MDDW has no dimension 'item': FAOSTAT answered ")
    named = [dimension.id for dimension in recorded_dimensions("MDDW_full")]
    assert f"names the dimensions {', '.join(named[:-1])} and {named[-1]}," in message
    assert 'list_dimensions("MDDW") lists them' in message


def test_list_codes_names_year3_where_fs_lacks_year(replay_fixture: ReplayFixture) -> None:
    """NOT RECORDED: FS's structure was recorded with ``full=true``, which the call does
    not send; the ids are the same without it (conventions §10, kind 3)."""
    replay_fixture(CODES, "year_FS_lacking_dimension_500")
    replay_fixture(DOMAINS, "all")
    replay_fixture(DIMENSIONS, "FS_full")
    with pytest.raises(NotFoundError) as raised:
        list_codes("FS", "year")
    assert "FS has no dimension 'year'" in str(raised.value)
    assert "Did you mean year3, years3?" in str(raised.value)


@pytest.mark.parametrize(
    ("dimension", "lang"), [("area", Lang.EN), ("countries", Lang.EN), ("area", Lang.FR)]
)
def test_a_refused_code_list_of_a_dimension_that_the_structure_names_is_a_failure_of_faostat(
    replay_fixture: ReplayFixture, dimension: str, lang: Lang
) -> None:
    """A dimension of QCL's, a part of one, and the dimension asked for in French: the error
    names the path in the call's language, though the two reads after it are in English.

    NOT RECORDED: the recorded empty HTTP 500 of an unknown dimension, served at one that QCL's
    structure names (conventions §10, kind 3). The list of domains names QCL and the structure
    the dimension, so both are right and the error is no ``NotFoundError``; it names the code
    list, which is not asked for again."""
    path = f"/{lang.value}/codes/{dimension}/QCL"
    codes = replay_fixture(CODES, "xxx_QCL_unknown_dimension_500", url=f"{BASE_URL}{path}")
    domains = replay_fixture(DOMAINS, "all")
    structure = replay_fixture(DIMENSIONS, "QCL")
    with pytest.raises(UpstreamError) as raised:
        list_codes("QCL", dimension, lang=lang)
    assert (codes.call_count, domains.call_count, structure.call_count) == (1, 1, 1)
    assert (raised.value.status, raised.value.body) == (500, "")
    assert raised.value.source == SOURCE
    assert str(raised.value) == (
        f"500 from GET /api/v1{path}: FAOSTAT answered with no body, as it answers a dataset "
        "that it lacks or a dimension that the dataset lacks, but its list of domains, read "
        f"next, lists the dataset QCL, and the structure of QCL names {dimension!r}, so both "
        f"are right and the failure is FAOSTAT's. {NOT_AGAIN}"
    )


def test_a_refused_code_list_after_a_503_says_what_was_not_tried_again(
    respx_mock: respx.MockRouter, replay_fixture: ReplayFixture
) -> None:
    """The code list was asked for twice, and its empty HTTP 500 once."""
    codes = respx_mock.get(f"{BASE_URL}/en/codes/area/QCL").mock(
        side_effect=refused_after_a_503(CODES, "xxx_QCL_unknown_dimension_500")
    )
    replay_fixture(DOMAINS, "all")
    replay_fixture(DIMENSIONS, "QCL")
    with pytest.raises(UpstreamError) as raised:
        list_codes("QCL", "area")
    assert codes.call_count == 2
    assert raised.value.status == 500
    assert str(raised.value).endswith(NOT_AGAIN)


@pytest.mark.parametrize(
    ("given", "hint"), [("a/b", ""), ("area/countries", " Did you mean countries?")]
)
def test_a_dimension_with_a_slash_is_asked_for_once_and_named_with_the_closest(
    replay_fixture: ReplayFixture, given: str, hint: str
) -> None:
    """The slash is sent quoted, so each is one id, which QCL lacks; no name is close to
    ``a/b``, whose refusal names QCL's dimensions alone.

    NOT RECORDED: the recorded empty HTTP 500 of an unknown dimension, served at an id with a
    slash, as FAOSTAT answers every unknown dimension alike (conventions §10, kind 3)."""
    path = f"/en/codes/{quote(given, safe='')}/QCL"
    codes = replay_fixture(CODES, "xxx_QCL_unknown_dimension_500", url=f"{BASE_URL}{path}")
    replay_fixture(DOMAINS, "all")
    replay_fixture(DIMENSIONS, "QCL")
    with pytest.raises(NotFoundError) as raised:
        list_codes("QCL", given)
    assert codes.call_count == 1, "not tried again"
    message = str(raised.value)
    assert message.startswith(
        f"QCL has no dimension {given!r}: FAOSTAT answered GET /api/v1{path} {EMPTY_500}; "
    )
    assert f"regions, specialgroups, elements, items, itemsagg and years.{hint} list_dim" in message


def test_a_refused_code_list_whose_structure_is_refused_too_is_a_failure_of_faostat(
    replay_fixture: ReplayFixture,
) -> None:
    """NOT RECORDED: the recorded empty HTTP 500s of an unknown dataset, served at QCL's code
    list and structure (conventions §10, kind 3). The list of domains names QCL, so the
    structure's refusal is a failure of FAOSTAT's, as ``list_dimensions`` raises it: whether
    the dimension is right stays open, and the error names the structure."""
    codes = replay_fixture(
        CODES, "area_XXX_unknown_domain_500", url=f"{BASE_URL}/en/codes/area/QCL"
    )
    domains = replay_fixture(DOMAINS, "all")
    structure = replay_fixture(
        DIMENSIONS, "XXX_unknown_domain_500", url=f"{BASE_URL}/en/dimensions/QCL"
    )
    with pytest.raises(UpstreamError) as refused:
        list_codes("QCL", "area")
    assert (codes.call_count, domains.call_count, structure.call_count) == (1, 1, 1)
    with pytest.raises(UpstreamError) as raised:
        list_dimensions("QCL")
    assert str(refused.value) == str(raised.value)
    assert "500 from GET /api/v1/en/dimensions/QCL: " in str(refused.value)


@pytest.mark.parametrize(
    ("domain", "dimension"), [("QCL", "area"), ("QCL", "xxx"), ("XXX", "area")]
)
def test_a_404_at_a_code_list_is_raised_as_core_raised_it(
    respx_mock: respx.MockRouter, domain: str, dimension: str
) -> None:
    """No list is read after it, whether FAOSTAT's lists name the dataset and the dimension or
    not: the test mounts none."""
    path = f"/en/codes/{dimension}/{domain}"
    codes = respx_mock.get(f"{BASE_URL}{path}").mock(return_value=not_found())
    with pytest.raises(NotFoundError) as raised:
        list_codes(domain, dimension)
    assert codes.call_count == 1
    assert str(raised.value) == f"404 from GET /api/v1{path}: No such page"
    assert raised.value.source == SOURCE


def test_a_404_at_the_structure_read_after_a_code_list_is_raised_as_core_raised_it(
    replay_fixture: ReplayFixture, respx_mock: respx.MockRouter
) -> None:
    """The read that tells the dimension failed, so neither refusal follows from it."""
    replay_fixture(CODES, "xxx_QCL_unknown_dimension_500")
    replay_fixture(DOMAINS, "all")
    structure = respx_mock.get(f"{BASE_URL}/en/dimensions/QCL").mock(return_value=not_found())
    with pytest.raises(NotFoundError) as raised:
        list_codes("QCL", "xxx")
    assert structure.call_count == 1
    assert str(raised.value) == "404 from GET /api/v1/en/dimensions/QCL: No such page"


@pytest.mark.parametrize("name", ["list_codes", "list_dimensions"])
@pytest.mark.anyio
async def test_the_description_states_the_most_a_refused_call_sends(name: str) -> None:
    """The most a call sends, retries counted (conventions §8): ``list_codes`` the code list,
    the list of domains and the structure, ``list_dimensions`` the structure and the list of
    domains, each up to four times, since the empty answer can come at the last try of a
    request that answered another 5xx before."""
    tools = {tool.name: tool for tool in await server.list_tools()}
    described = " ".join((tools[f"faostat_{name}"].description or "").split())
    most = {"list_codes": "twelve requests at most", "list_dimensions": "eight requests at most"}
    assert most[name] in described
    assert "NotFoundError" in described
    assert "UpstreamError" in described, "the class of an empty HTTP 500 to what the lists name"
    assert "refuses with 401 or 403" in described
    assert len(described) < 1000


@pytest.mark.anyio
async def test_the_description_names_full_and_what_it_adds() -> None:
    """``full`` and the two fields it adds stand in the text that an agent reads first, and
    the tool takes it with the document's default."""
    tools = {tool.name: tool for tool in await server.list_tools()}
    tool = tools["faostat_list_dimensions"]
    words = set(re.findall(r"\w+", tool.description or ""))
    assert {"full", "parameter", "options"} <= words
    assert tool.input_schema["properties"]["full"]["default"] is False


@pytest.mark.anyio
async def test_list_codes_tool_end_to_end(replay_fixture: ReplayFixture) -> None:
    replay_fixture(CODES, "year3_FS")
    payload = await mcp_call(
        server, "faostat_list_codes", {"domain_code": "FS", "dimension_id": "year3"}
    )
    assert [row["code"] for row in payload["data"]] == [
        code.code for code in recorded_codes("year3_FS")
    ]
    assert payload["meta"]["request"] == {
        "lang": "en",
        "domain_code": "FS",
        "dimension_id": "year3",
        "show_lists": True,
    }


@pytest.mark.anyio
async def test_list_codes_tool_cap_note_names_search(replay_fixture: ReplayFixture) -> None:
    """``MCP_CAPS``'s note, through a server built as ``mcp.py`` builds it, rows cut to 2."""
    replay_fixture(CODES, "countries_QCL")
    cap = tasks.MCP_CAPS["list_codes"]
    assert cap.max_rows == 1000
    assert cap.note is not None
    assert cap.note.startswith("pass search")
    narrow = build_server(
        ToolSet(
            SOURCE, [tasks.list_codes], caps={"list_codes": dataclasses.replace(cap, max_rows=2)}
        )
    )
    arguments = {"domain_code": "QCL", "dimension_id": "countries"}
    payload = await mcp_call(narrow, "faostat_list_codes", arguments)
    total = len(json.loads(recorded(CODES, "countries_QCL").response.body)["data"])
    assert len(payload["data"]) == 2
    assert payload["note"] == (
        f"showing 2 of {total} rows (cap: 2 rows or {cap.max_bytes} bytes); {cap.note}; "
        "continue with offset=2"
    )


@pytest.mark.anyio
async def test_list_dimensions_tool_end_to_end(replay_fixture: ReplayFixture) -> None:
    replay_fixture(DIMENSIONS, "QCL")
    payload = await mcp_call(server, "faostat_list_dimensions", {"domain_code": "QCL"})
    assert [row["id"] for row in payload["data"]] == ["area", "element", "item", "year"]
    assert payload["meta"]["endpoint"] == "get_dimensions"
    printed = json.loads(recorded(DIMENSIONS, "QCL").response.body)["data"]
    assert payload["data"] == printed, "neither parameter nor options without full"


@pytest.mark.anyio
async def test_list_dimensions_tool_and_route_take_full(replay_fixture: ReplayFixture) -> None:
    """Both serve what ``full`` adds under names in snake case, about twice the answer."""
    replay_fixture(DIMENSIONS, "QCL_full")
    arguments: dict[str, str | bool] = {"domain_code": "QCL", "full": True}
    payload = await mcp_call(server, "faostat_list_dimensions", arguments)
    assert "note" not in payload, "within the family's cap"
    countries = payload["data"][0]["subdimensions"][0]
    assert payload["data"][0]["parameter"] == countries["parameter"] == "List1Codes"
    assert countries["options"] == {
        "select_type": "multi",
        "type": "list",
        "visible": True,
        "select_default": False,
    }
    plain = json.loads(recorded(DIMENSIONS, "QCL").response.body)["data"]
    assert 1.8 < len(json.dumps(payload["data"])) / len(json.dumps(plain)) < 2.2
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as http:
        answered = http.get("/faostat/list_dimensions", params=arguments)
    assert answered.status_code == 200
    assert answered.json()["data"] == payload["data"]


@pytest.mark.anyio
async def test_the_tools_take_lang_as_the_documents_three_values() -> None:
    schemas = {tool.name: tool.input_schema for tool in await server.list_tools()}
    for name in ("faostat_list_codes", "faostat_list_dimensions"):
        assert "lang" in schemas[name]["properties"], name
    assert '"fr"' in json.dumps(schemas["faostat_list_codes"])


def test_list_codes_route_is_a_get(replay_fixture: ReplayFixture) -> None:
    replay_fixture(CODES, "survey_MDDW")
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as http:
        answered = http.get(
            "/faostat/list_codes",
            params={"domain_code": "MDDW", "dimension_id": "survey", "search": "angola"},
        )
    assert answered.status_code == 200
    expected = [
        code.code
        for code in recorded_codes("survey_MDDW")
        if matches("angola", code.code, code.label)
    ]
    assert [row["code"] for row in answered.json()["data"]] == expected
    assert expected


# Lang


def openapi_lang() -> tuple[str, list[str]]:
    """The default and the values of the document's ``lang`` schema, read from its YAML.

    PyYAML is no dependency of the package, so the block is read by its indentation, as the
    document is written.
    """
    text = OPENAPI.read_text(encoding="utf-8")
    block = re.search(r"^    lang:\n((?:      .*\n)+)", text, re.MULTILINE)
    assert block is not None
    default = re.search(r"^      default: (\w+)$", block[1], re.MULTILINE)
    values = re.search(r"^      enum:\n((?:      - \w+\n)+)", block[1], re.MULTILINE)
    assert default is not None
    assert values is not None
    return default[1], re.findall(r"- (\w+)", values[1])


WITHOUT_LANG = {"count_data", "download_dataset", "list_bulk_datasets"}
"""The tasks that take no ``lang``: a count prints no label, and neither the bulk catalogue nor
a dataset's ZIP is asked for by language."""


def test_lang_holds_the_values_of_the_openapi_document() -> None:
    """``Lang``, written by hand, holds the ``lang`` schema's values in its order, and every
    task that takes it takes its default (sdk-core ADR-0061, decision 12). The tasks are read
    from ``tasks.__all__``, so none is left out
    (https://github.com/xippios/sdk-faostat/issues/146)."""
    default, values = openapi_lang()
    assert [member.value for member in Lang] == values
    signatures = {name: inspect.signature(getattr(tasks, name)) for name in tasks.__all__}
    without = {name for name, taken in signatures.items() if "lang" not in taken.parameters}
    assert without == WITHOUT_LANG, "a task without lang says so there"
    for name in signatures.keys() - without:
        assert signatures[name].parameters["lang"].default == default, name
    text = OPENAPI.read_text(encoding="utf-8")
    code_list = text[text.index("operationId: getCodeList") :]
    lang_parameter = code_list[: code_list.index("name: dimension_id")]
    assert "$ref: '#/components/schemas/lang'" in lang_parameter


def fetched_on(file: str) -> str:
    """The day the snapshot fetched ``file``, from its row of ``docs/upstream/FETCHED.md``."""
    for line in FETCHED.read_text(encoding="utf-8").splitlines():
        cells = [cell.strip() for cell in line.split("|")]
        if len(cells) > 3 and cells[1] == file:
            return cells[3][:10]
    raise AssertionError(f"FETCHED.md has no row of {file}")


@pytest.mark.anyio
async def test_the_enums_give_their_documents_fetch_date_and_no_maintainers_file() -> None:
    """An enum's docstring reaches the tool's input schema, so it names the upstream list its
    values come from with its fetch date, and no file of the repository, which an agent cannot
    open (conventions §8, sdk-core ADR-0031 decision 6): ``Lang`` and ``Section`` name
    FAOSTAT's OpenAPI document on the day the snapshot fetched it."""
    fetched = fetched_on("openapi/faostat_openapi.yaml")
    for enum in (Lang, Section):
        described = " ".join((enum.__doc__ or "").split())
        assert f"FAOSTAT's OpenAPI document (fetched {fetched})" in described, enum.__name__
        assert MAINTAINERS_FILE.findall(described) == [], enum.__name__
    for tool in await server.list_tools():
        text = json.dumps(tool.input_schema) + (tool.description or "")
        assert MAINTAINERS_FILE.findall(text) == [], tool.name


def test_full_adds_parameter_and_options_alone() -> None:
    """The condition of the replays of the ``_full`` structures at a request without ``full``:
    QCL's structure recorded with and without it differs by ``parameter`` and ``options``
    alone."""

    def without_full(value: Any) -> Any:
        if isinstance(value, dict):
            return {
                key: without_full(item)
                for key, item in value.items()
                if key not in {"parameter", "options"}
            }
        if isinstance(value, list):
            return [without_full(item) for item in value]
        return value

    plain = json.loads(recorded(DIMENSIONS, "QCL").response.body)["data"]
    full = json.loads(recorded(DIMENSIONS, "QCL_full").response.body)["data"]
    assert full != plain
    assert without_full(full) == plain


def test_the_scope_cites_the_issue_of_each_parameter_that_it_leaves_out() -> None:
    """A documented parameter that a caller cannot set stands while the README's Scope names it
    with its public issue (conventions §2, sdk-core ADR-0060 decision 8): ``datasource``,
    ``get_updates``'s and ``get_bulkdownloads``'s ``domain_code`` in the query, the query
    parameters of the definitions, ``List1Codes`` to ``List9Codes`` and
    ``get_dimensions``'s two, ``report_code`` and ``domain_code``, which stay out by
    https://github.com/xippios/sdk-faostat/issues/129. ``full``, which ``list_dimensions``
    takes, is not named."""
    text = README.read_text(encoding="utf-8")
    scope = " ".join(text.split("\n## Scope\n", 1)[1].split("\n## ", 1)[0].split())
    assert "`full`" not in scope
    left_out = scope.split("These are left out: ", 1)[1]
    others, two = left_out.rsplit("`get_dimensions`'s", 1)
    assert all(f"`{name}`" in two for name in ("report_code", "domain_code"))
    assert ISSUE.findall(two) == ["129"], "the two stand last of what the Scope leaves out"
    assert ISSUE.findall(others) == ["72", "132", "133", "134", "22"], (
        "datasource, get_updates's and get_bulkdownloads's domain_code, the definitions' "
        "domain_code, type and output_type, then List1Codes"
    )
