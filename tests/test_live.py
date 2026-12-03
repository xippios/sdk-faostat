"""Live smoke tests, one per task, skipped unless XIPPIOS_LIVE_TESTS=1 (conventions §10).

``/add-endpoint`` adds them.

They need the FAO account: ``FAOSTAT_USERNAME`` and ``FAOSTAT_PASSWORD`` in the
environment (``live.yml`` passes the org secrets to its ``pytest -m live`` step only).
Five tests come first, so that they run first: ``get_series`` on FS by the codes of its
``year3`` list, Afghanistan's (area 2) item 21010 for the middle year 2001, which sends FS's
structure, its ``year3`` list and the data, three requests, the structure and the list kept
for a day for the tests that read them later; ``get_data`` on PP by its ``month`` in
French, January's wheat price in the United States of America in 2020, one request;
``list_domains`` with ``section=compare``, one request; and ``get_data`` on FS with two
element codes, the second the code that FS's rows print, refused after FS's element list,
one request, the structure read from the cache, and no data request; and ``count_data`` on
QCL, the United States' wheat production in every year, which reads QCL's structure, kept
for ``get_series``'s test, and sends the count, two requests, one of them new to the run.
``get_data`` has one per domain whose tables the package ships (``params.DOMAINS``): QCL,
TCL, FBS, PP and RL, each on the smallest slice with codes every one of them has, the
United States of America (area 231) in 2020, cut to its first five rows with
``page_size=5`` and ``page_number=1``. ``get_series`` has one, on the replay tests'
slice: wheat production in the United States of America, 2015 to 2021, QCL's
``area`` 231, ``item`` 15 and ``element`` 2510, which reads QCL's structure first, from
the cache that the count filled, one request. ``list_domains`` has one, and the three
code-list tasks one each per domain, answered from the packaged tables without a request.
``list_dimensions`` has one, FS's structure, and ``list_codes`` one, FS's ``year3`` codes,
which the client's cache keeps for a day from the first test. The other look-ups
of the release dates, ``get_series``'s among them, and ``list_domains`` answer from the
client's cache, which lives for the run, and each ``get_data`` test's check that every
column the answer prints is named or kept in ``columns`` reads its data request from the
cache as well. The bulk tasks have one each, without the account:
``list_bulk_datasets``'s fetches the catalogue, and ``download_dataset``'s downloads
MDDW's ZIP, the smallest dataset's, to a temporary file and reads its table with
``parse_bulk_csv`` and its code lists with ``parse_bulk_codes``, the live parser test of the
file kind ``bulk-csv`` (sdk-core ADR-0020, decision 6), its look-up in the catalogue a cache
hit, and a guard fails either test if a request goes through the account's login.

Core's nightly comparison, collected by the star import below, compares each of the fifteen
packaged tables, all declared in ``LIVE_LISTS``, with the list ``getCodeList`` serves now,
one request each under the account (sdk-core ADR-0055). Core's testing plugin prints the
run's requests as ``requests sent by the live run: <n>``, the count that ``live.yml``'s log
holds. The tests assert shape and release metadata, never values, which FAOSTAT revises.
A test that checks an answer's time reads the answer's reads back from the client's
cache, which sends nothing while the run lasts less than the cache keeps an answer, and
holds the time to the oldest of them (conventions §4).
"""

import csv
import io
import re
import zipfile
from collections.abc import Awaitable, Callable
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx
import pytest
from xippios.core import InvalidRequestError, PackagedCodes, UnknownCode
from xippios.core.testing.live import *  # noqa: F403

from xippios.faostat import api, params, tasks
from xippios.faostat._client import auth
from xippios.faostat.models import (
    BulkCode,
    BulkDataset,
    BulkRecord,
    CodeItem,
    DataRecord,
    Dimension,
    Domain,
    Lang,
    Section,
)
from xippios.faostat.parse import parse_bulk_codes, parse_bulk_csv
from xippios.faostat.parse.bulk_csv import MEMBER_SUFFIX

pytestmark = [pytest.mark.live, pytest.mark.anyio]


def _live_codes(dimension: str, domain: str) -> Callable[[], Awaitable[list[CodeItem]]]:
    """The fetch of ``codes/<dimension>/<domain>`` as ``getCodeList`` serves it now."""

    async def fetch() -> list[CodeItem]:
        answer = await api.get_code_list.get_code_list(tasks.LANG, dimension, domain)
        return answer.payload.data

    return fetch


LIVE_LISTS: dict[str, tuple[PackagedCodes, Callable[[], Awaitable[list[CodeItem]]]]] = {
    params.table_name(dimension, domain): (
        params.table(params.table_name(dimension, domain)),
        _live_codes(dimension, domain),
    )
    for domain in params.DOMAINS
    for dimension in params.DIMENSIONS
}
"""The fifteen packaged tables, each compared with upstream's list each night (ADR-0055)."""
NO_LIVE_LIST: dict[str, str] = {}
"""No packaged table is left out of the nightly comparison."""

DOMAINS = ("QCL", "TCL", "FBS", "PP", "RL")
"""The domains whose tables ship: production, trade, food balances, prices, land use."""
SLICE: dict[str, Any] = {"area": "231", "year": 2020, "page_size": 5, "page_number": 1}
"""The smallest slice with codes every domain has: one area, one year, five rows."""
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
"""``meta.vintage``, ``date_update`` as ``groupsanddomains`` prints it, e.g. ``2025-12-31``."""
HEADERS = {
    field.validation_alias for field in DataRecord.model_fields.values() if field.validation_alias
}
"""The columns ``DataRecord`` reads, under the headers upstream prints."""


OPTIONS: dict[str, Any] = {
    "show_codes": True,
    "show_unit": True,
    "show_flags": True,
    "show_notes": True,
    "null_values": False,
    "output_type": "objects",
}
"""The output options that ``get_data`` sends, for reading its data answer back from the cache."""


def assert_dated_by_its_reads(retrieved_at: datetime, *reads: datetime) -> None:
    """An answer's time is the oldest of its reads' times (conventions §4).

    Each read is the answer that the client's cache gives back after the call, the time it
    was stored, so the test sends nothing more; the cache lives for the run, so a read that an
    earlier test kept dates a later answer, whatever the order of the run.
    """
    assert retrieved_at == min(reads), f"{retrieved_at} is not the oldest of {sorted(reads)}"


async def test_get_series_fs_by_its_year3_codes() -> None:
    """FS's periods by the codes of its ``year3`` list: the middle year 2001 alone sends the
    list's code for it, and fewer periods come than the whole series of the slice."""
    result = await tasks.get_series_async("FS", area="2", item="21010", since=2001, until=2001)
    rows = result.data
    assert 0 < len(rows) < 24, "the period around 2001, not every period"
    assert all(isinstance(row, DataRecord) for row in rows)
    assert {(row.domain_code, row.area_code, row.item_code) for row in rows} == {
        ("FS", "2", "21010")
    }
    assert set(result.meta.request["filters"]) == {"year3"}
    assert "year" not in result.meta.request
    assert (result.meta.request["since"], result.meta.request["until"]) == (2001, 2001)


async def test_get_data_by_month_in_french() -> None:
    """PP's January by its dimension's id, in French: every header read under its field."""
    result = await tasks.get_data_async(
        "PP", area="231", item="15", year=2020, filters={"month": "7001"}, lang=Lang.FR
    )
    rows = result.data
    assert 0 < len(rows) <= 5, "January's prices of one item in one year"
    assert {(row.area_code, row.item_code, row.months_code) for row in rows} == {
        ("231", "15", "7001")
    }
    assert all(row.area and row.element and row.unit for row in rows)
    assert all(row.columns == {} for row in rows), "no French header left unread"
    assert result.meta.request["lang"] == "fr"


async def test_list_domains_by_section() -> None:
    """``compare`` leaves out the subgroups and some datasets of the whole list."""
    compared = await tasks.list_domains_async(section=Section.COMPARE)
    assert compared.data
    assert all(row.subgroup_flag != "1" for row in compared.data)
    assert compared.meta.request["section"] == "compare"


async def test_get_data_refuses_a_wrong_element_of_a_dataset_without_a_table() -> None:
    """FS ships no table: its element list, read before the data, refuses the code its rows
    print, naming the closest codes and ``list_codes``."""
    assert "FS" not in params.DOMAINS
    with pytest.raises(InvalidRequestError) as raised:
        await tasks.get_data_async("FS", area="2", element=["6120", "6121"])
    message = str(raised.value)
    assert message.startswith("'6121' is not a code of FS's element list. Did you mean ")
    assert 'list_codes("FS", "element")' in message
    assert not isinstance(raised.value, UnknownCode)


async def test_count_data() -> None:
    """Wheat production in the United States of America in every year QCL holds, counted by
    ``no_records``: a whole number, which ``meta.total`` repeats, after QCL's structure."""
    result = await tasks.count_data_async("QCL", area="231", item="15", element="2510")
    assert type(result.data) is int
    assert result.data > 0, "QCL holds years of the United States' wheat"
    assert result.meta.total == result.data
    assert result.meta.endpoint == "get_data"
    assert result.meta.request["no_records"] is True
    assert result.meta.vintage is not None
    assert DATE.fullmatch(result.meta.vintage)
    assert result.meta.names == {}


@pytest.mark.parametrize("domain", DOMAINS)
async def test_get_data(domain: str) -> None:
    result = await tasks.get_data_async(domain, **SLICE)
    rows = result.data
    assert 0 < len(rows) <= 5, "one page of at most five rows"
    assert all(isinstance(row, DataRecord) for row in rows)
    assert {row.domain_code for row in rows} == {domain}
    assert {row.area_code for row in rows} == {"231"}
    assert {row.year for row in rows} == {"2020"}
    assert all(isinstance(row.value, str | None) for row in rows)
    assert all(isinstance(row.value_number, Decimal | None) for row in rows)
    meta = result.meta
    assert meta.endpoint == "get_data"
    assert meta.vintage is not None
    assert DATE.fullmatch(meta.vintage)
    assert meta.published_at is None
    assert meta.total is None
    # The same two reads through the wrappers: cache hits, no request; the time, the columns.
    answer = await api.get_data.get_data(
        "en", domain, area="231", year="2020", page_size=5, page_number=1, **OPTIONS
    )
    released = await api.get_groupsanddomains.get_groupsanddomains(tasks.LANG)
    assert_dated_by_its_reads(meta.retrieved_at, answer.retrieved_at, released.retrieved_at)
    printed = {column.key for column in answer.payload.metadata.dsd}
    assert all(printed - HEADERS <= set(row.columns) for row in answer.payload.data), (
        f"{domain}: a column neither named nor kept in columns"
    )


async def test_get_series() -> None:
    """One data request, the years 2015 to 2021 as the year filter; years oldest first."""
    result = await tasks.get_series_async(
        "QCL", area="231", item="15", element="2510", since=2015, until=2021
    )
    rows = result.data
    years = [row.year for row in rows]
    assert 0 < len(rows) <= 7, "at most one row a year"
    assert all(isinstance(row, DataRecord) for row in rows)
    assert {(row.domain_code, row.area_code, row.item_code) for row in rows} == {
        ("QCL", "231", "15")
    }
    assert set(years) <= {str(year) for year in range(2015, 2022)}, "QCL prints a year in each row"
    assert years == sorted(year for year in years if year is not None), "year ascending"
    assert all(isinstance(row.value, str | None) for row in rows)
    assert all(isinstance(row.value_number, Decimal | None) for row in rows)
    meta = result.meta
    assert meta.endpoint == "get_data"
    assert meta.request["year"] == ",".join(str(year) for year in range(2015, 2022))
    assert (meta.request["since"], meta.request["until"]) == (2015, 2021)
    assert meta.vintage is not None
    assert DATE.fullmatch(meta.vintage)
    assert meta.published_at is None
    assert meta.total is None
    # The same two reads through the wrappers: cache hits, no request.
    answer = await api.get_data.get_data(
        "en", "QCL", area="231", item="15", element="2510", year=meta.request["year"], **OPTIONS
    )
    released = await api.get_groupsanddomains.get_groupsanddomains(tasks.LANG)
    assert_dated_by_its_reads(meta.retrieved_at, answer.retrieved_at, released.retrieved_at)


async def test_list_dimensions() -> None:
    """FS's structure, from the cache that the first test filled: ``year3`` in place of
    ``year``."""
    result = await tasks.list_dimensions_async("FS")
    assert result.data
    assert all(isinstance(dimension, Dimension) for dimension in result.data)
    assert "year3" in {dimension.id for dimension in result.data}
    assert all(dimension.subdimensions for dimension in result.data)
    assert result.meta.endpoint == "get_dimensions"
    assert result.meta.vintage is None


async def test_list_codes() -> None:
    """FS's ``year3`` codes, from the cache that the first test filled: one code per middle
    year of three."""
    result = await tasks.list_codes_async("FS", "year3")
    assert result.data
    assert all(isinstance(code, CodeItem) and code.code and code.label for code in result.data)
    assert result.meta.endpoint == "getCodeList"
    assert result.meta.vintage is None


async def test_list_domains() -> None:
    result = await tasks.list_domains_async()
    assert result.data
    assert all(isinstance(row, Domain) for row in result.data)
    listed = {row.domain_code: row for row in result.data}
    assert set(DOMAINS) <= set(listed), "every domain the data tests read is listed"
    assert all(isinstance(listed[domain].date_update, date) for domain in DOMAINS)
    assert result.meta.endpoint == "get_groupsanddomains"
    assert result.meta.vintage is None
    assert result.meta.total is None


@pytest.mark.parametrize("domain", DOMAINS)
async def test_list_elements(domain: str) -> None:
    """Answered from the packaged table, without a request; core's comparison fetches it."""
    result = await tasks.list_elements_async(domain)
    table = params.packaged(f"element_{domain}")
    assert result.data == table.parse(CodeItem, source="faostat")
    assert result.meta.endpoint == "getCodeList"
    assert result.meta.retrieved_at == table.fetched


@pytest.mark.parametrize("domain", DOMAINS)
async def test_list_areas(domain: str) -> None:
    """Answered from the packaged table, without a request; 231 is the data tests' area."""
    result = await tasks.list_areas_async(domain)
    assert result.data
    assert "231" in {code.code for code in result.data}, "the area the data tests read"
    assert result.meta.endpoint == "getCodeList"
    assert result.meta.retrieved_at == params.packaged(f"area_{domain}").fetched
    assert result.meta.vintage is None


@pytest.mark.parametrize("domain", DOMAINS)
async def test_list_items(domain: str) -> None:
    """Answered from the packaged table, without a request."""
    result = await tasks.list_items_async(domain)
    assert result.data
    assert all(code.code and code.label for code in result.data)
    assert result.meta.endpoint == "getCodeList"
    assert result.meta.retrieved_at == params.packaged(f"item_{domain}").fetched


DATE_UPDATE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}$")
"""``meta.vintage``, the catalogue's ``DateUpdate`` as printed, e.g. ``2026-10-02T00:00:00``."""
BULK_HEADERS = {
    field.validation_alias for field in BulkRecord.model_fields.values() if field.validation_alias
}
"""The columns ``BulkRecord`` names, under the headers the files print."""


@pytest.fixture
def without_the_account(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fail a request that goes through the client's ``LoginAuth``: the bulk side sends none."""

    def refused(request: httpx.Request) -> Any:
        raise AssertionError(f"{request.method} {request.url.path} went through LoginAuth")

    monkeypatch.setattr(auth, "async_auth_flow", refused)


@pytest.mark.usefixtures("without_the_account")
async def test_list_bulk_datasets() -> None:
    """The catalogue: one request, without the account."""
    result = await tasks.list_bulk_datasets_async()
    rows = result.data
    assert rows
    assert all(isinstance(row, BulkDataset) for row in rows)
    codes = [row.dataset_code for row in rows]
    assert len(set(codes)) == len(codes), "one row per dataset"
    assert {"MDDW", *DOMAINS} <= set(codes), "the download test's and the data tests' domains"
    assert all(row.file_location.startswith(f"{api.datasets_e.BULK_URL}/") for row in rows)
    assert all(row.file_location.endswith(".zip") for row in rows)
    assert all(isinstance(row.date_update, datetime) for row in rows)
    assert all(row.date_update.tzinfo is None for row in rows), "the catalogue states no zone"
    assert result.meta.endpoint == "production/datasets_E.json"
    assert result.meta.vintage is None
    assert result.meta.total is None
    catalogue = await api.datasets_e.datasets_e()  # a cache hit, no request
    assert_dated_by_its_reads(result.meta.retrieved_at, catalogue.retrieved_at)


@pytest.mark.usefixtures("without_the_account")
async def test_download_dataset_mddw(tmp_path: Path) -> None:
    """MDDW's ZIP, read with both parsers: every column of its table named or kept, and every
    code list beside it read, the flags and the elements by their fields."""
    dest = tmp_path / "MDDW.zip"
    result = await tasks.download_dataset_async("MDDW", dest=dest)
    assert result.data.path == dest
    assert result.data.bytes == dest.stat().st_size
    assert dest.read_bytes()[:4] == b"PK\x03\x04", "a ZIP"
    with zipfile.ZipFile(dest) as archive:
        tables = [name for name in archive.namelist() if name.endswith(MEMBER_SUFFIX)]
        assert len(tables) == 1, "one normalized table"
        with archive.open(tables[0]) as raw:
            header = next(csv.reader(io.TextIOWrapper(raw, encoding="utf-8-sig", newline="")))
    rows = list(parse_bulk_csv(dest))
    assert rows, "the table has rows"
    assert all(isinstance(row, BulkRecord) for row in rows)
    others = [column for column in header if column not in BULK_HEADERS]
    assert all(list(row.columns) == others for row in rows), "every other column in columns"
    assert all(isinstance(row.value, str | None) for row in rows)
    assert all(isinstance(row.value_number, Decimal | None) for row in rows)
    codes = list(parse_bulk_codes(dest))
    assert all(isinstance(code, BulkCode) for code in codes)
    with zipfile.ZipFile(dest) as archive:
        listed = [name for name in archive.namelist() if name.endswith(".csv")]
    lists = [name for name in listed if name not in tables]
    assert list(dict.fromkeys(code.member for code in codes)) == lists, "each list, in order"
    flags = [code for code in codes if code.member.endswith("_Flags.csv")]
    assert flags, "the list of flags"
    assert all(code.flag and code.description for code in flags)
    elements = [code for code in codes if code.member.endswith("_Elements.csv")]
    assert elements, "the list of elements"
    assert all(code.element_code and code.element for code in elements)
    meta = result.meta
    assert meta.endpoint == "All_Data_(Normalized).csv"
    assert meta.vintage is not None
    assert DATE_UPDATE.fullmatch(meta.vintage)
    assert meta.published_at is not None
    assert meta.published_at.tzinfo is None
    assert meta.published_at_naive is True
    assert meta.request["dataset_code"] == "MDDW"
    assert meta.request["url"].endswith("_All_Data_(Normalized).zip")
    catalogue = await api.datasets_e.datasets_e()  # a cache hit, no request
    assert_dated_by_its_reads(meta.retrieved_at, catalogue.retrieved_at, result.data.retrieved_at)
