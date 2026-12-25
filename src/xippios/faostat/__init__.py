"""Public API: ``__version__`` and the task functions re-exported here (conventions §2).

Upstream: FAOSTAT.
"""

from xippios.faostat._version import __version__
from xippios.faostat.tasks import (
    count_data,
    download_dataset,
    get_data,
    get_metadata,
    get_series,
    list_bulk_datasets,
    list_bulk_downloads,
    list_codes,
    list_definition_types,
    list_definitions,
    list_dimensions,
    list_domains,
)

__all__ = [
    "__version__",
    "count_data",
    "download_dataset",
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
]
