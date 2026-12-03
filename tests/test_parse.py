"""The parsers of a bulk ZIP on the samples, two ZIPs recorded on 2026-10-29 and a third
recorded on 2026-12-03.

Two file kinds stand in each ZIP, each read by the module of its own name (conventions §2):
``parse_bulk_csv`` of ``parse/bulk_csv.py`` reads the normalized table, the file kind
``bulk-csv``, and ``parse_bulk_codes`` of ``parse/bulk_codes.py`` the code lists beside it,
the file kind ``bulk-codes``. The samples of the table, under
``tests/fixtures/files/bulk-csv/``: ``MDDW.zip``, MDDW's whole ZIP, the response body of the
recorded ``download_dataset/MDDW.json`` byte for byte, which the first test checks, its
normalized table with MDDW's own columns (surveys, food groups, indicators, geographic
levels) beside four code lists; and ``RL_first_rows.zip``, a new ZIP holding RL's normalized
table cut to its header and first rows, the production-shaped header (area with its M49
code, item, element, year, unit, value, flag, note). The later one is
``TCLI_first_rows.zip``, TCLI's table cut likewise, with the items' CPC codes, beside its
four code lists, the areas and the items among them. The tests of the code lists read the
samples of their own file kind, under ``tests/fixtures/files/bulk-codes/``: copies of
``MDDW.zip`` and ``TCLI_first_rows.zip``, byte for byte, since one ZIP holds both kinds.
``tests/fixtures/files/README.md`` gives the provenance of each (sdk-core ADR-0020, decision
6). The tests assert the parsers' shape against the samples' own text, read here with the
standard library's ``zipfile`` and ``csv``, never values or sizes typed into a test
(conventions §10). A sample changed in memory to show a refusal is an input of its test,
which its docstring says in conventions §10's sentence.
"""

import csv
import hashlib
import importlib
import inspect
import io
import pkgutil
import zipfile
from decimal import Decimal
from pathlib import Path

import pytest
from xippios.core import ValidationError
from xippios.core.testing import load_fixture

from xippios.faostat import parse
from xippios.faostat.models import BulkCode, BulkRecord, DatasetsCatalogue
from xippios.faostat.parse.bulk_codes import parse_bulk_codes
from xippios.faostat.parse.bulk_csv import MEMBER_SUFFIX, parse_bulk_csv

TESTS = Path(__file__).parent
FIXTURES = TESTS / "fixtures"
FILES = FIXTURES / "files"
TABLES = FILES / "bulk-csv"
"""The samples of the file kind ``bulk-csv``, a bulk ZIP's normalized table."""
CODES = FILES / "bulk-codes"
"""The samples of the file kind ``bulk-codes``, the code lists beside the table."""
MDDW = TABLES / "MDDW.zip"
RL = TABLES / "RL_first_rows.zip"
TCLI = TABLES / "TCLI_first_rows.zip"
MDDW_CODES = CODES / "MDDW.zip"
TCLI_CODES = CODES / "TCLI_first_rows.zip"
RECORDED = FIXTURES / "download_dataset" / "MDDW.json"
CATALOGUE = FIXTURES / "datasets_e" / "all.json"
ZIP_MAGIC = b"PK\x03\x04"
NAMED = {
    field.validation_alias: name
    for name, field in BulkRecord.model_fields.items()
    if isinstance(field.validation_alias, str)
}
"""The headers ``BulkRecord`` names, each to its field."""
NAMED_IN_A_LIST = {
    field.validation_alias: name
    for name, field in BulkCode.model_fields.items()
    if isinstance(field.validation_alias, str)
}
"""The headers ``BulkCode`` names, each to its field."""


def members_of(sample: Path) -> dict[str, bytes]:
    """Every member of a ZIP, by name, in the archive's order."""
    with zipfile.ZipFile(sample) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


def table_name(sample: Path) -> str:
    """The name of the sample's normalized table."""
    [name] = [name for name in members_of(sample) if name.endswith(MEMBER_SUFFIX)]
    return name


def table_of(sample: Path) -> tuple[list[str], list[list[str]]]:
    """The header and the rows of the sample's normalized table, as the stdlib reads them."""
    text = members_of(sample)[table_name(sample)].decode("utf-8")
    header, *rows = csv.reader(io.StringIO(text, newline=""))
    return header, rows


def lists_of(sample: Path) -> dict[str, tuple[list[str], list[list[str]]]]:
    """The header and the rows of each code list, by its member's name, as the stdlib reads
    them, each header without the space that some of them open with."""
    lists = {}
    for name, data in members_of(sample).items():
        if name != table_name(sample):
            header, *rows = csv.reader(io.StringIO(data.decode("utf-8"), newline=""))
            lists[name] = ([column.strip() for column in header], rows)
    return lists


def list_name(suffix: str) -> str:
    """The name of MDDW's code list that ends in ``suffix``, e.g. ``"_Flags.csv"``."""
    [name] = [name for name in lists_of(MDDW_CODES) if name.endswith(suffix)]
    return name


def mddw_with(path: Path, name: str, data: bytes) -> Path:
    """MDDW's ZIP under ``bulk-codes/`` at ``path`` with ``data`` as the member ``name``, in its
    place or added."""
    return zipped(path, {**members_of(MDDW_CODES), name: data})


def zipped(path: Path, members: dict[str, bytes]) -> Path:
    """A ZIP at ``path`` holding ``members``, deflated: a sample changed in memory."""
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in members.items():
            archive.writestr(name, data)
    return path


def rl_lines() -> list[bytes]:
    """The lines of RL's sample table, as printed, CRLF-separated, the last one empty."""
    return members_of(RL)[table_name(RL)].split(b"\r\n")


def rl_with(path: Path, lines: list[bytes]) -> Path:
    """A ZIP at ``path`` holding RL's table with ``lines`` in place of its own."""
    return zipped(path, {table_name(RL): b"\r\n".join(lines)})


def damaged(path: Path, sample: Path, name: str) -> Path:
    """The ZIP ``sample`` at ``path``, the first byte of the deflated data of its member
    ``name`` set to a block type deflate does not have (RFC 1951: ``BTYPE`` 11)."""
    data = bytearray(sample.read_bytes())
    with zipfile.ZipFile(sample) as archive:
        member = archive.getinfo(name)
    assert member.compress_type == zipfile.ZIP_DEFLATED
    local = member.header_offset
    names = int.from_bytes(data[local + 26 : local + 28], "little")
    extra = int.from_bytes(data[local + 28 : local + 30], "little")
    data[local + 30 + names + extra] = 0b111
    path.write_bytes(bytes(data))
    return path


ENCRYPTED = 0x1
"""The general purpose flag of an encrypted member: bit 0 (PKWARE's APPNOTE.TXT, 4.4.4)."""

DEFLATE64 = 9
"""The compression method Deflate64 (APPNOTE.TXT, 4.4.5), which ``zipfile`` does not read."""


def _number(data: bytes | bytearray, at: int, size: int = 2) -> int:
    """The little-endian number of ``size`` bytes at ``at``, as a ZIP's headers hold them."""
    return int.from_bytes(data[at : at + size], "little")


def _directory_entry(data: bytes | bytearray, name: bytes) -> int:
    """Where the central directory's entry of the member ``name`` starts (APPNOTE.TXT, 4.3.12):
    the directory starts where its end record says (4.3.16), and each entry is 46 bytes with
    its name, its extra field and its comment."""
    entry = _number(data, data.rfind(b"PK\x05\x06") + 16, 4)
    while data[entry + 46 : entry + 46 + _number(data, entry + 28)] != name:
        entry += (
            46 + _number(data, entry + 28) + _number(data, entry + 30) + _number(data, entry + 32)
        )
    return entry


def patched(
    path: Path, sample: Path, name: str, *, flags: int = 0, method: int | None = None
) -> Path:
    """The ZIP ``sample`` at ``path``, its member ``name``'s headers changed: ``flags`` set in
    its general purpose flags and, where given, ``method`` as its compression method, in its
    local header (APPNOTE.TXT, 4.3.7: flags at 6, method at 8) and in its entry of the central
    directory (4.3.12: flags at 8, method at 10)."""
    data = bytearray(sample.read_bytes())
    with zipfile.ZipFile(sample) as archive:
        local = archive.getinfo(name).header_offset
    for start, flags_at, method_at in (
        (local, 6, 8),
        (_directory_entry(data, name.encode()), 8, 10),
    ):
        bits = _number(data, start + flags_at) | flags
        data[start + flags_at : start + flags_at + 2] = bits.to_bytes(2, "little")
        if method is not None:
            data[start + method_at : start + method_at + 2] = method.to_bytes(2, "little")
    path.write_bytes(bytes(data))
    return path


def provenance(readme: str, sample: Path) -> str:
    row = f"| `{sample.relative_to(FILES)}` |"
    assert row in readme, f"{sample.name} has its provenance row"
    return next(line for line in readme.splitlines() if line.startswith(row))


def cells(line: str) -> list[str]:
    """The cells of a provenance row: file, release, URL, bytes, sha256, fetched, what."""
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def test_each_parse_module_holds_one_parser_named_after_its_file_kind() -> None:
    """``parse/`` holds one module per file kind, ``parse/<file_kind>.py``, with one function,
    ``parse_<file_kind>`` (conventions §2): ``bulk_csv`` the table of a bulk ZIP and
    ``bulk_codes`` the code lists beside it, each named in its errors by its ``FILE_KIND``,
    and ``xippios.faostat.parse`` exports both."""
    modules = sorted(found.name for found in pkgutil.iter_modules(parse.__path__))
    assert modules == ["bulk_codes", "bulk_csv"]
    for name in modules:
        module = importlib.import_module(f"{parse.__name__}.{name}")
        functions = [
            found
            for found, value in vars(module).items()
            if inspect.isfunction(value)
            and value.__module__ == module.__name__
            and not found.startswith("_")
        ]
        assert functions == [f"parse_{name}"], name
        assert [found for found in module.__all__ if found.startswith("parse_")] == functions
        assert name.replace("_", "-") == module.FILE_KIND
        assert getattr(parse, f"parse_{name}") is getattr(module, f"parse_{name}")
    assert parse.__all__ == [f"parse_{name}" for name in modules]


def test_samples_are_the_recorded_body_and_a_real_cut() -> None:
    readme = (FILES / "README.md").read_text(encoding="utf-8")
    fixture = load_fixture(RECORDED)
    body = fixture.response.content
    assert fixture.response.body_base64 is True, "a ZIP, recorded whole and flagged binary"
    assert MDDW.read_bytes() == body, "the sample is the recorded body, byte for byte"
    line = provenance(readme, MDDW)
    assert f"| {fixture.request.url} |" in line
    assert f"| {len(body)} | `{hashlib.sha256(body).hexdigest()}` |" in line
    catalogue = DatasetsCatalogue.model_validate_json(load_fixture(CATALOGUE).response.body)
    listed = {dataset.dataset_code: dataset for dataset in catalogue.datasets.dataset}
    assert fixture.request.url == listed["MDDW"].file_location
    assert f"| `{listed['MDDW'].date_update.isoformat()}` (DateUpdate) |" in line
    line = provenance(readme, RL)
    assert f"| {listed['RL'].file_location} |" in line, "the full file's URL"
    assert f"| `{listed['RL'].date_update.isoformat()}` (DateUpdate) |" in line
    assert f"first {len(table_of(RL)[1])} rows" in line, "the rows kept"
    assert list(members_of(RL)) == [table_name(RL)], "one member of the archive"
    line = provenance(readme, TCLI)
    assert f"| {listed['TCLI'].file_location} |" in line, "the full file's URL"
    assert f"first {len(table_of(TCLI)[1])} rows" in line, "the rows kept"
    assert all(f"_{name.rpartition('_')[2]}" in line for name in members_of(TCLI)), "its lists"
    for sample in (MDDW, RL, TCLI):
        assert sample.read_bytes()[:4] == ZIP_MAGIC


def test_each_file_kind_has_its_samples_under_a_directory_of_its_name() -> None:
    """A sample of each file kind under ``tests/fixtures/files/<file_kind>/`` (conventions
    §10): one directory per ``FILE_KIND`` of ``parse/``, each with its ZIPs, and no other."""
    kinds = {
        importlib.import_module(f"{parse.__name__}.{found.name}").FILE_KIND
        for found in pkgutil.iter_modules(parse.__path__)
    }
    assert {path.name for path in FILES.iterdir() if path.is_dir()} == kinds
    assert all(any((FILES / kind).glob("*.zip")) for kind in kinds), "a sample of each kind"
    assert {TABLES.name, CODES.name} == kinds


def test_the_code_lists_samples_are_copies_of_two_zips_each_with_its_row() -> None:
    """A bulk ZIP holds both file kinds, so the samples under ``bulk-codes/`` are copies of
    MDDW's and TCLI's ZIPs under ``bulk-csv/``, byte for byte, each with its own provenance
    row, its original's release, URL, bytes, sha256 and fetch time (sdk-core ADR-0020,
    decision 6)."""
    readme = (FILES / "README.md").read_text(encoding="utf-8")
    assert sorted(path.name for path in CODES.iterdir()) == [MDDW_CODES.name, TCLI_CODES.name]
    for copy, original in ((MDDW_CODES, MDDW), (TCLI_CODES, TCLI)):
        assert copy.read_bytes() == original.read_bytes(), f"{copy.name}, byte for byte"
        row, kept = cells(provenance(readme, copy)), cells(provenance(readme, original))
        assert row[1:6] == kept[1:6], "the release, URL, bytes, sha256 and fetch time"
        assert row[6].startswith(f"a copy of `{original.relative_to(FILES)}`, byte for byte")
        assert all(name.rpartition("_")[2] in row[6] for name in lists_of(copy)), "its lists"


@pytest.mark.parametrize("sample", [MDDW, RL, TCLI], ids=["MDDW", "RL", "TCLI"])
def test_parse_bulk_csv_reads_every_row_as_printed(sample: Path) -> None:
    header, table = table_of(sample)
    others = [column for column in header if column not in NAMED]
    absent = [name for column, name in NAMED.items() if column not in header]
    rows = list(parse_bulk_csv(sample))
    assert len(rows) == len(table), "one row per data line, none dropped"
    for row, cells in zip(rows, table, strict=True):
        record = dict(zip(header, cells, strict=True))
        assert isinstance(row, BulkRecord)
        for column, text in record.items():
            if column == "Value":
                assert row.value == text, "the text as printed"
                assert isinstance(row.value_number, Decimal)
                assert str(row.value_number) == text, "its reading keeps the decimals printed"
            elif column in NAMED:
                assert getattr(row, NAMED[column]) == text, column
        assert list(row.columns) == others, "the other columns, in the header's order"
        assert list(row.columns.values()) == [record[column] for column in others]
        assert all(getattr(row, name) is None for name in absent), "a column not printed"


def test_parse_bulk_csv_keeps_mddws_own_columns() -> None:
    """MDDW prints no area, item or year: those fields are ``None`` and its survey, food
    group, indicator and geographic level columns are kept under their headers."""
    header, _ = table_of(MDDW)
    rows = list(parse_bulk_csv(MDDW))
    assert {"Element Code", "Unit", "Value", "Flag"} <= set(header)
    assert {"Area Code", "Item Code", "Year", "Note"}.isdisjoint(header)
    assert all(row.area_code is None and row.year is None and row.note is None for row in rows)
    assert all(row.columns for row in rows)
    assert {column.removesuffix(" Code") for column in rows[0].columns} == {
        "Survey",
        "Food Group",
        "Indicator",
        "Geographic Level",
    }


def test_parse_bulk_csv_names_every_column_of_rl() -> None:
    """RL's header is the production shape: every column named, none in ``columns``; the
    M49 code as printed, with its leading apostrophe; ``Note`` printed empty."""
    header, table = table_of(RL)
    assert set(header) <= set(NAMED)
    assert "Item Code (CPC)" not in header
    rows = list(parse_bulk_csv(RL))
    assert all(row.columns == {} for row in rows)
    assert all(row.item_code_cpc is None for row in rows), "RL prints no CPC code"
    assert all((row.area_code_m49 or "").startswith("'") for row in rows), "'004, as printed"
    assert [row.note for row in rows] == [cells[header.index("Note")] for cells in table]


def test_parse_bulk_csv_names_the_cpc_code_of_tcli() -> None:
    """TCLI prints the item's CPC code beside FAO's, with a leading apostrophe, and an
    indicator in place of the element; the item list beside the table prints both alike."""
    header, _ = table_of(TCLI)
    assert "Item Code (CPC)" in header
    assert {"Element Code", "Element"}.isdisjoint(header)
    [items] = [
        rows for name, (_, rows) in lists_of(TCLI).items() if name.endswith("_ItemCodes.csv")
    ]
    listed = {code: (cpc, item) for code, cpc, item in items}
    for row in parse_bulk_csv(TCLI):
        assert (row.item_code_cpc or "").startswith("'"), "'01341, as printed"
        assert (row.item_code_cpc, row.item) == listed[row.item_code or ""]
        assert (row.element_code, row.element) == (None, None), "columns not printed"
        assert list(row.columns) == ["Indicator Code", "Indicator"]


def test_parse_bulk_csv_is_a_generator(tmp_path: Path) -> None:
    rows = parse_bulk_csv(MDDW)
    assert inspect.isgenerator(rows)
    first = next(rows)
    rows.close()
    assert first == next(parse_bulk_csv(str(MDDW))), "a path as text works too"
    lines = rl_lines()
    header_only = rl_with(tmp_path / "header.zip", [lines[0], b""])
    assert list(parse_bulk_csv(header_only)) == [], "a header and no row yields nothing"
    empty = rl_with(tmp_path / "empty.zip", [b""])
    assert list(parse_bulk_csv(empty)) == [], "an empty table yields nothing"


def test_parse_bulk_csv_reads_an_empty_value_as_printed_and_no_number(tmp_path: Path) -> None:
    """RL's first row with its ``Value`` cell emptied in memory, as RL prints
    the values it flags ``L``, missing, as ``docs/upstream/OBSERVED.md`` notes.

    The sample so changed is an input of the test, not an answer from FAOSTAT.
    """
    lines = rl_lines()
    header = lines[0].decode().split(",")
    cells = lines[1].split(b",")
    cells[header.index("Value")] = b""
    lines[1] = b",".join(cells)
    first = next(parse_bulk_csv(rl_with(tmp_path / "missing.zip", lines)))
    assert first.value == "", "the empty cell as printed"
    assert first.value_number is None
    assert first.flag == cells[header.index("Flag")].decode().strip('"')


def test_parse_bulk_csv_refuses_an_archive_without_a_normalized_table(tmp_path: Path) -> None:
    """MDDW's four code lists alone, in a new ZIP.

    The sample so changed is an input of the test, not an answer from FAOSTAT.
    """
    lists = {name: data for name, data in members_of(MDDW).items() if name != table_name(MDDW)}
    path = zipped(tmp_path / "lists.zip", lists)
    with pytest.raises(ValidationError) as refused:
        next(parse_bulk_csv(path))
    assert str(refused.value) == (
        f"faostat: lists.zip holds no member named *{MEMBER_SUFFIX}, the normalized table; "
        f"its members: {', '.join(lists)}"
    )


def test_parse_bulk_csv_refuses_two_normalized_tables(tmp_path: Path) -> None:
    """RL's table and MDDW's in one new ZIP.

    The sample so changed is an input of the test, not an answer from FAOSTAT.
    """
    path = zipped(
        tmp_path / "two.zip",
        {table_name(RL): members_of(RL)[table_name(RL)], table_name(MDDW): b""},
    )
    with pytest.raises(ValidationError, match=r"^faostat: two\.zip holds 2 members named "):
        next(parse_bulk_csv(path))


@pytest.mark.parametrize("cut", ["half", "table"])
def test_parse_bulk_csv_refuses_a_file_that_is_no_whole_zip(tmp_path: Path, cut: str) -> None:
    """MDDW's ZIP cut to its first half, and RL's table on its own, no ZIP.

    The sample so changed is an input of the test, not an answer from FAOSTAT.
    """
    path = tmp_path / "cut.zip"
    data = MDDW.read_bytes()
    path.write_bytes(data[: len(data) // 2] if cut == "half" else members_of(RL)[table_name(RL)])
    with pytest.raises(ValidationError, match=r"^faostat: cut\.zip is not a whole ZIP file: "):
        next(parse_bulk_csv(path))


def test_parse_bulk_csv_refuses_a_damaged_member(tmp_path: Path) -> None:
    """MDDW's ZIP with its table's deflated data damaged in memory; the archive's
    directory still reads, the table's first read does not.

    The sample so changed is an input of the test, not an answer from FAOSTAT.
    """
    path = damaged(tmp_path / "damaged.zip", MDDW, table_name(MDDW))
    with pytest.raises(ValidationError, match=r"^faostat: damaged\.zip is not a whole ZIP file: "):
        list(parse_bulk_csv(path))


def test_parse_bulk_csv_refuses_a_row_that_does_not_match_its_header(tmp_path: Path) -> None:
    """RL's table with its second row's last two cells cut in memory.

    The sample so changed is an input of the test, not an answer from FAOSTAT.
    """
    lines = rl_lines()
    lines[2] = lines[2].rsplit(b",", 2)[0]
    rows = parse_bulk_csv(rl_with(tmp_path / "short.zip", lines))
    next(rows)
    with pytest.raises(ValidationError) as refused:
        next(rows)
    assert str(refused.value) == (
        f"faostat: {table_name(RL)} has a row, line 3, whose values do not match its header"
    )


def test_parse_bulk_csv_refuses_a_header_naming_a_column_twice(tmp_path: Path) -> None:
    """RL's header with ``Note`` renamed ``Flag`` in memory; a second
    ``Flag`` would drop the first.

    The sample so changed is an input of the test, not an answer from FAOSTAT.
    """
    lines = rl_lines()
    lines[0] = lines[0].replace(b",Note", b",Flag")
    with pytest.raises(ValidationError) as refused:
        next(parse_bulk_csv(rl_with(tmp_path / "twice.zip", lines)))
    assert str(refused.value) == (
        f"faostat: {table_name(RL)} names a column twice in its header: Flag"
    )


def test_parse_bulk_csv_refuses_text_that_is_not_utf8(tmp_path: Path) -> None:
    """RL's rows repeated past 64 KiB, the last row with a byte that is no
    UTF-8, in memory: the header and first rows read, the decoder refuses it later.

    The sample so changed is an input of the test, not an answer from FAOSTAT.
    """
    lines = rl_lines()
    rows = [line for line in lines[1:] if line]
    body = rows * (64 * 1024 // len(b"\r\n".join(rows)) + 1)
    body[-1] = body[-1].replace(b'"Afghanistan"', b'"Afghan\xffistan"')
    read = parse_bulk_csv(rl_with(tmp_path / "latin.zip", [lines[0], *body, b""]))
    assert next(read).area is not None, "the header and first rows read"
    with pytest.raises(ValidationError) as refused:
        list(read)
    assert str(refused.value) == (
        f"faostat: {table_name(RL)} is not UTF-8 text: invalid start byte"
    )


def test_parse_bulk_csv_refuses_csv_the_csv_module_cannot_read(tmp_path: Path) -> None:
    """RL's table with one ``Note`` cell made longer than the csv module's
    field limit (131,072 characters) in memory.

    The sample so changed is an input of the test, not an answer from FAOSTAT.
    """
    lines = rl_lines()
    lines[1] = lines[1] + b'"' + b"n" * (csv.field_size_limit() + 1) + b'"'
    with pytest.raises(ValidationError) as refused:
        list(parse_bulk_csv(rl_with(tmp_path / "wide.zip", lines)))
    assert str(refused.value) == (
        f"faostat: {table_name(RL)} is not CSV the csv module reads: field larger "
        f"than field limit ({csv.field_size_limit()})"
    )


def test_parse_bulk_codes_reads_every_row_of_mddws_four_lists() -> None:
    lists = lists_of(MDDW_CODES)
    assert {name.rpartition("_")[2] for name in lists} == {
        "Elements.csv",
        "Flags.csv",
        "Indicators.csv",
        "Surveys.csv",
    }
    printed = [
        (name, dict(zip(header, cells, strict=True)))
        for name, (header, rows) in lists.items()
        for cells in rows
    ]
    codes = list(parse_bulk_codes(MDDW_CODES))
    assert len(codes) == len(printed), "one record per data line, none dropped"
    for code, (name, record) in zip(codes, printed, strict=True):
        assert isinstance(code, BulkCode)
        assert code.member == name, "the list it stands in, in the archive's order"
        for column, field in NAMED_IN_A_LIST.items():
            assert getattr(code, field) == record.get(column), "as printed, or no such column"
        others = {column: text for column, text in record.items() if column not in NAMED_IN_A_LIST}
        assert code.columns == others, "every other column under its header"


def test_parse_bulk_codes_names_the_flags_and_the_elements_as_the_table_does() -> None:
    """A code's columns read under the names its table's row has them under: the fields that
    ``BulkRecord`` has for a header, and in MDDW's lists the same headers in ``columns``."""
    header, _ = table_of(MDDW)
    row = next(parse_bulk_csv(MDDW))
    lists = lists_of(MDDW_CODES)
    shared = {"Area Code", "Area", "Item Code", "Item", "Element Code", "Element", "Flag"}
    assert NAMED.keys() & NAMED_IN_A_LIST.keys() == shared
    assert all(NAMED[column] == NAMED_IN_A_LIST[column] for column in shared)
    named = {*lists[list_name("_Elements.csv")][0], *lists[list_name("_Flags.csv")][0]}
    assert named <= NAMED_IN_A_LIST.keys()
    for code in parse_bulk_codes(MDDW_CODES):
        if code.member.endswith("_Flags.csv"):
            assert code.flag
            assert code.description
        elif code.member.endswith("_Elements.csv"):
            assert code.element_code
            assert code.element
        else:
            assert set(code.columns) <= set(row.columns), "the headers the table prints"
    assert {"Flag", "Element Code", "Element"} <= set(header)
    assert all(
        column.startswith(" ")
        for name in lists
        for column in members_of(MDDW_CODES)[name].decode("utf-8").splitlines()[0].split(",")
    ), "the space that each header of MDDW's lists opens with, and none of its table's"
    assert not any(column.startswith(" ") for column in header)


def test_parse_bulk_codes_names_the_areas_and_the_items_with_both_their_codes() -> None:
    """TCLI's lists head the M49 and the CPC code otherwise than its table and print them
    alike, with a leading apostrophe, and a name with a semicolon where a comma would stand."""
    lists = {name.rpartition("_")[2]: rows for name, (_, rows) in lists_of(TCLI_CODES).items()}
    read: dict[str, list[BulkCode]] = {name: [] for name in lists}
    for code in parse_bulk_codes(TCLI_CODES):
        read[code.member.rpartition("_")[2]].append(code)
    areas, items, flags = read["AreaCodes.csv"], read["ItemCodes.csv"], read["Flags.csv"]
    assert [[code.area_code, code.m49_code, code.area] for code in areas] == lists["AreaCodes.csv"]
    assert [[code.item_code, code.cpc_code, code.item] for code in items] == lists["ItemCodes.csv"]
    assert [[code.flag, code.description] for code in flags] == lists["Flags.csv"]
    assert all(code.columns == {} for code in [*areas, *items, *flags]), "every column a field"
    indicators = read["Indicators.csv"]
    assert [list(code.columns.values()) for code in indicators] == lists["Indicators.csv"]
    assert all((code.m49_code or "").startswith("'") for code in areas), "'004, as printed"
    assert any(";" in (code.area or "") for code in areas), "China; mainland, as printed"
    row = next(parse_bulk_csv(TCLI))
    [area] = [code for code in areas if code.area_code == row.area_code]
    assert (area.m49_code, area.area) == (row.area_code_m49, row.area), "as the table has them"


def test_parse_bulk_codes_is_a_generator() -> None:
    codes = parse_bulk_codes(MDDW_CODES)
    assert inspect.isgenerator(codes)
    first = next(codes)
    codes.close()
    assert first == next(parse_bulk_codes(str(MDDW_CODES))), "a path as text works too"


def test_parse_bulk_codes_yields_nothing_where_no_list_has_a_row(tmp_path: Path) -> None:
    """RL's sample holds its table alone, and MDDW's flags are cut in memory to their header
    and to nothing.

    The sample so changed is an input of the test, not an answer from FAOSTAT.
    """
    assert list(parse_bulk_codes(RL)) == [], "a ZIP without a list"
    flags = list_name("_Flags.csv")
    others = [code for code in parse_bulk_codes(MDDW_CODES) if code.member != flags]
    for data in (members_of(MDDW_CODES)[flags].splitlines(keepends=True)[0], b""):
        path = mddw_with(tmp_path / "flags.zip", flags, data)
        assert list(parse_bulk_codes(path)) == others, "the other lists, and no flag"


def test_parse_bulk_codes_reads_a_quoted_comma_and_a_byte_order_mark(tmp_path: Path) -> None:
    """MDDW's flags with a comma put into a description, its cell quoted, and a byte order
    mark before the header, in memory.

    The sample so changed is an input of the test, not an answer from FAOSTAT.
    """
    flags = list_name("_Flags.csv")
    data = members_of(MDDW_CODES)[flags].replace(b"Official figure", b'"Official figure, revised"')
    path = mddw_with(tmp_path / "quoted.zip", flags, b"\xef\xbb\xbf" + data)
    [first, *_] = [code for code in parse_bulk_codes(path) if code.member == flags]
    assert first.flag == "A"
    assert first.description == "Official figure, revised"


def test_parse_bulk_codes_reads_the_csv_members_alone(tmp_path: Path) -> None:
    """MDDW's ZIP with a text file added in memory, which is no table of codes.

    The sample so changed is an input of the test, not an answer from FAOSTAT.
    """
    path = mddw_with(tmp_path / "note.zip", "README.txt", b"a note, and no list\r\n\xff")
    assert list(parse_bulk_codes(path)) == list(parse_bulk_codes(MDDW_CODES))


def test_parse_bulk_csv_refuses_an_encrypted_table(tmp_path: Path) -> None:
    """RL's sample with its table marked encrypted in memory, which ``zipfile`` reads only
    with a password.

    The sample so changed is an input of the test, not an answer from FAOSTAT.
    """
    path = patched(tmp_path / "locked.zip", RL, table_name(RL), flags=ENCRYPTED)
    with pytest.raises(ValidationError) as refused:
        next(parse_bulk_csv(path))
    assert str(refused.value) == (
        f"faostat: {table_name(RL)} is encrypted, and the parser reads no member that needs "
        "a password"
    )


def test_parse_bulk_csv_refuses_a_table_compressed_by_a_method_zipfile_lacks(
    tmp_path: Path,
) -> None:
    """RL's sample with its table's compression method set to Deflate64 in memory.

    The sample so changed is an input of the test, not an answer from FAOSTAT.
    """
    path = patched(tmp_path / "deflate64.zip", RL, table_name(RL), method=DEFLATE64)
    with pytest.raises(ValidationError, match=r"^faostat: ") as refused:
        next(parse_bulk_csv(path))
    assert str(refused.value).startswith(
        f"faostat: {table_name(RL)} is stored in a form that the zipfile module does not read: "
    )


@pytest.mark.parametrize(
    ("flags", "method", "reason"),
    [
        (ENCRYPTED, None, "is encrypted, and the parser reads no member that needs a password"),
        (0, DEFLATE64, "is stored in a form that the zipfile module does not read: "),
    ],
    ids=["encrypted", "deflate64"],
)
def test_parse_bulk_codes_refuses_a_list_it_cannot_open(
    tmp_path: Path, flags: int, method: int | None, reason: str
) -> None:
    """MDDW's flags marked encrypted, or set to Deflate64, in memory, refused by the list's
    name once the list before them, the elements, is read.

    The sample so changed is an input of the test, not an answer from FAOSTAT.
    """
    flags_list = list_name("_Flags.csv")
    path = patched(tmp_path / "changed.zip", MDDW_CODES, flags_list, flags=flags, method=method)
    codes = parse_bulk_codes(path)
    assert next(codes).member == list_name("_Elements.csv")
    with pytest.raises(ValidationError) as refused:
        list(codes)
    assert str(refused.value).startswith(f"faostat: {flags_list} {reason}")


@pytest.mark.parametrize("case", ["no table", "two tables", "half", "no ZIP"])
def test_parse_bulk_codes_refuses_an_archive_as_parse_bulk_csv_does(
    tmp_path: Path, case: str
) -> None:
    """MDDW's lists alone, MDDW's ZIP with RL's table added, its first half, and RL's table on
    its own, no ZIP: no bulk file, refused before any row in the table's parser's words.

    The sample so changed is an input of the test, not an answer from FAOSTAT.
    """
    path = tmp_path / "refused.zip"
    members = members_of(MDDW_CODES)
    if case == "no table":
        zipped(path, {name: members[name] for name in lists_of(MDDW_CODES)})
    elif case == "two tables":
        zipped(path, {**members, **members_of(RL)})
    elif case == "half":
        path.write_bytes(MDDW_CODES.read_bytes()[: MDDW_CODES.stat().st_size // 2])
    else:
        path.write_bytes(members_of(RL)[table_name(RL)])
    with pytest.raises(ValidationError, match=r"^faostat: refused\.zip ") as refused:
        next(parse_bulk_codes(path))
    with pytest.raises(ValidationError) as table_refused:
        next(parse_bulk_csv(path))
    assert str(refused.value) == str(table_refused.value)


@pytest.mark.parametrize(
    ("old", "new", "reason"),
    [
        (
            b"Official figure",
            b"Official figure, revised",
            "has a row, line 2, whose values do not match its header",
        ),
        (
            b"E,Estimated value",
            b"E",
            "has a row, line 3, whose values do not match its header",
        ),
        (b" Description", b" Flag", "names a column twice in its header: Flag"),
        (b" Description", b"Flag", "names a column twice in its header: Flag"),
        (b"Estimated", b"\xffEstimated", "is not UTF-8 text: invalid start byte"),
        (
            b"Estimated value",
            b"n" * (csv.field_size_limit() + 1),
            "is not CSV the csv module reads: field larger than field limit "
            f"({csv.field_size_limit()})",
        ),
    ],
    ids=["unquoted comma", "short row", "twice", "twice but for its space", "latin", "wide"],
)
def test_parse_bulk_codes_refuses_a_list_it_cannot_read_whole(
    tmp_path: Path, old: bytes, new: bytes, reason: str
) -> None:
    """MDDW's flags changed in memory, refused by the list's name once the list before them,
    the elements, is read: a row is never cut or filled to fit its header.

    The sample so changed is an input of the test, not an answer from FAOSTAT.
    """
    flags = list_name("_Flags.csv")
    data = members_of(MDDW_CODES)[flags]
    assert data.count(old) == 1
    codes = parse_bulk_codes(mddw_with(tmp_path / "changed.zip", flags, data.replace(old, new)))
    assert next(codes).member == list_name("_Elements.csv")
    with pytest.raises(ValidationError) as refused:
        list(codes)
    assert str(refused.value) == f"faostat: {flags} {reason}"


def test_parse_bulk_codes_refuses_a_damaged_list(tmp_path: Path) -> None:
    """MDDW's ZIP with the deflated data of its surveys damaged in memory; the lists before
    them read.

    The sample so changed is an input of the test, not an answer from FAOSTAT.
    """
    surveys = list_name("_Surveys.csv")
    codes = parse_bulk_codes(damaged(tmp_path / "damaged.zip", MDDW_CODES, surveys))
    before = [code for code in parse_bulk_codes(MDDW_CODES) if code.member != surveys]
    assert [next(codes) for _ in before] == before
    with pytest.raises(ValidationError, match=r"^faostat: damaged\.zip is not a whole ZIP file: "):
        next(codes)
