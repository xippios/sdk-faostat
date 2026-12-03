"""File parsers, layer 1 beside ``api/``: one module per file kind (conventions §2).

Each module has one function, ``parse_<file_kind>(path) -> list[Model]``, or an iterator
of models for a bulk file kind (sdk-core ADR-0020); a parser's library is this package's
dependency, declared in ``pyproject.toml``, never core's. A bulk dataset's ZIP holds two file
kinds, each read row by row through core's ``decode_csv`` by a generator: ``bulk_csv`` reads
the file kind ``bulk-csv``, its normalized table (``parse_bulk_csv``), and ``bulk_codes`` the
file kind ``bulk-codes``, the code lists beside it (``parse_bulk_codes``).
"""

from xippios.faostat.parse.bulk_codes import parse_bulk_codes
from xippios.faostat.parse.bulk_csv import parse_bulk_csv

__all__ = ["parse_bulk_codes", "parse_bulk_csv"]
