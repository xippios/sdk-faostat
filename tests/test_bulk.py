"""Replay tests of the bulk downloads' tasks.

``list_bulk_datasets`` and ``download_dataset`` read the bulk catalogue recorded as
``tests/fixtures/datasets_e/all.json`` (69 datasets), and ``download_dataset`` replays
``tests/fixtures/download_dataset/MDDW.json``, the GET of MDDW's ZIP, the smallest dataset's,
recorded whole (12,146 bytes) and flagged binary; both were recorded on 2026-10-29 without the
account. The tests take the expected values from the recordings, and check that no request of
the two carried an ``Authorization`` header and none went to the API's host, so no login was
sent either. What a downloaded ZIP holds is ``tests/test_parse.py``'s.

``list_bulk_downloads`` asks the API, with the account: ``tests/fixtures/get_bulkdownloads/``
holds its answers for QCL, eight files, and for a dataset FAOSTAT does not have, the empty
list, both recorded on 2026-12-25. The list of domains, read after an empty list, is
``tests/fixtures/get_groupsanddomains/all.json``.
"""

import dataclasses
import inspect
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
import respx
from fastapi import FastAPI
from fastapi.testclient import TestClient
from xippios.core import Downloaded, InvalidRequestError, NotFoundError, matches
from xippios.core.mcp import ToolSet, build_server
from xippios.core.testing import (
    Fixture,
    ReplayFixture,
    assert_time_between,
    load_fixture,
    mcp_call,
    sent_query,
    sent_urls,
)

from xippios.faostat import (
    api,
    download_dataset,
    list_bulk_datasets,
    list_bulk_downloads,
    tasks,
)
from xippios.faostat._client import BASE_URL, SOURCE
from xippios.faostat.http import router
from xippios.faostat.mcp import server
from xippios.faostat.models import (
    BulkDataset,
    BulkDownload,
    BulkDownloadsResponse,
    DatasetsCatalogue,
    Lang,
)
from xippios.faostat.parse import parse_bulk_csv

pytestmark = pytest.mark.usefixtures("logged_in")

FIXTURES = Path(__file__).parent / "fixtures"
CATALOGUE = "datasets_e"
DOWNLOAD = "download_dataset"
FILES = "get_bulkdownloads"
DOMAINS = "get_groupsanddomains"
BULK_HOST = "bulks-faostat.fao.org"
NOTHING_SENT = "Nothing was sent."
"""The sentence of every refusal before a request (conventions §5)."""


def recorded(endpoint: str, case: str) -> Fixture:
    return load_fixture(FIXTURES / endpoint / f"{case}.json")


def recorded_catalogue() -> list[BulkDataset]:
    body = recorded(CATALOGUE, "all").response.body
    return DatasetsCatalogue.model_validate_json(body).datasets.dataset


def recorded_dataset(code: str) -> BulkDataset:
    return next(dataset for dataset in recorded_catalogue() if dataset.dataset_code == code)


def recorded_files() -> list[BulkDownload]:
    """The files of QCL, as recorded."""
    return BulkDownloadsResponse.model_validate_json(recorded(FILES, "QCL").response.body).data


def sent_without_the_account(respx_mock: respx.MockRouter) -> bool:
    """Whether every request went to the bulk host without an ``Authorization`` header.

    Hosts and header presence only: no request is kept in the test's frame.
    """
    return all(
        call.request.url.host == BULK_HOST and "authorization" not in call.request.headers
        for call in respx_mock.calls
    )


def test_list_bulk_datasets(replay_fixture: ReplayFixture, respx_mock: respx.MockRouter) -> None:
    route = replay_fixture(CATALOGUE, "all")
    before = datetime.now(UTC)
    result = list_bulk_datasets()
    after = datetime.now(UTC)
    assert sent_urls(route) == [api.datasets_e.URL]
    assert sent_without_the_account(respx_mock)
    assert result.data == recorded_catalogue()
    assert all(isinstance(dataset, BulkDataset) for dataset in result.data)
    meta = result.meta
    assert meta.source == SOURCE
    assert meta.endpoint == "production/datasets_E.json"
    assert_time_between(meta.retrieved_at, before, after)
    assert meta.published_at is None
    assert meta.vintage is None, "the catalogue carries no version"
    assert meta.total is None
    assert meta.request == {}, "search left None is omitted"
    list_bulk_datasets(search="QCL")
    assert route.call_count == 1, "the second call is a cache hit"


def test_a_bulk_dataset_reads_its_date_update_as_a_time_without_a_zone() -> None:
    printed = json.loads(recorded(CATALOGUE, "all").response.body)["Datasets"]["Dataset"]
    for dataset, row in zip(recorded_catalogue(), printed, strict=True):
        assert isinstance(dataset.date_update, datetime)
        assert dataset.date_update.tzinfo is None, "the catalogue states no zone"
        assert dataset.date_update.isoformat() == row["DateUpdate"]


@pytest.mark.parametrize("search", ["QCL", "qcl", "trade", "land use", "Diversity"])
def test_list_bulk_datasets_search(replay_fixture: ReplayFixture, search: str) -> None:
    replay_fixture(CATALOGUE, "all")
    result = list_bulk_datasets(search=search)
    expected = [
        dataset
        for dataset in recorded_catalogue()
        if matches(search, dataset.dataset_code, dataset.dataset_name)
    ]
    assert result.data == expected
    assert result.data, f"the recorded catalogue has a dataset for {search!r}"
    assert result.meta.request == {"search": search}


def test_list_bulk_datasets_search_matches_code_and_name_only(
    replay_fixture: ReplayFixture,
) -> None:
    replay_fixture(CATALOGUE, "all")
    assert [dataset.dataset_code for dataset in list_bulk_datasets(search="rl").data] == [
        dataset.dataset_code
        for dataset in recorded_catalogue()
        if "rl" in dataset.dataset_code.lower() or "rl" in dataset.dataset_name.lower()
    ]
    catalogue = recorded_catalogue()
    topic = recorded_dataset("MDDW").topic or ""
    only_in_topic = next(
        word
        for word in topic.split()
        if word.isalpha()
        and not any(matches(word, row.dataset_code, row.dataset_name) for row in catalogue)
    )
    assert list_bulk_datasets(search=only_in_topic).data == [], "the topic is not searched"
    assert list_bulk_datasets(search="no such dataset anywhere").data == []


@pytest.mark.anyio
async def test_list_bulk_datasets_tool_end_to_end(
    replay_fixture: ReplayFixture, respx_mock: respx.MockRouter
) -> None:
    replay_fixture(CATALOGUE, "all")
    payload = await mcp_call(server, "faostat_list_bulk_datasets", {"search": "land use"})
    expected = [
        dataset.dataset_code
        for dataset in recorded_catalogue()
        if matches("land use", dataset.dataset_code, dataset.dataset_name)
    ]
    assert [row["dataset_code"] for row in payload["data"]] == expected
    assert isinstance(payload["data"][0]["file_rows"], int)
    assert payload["meta"]["endpoint"] == "production/datasets_E.json"
    assert payload["meta"]["request"] == {"search": "land use"}
    assert "note" not in payload
    assert sent_without_the_account(respx_mock)


@pytest.mark.anyio
async def test_list_bulk_datasets_tool_serves_the_whole_catalogue_uncut(
    replay_fixture: ReplayFixture,
) -> None:
    """The cap of its own (sdk-core ADR-0038) serves the whole recorded catalogue, no note."""
    replay_fixture(CATALOGUE, "all")
    cap = tasks.MCP_CAPS["list_bulk_datasets"]
    assert cap.note is not None
    assert cap.note.startswith("pass search")
    payload = await mcp_call(server, "faostat_list_bulk_datasets", {})
    assert [row["dataset_code"] for row in payload["data"]] == [
        dataset.dataset_code for dataset in recorded_catalogue()
    ], "every dataset, in the catalogue's order"
    assert "note" not in payload, "uncut"


@pytest.mark.anyio
async def test_list_bulk_datasets_tool_cap_note_names_search(
    replay_fixture: ReplayFixture,
) -> None:
    """``MCP_CAPS``'s note, through a server built as ``mcp.py`` builds it, rows cut to 2."""
    replay_fixture(CATALOGUE, "all")
    cap = tasks.MCP_CAPS["list_bulk_datasets"]
    narrow = build_server(
        ToolSet(
            SOURCE,
            [tasks.list_bulk_datasets],
            caps={"list_bulk_datasets": dataclasses.replace(cap, max_rows=2)},
        )
    )
    payload = await mcp_call(narrow, "faostat_list_bulk_datasets", {})
    total = len(recorded_catalogue())
    assert len(payload["data"]) == 2
    assert payload["note"] == (
        f"showing 2 of {total} rows (cap: 2 rows or {cap.max_bytes} bytes); {cap.note}; "
        "continue with offset=2"
    )


def test_list_bulk_datasets_route_is_a_get(replay_fixture: ReplayFixture) -> None:
    replay_fixture(CATALOGUE, "all")
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as http:
        answered = http.get("/faostat/list_bulk_datasets", params={"search": "QCL"})
    assert answered.status_code == 200
    assert [row["dataset_code"] for row in answered.json()["data"]] == ["QCL"]


def test_list_bulk_downloads(replay_fixture: ReplayFixture) -> None:
    route = replay_fixture(FILES, "QCL")
    before = datetime.now(UTC)
    result = list_bulk_downloads("QCL")
    after = datetime.now(UTC)
    assert sent_urls(route) == [f"{BASE_URL}/en/bulkdownloads/QCL/"]
    assert result.data == recorded_files()
    assert all(isinstance(file, BulkDownload) for file in result.data)
    assert {file.domain_code for file in result.data} == {"QCL"}
    assert [file.type for file in result.data[:3]] == ["All", "AllNorm", "Group"]
    assert {file.type for file in result.data[3:]} == {"Region"}, "then one file per region"
    meta = result.meta
    assert meta.source == SOURCE
    assert meta.endpoint == "get_bulkdownloads"
    assert_time_between(meta.retrieved_at, before, after)
    assert meta.published_at is None, "a file's creation is no release"
    assert meta.vintage is None, "the list carries no version"
    assert meta.total is None
    assert meta.request == {"lang": "en", "domain_code": "QCL"}
    list_bulk_downloads("QCL")
    assert route.call_count == 1, "the second call is a cache hit"


def test_the_catalogue_names_one_of_a_datasets_files() -> None:
    """What ``list_bulk_downloads`` adds to ``list_bulk_datasets``: every file but one, and
    when each was created. The size and the URL of the normalized ZIP stand in both lists."""
    qcl = recorded_dataset("QCL")
    files = recorded_files()
    (normalized,) = [file for file in files if file.url == qcl.file_location]
    assert normalized.type == "AllNorm"
    assert f"{normalized.file_size}{normalized.file_size_unit}" == qcl.file_size
    catalogued = {dataset.file_location for dataset in recorded_catalogue()}
    others = [file for file in files if file is not normalized]
    assert others
    assert catalogued.isdisjoint(file.url for file in others)
    assert all(file.url == f"{api.datasets_e.BULK_URL}/{file.file_name}" for file in files)
    assert all(file.created_date != qcl.date_update for file in files)


def test_list_bulk_downloads_refuses_an_unknown_dataset_by_the_list_of_domains(
    replay_fixture: ReplayFixture,
) -> None:
    """FAOSTAT answers it with an empty list, no error, and the task refuses it as
    ``list_dimensions`` refuses a dataset that the list of domains lacks."""
    files = replay_fixture(FILES, "XXX_unknown_domain")
    domains = replay_fixture(DOMAINS, "all")
    with pytest.raises(NotFoundError) as raised:
        list_bulk_downloads("XXX")
    assert (files.call_count, domains.call_count) == (1, 1)
    message = str(raised.value)
    assert message.startswith(
        "FAOSTAT has no dataset 'XXX': it answered GET /api/v1/en/bulkdownloads/XXX/ with an "
        "empty list, and its list of domains, read next, lists no such dataset."
    )
    assert "list_domains lists the datasets (over MCP, the tool faostat_list_domains)" in message
    assert NOTHING_SENT not in message


def test_list_bulk_downloads_answers_a_listed_dataset_without_files_with_the_empty_list(
    replay_fixture: ReplayFixture,
) -> None:
    """NOT RECORDED: the recorded empty list of an unknown dataset, served at QCL's path, for a
    dataset of the list of domains that has no file (conventions §10, kind 3). A list without a
    row is its answer (sdk-core ADR-0061, decision 6), and the dataset is not called unknown."""
    files = replay_fixture(FILES, "XXX_unknown_domain", url=f"{BASE_URL}/en/bulkdownloads/QCL/")
    domains = replay_fixture(DOMAINS, "all")
    result = list_bulk_downloads("QCL")
    assert result.data == []
    assert result.meta.request == {"lang": "en", "domain_code": "QCL"}
    assert (files.call_count, domains.call_count) == (1, 1)


def test_list_bulk_downloads_sends_lang(replay_fixture: ReplayFixture) -> None:
    # NOT RECORDED: the recorded English answer serves the French path, and the test asserts
    # what was sent (conventions §10, kind 3).
    route = replay_fixture(FILES, "QCL", url=f"{BASE_URL}/fr/bulkdownloads/QCL/")
    result = list_bulk_downloads("QCL", lang=Lang.FR)
    assert route.call_count == 1
    assert sent_query(route) == {}
    assert result.meta.request == {"lang": "fr", "domain_code": "QCL"}


@pytest.mark.anyio
async def test_list_bulk_downloads_tool_end_to_end(replay_fixture: ReplayFixture) -> None:
    replay_fixture(FILES, "QCL")
    payload = await mcp_call(server, "faostat_list_bulk_downloads", {"domain_code": "QCL"})
    assert [row["url"] for row in payload["data"]] == [file.url for file in recorded_files()]
    assert payload["data"][0]["created_date"] == recorded_files()[0].created_date.isoformat()
    assert payload["meta"]["endpoint"] == "get_bulkdownloads"
    assert payload["meta"]["request"] == {"lang": "en", "domain_code": "QCL"}
    assert "note" not in payload, "uncut"


@pytest.mark.anyio
async def test_the_two_bulk_lists_tell_each_other_apart() -> None:
    """Each description names the other list's task, and the new one states the most that a
    call sends (conventions §8): the files and, after an empty list, the list of domains, each
    up to four times."""
    tools = {tool.name: tool for tool in await server.list_tools()}
    described = {
        name: " ".join((tools[f"faostat_{name}"].description or "").split())
        for name in ("list_bulk_datasets", "list_bulk_downloads")
    }
    assert "list_bulk_downloads" in described["list_bulk_datasets"]
    assert "list_bulk_datasets" in described["list_bulk_downloads"]
    assert "eight requests at most" in described["list_bulk_downloads"]
    assert "refuses with 401 or 403" in described["list_bulk_downloads"]
    assert "NotFoundError" in described["list_bulk_downloads"]
    assert all(len(text) < 1000 for text in described.values())


def test_list_bulk_downloads_route_is_a_get(replay_fixture: ReplayFixture) -> None:
    replay_fixture(FILES, "QCL")
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as http:
        answered = http.get("/faostat/list_bulk_downloads", params={"domain_code": "QCL"})
    assert answered.status_code == 200
    names = [row["file_name"] for row in answered.json()["data"]]
    assert names == [file.file_name for file in recorded_files()]


def test_download_dataset_mddw(
    replay_fixture: ReplayFixture, respx_mock: respx.MockRouter, tmp_path: Path
) -> None:
    catalogue = replay_fixture(CATALOGUE, "all")
    fixture = recorded(DOWNLOAD, "MDDW")
    route = replay_fixture(DOWNLOAD, "MDDW")
    mddw = recorded_dataset("MDDW")
    dest = tmp_path / "MDDW.zip"
    before = datetime.now(UTC)
    result = download_dataset("MDDW", dest=dest)
    after = datetime.now(UTC)
    assert sent_urls(catalogue) == [api.datasets_e.URL]
    assert sent_urls(route) == [mddw.file_location] == [fixture.request.url]
    assert sent_without_the_account(respx_mock), "the token never goes to the bulk host"
    downloaded = result.data
    assert isinstance(downloaded, Downloaded)
    assert downloaded.path == dest
    assert dest.read_bytes() == fixture.response.content, "the recorded ZIP, byte for byte"
    assert downloaded.bytes == len(fixture.response.content)
    headers = dict(fixture.response.headers)
    assert downloaded.content_type == headers["content-type"]
    assert downloaded.etag == headers["etag"]
    assert downloaded.last_modified == headers["last-modified"]
    assert_time_between(downloaded.retrieved_at, before, after)
    assert list(tmp_path.iterdir()) == [dest], "no partial file left behind"
    meta = result.meta
    assert meta.source == SOURCE
    assert meta.endpoint == "All_Data_(Normalized).csv"
    printed = json.loads(recorded(CATALOGUE, "all").response.body)["Datasets"]["Dataset"]
    assert meta.vintage == next(
        row["DateUpdate"] for row in printed if row["DatasetCode"] == "MDDW"
    )
    assert meta.published_at == mddw.date_update
    assert meta.published_at.tzinfo is None, "a time printed without a zone"
    assert meta.published_at_naive is True
    assert meta.request == {"dataset_code": "MDDW", "url": mddw.file_location}
    assert meta.total is None
    assert_time_between(meta.retrieved_at, before, after)
    rows = list(parse_bulk_csv(dest))
    assert rows, "the downloaded ZIP reads"
    assert rows == list(parse_bulk_csv(Path(__file__).parent / "fixtures/files/bulk-csv/MDDW.zip"))


def test_download_dataset_dates_its_answer_by_the_older_of_its_two_reads(
    replay_fixture: ReplayFixture, tmp_path: Path
) -> None:
    """``meta.retrieved_at`` is the time of the older read, here the kept catalogue.

    ``list_bulk_datasets`` keeps the catalogue in the client's cache first, so the ZIP that
    ``download_dataset`` streams after it is the newer read, and the envelope, whose
    vintage the catalogue gives, states the kept catalogue's time (conventions §4).
    """
    catalogue = replay_fixture(CATALOGUE, "all")
    replay_fixture(DOWNLOAD, "MDDW")
    kept = list_bulk_datasets()
    between = datetime.now(UTC)
    result = download_dataset("MDDW", dest=tmp_path / "MDDW.zip")
    assert catalogue.call_count == 1, "the catalogue is read from the kept answer"
    assert_time_between(result.data.retrieved_at, between, datetime.now(UTC))
    assert result.meta.retrieved_at == kept.meta.retrieved_at, "the older read's time"
    assert result.meta.retrieved_at <= between, "older than the download"


def test_download_dataset_refuses_a_domain_the_catalogue_lacks(
    replay_fixture: ReplayFixture, tmp_path: Path
) -> None:
    replay_fixture(CATALOGUE, "all")
    route = replay_fixture(DOWNLOAD, "MDDW")
    with pytest.raises(NotFoundError) as raised:
        download_dataset("mddw", dest=tmp_path / "MDDW.zip")
    assert route.call_count == 0, "no file requested"
    assert str(raised.value) == (
        "FAOSTAT's bulk catalogue lists no dataset 'mddw'. The catalogue was requested and no "
        "file was. Did you mean MDDW? list_bulk_datasets lists them."
    )
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("where", ["directory", "missing"])
def test_download_dataset_refuses_a_dest_it_cannot_write(
    respx_mock: respx.MockRouter, tmp_path: Path, where: str
) -> None:
    dest = tmp_path if where == "directory" else tmp_path / "missing" / "MDDW.zip"
    with pytest.raises(InvalidRequestError, match=rf"^dest.*\. {NOTHING_SENT}$"):
        download_dataset("MDDW", dest=dest)
    assert not respx_mock.calls, "refused before any request"


def test_download_dataset_takes_its_dest_by_keyword(tmp_path: Path) -> None:
    """The dataset's code identifies the file; ``dest`` is the package's own argument."""
    with pytest.raises(TypeError):
        download_dataset("MDDW", tmp_path / "MDDW.zip")  # type: ignore[call-arg]


def test_download_dataset_takes_the_catalogues_dataset_code() -> None:
    parameters = inspect.signature(tasks.download_dataset).parameters
    assert list(parameters) == ["dataset_code", "dest"]
    assert parameters["dest"].kind is inspect.Parameter.KEYWORD_ONLY


@pytest.mark.anyio
async def test_download_dataset_is_served_by_no_adapter() -> None:
    """A bulk task: no tool, no route (sdk-core ADR-0040, decision 4); the catalogue has both."""
    assert {"download_dataset"} == tasks.BULK_TASKS
    assert "download_dataset" in tasks.__all__
    tools = {tool.name for tool in await server.list_tools()}
    assert "faostat_download_dataset" not in tools
    assert "faostat_list_bulk_datasets" in tools
    paths = {getattr(route, "path", None) for route in router.routes}
    assert "/faostat/download_dataset" not in paths
    assert "/faostat/list_bulk_datasets" in paths
