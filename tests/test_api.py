"""The endpoint wrappers' own tests, each on its recordings.

Every wrapper that reads a cached answer returns core's ``Answer``, the parsed answer as
its ``payload`` beside ``retrieved_at``, never a pair of its own (conventions §6).

``tests/fixtures/get_code_list/`` holds ``getCodeList``'s answers for QCL, recorded on
2026-10-29 through the package's client with the account's token:
``codes/area/QCL``, ``codes/element/QCL``, ``codes/item/QCL`` and
``codes/countries/QCL``, none with ``show_lists``, so upstream's default applies.
``tests/fixtures/datasets_e/all.json`` is the bulk catalogue ``datasets_E.json``, recorded
later that day without the account, whole (107,107 bytes, a JSON object the recorder does
not cut); its body was the snapshot's ``docs/upstream/bulk/datasets_E.json`` byte for byte
then.
``tests/fixtures/get_dimensions/QCL.json`` is ``get_dimensions``'s answer for QCL without a
parameter, and ``QCL_full.json`` its answer to ``full=true``, both recorded on 2026-12-03.
``tests/fixtures/get_updates/`` holds two answers of ``get_updates``, recorded on 2026-12-25
without a query: ``QCL_500.json``, the HTTP 500 without a body to the history of QCL, and
``XXX_unknown_domain.json``, the empty list to that of a dataset FAOSTAT does not have.
Neither holds a row, so the row that ``HistoryUpdate`` is tested on is built by hand from the
names that the OpenAPI document gives it.
``tests/fixtures/get_bulkdownloads/`` holds two answers of ``get_bulkdownloads``, recorded on
2026-12-25 without a query: ``QCL.json``, the eight files of QCL, and
``XXX_unknown_domain.json``, the empty list of a dataset FAOSTAT does not have.
The answers of the four operations of the definitions stand under a folder each, recorded on
2026-12-25 without a query: ``tests/fixtures/get_definitions_types/all.json``,
``tests/fixtures/get_definitions_by_type/`` with ``unit.json`` and the HTTP 500 without a body
to a type that FAOSTAT does not have, ``xxx_unknown_type_500.json``,
``tests/fixtures/get_definitions_domain/`` with ``QCL.json`` and the empty list of an unknown
dataset, ``XXX_unknown_domain.json``, and ``tests/fixtures/get_definitions_domain_by_type/``
with ``QCL_glossary.json`` and the HTTP 500 to a type that QCL lacks,
``QCL_purpose_lacking_type_500.json``. ``tests/test_definitions.py`` reads the others.
``tests/fixtures/get_metadata/`` holds the metadata of QCL, ``QCL.json``, and the empty list
of an unknown dataset, ``XXX_unknown_domain.json``, both recorded on 2026-12-25 without a
query. ``tests/test_metadata.py`` reads the others.
"""

import json
import re
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
import respx
from xippios.core import Answer, NotFoundError, UpstreamError
from xippios.core.testing import (
    ReplayFixture,
    assert_time_between,
    load_fixture,
    sent_query,
    sent_urls,
)

from xippios.faostat import api
from xippios.faostat._client import BASE_URL, SOURCE, config
from xippios.faostat.models import (
    BulkDataset,
    BulkDownload,
    BulkDownloadsResponse,
    CodeItem,
    CodeResponse,
    DatasetsCatalogue,
    DefinitionsResponse,
    DefinitionTypesResponse,
    Dimension,
    DimensionsResponse,
    GroupsAndDomainsResponse,
    HistoryUpdate,
    MetadataResponse,
    UpdatesResponse,
)

FIXTURES = Path(__file__).parent / "fixtures"
OPENAPI = Path(__file__).parents[1] / "docs" / "upstream" / "openapi" / "faostat_openapi.yaml"
README = Path(__file__).parents[1] / "README.md"
CODES = "get_code_list"
CATALOGUE = "datasets_e"
UPDATES = "get_updates"
BULK_DOWNLOADS = "get_bulkdownloads"

pytestmark = [pytest.mark.anyio, pytest.mark.usefixtures("logged_in")]


def recorded(case: str) -> CodeResponse:
    body = load_fixture(FIXTURES / CODES / f"{case}.json").response.body
    return CodeResponse.model_validate_json(body)


@pytest.mark.parametrize(
    ("dimension", "case"),
    [
        ("area", "area_QCL"),
        ("element", "element_QCL"),
        ("item", "item_QCL"),
        ("countries", "countries_QCL"),
    ],
)
async def test_get_code_list(replay_fixture: ReplayFixture, dimension: str, case: str) -> None:
    route = replay_fixture(CODES, case)
    before = datetime.now(UTC)
    answer = await api.get_code_list.get_code_list("en", dimension, "QCL")
    after = datetime.now(UTC)
    assert route.call_count == 1
    assert sent_query(route) == {}, "show_lists left to upstream's default"
    assert isinstance(answer, Answer)
    assert answer.payload == recorded(case)
    assert answer.payload.data
    assert all(isinstance(code, CodeItem) for code in answer.payload.data)
    assert answer.payload.metadata.output_type == "OBJECTS"
    assert_time_between(answer.retrieved_at, before, after)


async def test_get_code_list_sends_show_lists_when_given(replay_fixture: ReplayFixture) -> None:
    # NOT RECORDED: the recorded answer serves a query with show_lists, and the test asserts what
    # was sent (conventions §10, kind 3).
    route = replay_fixture(CODES, "element_QCL")
    await api.get_code_list.get_code_list("en", "element", "QCL", show_lists=False)
    assert sent_query(route) == {"show_lists": "false"}


async def test_get_code_list_keeps_upstreams_records(replay_fixture: ReplayFixture) -> None:
    """Each code dumps back to the record upstream sent: ``parent`` where it was sent."""
    replay_fixture(CODES, "item_QCL")
    answer = await api.get_code_list.get_code_list("en", "item", "QCL")
    body = load_fixture(FIXTURES / CODES / "item_QCL.json").response.body
    assert [code.dump_upstream() for code in answer.payload.data] == json.loads(body)["data"]


def test_code_list_path_quotes_each_segment() -> None:
    assert api.get_code_list.code_list_path("en", "element", "QCL") == "/en/codes/element/QCL"
    assert api.get_code_list.code_list_path("en", "a/b", "Q L") == "/en/codes/a%2Fb/Q%20L"


async def test_get_dimensions(replay_fixture: ReplayFixture) -> None:
    route = replay_fixture("get_dimensions", "QCL")
    before = datetime.now(UTC)
    answer = await api.get_dimensions.get_dimensions("en", "QCL")
    after = datetime.now(UTC)
    assert route.call_count == 1
    assert sent_query(route) == {}, "full, datasource and report_code left out"
    body = load_fixture(FIXTURES / "get_dimensions" / "QCL.json").response.body
    assert isinstance(answer, Answer)
    assert answer.payload == DimensionsResponse.model_validate_json(body)
    assert all(isinstance(dimension, Dimension) for dimension in answer.payload.data)
    printed = json.loads(body)["data"]
    assert [dimension.model_dump() for dimension in answer.payload.data] == printed
    assert_time_between(answer.retrieved_at, before, after)


async def test_get_dimensions_sends_full_when_given(replay_fixture: ReplayFixture) -> None:
    """Every key that FAOSTAT adds is read, and dumps back under FAOSTAT's own name."""
    route = replay_fixture("get_dimensions", "QCL_full")
    answer = await api.get_dimensions.get_dimensions("en", "QCL", full=True)
    assert route.call_count == 1
    assert sent_query(route) == {"full": "true"}
    body = load_fixture(FIXTURES / "get_dimensions" / "QCL_full.json").response.body
    printed = json.loads(body)["data"]
    assert [dimension.dump_upstream() for dimension in answer.payload.data] == printed


def test_dimensions_path_quotes_the_domain() -> None:
    assert api.get_dimensions.dimensions_path("en", "QCL") == "/en/dimensions/QCL"
    assert api.get_dimensions.dimensions_path("fr", "Q/L") == "/fr/dimensions/Q%2FL"


async def test_get_updates_raises_the_refusal_of_a_dataset(replay_fixture: ReplayFixture) -> None:
    """FAOSTAT's HTTP 500 without a body is core's ``UpstreamError``, not ``NotFoundError``.

    QCL is a dataset that FAOSTAT has, so the call is not at fault: core's client asks as
    often as it does for any read after a 5xx, and raises the last answer.
    """
    route = replay_fixture(UPDATES, "QCL_500")
    with pytest.raises(UpstreamError) as raised:
        await api.get_updates.get_updates("en", "QCL")
    assert (raised.value.status, raised.value.body) == (500, "")
    assert str(raised.value) == "500 from GET /api/v1/en/updates/QCL/: Internal Server Error"
    assert raised.value.source == SOURCE
    assert sent_query(route) == {}, "datasource and the query's domain_code left out"
    assert route.call_count == config.retry.max_attempts


async def test_get_updates_answers_an_unknown_dataset_with_the_empty_list(
    replay_fixture: ReplayFixture,
) -> None:
    """The list as FAOSTAT prints it, beside its metadata: the wrapper refuses nothing."""
    route = replay_fixture(UPDATES, "XXX_unknown_domain")
    before = datetime.now(UTC)
    answer = await api.get_updates.get_updates("en", "XXX")
    after = datetime.now(UTC)
    assert route.call_count == 1
    assert isinstance(answer, Answer)
    body = load_fixture(FIXTURES / UPDATES / "XXX_unknown_domain.json").response.body
    assert answer.payload == UpdatesResponse.model_validate_json(body)
    assert answer.payload.model_dump() == json.loads(body), "nothing dropped, nothing added"
    assert answer.payload.data == []
    assert_time_between(answer.retrieved_at, before, after)


def test_updates_path_quotes_the_domain_and_keeps_the_closing_slash() -> None:
    assert api.get_updates.updates_path("en", "QCL") == "/en/updates/QCL/"
    assert api.get_updates.updates_path("fr", "Q/L") == "/fr/updates/Q%2FL/"


def documented_update() -> list[str]:
    """The names that the OpenAPI document gives a row of ``get_updates``, in its order.

    PyYAML is no dependency of the package, so the block is read by its indentation, as the
    document is written.
    """
    text = OPENAPI.read_text(encoding="utf-8")
    operation = text[text.index("operationId: get_updates\n") :]
    block = re.search(
        r"^                      properties:\n((?: {24}.*\n)+)", operation, re.MULTILINE
    )
    assert block is not None
    return re.findall(r"^ {24}(\w+):$", block[1], re.MULTILINE)


def test_an_update_has_the_documents_fields_and_keeps_every_other_key() -> None:
    """No row of a history was recorded, so the document alone names the fields: each may be
    missing, and a key that the document does not name is kept in ``columns``.

    The row is an input of the test, not an answer from FAOSTAT.
    """
    names = documented_update()
    assert names == ["Date_Update", "DomainCode", "Note", "Update_Type"]
    fields = {
        name: field.validation_alias
        for name, field in HistoryUpdate.model_fields.items()
        if name != "columns"
    }
    assert list(fields.values()) == names
    row = {name: f"the text of {name}" for name in names}
    update = HistoryUpdate.model_validate({**row, "Another_Key": "its text"})
    assert {alias: getattr(update, name) for name, alias in fields.items()} == row
    assert update.columns == {"Another_Key": "its text"}
    empty = HistoryUpdate.model_validate({})
    assert [getattr(empty, name) for name in fields] == [None] * len(names)


async def test_get_bulkdownloads(replay_fixture: ReplayFixture) -> None:
    """QCL's files as FAOSTAT prints them: every key a field, each creation time read whole."""
    route = replay_fixture(BULK_DOWNLOADS, "QCL")
    before = datetime.now(UTC)
    answer = await api.get_bulkdownloads.get_bulkdownloads("en", "QCL")
    after = datetime.now(UTC)
    assert route.call_count == 1
    assert sent_query(route) == {}, "datasource and the query's domain_code left out"
    assert isinstance(answer, Answer)
    body = load_fixture(FIXTURES / BULK_DOWNLOADS / "QCL.json").response.body
    assert answer.payload == BulkDownloadsResponse.model_validate_json(body)
    assert_time_between(answer.retrieved_at, before, after)
    files = answer.payload.data
    printed = json.loads(body)["data"]
    assert files
    assert all(isinstance(file, BulkDownload) for file in files)
    fields = {
        name: str(field.validation_alias) for name, field in BulkDownload.model_fields.items()
    }
    for file, row in zip(files, printed, strict=True):
        assert set(row) == set(fields.values()), "every key that FAOSTAT prints, and no other"
        read = {alias: getattr(file, name) for name, alias in fields.items()}
        assert read.pop("CreatedDate") == datetime.fromisoformat(row.pop("CreatedDate"))
        assert read == row
    assert all(file.created_date.tzinfo is None for file in files), "FAOSTAT prints no zone"


async def test_get_bulkdownloads_answers_an_unknown_dataset_with_the_empty_list(
    replay_fixture: ReplayFixture,
) -> None:
    """The list as FAOSTAT prints it: the refusal is the task's."""
    route = replay_fixture(BULK_DOWNLOADS, "XXX_unknown_domain")
    answer = await api.get_bulkdownloads.get_bulkdownloads("en", "XXX")
    assert route.call_count == 1
    body = load_fixture(FIXTURES / BULK_DOWNLOADS / "XXX_unknown_domain.json").response.body
    assert answer.payload.model_dump() == json.loads(body), "nothing dropped, nothing added"
    assert answer.payload.data == []


def test_bulkdownloads_path_quotes_the_domain_and_keeps_the_closing_slash() -> None:
    path = api.get_bulkdownloads.bulkdownloads_path
    assert path("en", "QCL") == "/en/bulkdownloads/QCL/"
    assert path("fr", "Q/L") == "/fr/bulkdownloads/Q%2FL/"


DEFINITIONS: dict[str, tuple[Callable[[], Awaitable[Answer[Any]]], str, str]] = {
    "get_definitions_types": (
        lambda: api.get_definitions_types.get_definitions_types("en"),
        "all",
        "/en/definitions/types",
    ),
    "get_definitions_by_type": (
        lambda: api.get_definitions_by_type.get_definitions_by_type("en", "unit"),
        "unit",
        "/en/definitions/types/unit",
    ),
    "get_definitions_domain": (
        lambda: api.get_definitions_domain.get_definitions_domain("en", "QCL"),
        "QCL",
        "/en/definitions/domain/QCL",
    ),
    "get_definitions_domain_by_type": (
        lambda: api.get_definitions_domain_by_type.get_definitions_domain_by_type(
            "en", "QCL", "glossary"
        ),
        "QCL_glossary",
        "/en/definitions/domain/QCL/glossary",
    ),
}
"""A call of each wrapper of the definitions, by its operation, its recording and its path."""


@pytest.mark.parametrize("operation", list(DEFINITIONS))
async def test_the_wrappers_of_the_definitions(
    replay_fixture: ReplayFixture, operation: str
) -> None:
    """Each sends its operation's path alone, and hands on every row that FAOSTAT answered."""
    call, case, path = DEFINITIONS[operation]
    assert f"operationId: {operation}\n" in OPENAPI.read_text(encoding="utf-8")
    assert operation == getattr(api, operation).ENDPOINT
    route = replay_fixture(operation, case)
    before = datetime.now(UTC)
    answer = await call()
    after = datetime.now(UTC)
    assert sent_urls(route) == [f"{BASE_URL}{path}"], "without the document's query parameters"
    assert isinstance(answer, Answer)
    model = DefinitionsResponse if operation.endswith("by_type") else DefinitionTypesResponse
    body = load_fixture(FIXTURES / operation / f"{case}.json").response.body
    assert answer.payload == model.model_validate_json(body)
    assert len(answer.payload.data) == len(json.loads(body)["data"]) > 0
    assert_time_between(answer.retrieved_at, before, after)


async def test_a_type_that_faostat_lacks_costs_the_wrappers_one_request(
    replay_fixture: ReplayFixture,
) -> None:
    """The empty HTTP 500 is not found, so core's client does not ask again."""
    everywhere = replay_fixture("get_definitions_by_type", "xxx_unknown_type_500")
    dataset = replay_fixture("get_definitions_domain_by_type", "QCL_purpose_lacking_type_500")
    with pytest.raises(NotFoundError):
        await api.get_definitions_by_type.get_definitions_by_type("en", "xxx")
    with pytest.raises(NotFoundError):
        await api.get_definitions_domain_by_type.get_definitions_domain_by_type(
            "en", "QCL", "purpose"
        )
    assert (everywhere.call_count, dataset.call_count) == (1, 1)


async def test_get_definitions_domain_answers_an_unknown_dataset_with_the_empty_list(
    replay_fixture: ReplayFixture,
) -> None:
    """The list as FAOSTAT prints it: the refusal is the task's."""
    route = replay_fixture("get_definitions_domain", "XXX_unknown_domain")
    answer = await api.get_definitions_domain.get_definitions_domain("en", "XXX")
    assert route.call_count == 1
    assert answer.payload.data == []


def test_the_paths_of_the_definitions_quote_their_segments() -> None:
    assert api.get_definitions_types.definitions_types_path("fr") == "/fr/definitions/types"
    by_type = api.get_definitions_by_type.definitions_by_type_path
    assert by_type("en", "a/b") == "/en/definitions/types/a%2Fb"
    domain = api.get_definitions_domain.definitions_domain_path
    assert domain("en", "Q/L") == "/en/definitions/domain/Q%2FL"
    domain_by_type = api.get_definitions_domain_by_type.definitions_domain_by_type_path
    assert domain_by_type("en", "Q/L", "a/b") == "/en/definitions/domain/Q%2FL/a%2Fb"


async def test_get_metadata(replay_fixture: ReplayFixture) -> None:
    """It sends its operation's path alone, and hands on every entry that FAOSTAT answered."""
    assert f"operationId: {api.get_metadata.ENDPOINT}\n" in OPENAPI.read_text(encoding="utf-8")
    route = replay_fixture("get_metadata", "QCL")
    before = datetime.now(UTC)
    answer = await api.get_metadata.get_metadata("en", "QCL")
    after = datetime.now(UTC)
    assert sent_urls(route) == [f"{BASE_URL}/en/metadata/QCL"], "datasource left out"
    assert isinstance(answer, Answer)
    body = load_fixture(FIXTURES / "get_metadata" / "QCL.json").response.body
    assert answer.payload == MetadataResponse.model_validate_json(body)
    assert len(answer.payload.data) == len(json.loads(body)["data"]) > 0
    assert_time_between(answer.retrieved_at, before, after)


async def test_get_metadata_answers_an_unknown_dataset_with_the_empty_list(
    replay_fixture: ReplayFixture,
) -> None:
    """The list as FAOSTAT prints it: the refusal is the task's."""
    route = replay_fixture("get_metadata", "XXX_unknown_domain")
    answer = await api.get_metadata.get_metadata("en", "XXX")
    assert route.call_count == 1
    assert answer.payload.data == []


def test_metadata_path_quotes_the_domain() -> None:
    assert api.get_metadata.metadata_path("en", "QCL") == "/en/metadata/QCL"
    assert api.get_metadata.metadata_path("fr", "Q/L") == "/fr/metadata/Q%2FL"


@pytest.mark.parametrize(
    ("operation", "repeated"),
    [
        ("get_codes", api.get_code_list),
        ("get_domains", api.get_groupsanddomains),
        ("get_groups", api.get_groupsanddomains),
    ],
    ids=["get_codes", "get_domains", "get_groups"],
)
def test_an_operation_that_repeats_a_served_one_has_no_wrapper(
    operation: str, repeated: ModuleType
) -> None:
    """FAOSTAT answers it with what another operation answers, so the package wraps that one:
    its wrapper names the operation, and so does the README's Scope
    (https://github.com/xippios/sdk-faostat/issues/43)."""
    assert f"operationId: {operation}\n" in OPENAPI.read_text(encoding="utf-8")
    assert operation not in api.__all__
    assert f"``{operation}``" in (repeated.__doc__ or "")
    scope = README.read_text(encoding="utf-8").split("\n## Scope\n", 1)[1].split("\n## ", 1)[0]
    assert f"`{operation}`" in scope


async def test_datasets_e(replay_fixture: ReplayFixture, respx_mock: respx.MockRouter) -> None:
    """The catalogue on ``bulks-faostat.fao.org``, fetched without the account."""
    route = replay_fixture(CATALOGUE, "all")
    body = load_fixture(FIXTURES / CATALOGUE / "all.json").response.body
    before = datetime.now(UTC)
    answer = await api.datasets_e.datasets_e()
    after = datetime.now(UTC)
    assert sent_urls(route) == [api.datasets_e.URL]
    assert isinstance(answer, Answer)
    assert [call.request.headers.get("authorization") for call in route.calls] == [None]
    assert {call.request.url.host for call in respx_mock.calls} == {"bulks-faostat.fao.org"}, (
        "no login"
    )
    assert answer.payload.catalogue == DatasetsCatalogue.model_validate_json(body)
    assert_time_between(answer.retrieved_at, before, after)
    datasets = answer.payload.catalogue.datasets.dataset
    printed = json.loads(body)["Datasets"]["Dataset"]
    assert answer.payload.printed == {row["DatasetCode"]: row["DateUpdate"] for row in printed}
    assert [dataset.dataset_code for dataset in datasets] == [row["DatasetCode"] for row in printed]
    assert all(isinstance(dataset, BulkDataset) for dataset in datasets)
    assert len({dataset.dataset_code for dataset in datasets}) == len(datasets), "one per code"
    named = {field.validation_alias for field in BulkDataset.model_fields.values()}
    assert {key for row in printed for key in row} == named, "every field the catalogue prints"
    assert all(
        dataset.file_location.startswith(f"{api.datasets_e.BULK_URL}/") for dataset in datasets
    )
    assert all(dataset.file_location.endswith(".zip") for dataset in datasets)
    assert all(isinstance(dataset.file_rows, int) for dataset in datasets)
    assert {(row.compression_format, row.file_type) for row in datasets} == {("zip", "csv")}


@pytest.mark.parametrize(
    ("module", "pair"),
    [
        (api.get_data, "DataAnswer"),
        (api.get_code_list, "CodeListAnswer"),
        (api.get_groupsanddomains, "GroupsAndDomainsAnswer"),
        (api.datasets_e, "DatasetsCatalogueAnswer"),
    ],
)
def test_no_wrapper_keeps_a_pair_of_its_own(module: object, pair: str) -> None:
    """Core's ``Answer[T]`` replaced the pairs (https://github.com/xippios/sdk-core/issues/123)."""
    assert pair not in vars(module)
    assert pair not in getattr(module, "__all__", ())


@pytest.mark.anyio
async def test_get_groupsanddomains_hands_each_date_update_as_sent(
    replay_fixture: ReplayFixture,
) -> None:
    """The domains as read, and each ``date_update`` as FAOSTAT sent it, for ``meta.vintage``."""
    replay_fixture("get_groupsanddomains", "all")
    body = load_fixture(FIXTURES / "get_groupsanddomains" / "all.json").response.body
    answer = await api.get_groupsanddomains.get_groupsanddomains("en")
    assert isinstance(answer, Answer)
    assert answer.payload.response == GroupsAndDomainsResponse.model_validate_json(body)
    printed = json.loads(body)["data"]
    assert answer.payload.printed == {row["domain_code"]: row.get("date_update") for row in printed}
