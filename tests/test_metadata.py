"""Replay tests of ``get_metadata``, a dataset's metadata.

The fixtures under ``tests/fixtures/get_metadata/`` were recorded on 2026-12-25 through the
package's client, with the FAO account's token, each request without a query: the metadata of
QCL in English (``QCL``) and in French (``QCL_fr``), that of FS in English (``FS``), and the
empty list of a dataset that FAOSTAT does not have (``XXX_unknown_domain``). The list of domains
is ``tests/fixtures/get_groupsanddomains/all.json``. Every expected entry is read from the
recordings, never pinned beside them. Two inputs are not recorded, and their tests say so: the
one entry with a key that FAOSTAT was not seen to print, which its test builds, and the empty
list served at QCL's path, for a listed dataset without metadata.
"""

import dataclasses
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from xippios.core import NamedBy, NotFoundError
from xippios.core.mcp import ToolSet, build_server
from xippios.core.testing import (
    ReplayFixture,
    assert_time_between,
    load_fixture,
    mcp_call,
    sent_urls,
)

from xippios.faostat import get_metadata, tasks
from xippios.faostat._client import BASE_URL, SOURCE
from xippios.faostat.http import router
from xippios.faostat.mcp import server
from xippios.faostat.models import Lang, MetadataEntry

pytestmark = pytest.mark.usefixtures("logged_in")

FIXTURES = Path(__file__).parent / "fixtures"
METADATA = "get_metadata"
DOMAINS = "get_groupsanddomains"
NOTHING_SENT = "Nothing was sent."
"""The sentence of every refusal before a request (conventions §5)."""


def printed(case: str) -> list[dict[str, Any]]:
    """The recorded entries as FAOSTAT printed them."""
    rows = json.loads(load_fixture(FIXTURES / METADATA / f"{case}.json").response.body)["data"]
    assert isinstance(rows, list)
    return rows


def served(case: str) -> list[dict[str, Any]]:
    """The recorded entries as the adapters serve them, a text that is not there as null."""
    return [
        {**row, "metadata_text": row.get("metadata_text"), "columns": {}} for row in printed(case)
    ]


@pytest.mark.parametrize(
    ("domain", "lang", "case"),
    [("QCL", Lang.EN, "QCL"), ("FS", Lang.EN, "FS"), ("QCL", Lang.FR, "QCL_fr")],
    ids=["QCL", "FS", "QCL_fr"],
)
def test_get_metadata_answers_every_entry_as_printed(
    replay_fixture: ReplayFixture, domain: str, lang: Lang, case: str
) -> None:
    """Every key is a field under FAOSTAT's own name, its text as printed, the HTML in it
    included, and an entry that FAOSTAT prints without a text has ``None``."""
    route = replay_fixture(METADATA, case)
    before = datetime.now(UTC)
    result = get_metadata(domain, lang=lang)
    after = datetime.now(UTC)
    assert sent_urls(route) == [f"{BASE_URL}/{lang}/metadata/{domain}"], "datasource left out"
    rows = printed(case)
    assert rows
    assert all(isinstance(entry, MetadataEntry) for entry in result.data)
    read = [entry.model_dump(exclude={"columns"}, exclude_none=True) for entry in result.data]
    assert read == rows
    assert all(entry.columns == {} for entry in result.data)
    without = [entry.metadata_code for entry in result.data if entry.metadata_text is None]
    assert without == [row["metadata_code"] for row in rows if "metadata_text" not in row]
    assert without, "FAOSTAT prints an entry without a text"
    meta = result.meta
    assert meta.source == SOURCE
    assert meta.endpoint == "get_metadata"
    assert_time_between(meta.retrieved_at, before, after)
    assert meta.vintage is None, "the metadata's own dates are entries, no release of the data"
    assert meta.published_at is None
    assert meta.total is None
    assert meta.names == {}, "each code's label stands beside it"
    assert meta.request == {"lang": lang.value, "domain_code": domain}
    get_metadata(domain, lang=lang)
    assert route.call_count == 1, "the second call is a cache hit"


def test_get_metadata_in_french_translates_the_labels_and_keeps_the_keys(
    replay_fixture: ReplayFixture,
) -> None:
    """The French entries have the keys, the codes and the order of the English ones, where a
    French data row prints translated headers, so each field is read in either language."""
    english, french = printed("QCL"), printed("QCL_fr")
    assert [list(row) for row in french] == [list(row) for row in english]
    same = ("domain_code", "metadata_group_code", "metadata_code", "ord")
    assert [[row[key] for key in same] for row in french] == [
        [row[key] for key in same] for row in english
    ]
    replay_fixture(METADATA, "QCL_fr")
    entries = {entry.metadata_code: entry for entry in get_metadata("QCL", lang=Lang.FR).data}
    source = entries["2.2"]
    assert source.metadata_group_label == "Informations sur la source des données"
    assert source.metadata_label == "Source des données"
    labelled = {row["metadata_code"]: row["metadata_label"] for row in english}
    assert labelled["2.2"] == "Data source"


def test_a_key_that_no_field_names_stays_in_columns() -> None:
    """The entry is an input of the test, not an answer from FAOSTAT."""
    row = {**printed("QCL")[0], "another_key": "its text"}
    entry = MetadataEntry.model_validate(row)
    assert entry.columns == {"another_key": "its text"}


def test_a_metadata_code_is_named_by_the_label_beside_it() -> None:
    """The record's own label names its code (conventions §4)."""
    marked = {
        name: mark.by
        for name, field in MetadataEntry.model_fields.items()
        for mark in field.metadata
        if isinstance(mark, NamedBy)
    }
    assert marked == {
        "metadata_group_code": "metadata_group_label",
        "metadata_code": "metadata_label",
    }


def test_get_metadata_refuses_an_unknown_dataset_by_the_list_of_domains(
    replay_fixture: ReplayFixture,
) -> None:
    """FAOSTAT answers it with an empty list, no error, and the task refuses it as
    ``list_bulk_downloads`` refuses a dataset that the list of domains lacks: two requests."""
    metadata = replay_fixture(METADATA, "XXX_unknown_domain")
    domains = replay_fixture(DOMAINS, "all")
    with pytest.raises(NotFoundError) as raised:
        get_metadata("XXX")
    assert (metadata.call_count, domains.call_count) == (1, 1)
    message = str(raised.value)
    assert message.startswith(
        "FAOSTAT has no dataset 'XXX': it answered GET /api/v1/en/metadata/XXX with an empty "
        "list, and its list of domains, read next, lists no such dataset."
    )
    assert "list_domains lists the datasets (over MCP, the tool faostat_list_domains)" in message
    assert NOTHING_SENT not in message


def test_get_metadata_answers_a_listed_dataset_without_metadata_with_the_empty_list(
    replay_fixture: ReplayFixture,
) -> None:
    """NOT RECORDED: the recorded empty list of an unknown dataset, served at QCL's path, for a
    dataset of the list of domains that has no metadata (conventions §10, kind 3). A list
    without a row is its answer (sdk-core ADR-0061, decision 6), and the dataset is not called
    unknown."""
    metadata = replay_fixture(METADATA, "XXX_unknown_domain", url=f"{BASE_URL}/en/metadata/QCL")
    domains = replay_fixture(DOMAINS, "all")
    result = get_metadata("QCL")
    assert result.data == []
    assert result.meta.request == {"lang": "en", "domain_code": "QCL"}
    assert (metadata.call_count, domains.call_count) == (1, 1)


# The tool and the route


@pytest.mark.anyio
async def test_the_description_tells_the_metadata_from_the_domains_and_the_definitions() -> None:
    """It names the neighbours' tasks and states the most that a call sends (conventions §8):
    the metadata and, after an empty list, the list of domains, each up to four times."""
    tools = {tool.name: tool for tool in await server.list_tools()}
    described = " ".join((tools["faostat_get_metadata"].description or "").split())
    assert "list_domains" in described
    assert "list_definitions" in described
    assert "eight requests at most" in described
    assert "refuses with 401 or 403" in described
    assert "NotFoundError" in described
    assert len(described) < 1000


@pytest.mark.anyio
async def test_get_metadata_tool_serves_the_entries_whole(replay_fixture: ReplayFixture) -> None:
    replay_fixture(METADATA, "QCL")
    payload = await mcp_call(server, "faostat_get_metadata", {"domain_code": "QCL"})
    assert payload["data"] == served("QCL")
    assert payload["meta"]["endpoint"] == "get_metadata"
    assert payload["meta"]["request"] == {"lang": "en", "domain_code": "QCL"}
    assert "note" not in payload, "uncut"


@pytest.mark.anyio
async def test_get_metadata_tool_continues_a_cut_answer_without_a_request(
    replay_fixture: ReplayFixture,
) -> None:
    """Through a server built as ``mcp.py`` builds it, its entries cut to 40: the note names the
    next ``offset`` and no filter, since the tool has none, and the next page reads the kept
    answer."""
    route = replay_fixture(METADATA, "QCL")
    caps = {"get_metadata": dataclasses.replace(tasks.MCP_CAPS["get_metadata"], max_rows=40)}
    narrow = build_server(ToolSet(SOURCE, [tasks.get_metadata], caps=caps))
    first = await mcp_call(narrow, "faostat_get_metadata", {"domain_code": "QCL"})
    assert first["note"].endswith("; continue with offset=40")
    assert "search" not in first["note"]
    rest = await mcp_call(narrow, "faostat_get_metadata", {"domain_code": "QCL", "offset": 40})
    assert [*first["data"], *rest["data"]] == served("QCL")
    assert route.call_count == 1


def test_get_metadata_route_is_a_get(replay_fixture: ReplayFixture) -> None:
    replay_fixture(METADATA, "FS")
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as http:
        answered = http.get("/faostat/get_metadata", params={"domain_code": "FS"})
    assert answered.status_code == 200
    assert answered.json()["data"] == served("FS")
