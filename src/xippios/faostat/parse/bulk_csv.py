"""A bulk dataset's ZIP: ``parse_bulk_csv`` reads its table, ``parse_bulk_codes`` its lists.

The file kind ``bulk-csv``: the ZIP ``download_dataset`` writes, one per dataset of the
catalogue ``datasets_E.json``, whose ``FileLocation`` names it
(``<Name>_E_All_Data_(Normalized).zip``). It holds the dataset's normalized table, the
member ``<Name>_E_All_Data_(Normalized).csv``, beside small code lists
(``<Name>_E_AreaCodes.csv``, ``_Elements.csv``, ``_Flags.csv``, ``_ItemCodes.csv``; MDDW's
``_Indicators.csv`` and ``_Surveys.csv``), as ``docs/upstream/OBSERVED.md`` notes
(``tests/fixtures/files/bulk-csv/``). The table is UTF-8 without a byte order mark,
comma-separated, every cell quoted but an empty one, lines ending in CRLF, a header row
and one row per value; its columns are the dataset's own. RL's, its first row cut short
here where it runs past the line::

    Area Code,Area Code (M49),Area,Item Code,Item,Element Code,Element,Year Code,Year,...
    "2","'004","Afghanistan","6600","Country area","5110","Area","1961","1961",...

its last four columns ``Unit``, ``Value``, ``Flag`` and ``Note`` (``"1000 ha"``,
``"65286.000000"``, ``"A"`` and an empty cell). MDDW's are ``Survey Code``, ``Survey``,
``Food Group Code``, ``Food Group``, ``Indicator Code``, ``Indicator``, ``Geographic
Level Code``, ``Geographic Level``, ``Element Code``, ``Element``, ``Unit``, ``Value``
and ``Flag``. Each row becomes a ``models.BulkRecord``, the
columns it names as fields and every other under its header in ``columns``, nothing
renamed or computed (sdk-core ADR-0020, decision 2); ``Value`` is kept as printed, with its
reading as a ``Decimal`` beside it in ``value_number``.

The member is chosen by its name, the one ending in ``_All_Data_(Normalized).csv``;
none, or more than one, is refused. Its rows are read lazily from the archive, through
core's ``decode_csv`` over ``io.TextIOWrapper(..., encoding="utf-8-sig", newline="")``
of the member the standard library's ``zipfile`` opens, headers as printed, so an error
of the table names the member alone, as ``decode_csv`` names a stream by its file. The
header is read apart first, from a second opening of the member, since ``decode_csv``'s
mappings keep one value of a column named twice. Neither the archive nor the table is
ever held in memory whole, nor decompressed to disk.

The code lists are the archive's other members that end in ``.csv``, each read in the
archive's order and as the table is, its rows lazily and its header first. Those of MDDW and
TCLI are UTF-8 without a byte order mark, comma-separated, lines ending in CRLF, a header row
and one row per code, no cell quoted, as ``docs/upstream/OBSERVED.md`` notes. MDDW's
``_Flags.csv`` and the first rows of TCLI's ``_AreaCodes.csv``::

     Flag, Description
    A,Official figure
    E,Estimated value

    Area Code,M49 Code,Area
    2,'004,Afghanistan

Where a list prints an outer space with a header, as before each of MDDW's, it is taken off, so
that ``Flag`` or ``Survey Code`` has one name in the list and in the table. Nothing else of a
header changes: the M49 and the CPC code keep the lists' own, ``M49 Code`` and ``CPC Code``,
where the table prints ``Area Code (M49)`` and ``Item Code (CPC)``. Each row becomes a
``models.BulkCode``, which keeps the member's name, and no list is joined to the table or to
another list (sdk-core ADR-0020, decision 2).

A member, the table or a list, that ``zipfile`` reads only with a password or in a compression
it lacks (Deflate64, say) is refused with ``ValidationError`` naming it, as a damaged one is,
where ``zipfile`` raises a bare ``RuntimeError`` or ``NotImplementedError``: neither parser asks
for a password, and none of the samples is encrypted or so compressed.
"""

import csv
import io
import os
import zipfile
import zlib
from collections.abc import Generator, Iterator
from contextlib import closing, contextmanager
from pathlib import Path
from typing import IO, Final

import pydantic
from xippios.core import ValidationError, parse
from xippios.core.client import decode_csv

from xippios.faostat._client import SOURCE
from xippios.faostat.models import BulkCode, BulkRecord

__all__ = ["FILE_KIND", "LIST_SUFFIX", "MEMBER_SUFFIX", "parse_bulk_codes", "parse_bulk_csv"]

FILE_KIND = "bulk-csv"
"""The file kind, named in a parse error and in the samples' directory."""

MEMBER_SUFFIX = "_All_Data_(Normalized).csv"
"""How the normalized table's member name ends, e.g.
``Inputs_LandUse_E_All_Data_(Normalized).csv``."""

LIST_SUFFIX = ".csv"
"""How the name of each code list beside the table ends, e.g. ``..._E_Flags.csv``."""


def _refuse(name: str, reason: str) -> ValidationError:
    """A refusal worded as ``decode_csv`` words its own: ``"faostat: <file> <reason>"``."""
    return ValidationError(f"{SOURCE}: {name} {reason}", raw="", source=SOURCE)


def _text(raw: IO[bytes]) -> io.TextIOWrapper:
    """The member's text, as the table is printed: UTF-8, a byte order mark dropped."""
    return io.TextIOWrapper(raw, encoding="utf-8-sig", newline="")


ENCRYPTED: Final = 0x1
"""The general purpose flag of an encrypted member, bit 0 (PKWARE's APPNOTE.TXT, 4.4.4)."""


@contextmanager
def _reading(archive: str, name: str) -> Iterator[None]:
    """Map what reading the archive and its table can raise to ``ValidationError``.

    ``archive`` names the ZIP, for a damaged archive; ``name`` the member being read, for
    text that is not UTF-8 or not CSV, as ``decode_csv`` names its file, and for a member
    that ``zipfile`` opens in no form it has, a compression method such as Deflate64, for
    which it raises ``NotImplementedError``.
    """
    try:
        yield
    except UnicodeDecodeError as exc:
        raise _refuse(name, f"is not UTF-8 text: {exc.reason}") from None
    except csv.Error as exc:
        raise _refuse(name, f"is not CSV the csv module reads: {exc}") from None
    except (zipfile.BadZipFile, EOFError, zlib.error) as exc:
        raise _refuse(archive, f"is not a whole ZIP file: {exc}") from None
    except NotImplementedError as exc:
        raise _refuse(
            name, f"is stored in a form that the zipfile module does not read: {exc}"
        ) from None


def _member(archive: zipfile.ZipFile, name: str) -> zipfile.ZipInfo:
    """The one member whose name ends in ``MEMBER_SUFFIX``.

    Raises:
        ValidationError: No member's name ends so, or more than one's does; the message
            names the members.
    """
    members = archive.infolist()
    tables = [member for member in members if member.filename.endswith(MEMBER_SUFFIX)]
    if len(tables) == 1:
        return tables[0]
    listed = ", ".join(member.filename for member in members) or "none"
    if not tables:
        reason = f"holds no member named *{MEMBER_SUFFIX}, the normalized table; its members: "
    else:
        reason = f"holds {len(tables)} members named *{MEMBER_SUFFIX}, not one: "
    raise _refuse(name, reason + listed)


def _rows(
    archive: zipfile.ZipFile, zipped: str, member: zipfile.ZipInfo, *, strip: bool = False
) -> Generator[tuple[int, dict[str, str]], None, None]:
    """Each row of a member with its line, its cells under the member's headers.

    The header is read and checked before any row, and a member with a header and no row,
    or an empty one, yields nothing. ``zipped`` names the ZIP, for a damaged archive;
    ``strip`` takes the outer spaces off the headers, which some code lists print. An
    encrypted member is refused before it is opened, since ``zipfile`` would ask for a
    password with a bare ``RuntimeError``.

    Raises:
        ValidationError: The member is encrypted, the header names a column twice, a row
            has more or fewer values than the header, or ``_reading`` maps what the
            member's bytes raised.
    """
    name = member.filename
    if member.flag_bits & ENCRYPTED:
        raise _refuse(name, "is encrypted, and the parser reads no member that needs a password")
    with _reading(zipped, name):
        with archive.open(member) as raw, _text(raw) as text:
            header = next(csv.reader(text), None)
        if header is None:
            return
        if strip:
            header = [column.strip() for column in header]
        twice = sorted({column for column in header if header.count(column) > 1})
        if twice:
            raise _refuse(name, f"names a column twice in its header: {', '.join(twice)}")
        with archive.open(member) as raw, _text(raw) as text:
            for line, record in enumerate(decode_csv(text, source=SOURCE), start=2):
                if None in record or None in record.values():
                    raise _refuse(
                        name, f"has a row, line {line}, whose values do not match its header"
                    )
                yield line, dict(zip(header, record.values(), strict=True)) if strip else record


def parse_bulk_csv(path: str | os.PathLike[str]) -> Generator[BulkRecord, None, None]:
    """Read a bulk dataset's ZIP row by row, each row of its normalized table one ``BulkRecord``.

    A generator: the archive is opened and its table read as the rows are taken, and
    both are closed when the generator ends or is closed; ``list(parse_bulk_csv(path))``
    reads it all, which for a large dataset (TCL's 17 million rows) is better left
    undone. The archive is checked first, before any row: a file that is not a ZIP, or
    one without exactly one member named ``*_All_Data_(Normalized).csv``, is refused at
    the first ``next``. A table with a header and no row, or an empty one, yields
    nothing.

    Args:
        path: The ZIP, e.g. ``result.data.path`` of ``download_dataset``, or
            ``"Inputs_LandUse_E_All_Data_(Normalized).zip"``.

    Raises:
        ValidationError: The file is not a whole ZIP file, holds no normalized table or
            more than one, its table is encrypted or compressed by a method that
            ``zipfile`` lacks, its header names a column twice, a row has more or fewer
            values than the header, or the text is not UTF-8 or not CSV. Raised at the
            first ``next``, or at the row where it is found.
    """
    file = Path(path)
    with (
        _reading(file.name, file.name),
        zipfile.ZipFile(file) as archive,
        closing(_rows(archive, file.name, _member(archive, file.name))) as rows,
    ):
        for line, record in rows:
            try:
                yield BulkRecord.model_validate(record)
            except pydantic.ValidationError:
                yield parse(BulkRecord, record, source=SOURCE, endpoint=f"{FILE_KIND} line {line}")


def parse_bulk_codes(path: str | os.PathLike[str]) -> Generator[BulkCode, None, None]:
    """Read the code lists of a bulk dataset's ZIP, each row of each list one ``BulkCode``.

    The lists are the members beside the normalized table that end in ``.csv``, which differ
    by dataset, e.g. MDDW's ``..._Elements.csv``, ``..._Flags.csv``, ``..._Indicators.csv``
    and ``..._Surveys.csv``. They give the meaning of the codes that ``parse_bulk_csv``'s
    rows print: ``{code.flag: code.description for code in parse_bulk_codes(path) if
    code.flag}`` holds the flags. Nothing is joined: a record is its list's row, with the
    list's name in ``member``. A row is looked up by its code, since a list can print a name
    otherwise than the table does, ``"China; mainland"`` for ``"China, mainland"``.

    A generator, as ``parse_bulk_csv`` is: the lists are read in the archive's order as the
    records are taken, and the archive is closed when the generator ends or is closed. The
    archive is checked first, before any row, in the same words: a file that is not a ZIP, or
    one without exactly one member named ``*_All_Data_(Normalized).csv``, is no bulk file and
    is refused at the first ``next``. A list without a row yields nothing, and neither does
    an archive without a list.

    Args:
        path: The ZIP, e.g. ``result.data.path`` of ``download_dataset``, or
            ``"Inputs_LandUse_E_All_Data_(Normalized).zip"``.

    Raises:
        ValidationError: The file is not a whole ZIP file, holds no normalized table or
            more than one, a list is encrypted or compressed by a method that ``zipfile``
            lacks, a list's header names a column twice, a row has more or fewer values
            than the header, as a comma in a cell that is not quoted makes it, or the text
            is not UTF-8 or not CSV. Raised at the first ``next``, or at the row
            where it is found; a damaged archive and text that is not UTF-8 are found as a
            block is read, which can be before the rows ahead of them.
    """
    file = Path(path)
    with _reading(file.name, file.name), zipfile.ZipFile(file) as archive:
        table = _member(archive, file.name)
        for member in archive.infolist():
            name = member.filename
            if member is table or not name.endswith(LIST_SUFFIX):
                continue
            with closing(_rows(archive, file.name, member, strip=True)) as rows:
                for line, record in rows:
                    yield parse(
                        BulkCode,
                        {**record, "member": name},
                        source=SOURCE,
                        endpoint=f"{FILE_KIND} {name} line {line}",
                    )
