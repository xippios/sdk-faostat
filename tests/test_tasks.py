"""Tests of what holds for several tasks at once, on their signatures, tools and refusals.

The replay tests on recorded fixtures, at least one per task (conventions §10), stand in a
module per family of tasks, which ``docs/layout.md`` lists: ``/add-endpoint`` and
``/record-fixture`` add them. Nothing here replays an answer but the login of ``logged_in``:
a refusal is tested before anything is sent, and the rest reads the tasks, their caps, the
models and the tools that the package's server lists.
"""

import importlib.util
import inspect
import re
from pathlib import Path
from typing import Any

import pytest
import respx
from xippios.core import InvalidRequestError, NamedBy, tool_name

from xippios.faostat import tasks
from xippios.faostat._client import SOURCE
from xippios.faostat.mcp import server
from xippios.faostat.models import BulkRecord, DataRecord

pytestmark = pytest.mark.usefixtures("logged_in")

TOOLS = (
    "count_data",
    "get_data",
    "get_metadata",
    "get_series",
    "list_bulk_datasets",
    "list_bulk_downloads",
    "list_codes",
    "list_definition_types",
    "list_definitions",
    "list_dimensions",
    "list_domains",
)
"""The tasks that the MCP server serves, ``list_codes`` the one that lists codes."""
PACKAGE_DIR = Path(tasks.__file__).parent
"""The package's folder, ``src/xippios/faostat/``, which the wheel holds whole."""
PACKAGED_TABLE = re.compile(
    r"reference/|PackagedList|PackagedCodes|packaged tables?\b|refresh_reference|"
    r"\bparams\.|\blist_(?:areas|elements|items)\b"
)
"""What names a packaged code table, its folder, core's readers of one or its three tasks."""
NOTHING_SENT = "Nothing was sent."
"""The sentence of every refusal before a request (conventions §5)."""


def named_by(model: type[DataRecord] | type[BulkRecord], field: str) -> object:
    """What the one ``NamedBy`` of ``model``'s ``field`` names its codes by."""
    (mark,) = [mark for mark in model.model_fields[field].metadata if isinstance(mark, NamedBy)]
    return mark.by


@pytest.mark.anyio
async def test_list_codes_takes_the_place_of_the_three_tasks_of_the_packaged_tables() -> None:
    """The tools, ``list_codes`` for the codes of any dataset, where ``list_areas``,
    ``list_elements`` and ``list_items`` read the packaged tables of five (ADR-0001)."""
    tools = {tool.name: tool for tool in await server.list_tools()}
    assert set(tools) == {f"faostat_{name}" for name in TOOLS}
    assert all(len(tool.description or "") < 1000 for tool in tools.values())
    assert set(tasks.__all__) == {*TOOLS, *tasks.BULK_TASKS}
    assert set(tasks.MCP_CAPS) <= set(TOOLS), "a cap for each served tool alone"


@pytest.mark.anyio
async def test_no_task_and_no_tool_stands_over_the_update_history() -> None:
    """FAOSTAT refuses the history of the datasets it was asked for, so ``api.get_updates`` has
    no caller in ``tasks.py`` (https://github.com/xippios/sdk-faostat/issues/39)."""
    assert "get_updates" not in Path(tasks.__file__).read_text(encoding="utf-8")
    tools = [tool.name for tool in await server.list_tools()]
    assert [name for name in (*tasks.__all__, *tools) if "update" in name] == []


def test_no_file_of_the_package_names_a_packaged_table() -> None:
    """The package ships no code list, so the wheel holds none (ADR-0001)."""
    assert not (PACKAGE_DIR / "reference").exists()
    assert importlib.util.find_spec("xippios.faostat.params") is None
    assert sorted(PACKAGE_DIR.rglob("*.json")) == [], "no data file in the package"
    named = [
        path.relative_to(PACKAGE_DIR).as_posix()
        for path in sorted(PACKAGE_DIR.rglob("*.py"))
        if PACKAGED_TABLE.search(path.read_text(encoding="utf-8"))
    ]
    assert named == []


@pytest.mark.parametrize("module", ["errors", "enums"])
def test_the_package_keeps_no_empty_stub_of_the_scaffold(module: str) -> None:
    """A stub that the package never filled says nothing, and the update leaves it deleted."""
    assert importlib.util.find_spec(f"xippios.faostat.{module}") is None


CODED_TASKS = (
    "count_data",
    "get_data",
    "get_metadata",
    "get_series",
    "list_bulk_downloads",
    "list_dimensions",
)
"""The tasks of one dataset, which send FAOSTAT's path parameter ``domain_code``, under
upstream's name. The two tasks of the definitions take it too, as an optional filter."""


@pytest.mark.parametrize("name", CODED_TASKS)
def test_a_task_takes_the_domain_by_upstreams_name_first_and_positional(name: str) -> None:
    """What identifies the record is positional; every other argument is keyword-only."""
    parameters = list(inspect.signature(getattr(tasks, name)).parameters.values())
    assert (parameters[0].name, parameters[0].kind) == (
        "domain_code",
        inspect.Parameter.POSITIONAL_OR_KEYWORD,
    )
    assert all(p.kind is inspect.Parameter.KEYWORD_ONLY for p in parameters[1:]), name


NO_SEGMENT = ["", ".", ".."]
"""Texts that name no path segment: an empty one leaves ``//``, and a URL resolves the dot
segments away, so the request would ask for another path than the operation's."""


@pytest.mark.parametrize("value", NO_SEGMENT)
@pytest.mark.parametrize("name", ["get_data", "get_series", "count_data"])
def test_a_data_task_refuses_a_dataset_that_names_no_segment(
    respx_mock: respx.MockRouter, name: str, value: str
) -> None:
    """As ``list_codes`` and ``list_dimensions`` refuse it, before any request
    (https://github.com/xippios/sdk-faostat/issues/108)."""
    with pytest.raises(InvalidRequestError) as raised:
        getattr(tasks, name)(value, area="231")
    assert str(raised.value) == (
        f"domain_code={value!r} names no dataset: give the code of one, as list_domains lists "
        f"them (over MCP, the tool faostat_list_domains), e.g. 'QCL' or 'FS'. {NOTHING_SENT}"
    )
    assert not respx_mock.calls


REFUSED_BEFORE_SENDING: dict[str, tuple[str, tuple[Any, ...], dict[str, Any]]] = {
    "a domain_code of no segment": ("get_data", ("",), {"area": "231"}),
    "a count's domain_code of no segment": ("count_data", (".",), {"area": "231"}),
    "a series' domain_code of no segment": ("get_series", ("..",), {"area": "231"}),
    "a structure's domain_code of no segment": ("list_dimensions", ("",), {}),
    "a code list's domain_code of no segment": ("list_codes", ("", "area"), {}),
    "a file list's domain_code of no segment": ("list_bulk_downloads", ("..",), {}),
    "a file list's language of none": ("list_bulk_downloads", ("QCL",), {"lang": "de"}),
    "a metadata's domain_code of no segment": ("get_metadata", ("",), {}),
    "a metadata's language of none": ("get_metadata", ("QCL",), {"lang": "de"}),
    "a type list's domain_code of no segment": ("list_definition_types", (), {"domain_code": ""}),
    "a type list's language of none": ("list_definition_types", (), {"lang": "de"}),
    "a definition's type of no segment": ("list_definitions", ("..",), {}),
    "a definition's domain_code of no segment": (
        "list_definitions",
        ("unit",),
        {"domain_code": "."},
    ),
    "a definition's language of none": ("list_definitions", ("unit",), {"lang": "de"}),
    "a dimension_id of no segment": ("list_codes", ("QCL", "."), {}),
    "a filter without an id": ("get_data", ("PP",), {"area": "231", "filters": {"": "7001"}}),
    "a filter of count_data's option": (
        "count_data",
        ("QCL",),
        {"item": "15", "filters": {"no_records": "true"}},
    ),
    "a filter of get_data's argument": ("get_data", ("QCL",), {"filters": {"area": "231"}}),
    "a count's filter of get_data's paging": (
        "count_data",
        ("QCL",),
        {"item": "15", "filters": {"page_size": "5"}},
    ),
    "a series' filter by its years": (
        "get_series",
        ("FS",),
        {"area": "2", "filters": {"year3": "20013"}, "since": 2001, "until": 2001},
    ),
    "a series' year alone": ("get_series", ("QCL",), {"area": "231", "since": 2001}),
    "a query without a filter": ("get_data", ("QCL",), {}),
    "a page without its size": ("get_data", ("QCL",), {"area": "231", "page_number": 2}),
    "a page below the first": (
        "get_data",
        ("QCL",),
        {"area": "231", "page_size": 2, "page_number": 0},
    ),
    "a language of none": ("list_domains", (), {"lang": "de"}),
    "a section of none": ("list_domains", (), {"section": "search"}),
}
"""A call of each refusal that a tool can return before it sends anything, by what it refuses."""


@pytest.mark.parametrize(
    ("name", "args", "kwargs"),
    list(REFUSED_BEFORE_SENDING.values()),
    ids=list(REFUSED_BEFORE_SENDING),
)
def test_a_refusal_that_names_a_task_names_its_tool_too(
    respx_mock: respx.MockRouter, name: str, args: tuple[Any, ...], kwargs: dict[str, Any]
) -> None:
    """Conventions §8: an error that a tool can return and that names another task names that
    task's MCP tool too, as ``list_dimensions`` and ``faostat_list_dimensions``. A task of
    ``BULK_TASKS`` has no tool, and no refusal before sending names one."""
    with pytest.raises(InvalidRequestError) as raised:
        getattr(tasks, name)(*args, **kwargs)
    message = str(raised.value)
    assert message.endswith(NOTHING_SENT), message
    for task in tasks.__all__:
        if re.search(rf"\b{task}\b", message):
            assert task not in tasks.BULK_TASKS, message
            assert f"the tool {tool_name(SOURCE, task)}" in message, (task, message)
    assert not respx_mock.calls


PAGED_TOOLS = (
    "get_metadata",
    "list_bulk_datasets",
    "list_bulk_downloads",
    "list_codes",
    "list_definition_types",
    "list_definitions",
    "list_dimensions",
    "list_domains",
)
"""The tools whose next page runs the task again on a cached answer."""


@pytest.mark.anyio
async def test_a_tool_takes_offset_where_its_next_page_sends_nothing_new() -> None:
    schemas = {tool.name: tool.input_schema for tool in await server.list_tools()}
    takes = {name for name, schema in schemas.items() if "offset" in schema["properties"]}
    assert takes == {f"faostat_{name}" for name in PAGED_TOOLS}
    assert "offset" not in schemas["faostat_get_data"]["properties"], "FAOSTAT's paging"
    assert all(tasks.MCP_CAPS[name].paged for name in PAGED_TOOLS)
    for name in CODED_TASKS:
        assert "domain_code" in schemas[f"faostat_{name}"]["properties"], name
        assert "domain" not in schemas[f"faostat_{name}"]["properties"], name


@pytest.mark.parametrize("name", ["get_data", "get_series"])
@pytest.mark.anyio
async def test_the_description_states_the_most_a_call_sends_with_a_renewed_login(
    name: str,
) -> None:
    """The description the package's server lists for the tool, as an endpoint shows it."""
    tools = {tool.name: tool for tool in await server.list_tools()}
    described = tools[f"faostat_{name}"].description
    assert described is not None
    assert "refuses with 401 or 403" in " ".join(described.split())
    assert len(described) < 1000


def test_a_row_names_its_area_code_by_the_area_beside_it() -> None:
    """The record's own label names its code (conventions §4); the answer's names stay empty."""
    assert named_by(DataRecord, "area_code") == "area"
    assert named_by(BulkRecord, "area_code") == "area"
    assert named_by(BulkRecord, "area_code_m49") == "area"
