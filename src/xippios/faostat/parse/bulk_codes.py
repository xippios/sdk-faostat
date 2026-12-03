"""The code lists of a bulk dataset's ZIP, read row by row by ``parse_bulk_codes``.

The file kind ``bulk-codes``: the small code lists that stand beside the normalized table in
the ZIP ``download_dataset`` writes (``<Name>_E_AreaCodes.csv``, ``_Elements.csv``,
``_Flags.csv``, ``_ItemCodes.csv``; MDDW's ``_Indicators.csv`` and ``_Surveys.csv``), as
``docs/upstream/OBSERVED.md`` notes (the samples under ``tests/fixtures/files/bulk-codes/``,
copies of two ZIPs under ``bulk-csv/``, since one ZIP holds both file kinds). The table is
the file kind ``bulk-csv``, which ``parse/bulk_csv.py`` reads; the lists are the archive's
other members that end in ``.csv``, each read in the archive's order and as the table is,
its rows lazily and its header first, through that module's readers of the archive and its
members, so that an archive that is no bulk file is refused in the table's parser's words.
Those of MDDW and TCLI are UTF-8 without a byte order mark, comma-separated, lines ending in
CRLF, a header row and one row per code, no cell quoted. MDDW's ``_Flags.csv`` and the
first rows of TCLI's ``_AreaCodes.csv``::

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

A list that ``zipfile`` reads only with a password or in a compression it lacks (Deflate64,
say) is refused with ``ValidationError`` naming it, as a damaged one is, where ``zipfile``
raises a bare ``RuntimeError`` or ``NotImplementedError``: the parser asks for no password,
and none of the samples is encrypted or so compressed.
"""

import os
import zipfile
from collections.abc import Generator
from contextlib import closing
from pathlib import Path

from xippios.core import parse

from xippios.faostat._client import SOURCE
from xippios.faostat.models import BulkCode
from xippios.faostat.parse.bulk_csv import _member, _reading, _rows

__all__ = ["FILE_KIND", "LIST_SUFFIX", "parse_bulk_codes"]

FILE_KIND = "bulk-codes"
"""The file kind, named in a parse error and in the samples' directory."""

LIST_SUFFIX = ".csv"
"""How the name of each code list beside the table ends, e.g. ``..._E_Flags.csv``."""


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
