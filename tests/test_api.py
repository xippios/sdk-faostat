"""The endpoint wrappers' own tests: ``get_code_list``, ``get_dimensions`` and ``datasets_e``.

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
``tests/fixtures/get_dimensions/QCL.json`` is ``get_dimensions``'s answer for QCL, recorded
on 2026-12-03 without a parameter.
"""

import json
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
import respx
from xippios.core import Answer
from xippios.core.testing import (
    ReplayFixture,
    assert_time_between,
    load_fixture,
    sent_query,
    sent_urls,
)

from xippios.faostat import api
from xippios.faostat._client import auth
from xippios.faostat.models import (
    BulkDataset,
    CodeItem,
    CodeResponse,
    DatasetsCatalogue,
    Dimension,
    DimensionsResponse,
    GroupsAndDomainsResponse,
)

FIXTURES = Path(__file__).parent / "fixtures"
CODES = "get_code_list"
CATALOGUE = "datasets_e"

pytestmark = pytest.mark.anyio


def recorded(case: str) -> CodeResponse:
    body = load_fixture(FIXTURES / CODES / f"{case}.json").response.body
    return CodeResponse.model_validate_json(body)


@pytest.fixture(autouse=True)
def logged_in(replay_fixture: ReplayFixture) -> Iterator[None]:
    """Every request logs in through the recorded login, the process's token forgotten."""
    auth.reset()
    replay_fixture("auth_login", "login")
    yield
    auth.reset()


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


def test_dimensions_path_quotes_the_domain() -> None:
    assert api.get_dimensions.dimensions_path("en", "QCL") == "/en/dimensions/QCL"
    assert api.get_dimensions.dimensions_path("fr", "Q/L") == "/fr/dimensions/Q%2FL"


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
