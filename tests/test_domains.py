"""Replay tests of ``list_domains``, the domains and subgroups with their release dates.

They read ``tests/fixtures/get_groupsanddomains/all.json`` (78 rows), recorded on 2026-10-29
through the package's client with the FAO account's token, and take the expected values from
it. The list by ``section`` and ``lang`` is ``tests/test_filters.py``'s.
"""

import json
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from xippios.core import matches
from xippios.core.testing import (
    Fixture,
    ReplayFixture,
    assert_time_between,
    load_fixture,
    mcp_call,
    sent_query,
)

from xippios.faostat import list_domains
from xippios.faostat._client import SOURCE
from xippios.faostat.mcp import server
from xippios.faostat.models import Domain, GroupsAndDomainsResponse

pytestmark = pytest.mark.usefixtures("logged_in")

FIXTURES = Path(__file__).parent / "fixtures"
DOMAINS = "get_groupsanddomains"


def recorded(endpoint: str, case: str) -> Fixture:
    return load_fixture(FIXTURES / endpoint / f"{case}.json")


def recorded_domains() -> list[Domain]:
    return GroupsAndDomainsResponse.model_validate_json(recorded(DOMAINS, "all").response.body).data


def test_list_domains(replay_fixture: ReplayFixture) -> None:
    route = replay_fixture(DOMAINS, "all")
    before = datetime.now(UTC)
    result = list_domains()
    after = datetime.now(UTC)
    assert sent_query(route) == {}
    assert result.data == recorded_domains()
    assert len(result.data) == len(json.loads(recorded(DOMAINS, "all").response.body)["data"])
    qcl = next(row for row in result.data if row.domain_code == "QCL")
    assert qcl.domain_name == "Crops and livestock products"
    assert qcl.focal_point is not None
    subgroups = [row for row in result.data if row.subgroup_flag == "1"]
    assert subgroups, "the recorded list holds subgroups"
    assert all(row.date_update is None and row.domain_level == 1 for row in subgroups)
    meta = result.meta
    assert meta.source == SOURCE
    assert meta.endpoint == "get_groupsanddomains"
    assert_time_between(meta.retrieved_at, before, after)
    assert meta.vintage is None
    assert meta.published_at is None
    assert meta.total is None
    assert meta.request == {"lang": "en"}


def test_a_domain_reads_its_date_update_as_a_date() -> None:
    printed = json.loads(recorded(DOMAINS, "all").response.body)["data"]
    for domain, row in zip(recorded_domains(), printed, strict=True):
        if row.get("date_update") is None:
            assert domain.date_update is None
            continue
        assert isinstance(domain.date_update, date)
        assert domain.date_update.isoformat() == row["date_update"], "no text beside it"


@pytest.mark.parametrize("search", ["QCL", "crops", "PRICES", "land use"])
def test_list_domains_search(replay_fixture: ReplayFixture, search: str) -> None:
    replay_fixture(DOMAINS, "all")
    result = list_domains(search=search)
    expected = [
        row
        for row in recorded_domains()
        if matches(search, row.domain_code, row.domain_name, row.group_name)
    ]
    assert result.data == expected
    assert result.data, f"the recorded list has a row for {search!r}"
    assert result.meta.request == {"lang": "en", "search": search}


def test_list_domains_search_matches_code_name_and_group(replay_fixture: ReplayFixture) -> None:
    replay_fixture(DOMAINS, "all")
    assert [row.domain_code for row in list_domains(search="qcl").data] == ["QCL"]
    crops = {row.domain_code for row in list_domains(search="crops and livestock").data}
    assert {"QCL", "TCL"} <= crops, "production and trade both name it"
    prices = list_domains(search="prices").data
    assert "PP" in {row.domain_code for row in prices}
    assert list_domains(search="no such domain anywhere").data == []


@pytest.mark.anyio
async def test_list_domains_tool_end_to_end(replay_fixture: ReplayFixture) -> None:
    replay_fixture(DOMAINS, "all")
    payload = await mcp_call(server, "faostat_list_domains", {"search": "QCL"})
    assert [row["domain_code"] for row in payload["data"]] == ["QCL"]
    assert payload["data"][0]["focal_point"] is not None
    assert payload["meta"]["endpoint"] == "get_groupsanddomains"
    assert payload["meta"]["request"] == {"lang": "en", "search": "QCL"}
