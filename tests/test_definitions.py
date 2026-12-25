"""Replay tests of ``list_definition_types`` and ``list_definitions``.

The fixtures were recorded on 2026-12-25 through the package's client, with the FAO
account's token, each request without a query. ``tests/fixtures/get_definitions_types/``
holds the types of all of FAOSTAT's data in English (``all``) and in French (``all_fr``),
``tests/fixtures/get_definitions_domain/`` QCL's own types and the empty list of a dataset
that FAOSTAT does not have (``XXX_unknown_domain``).
``tests/fixtures/get_definitions_by_type/`` holds the definitions of six types and
``tests/fixtures/get_definitions_domain_by_type/`` those of five types of QCL, one file for
each set of columns, and each of the two folders one empty HTTP 500, to a type that no list
names (``xxx_unknown_type_500``) and to one that QCL's list lacks
(``QCL_purpose_lacking_type_500``). A case that ends in ``_fr`` is the French answer of the
case without it, and ``flag_es`` the Spanish one of ``flag``, recorded likewise on the same
day: QCL's own types, the definitions of the six types and QCL's of ``glossary``,
``itemfactor`` and ``year``. The list of domains is
``tests/fixtures/get_groupsanddomains/all.json``. Every expected value is read from the
recordings, never pinned beside them.

The answers of the other types are too large for a fixture, so ``HEADERS`` names their
columns by hand, as the answers printed them (``docs/upstream/OBSERVED.md``), and the rows
built from it are inputs of their test. ``FRENCH_AREA`` and ``FRENCH_ELEMENT`` name by hand the
French headers of two of them, which a test puts on QCL's recorded English rows.
"""

import dataclasses
import inspect
import json
from collections import Counter
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx
import pytest
import respx
from fastapi import FastAPI
from fastapi.testclient import TestClient
from xippios.core import InvalidRequestError, NamedBy, NotFoundError, UpstreamError
from xippios.core.mcp import ToolSet, build_server
from xippios.core.testing import (
    Fixture,
    ReplayFixture,
    load_fixture,
    mcp_call,
    response_from_fixture,
    sent_query,
)

from xippios.faostat import list_definition_types, list_definitions, models, tasks
from xippios.faostat._client import BASE_URL, SOURCE, classify
from xippios.faostat.http import router
from xippios.faostat.mcp import server
from xippios.faostat.models import Definition, DefinitionType, Lang

pytestmark = pytest.mark.usefixtures("logged_in")

FIXTURES = Path(__file__).parent / "fixtures"
TYPES = "get_definitions_types"
BY_TYPE = "get_definitions_by_type"
DOMAIN = "get_definitions_domain"
DOMAIN_BY_TYPE = "get_definitions_domain_by_type"
DOMAINS = "get_groupsanddomains"
UNKNOWN_TYPE = "xxx_unknown_type_500"
LACKING_TYPE = "QCL_purpose_lacking_type_500"
NOTHING_SENT = "Nothing was sent."
"""The sentence of every refusal before a request (conventions §5)."""
FIELDS = {
    str(field.validation_alias): name
    for name, field in Definition.model_fields.items()
    if name != "columns"
}
"""The field of each column that ``Definition`` names, by the header FAOSTAT prints."""

RECORDED: list[tuple[str, str | None, str, str]] = [
    ("abbreviation", None, BY_TYPE, "abbreviation"),
    ("donor", None, BY_TYPE, "donor"),
    ("flag", None, BY_TYPE, "flag"),
    ("purpose", None, BY_TYPE, "purpose"),
    ("purposegroup", None, BY_TYPE, "purposegroup"),
    ("unit", None, BY_TYPE, "unit"),
    ("area", "QCL", DOMAIN_BY_TYPE, "QCL_area"),
    ("element", "QCL", DOMAIN_BY_TYPE, "QCL_element"),
    ("glossary", "QCL", DOMAIN_BY_TYPE, "QCL_glossary"),
    ("itemfactor", "QCL", DOMAIN_BY_TYPE, "QCL_itemfactor"),
    ("year", "QCL", DOMAIN_BY_TYPE, "QCL_year"),
]
"""Each recorded list of definitions: its type, its dataset, its operation and its case."""

HEADERS = {
    "areagroup": (
        "Country Group Code, Country Group, Group M49 Code, Country Code, Country, M49 Code, "
        "ISO2 Code, ISO3 Code"
    ),
    "donorgroup": (
        "Donor Group Code, Donor Group, Donor Code, Donor, M49 Code, ISO2 Code, ISO3 Code"
    ),
    "element": "Domain Code, Domain, Element Code, Element, Unit, Description",
    "indicator": "Domain Code, Domain, Indicator Code, Indicator, Description",
    "item": (
        "Domain Code, Domain, Item Code, Item, Description, CPC Code, HS Code, HS07 Code, HS12 Code"
    ),
    "itemgroup": (
        "Domain Code, Domain, Item Group Code, Item Group, Item Code, Item, Factor, CPC Code, "
        "HS Code, HS07 Code, HS12 Code"
    ),
}
"""The columns of the types whose answers over all data are in no fixture, in their order.
QCL's own answers of ``element``, ``item`` and ``itemgroup`` print them without the two of the
domain."""

TRANSLATED: list[tuple[str, str | None, str, str, Lang]] = [
    ("abbreviation", None, BY_TYPE, "abbreviation", Lang.FR),
    ("donor", None, BY_TYPE, "donor", Lang.FR),
    ("flag", None, BY_TYPE, "flag", Lang.FR),
    ("flag", None, BY_TYPE, "flag", Lang.ES),
    ("purpose", None, BY_TYPE, "purpose", Lang.FR),
    ("purposegroup", None, BY_TYPE, "purposegroup", Lang.FR),
    ("unit", None, BY_TYPE, "unit", Lang.FR),
    ("glossary", "QCL", DOMAIN_BY_TYPE, "QCL_glossary", Lang.FR),
    ("itemfactor", "QCL", DOMAIN_BY_TYPE, "QCL_itemfactor", Lang.FR),
    ("year", "QCL", DOMAIN_BY_TYPE, "QCL_year", Lang.FR),
]
"""Each recorded list of definitions in French or Spanish: its type, its dataset, its operation,
the case of its English twin and its language."""

FRENCH_AREA = "Code Pays, Pays, Code M49, Code ISO2, Code ISO3, Année de début, Año de inicio"
"""``area``'s headers in French, in their order, as the answer for all data printed them. The
seventh is Spanish and says "start year", and its column holds the end years
(``docs/upstream/OBSERVED.md``)."""
FRENCH_ELEMENT = "Code Élément, Élément, Unité, Description"
"""``element``'s, likewise, after ``Code Domaine`` and ``Domaine``."""


def recorded(endpoint: str, case: str) -> Fixture:
    return load_fixture(FIXTURES / endpoint / f"{case}.json")


def printed(endpoint: str, case: str) -> list[dict[str, Any]]:
    """The recorded rows as FAOSTAT printed them, each number with its digits."""
    body = recorded(endpoint, case).response.body
    rows = json.loads(body, parse_float=Decimal)["data"]
    assert isinstance(rows, list)
    return rows


def read_back(row: Definition) -> dict[str, Any]:
    """The row's columns under FAOSTAT's headers: the fields that it prints and ``columns``."""
    named = {header: getattr(row, name) for header, name in FIELDS.items()}
    return {header: value for header, value in named.items() if value is not None} | {**row.columns}


# list_definition_types


def test_list_definition_types_answers_the_types_of_all_data(
    replay_fixture: ReplayFixture,
) -> None:
    route = replay_fixture(TYPES, "all")
    result = list_definition_types()
    assert route.call_count == 1
    assert sent_query(route) == {}, "datasource left out"
    rows = printed(TYPES, "all")
    assert rows
    assert all(isinstance(row, DefinitionType) for row in result.data)
    assert [{"code": row.code, "label": row.label} for row in result.data] == rows
    assert {(row.id, row.subdimension_id) for row in result.data} == {(None, None)}
    assert all(row.columns == {} for row in result.data)
    assert result.meta.endpoint == "get_definitions_types"
    assert result.meta.request == {"lang": "en"}
    assert result.meta.vintage is None
    assert result.meta.published_at is None
    assert result.meta.total is None


def test_list_definition_types_in_french(replay_fixture: ReplayFixture) -> None:
    """The labels are translated, and the codes, which ``list_definitions`` takes, are not."""
    route = replay_fixture(TYPES, "all_fr")
    result = list_definition_types(lang=Lang.FR)
    assert route.call_count == 1
    french = {row.code: row.label for row in result.data}
    assert french == {row["code"]: row["label"] for row in printed(TYPES, "all_fr")}
    english = {row["code"]: row["label"] for row in printed(TYPES, "all")}
    assert set(french) == set(english)
    assert french["area"] == "Pays/Région"
    assert english["area"] == "Country/Region"
    assert result.meta.request == {"lang": "fr"}


def test_list_definition_types_of_a_dataset_are_its_own(replay_fixture: ReplayFixture) -> None:
    """QCL's list names types that the list of all data lacks, and lacks some that it names."""
    route = replay_fixture(DOMAIN, "QCL")
    result = list_definition_types(domain_code="QCL")
    assert route.call_count == 1
    assert sent_query(route) == {}, "datasource and the query's domain_code left out"
    assert [row.model_dump(exclude={"columns"}) for row in result.data] == printed(DOMAIN, "QCL")
    assert all(row.columns == {} for row in result.data)
    own = {row.code for row in result.data}
    everywhere = {row["code"] for row in printed(TYPES, "all")}
    assert own - everywhere == {"itemfactor", "year", "glossary"}
    assert "purpose" in everywhere - own
    assert result.meta.endpoint == "get_definitions_domain"
    assert result.meta.request == {"lang": "en", "domain_code": "QCL"}


def test_list_definition_types_of_a_dataset_keep_their_keys_in_french(
    replay_fixture: ReplayFixture,
) -> None:
    """The labels are translated. The keys are not, as the headers of a type's definitions are,
    nor the codes and the ids."""
    route = replay_fixture(DOMAIN, "QCL_fr")
    result = list_definition_types(domain_code="QCL", lang=Lang.FR)
    assert route.call_count == 1
    french, english = printed(DOMAIN, "QCL_fr"), printed(DOMAIN, "QCL")
    assert [row.model_dump(exclude={"columns"}) for row in result.data] == french
    assert all(row.columns == {} for row in result.data)
    ids = {(row["code"], row["id"], row["subdimension_id"]) for row in english}
    assert {(row.code, row.id, row.subdimension_id) for row in result.data} == ids
    assert {row.label for row in result.data}.isdisjoint(row["label"] for row in english)
    assert result.meta.request == {"lang": "fr", "domain_code": "QCL"}


def test_list_definition_types_refuses_an_unknown_dataset_by_the_list_of_domains(
    replay_fixture: ReplayFixture,
) -> None:
    """FAOSTAT answers it with an empty list, no error."""
    types = replay_fixture(DOMAIN, "XXX_unknown_domain")
    domains = replay_fixture(DOMAINS, "all")
    with pytest.raises(NotFoundError) as raised:
        list_definition_types(domain_code="XXX")
    assert (types.call_count, domains.call_count) == (1, 1)
    message = str(raised.value)
    assert message.startswith(
        "FAOSTAT has no dataset 'XXX': it answered GET /api/v1/en/definitions/domain/XXX with "
        "an empty list, and its list of domains, read next, lists no such dataset."
    )
    assert "list_domains lists the datasets (over MCP, the tool faostat_list_domains)" in message
    assert NOTHING_SENT not in message


def test_list_definition_types_answers_a_listed_dataset_without_types_with_the_empty_list(
    replay_fixture: ReplayFixture,
) -> None:
    """NOT RECORDED: the recorded empty list of an unknown dataset, served at QCL's path, for a
    dataset of the list of domains that has no type (conventions §10, kind 3). A list without a
    row is its answer (sdk-core ADR-0061, decision 6), and the dataset is not called unknown."""
    replay_fixture(DOMAIN, "XXX_unknown_domain", url=f"{BASE_URL}/en/definitions/domain/QCL")
    domains = replay_fixture(DOMAINS, "all")
    assert list_definition_types(domain_code="QCL").data == []
    assert domains.call_count == 1


# list_definitions


@pytest.mark.parametrize(
    ("type_", "domain", "endpoint", "case"), RECORDED, ids=[case for *_, case in RECORDED]
)
def test_list_definitions_answers_each_recorded_type_as_printed(
    replay_fixture: ReplayFixture, type_: str, domain: str | None, endpoint: str, case: str
) -> None:
    """Every column that the type prints is a field, and each other field is ``None``."""
    route = replay_fixture(endpoint, case)
    result = list_definitions(type_, domain_code=domain)
    assert route.call_count == 1, "a right type costs one request"
    assert sent_query(route) == {}
    rows = printed(endpoint, case)
    assert rows
    assert all(isinstance(row, Definition) for row in result.data)
    assert [read_back(row) for row in result.data] == rows
    assert all(row.columns == {} for row in result.data)
    assert result.meta.endpoint == endpoint
    named = {} if domain is None else {"domain_code": domain}
    assert result.meta.request == {"lang": "en", "type": type_, **named}
    assert result.meta.vintage is None
    assert result.meta.published_at is None
    assert result.meta.total is None


@pytest.mark.parametrize("type_", list(HEADERS))
def test_a_definition_names_the_columns_of_the_types_without_a_fixture(type_: str) -> None:
    """The row is an input of the test, not an answer from FAOSTAT."""
    row = {
        header: Decimal("0.35") if header == "Factor" else f"the text of {header}"
        for header in HEADERS[type_].split(", ")
    }
    definition = Definition.model_validate(row)
    assert read_back(definition) == row
    assert definition.columns == {}


def test_a_column_that_no_field_names_stays_in_columns() -> None:
    """The row is an input of the test, not an answer from FAOSTAT."""
    row = {"Unit Name": "t", "Description": "Tonnes", "Another Column": "its text"}
    definition = Definition.model_validate(row)
    assert (definition.unit_name, definition.description) == ("t", "Tonnes")
    assert definition.columns == {"Another Column": "its text"}
    served = {"description": "Tonnes", "unit_name": "t", "columns": definition.columns}
    assert definition.model_dump(mode="json") == served, "no field that the row does not print"


def test_the_element_definitions_name_the_codes_that_the_rows_print(
    replay_fixture: ReplayFixture,
) -> None:
    """The definitions explain a row's ``element_code``, 5510, and not the code that a query
    filters by, 2510, which ``list_codes`` lists."""
    replay_fixture(DOMAIN_BY_TYPE, "QCL_element")
    defined = {row.element_code for row in list_definitions("element", domain_code="QCL").data}
    rows = printed("get_data", "QCL_231_2510_15_2015_2021")
    assert {row["Element Code"] for row in rows} == {"5510"} <= defined
    assert defined.isdisjoint(row["code"] for row in printed("get_code_list", "element_QCL"))


def test_list_definitions_search_reads_every_column(replay_fixture: ReplayFixture) -> None:
    route = replay_fixture(DOMAIN_BY_TYPE, "QCL_area")
    rows = printed(DOMAIN_BY_TYPE, "QCL_area")
    for search in ("CHE", "756", "switzerland"):
        found = list_definitions("area", domain_code="QCL", search=search)
        assert [read_back(row) for row in found.data] == [
            row for row in rows if any(search.casefold() in str(v).casefold() for v in row.values())
        ]
        assert "Switzerland" in {row.country for row in found.data}, search
        assert found.meta.request["search"] == search
    assert route.call_count == 1, "the later searches read the kept answer"
    assert list_definitions("area", domain_code="QCL", search="country").data == [], (
        "a header is no column's text"
    )


# The definitions in French and Spanish


@pytest.mark.parametrize(
    ("type_", "domain", "endpoint", "twin", "lang"),
    TRANSLATED,
    ids=[f"{twin}_{lang.value}" for *_, twin, lang in TRANSLATED],
)
def test_list_definitions_fills_the_same_fields_in_each_language(
    replay_fixture: ReplayFixture,
    type_: str,
    domain: str | None,
    endpoint: str,
    twin: str,
    lang: Lang,
) -> None:
    """FAOSTAT translates the headers and keeps the columns' places, so each value of a row is
    in the field of the English header at its place."""
    route = replay_fixture(endpoint, f"{twin}_{lang.value}")
    result = list_definitions(type_, domain_code=domain, lang=lang)
    assert route.call_count == 1, "the English answer is not asked for"
    headers = list(printed(endpoint, twin)[0])
    rows = printed(endpoint, f"{twin}_{lang.value}")
    assert rows
    assert all(list(row) != headers for row in rows), "translated"
    assert [read_back(row) for row in result.data] == [
        dict(zip(headers, row.values(), strict=True)) for row in rows
    ]
    assert all(row.columns == {} for row in result.data)
    named = {} if domain is None else {"domain_code": domain}
    assert result.meta.request == {"lang": lang.value, "type": type_, **named}


@pytest.mark.parametrize(
    ("type_", "domain", "endpoint", "twin", "lang"),
    [row for row in TRANSLATED if row[0] not in ("abbreviation", "unit")],
    ids=[
        f"{twin}_{lang.value}"
        for type_, *_, twin, lang in TRANSLATED
        if type_ not in ("abbreviation", "unit")
    ],
)
def test_a_translated_answer_holds_the_codes_of_its_english_twin(
    replay_fixture: ReplayFixture,
    type_: str,
    domain: str | None,
    endpoint: str,
    twin: str,
    lang: Lang,
) -> None:
    """A code, a flag, a factor and a year read the same in every language, so equal ones in
    both answers show that a column's place is the English one. The rows can stand in another
    order, as the purposes do, so the values are counted. An abbreviation and a unit's name are
    translated, so their types hold nothing to compare."""
    replay_fixture(endpoint, twin)
    replay_fixture(endpoint, f"{twin}_{lang.value}")
    english = list_definitions(type_, domain_code=domain).data
    translated = list_definitions(type_, domain_code=domain, lang=lang).data
    compared = [
        name
        for name in sorted(english[0].model_fields_set)
        if name.endswith("_code") or name in ("flag", "factor", "year")
    ]
    assert compared
    for name in compared:
        assert Counter(getattr(row, name) for row in translated) == Counter(
            getattr(row, name) for row in english
        ), name


@pytest.mark.parametrize(
    ("type_", "domain", "path", "french"),
    [
        ("area", "QCL", "domain/QCL/area", FRENCH_AREA),
        ("element", "QCL", "domain/QCL/element", FRENCH_ELEMENT),
        ("element", None, "types/element", f"Code Domaine, Domaine, {FRENCH_ELEMENT}"),
    ],
    ids=["QCL_area", "QCL_element", "element"],
)
def test_a_column_is_read_by_its_place_and_not_by_the_words_of_its_header(
    respx_mock: respx.MockRouter, type_: str, domain: str | None, path: str, french: str
) -> None:
    """NOT RECORDED: QCL's recorded English rows under the French headers of the type, so that
    each field can be compared with its English value (conventions §10, kind 4). ``area``'s
    seventh header is in Spanish and names the start year, and its column is the end year's.
    ``element`` prints the two columns of the domain for all data, added here before QCL's own
    columns, and leaves them out for a dataset."""
    body = json.loads(recorded(DOMAIN_BY_TYPE, f"QCL_{type_}").response.body)
    named = {"Domain Code": "QCL", "Domain": "Production: Crops and livestock products"}
    english = [{**({} if domain else named), **row} for row in body["data"]]
    headers = french.split(", ")
    rows = [dict(zip(headers, row.values(), strict=True)) for row in english]
    respx_mock.get(f"{BASE_URL}/fr/definitions/{path}").mock(
        return_value=httpx.Response(200, json={**body, "data": rows})
    )
    result = list_definitions(type_, domain_code=domain, lang=Lang.FR)
    assert [read_back(row) for row in result.data] == english
    assert all(row.columns == {} for row in result.data)


def one_column_more(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{"Autre colonne": "son texte", **row} for row in rows]


def one_column_fewer(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{"Description": row["Description"]} for row in rows]


def description_first(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{"Description": row["Description"], **row} for row in rows]


def one_row_of_other_columns(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [*rows[:-1], {"Description": "son texte", "Autre colonne": "un autre"}]


@pytest.mark.parametrize(
    "changed",
    [one_column_more, one_column_fewer, description_first, one_row_of_other_columns],
    ids=lambda f: f.__name__,
)
def test_a_translated_answer_of_other_columns_stays_in_columns_whole(
    respx_mock: respx.MockRouter, changed: Callable[[list[dict[str, Any]]], list[dict[str, Any]]]
) -> None:
    """NOT RECORDED: the recorded French units, their columns changed in memory to a form that
    FAOSTAT was not seen to send (conventions §10, kind 4). ``Description``, whose French header
    is the English one, shows by its place that the order changed. A place then says nothing, so
    no field is guessed: each column stays under the header that FAOSTAT printed,
    ``Description`` too, and ``search`` finds it there."""
    body = json.loads(recorded(BY_TYPE, "unit_fr").response.body)
    rows = changed(body["data"])
    respx_mock.get(f"{BASE_URL}/fr/definitions/types/unit").mock(
        return_value=httpx.Response(200, json={**body, "data": rows})
    )
    result = list_definitions("unit", lang=Lang.FR)
    assert [row.columns for row in result.data] == rows
    assert all(row.model_dump() == {"columns": row.columns} for row in result.data)
    found = list_definitions("unit", lang=Lang.FR, search="pour cent").data
    assert [row.columns for row in found] == [
        row for row in rows if "pour cent" in row["Description"].casefold()
    ]
    assert found


def test_an_english_answer_with_one_column_more_keeps_its_fields(
    respx_mock: respx.MockRouter,
) -> None:
    """NOT RECORDED: the recorded English units with a column added in memory (conventions §10,
    kind 4). An English header names its column, so the fields are read by their headers, and
    the added column alone stays in ``columns``."""
    body = json.loads(recorded(BY_TYPE, "unit").response.body)
    rows = [{"Another Column": "its text", **row} for row in body["data"]]
    respx_mock.get(f"{BASE_URL}/en/definitions/types/unit").mock(
        return_value=httpx.Response(200, json={**body, "data": rows})
    )
    result = list_definitions("unit")
    assert [read_back(row) for row in result.data] == rows
    assert all(row.columns == {"Another Column": "its text"} for row in result.data)


def test_a_translated_type_that_no_recording_holds_stays_in_columns(
    replay_fixture: ReplayFixture,
) -> None:
    """NOT RECORDED: the recorded French units, served as a type that no recording holds
    (conventions §10, kind 3), whose columns the package does not know."""
    url = f"{BASE_URL}/fr/definitions/types/method"
    replay_fixture(BY_TYPE, "unit_fr", url=url)
    result = list_definitions("method", lang=Lang.FR)
    assert [row.columns for row in result.data] == printed(BY_TYPE, "unit_fr")
    assert all(row.model_dump() == {"columns": row.columns} for row in result.data)


@pytest.mark.parametrize(
    ("type_", "domain", "endpoint", "case"), RECORDED, ids=[case for *_, case in RECORDED]
)
def test_the_headers_by_place_are_those_that_each_english_answer_prints(
    type_: str, domain: str | None, endpoint: str, case: str
) -> None:
    """The columns by which a French or Spanish row is read, held to the English recordings."""
    headers = models.definition_headers(type_, dataset=domain is not None)
    assert {tuple(row) for row in printed(endpoint, case)} == {headers}


def test_the_headers_by_place_cover_every_type_that_was_recorded() -> None:
    """``HEADERS`` holds the types whose answers are in no fixture. A dataset's own answer lacks
    the two columns of the domain, and a type that no recording holds has no headers."""
    for type_, printed_headers in HEADERS.items():
        headers = models.definition_headers(type_, dataset=False)
        assert headers == tuple(printed_headers.split(", "))
        own = [header for header in headers if header not in ("Domain Code", "Domain")]
        assert models.definition_headers(type_, dataset=True) == tuple(own)
    listed = {row["code"] for case in ("all", "all_fr") for row in printed(TYPES, case)}
    listed |= {row["code"] for case in ("QCL", "QCL_fr") for row in printed(DOMAIN, case)}
    assert all(models.definition_headers(type_, dataset=True) for type_ in listed)
    assert models.definition_headers("method", dataset=False) == ()


def test_a_code_of_a_country_or_a_donor_is_named_by_the_text_beside_it() -> None:
    """The record's own label names its code (conventions §4). The M49 and the ISO codes stand
    beside a country in one type and beside a donor in another, so they carry no mark."""
    marked = {
        name: mark.by
        for name, field in Definition.model_fields.items()
        for mark in field.metadata
        if isinstance(mark, NamedBy)
    }
    assert marked == {
        "country_group_code": "country_group",
        "country_code": "country",
        "donor_group_code": "donor_group",
        "donor_code": "donor",
    }


# The refusals of list_definitions


def test_list_definitions_refuses_a_type_that_no_list_names(replay_fixture: ReplayFixture) -> None:
    """Two requests: the empty HTTP 500, not asked again, and the list of types."""
    definitions = replay_fixture(BY_TYPE, UNKNOWN_TYPE)
    types = replay_fixture(TYPES, "all")
    with pytest.raises(NotFoundError) as raised:
        list_definitions("xxx")
    assert (definitions.call_count, types.call_count) == (1, 1)
    codes = [row["code"] for row in printed(TYPES, "all")]
    assert str(raised.value) == (
        "FAOSTAT has no definitions of the type 'xxx': it answered GET "
        "/api/v1/en/definitions/types/xxx with HTTP 500 and no body, and its list of types, "
        f"read next, names {', '.join(codes[:-1])} and {codes[-1]}. list_definition_types "
        "lists them, and with domain_code a dataset's own, which can name others (over MCP, the "
        "tool faostat_list_definition_types)."
    )


def test_list_definitions_refuses_a_type_that_the_dataset_lacks(
    replay_fixture: ReplayFixture,
) -> None:
    """``purpose`` is a type of all data, and QCL's own list does not name it: the list that
    refuses it is QCL's, and the list of domains is not read."""
    definitions = replay_fixture(DOMAIN_BY_TYPE, LACKING_TYPE)
    types = replay_fixture(DOMAIN, "QCL")
    domains = replay_fixture(DOMAINS, "all")
    with pytest.raises(NotFoundError) as raised:
        list_definitions("purpose", domain_code="QCL")
    assert (definitions.call_count, types.call_count, domains.call_count) == (1, 1, 0)
    codes = [row["code"] for row in printed(DOMAIN, "QCL")]
    assert str(raised.value) == (
        "QCL has no definitions of the type 'purpose': FAOSTAT answered GET "
        "/api/v1/en/definitions/domain/QCL/purpose with HTTP 500 and no body, and the dataset's "
        f"list of types, read next, names {', '.join(codes[:-1])} and {codes[-1]}. "
        'list_definition_types(domain_code="QCL") lists them (over MCP, the tool '
        "faostat_list_definition_types)."
    )


@pytest.mark.parametrize(
    ("given", "meant"),
    [
        ("units", "unit"),
        ("ITEM", "item, itemgroup"),
        ("country", "area"),
        ("Country/Region", "area"),
    ],
)
def test_a_wrong_type_is_named_with_the_closest(
    replay_fixture: ReplayFixture, given: str, meant: str
) -> None:
    """The closest code, else the code of the closest label, ``Country/Region`` say, whose slash
    is sent quoted; each costs two requests.

    NOT RECORDED: the recorded empty HTTP 500 of an unknown type, served at a type close to one
    that the list names, or at a label of the list, as FAOSTAT answers each type that it lacks
    alike (conventions §10, kind 3).
    """
    url = f"{BASE_URL}/en/definitions/types/{quote(given, safe='')}"
    definitions = replay_fixture(BY_TYPE, UNKNOWN_TYPE, url=url)
    types = replay_fixture(TYPES, "all")
    with pytest.raises(NotFoundError, match=rf"\. Did you mean [a-z, ]*\b{meant}\b"):
        list_definitions(given)
    assert (definitions.call_count, types.call_count) == (1, 1)


def without_a_row() -> httpx.Response:
    """NOT RECORDED: QCL's recorded years, their rows taken out in memory, a form FAOSTAT was
    not seen to send for a type (conventions §10, kind 4)."""
    body = json.loads(recorded(DOMAIN_BY_TYPE, "QCL_year").response.body)
    return httpx.Response(200, json={**body, "data": []})


def refused() -> httpx.Response:
    """NOT RECORDED: the recorded status and empty body of a type that QCL lacks, for a request
    that FAOSTAT was not sent, a type of an unknown dataset (conventions §10, kind 4)."""
    return httpx.Response(recorded(DOMAIN_BY_TYPE, LACKING_TYPE).response.status)


@pytest.mark.parametrize(
    ("answer", "answered"),
    [(refused, "with HTTP 500 and no body"), (without_a_row, "with an empty list")],
    ids=["refused", "without_a_row"],
)
def test_list_definitions_refuses_an_unknown_dataset_however_faostat_answers_it(
    replay_fixture: ReplayFixture, respx_mock: respx.MockRouter, answer: Any, answered: str
) -> None:
    """The dataset's list of types is empty, as recorded, so the list of domains is read, and
    the refusal names the dataset and not the type."""
    path = "/en/definitions/domain/XXX/unit"
    definitions = respx_mock.get(f"{BASE_URL}{path}").mock(return_value=answer())
    types = replay_fixture(DOMAIN, "XXX_unknown_domain")
    domains = replay_fixture(DOMAINS, "all")
    with pytest.raises(NotFoundError) as raised:
        list_definitions("unit", domain_code="XXX")
    assert (definitions.call_count, types.call_count, domains.call_count) == (1, 1, 1)
    assert str(raised.value).startswith(
        f"FAOSTAT has no dataset 'XXX': it answered GET /api/v1{path} {answered}, and its list "
        "of domains, read next, lists no such dataset."
    )


@pytest.mark.parametrize("domain", [None, "QCL"])
def test_a_refused_type_that_the_list_names_is_a_failure_of_faostat(
    replay_fixture: ReplayFixture, domain: str | None
) -> None:
    """NOT RECORDED: the recorded empty HTTP 500 of a type that a list lacks, served at one that
    the list names (conventions §10, kind 3). The list says that the type is right, so the
    error is no ``NotFoundError``, and it names the request, not sent again."""
    if domain is None:
        path = "/en/definitions/types/unit"
        definitions = replay_fixture(BY_TYPE, UNKNOWN_TYPE, url=f"{BASE_URL}{path}")
        types = replay_fixture(TYPES, "all")
        named = "its list of types"
    else:
        path = f"/en/definitions/domain/{domain}/unit"
        definitions = replay_fixture(DOMAIN_BY_TYPE, LACKING_TYPE, url=f"{BASE_URL}{path}")
        types = replay_fixture(DOMAIN, domain)
        named = "the dataset's list of types"
    with pytest.raises(UpstreamError) as raised:
        list_definitions("unit", domain_code=domain)
    assert (definitions.call_count, types.call_count) == (1, 1)
    assert (raised.value.status, raised.value.body) == (500, "")
    assert raised.value.source == SOURCE
    assert str(raised.value) == (
        f"500 from GET /api/v1{path}: FAOSTAT answered with no body, as it answers a type that "
        f"it lacks, but {named}, read next, names 'unit', so the type is right and the failure "
        "is FAOSTAT's. This HTTP 500 was not tried again; ask again later."
    )


def test_a_refused_type_that_the_list_names_after_a_503_says_what_was_not_tried_again(
    respx_mock: respx.MockRouter, replay_fixture: ReplayFixture
) -> None:
    """NOT RECORDED: a 503 of no shape FAOSTAT sends, which core's client tries again
    (conventions §10, kind 5), then the recorded empty HTTP 500 of a type that the list lacks,
    served at one that it names (kind 3). The definitions were asked for twice."""
    refused = recorded(BY_TYPE, UNKNOWN_TYPE).response
    path = "/en/definitions/types/unit"
    definitions = respx_mock.get(f"{BASE_URL}{path}").mock(
        side_effect=[
            httpx.Response(503, text="Service Unavailable"),
            httpx.Response(refused.status, headers=refused.headers, content=refused.content),
        ]
    )
    types = replay_fixture(TYPES, "all")
    with pytest.raises(UpstreamError) as raised:
        list_definitions("unit")
    assert (definitions.call_count, types.call_count) == (2, 1)
    assert raised.value.status == 500
    assert str(raised.value).startswith(f"500 from GET /api/v1{path}: ")
    assert str(raised.value).endswith("This HTTP 500 was not tried again; ask again later.")


@pytest.mark.parametrize(
    ("type_", "domain"),
    [("unit", None), ("unit", "QCL"), ("xxx", None), ("xxx", "QCL")],
)
def test_a_404_is_raised_as_core_raised_it(
    respx_mock: respx.MockRouter, type_: str, domain: str | None
) -> None:
    """NOT RECORDED: a 404 of no shape FAOSTAT sends, to show that the task leaves it to core
    (conventions §10, kind 5). Core's error is a ``NotFoundError`` as ``classify``'s of the
    empty HTTP 500 is, but no list of types is read after it, whether it names the type or
    not: the test mounts none."""
    path = f"/en/definitions/types/{type_}"
    if domain is not None:
        path = f"/en/definitions/domain/{domain}/{type_}"
    definitions = respx_mock.get(f"{BASE_URL}{path}").mock(
        return_value=httpx.Response(404, text="No such page")
    )
    with pytest.raises(NotFoundError) as raised:
        list_definitions(type_, domain_code=domain)
    assert definitions.call_count == 1
    assert str(raised.value) == f"404 from GET /api/v1{path}: No such page"
    assert raised.value.source == SOURCE


def test_a_refused_type_of_a_dataset_without_types_raises_classifys_error(
    replay_fixture: ReplayFixture,
) -> None:
    """NOT RECORDED: the recorded empty list of types of an unknown dataset, served at QCL's
    path, for a dataset of the list of domains that has no type (conventions §10, kind 3). Its
    empty list says no more than the refusal did, so the error is the one ``classify`` gave."""
    definitions = replay_fixture(DOMAIN_BY_TYPE, LACKING_TYPE)
    url = f"{BASE_URL}/en/definitions/domain/QCL"
    types = replay_fixture(DOMAIN, "XXX_unknown_domain", url=url)
    domains = replay_fixture(DOMAINS, "all")
    with pytest.raises(NotFoundError) as raised:
        list_definitions("purpose", domain_code="QCL")
    assert (definitions.call_count, types.call_count, domains.call_count) == (1, 1, 1)
    expected = classify(response_from_fixture(recorded(DOMAIN_BY_TYPE, LACKING_TYPE)))
    assert isinstance(expected, NotFoundError)
    assert str(raised.value) == str(expected)


def test_a_listed_type_without_a_row_keeps_the_empty_list(
    replay_fixture: ReplayFixture, respx_mock: respx.MockRouter
) -> None:
    """No data is the empty list of a list task (sdk-core ADR-0061, decision 6)."""
    respx_mock.get(f"{BASE_URL}/en/definitions/domain/QCL/year").mock(return_value=without_a_row())
    types = replay_fixture(DOMAIN, "QCL")
    assert list_definitions("year", domain_code="QCL").data == []
    assert types.call_count == 1


@pytest.mark.parametrize("value", ["", ".", ".."])
def test_a_type_or_a_dataset_that_names_no_segment_is_refused_before_sending(
    respx_mock: respx.MockRouter, value: str
) -> None:
    """``definitions/types/`` would answer the list of types in place of a type's definitions."""
    with pytest.raises(InvalidRequestError) as raised:
        list_definitions(value)
    assert str(raised.value) == (
        f"type={value!r} names no type of definition: give the code of one, as "
        "list_definition_types lists them (over MCP, the tool faostat_list_definition_types), "
        f"e.g. 'item' or 'unit'. {NOTHING_SENT}"
    )
    for call in (
        lambda: list_definitions("unit", domain_code=value),
        lambda: list_definition_types(domain_code=value),
    ):
        with pytest.raises(InvalidRequestError) as raised:
            call()
        assert str(raised.value).startswith(f"domain_code={value!r} names no dataset: ")
        assert str(raised.value).endswith(NOTHING_SENT)
    assert not respx_mock.calls


# The arguments, the tools and the route


def test_the_type_comes_first_and_the_dataset_narrows_by_keyword() -> None:
    """The type identifies the definitions, and ``domain_code`` is an optional filter of both
    tasks, so it is keyword-only (sdk-core ADR-0061, decision 5)."""
    definitions = list(inspect.signature(tasks.list_definitions).parameters.values())
    assert (definitions[0].name, definitions[0].kind) == (
        "type",
        inspect.Parameter.POSITIONAL_OR_KEYWORD,
    )
    types = list(inspect.signature(tasks.list_definition_types).parameters.values())
    for narrowing in (definitions[1:], types):
        assert narrowing[0].name == "domain_code"
        assert narrowing[0].default is None
        assert all(p.kind is inspect.Parameter.KEYWORD_ONLY for p in narrowing)


@pytest.mark.anyio
async def test_the_descriptions_tell_the_definitions_from_the_codes_and_the_dimensions() -> None:
    """Each states the most that a call sends (conventions §8): the types and the list of
    domains, or the definitions, the types and the list of domains, each up to four times."""
    tools = {tool.name: tool for tool in await server.list_tools()}
    described = {
        name: " ".join((tools[f"faostat_{name}"].description or "").split())
        for name in ("list_definition_types", "list_definitions")
    }
    assert "list_dimensions" in described["list_definition_types"]
    assert "list_definitions" in described["list_definition_types"]
    assert "list_codes" in described["list_definitions"]
    assert "list_definition_types" in described["list_definitions"]
    assert "eight requests at most" in described["list_definition_types"]
    assert "twelve requests at most" in described["list_definitions"]
    assert "French" in described["list_definitions"]
    assert "Spanish" in described["list_definitions"]
    for text in described.values():
        assert "refuses with 401 or 403" in text
        assert "NotFoundError" in text
        assert len(text) < 1000


@pytest.mark.anyio
async def test_list_definition_types_tool_end_to_end(replay_fixture: ReplayFixture) -> None:
    replay_fixture(TYPES, "all")
    payload = await mcp_call(server, "faostat_list_definition_types", {})
    assert [row["code"] for row in payload["data"]] == [
        row["code"] for row in printed(TYPES, "all")
    ]
    assert payload["meta"]["request"] == {"lang": "en"}
    assert "note" not in payload, "uncut"


@pytest.mark.anyio
async def test_list_definitions_tool_serves_the_columns_that_the_type_prints(
    replay_fixture: ReplayFixture,
) -> None:
    """A type prints a few of the model's columns, so a served row leaves the others out, where
    each would repeat the names of the fields of every other type."""
    replay_fixture(DOMAIN_BY_TYPE, "QCL_itemfactor")
    arguments = {"type": "itemfactor", "domain_code": "QCL"}
    payload = await mcp_call(server, "faostat_list_definitions", arguments)
    rows = json.loads(recorded(DOMAIN_BY_TYPE, "QCL_itemfactor").response.body)["data"]
    assert payload["data"] == [
        {**{FIELDS[header]: value for header, value in row.items()}, "columns": {}} for row in rows
    ]
    assert payload["meta"]["request"] == {"lang": "en", **arguments}


@pytest.mark.anyio
async def test_list_definitions_tool_serves_the_same_fields_in_french(
    replay_fixture: ReplayFixture,
) -> None:
    replay_fixture(BY_TYPE, "flag_fr")
    arguments = {"type": "flag", "lang": "fr"}
    payload = await mcp_call(server, "faostat_list_definitions", arguments)
    assert payload["data"] == [
        {"flag": row["Symbole"], "flags": row["Symboles"], "columns": {}}
        for row in printed(BY_TYPE, "flag_fr")
    ]
    assert payload["meta"]["request"] == arguments


@pytest.mark.anyio
async def test_list_definitions_tool_continues_a_cut_answer_without_a_request(
    replay_fixture: ReplayFixture,
) -> None:
    """A type of one dataset comes whole where it fits. Through a server built as ``mcp.py``
    builds it, its rows cut to 200, the note names what narrows the answer and the next
    ``offset``, and the next page reads the kept answer."""
    route = replay_fixture(DOMAIN_BY_TYPE, "QCL_area")
    arguments = {"type": "area", "domain_code": "QCL"}
    codes = [row["Country Code"] for row in printed(DOMAIN_BY_TYPE, "QCL_area")]
    whole = await mcp_call(server, "faostat_list_definitions", arguments)
    assert [row["country_code"] for row in whole["data"]] == codes
    assert "note" not in whole, "uncut"
    cap = tasks.MCP_CAPS["list_definitions"]
    assert cap.note is not None
    assert cap.note.startswith("pass search")
    assert "domain_code" in cap.note
    caps = {"list_definitions": dataclasses.replace(cap, max_rows=200)}
    narrow = build_server(ToolSet(SOURCE, [tasks.list_definitions], caps=caps))
    first = await mcp_call(narrow, "faostat_list_definitions", arguments)
    assert first["note"].endswith(f"{cap.note}; continue with offset=200")
    rest = await mcp_call(narrow, "faostat_list_definitions", {**arguments, "offset": 200})
    assert [row["country_code"] for row in [*first["data"], *rest["data"]]] == codes
    assert route.call_count == 1


def test_list_definitions_route_is_a_get(replay_fixture: ReplayFixture) -> None:
    replay_fixture(BY_TYPE, "unit")
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as http:
        answered = http.get("/faostat/list_definitions", params={"type": "unit", "search": "tonne"})
        schema = http.get("/openapi.json").json()
    assert answered.status_code == 200
    rows = answered.json()["data"]
    assert rows
    assert all(set(row) == {"unit_name", "description", "columns"} for row in rows)
    assert {row["description"] for row in rows} <= {
        row["Description"] for row in printed(BY_TYPE, "unit")
    }
    assert set(schema["components"]["schemas"]["Definition"]["properties"]) == set(
        Definition.model_fields
    ), "the route's schema names every field"
