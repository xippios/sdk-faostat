"""``GET /{lang}/bulkdownloads/{domain_code}/``: ``get_bulkdownloads``, a dataset's bulk files.

Reference: ``docs/upstream/openapi/faostat_openapi.yaml``, path
``/{lang}/bulkdownloads/{domain_code}/``, operation ``get_bulkdownloads`` ("Bulk Downloads",
"List of available bulk downloads."): the path parameters ``lang`` and ``domain_code``, and
the query parameters ``datasource`` and ``domain_code`` once more. The document's rows hold
``code``, ``content``, ``date``, ``filename`` and ``label``; the recorded ones hold other
keys, ``DomainCode``, ``FileContent``, ``CreatedDate``, ``FileName`` and their like
(``docs/upstream/OBSERVED.md``), which ``models.BulkDownload`` mirrors.

The files lie on ``bulks-faostat.fao.org``, and the list of them is the API's, asked for with
the account. The catalogue on that host (``api.datasets_e``) names one ZIP of each dataset,
its normalized one, which stands in this list too; the ZIPs of all its data in the other
form, of its area groups and of each region stand here alone.

The path is sent with the document's closing slash and without a query, as recorded.
``datasource`` is left out, since the answer's ``metadata`` names one, ``PRODUCTION``, and
the query's ``domain_code``, since it repeats the path's and FAOSTAT answers without it.
"""

from urllib.parse import quote

from xippios.core import Answer

from xippios.faostat._client import client
from xippios.faostat.models import BulkDownloadsResponse

__all__ = ["ENDPOINT", "bulkdownloads_path", "get_bulkdownloads"]

ENDPOINT = "get_bulkdownloads"
"""The operation's ``operationId``."""


def bulkdownloads_path(lang: str, domain_code: str) -> str:
    """``get_bulkdownloads``'s path under ``BASE_URL``, e.g. ``"/en/bulkdownloads/QCL/"``."""
    return f"/{quote(lang, safe='')}/bulkdownloads/{quote(domain_code, safe='')}/"


async def get_bulkdownloads(lang: str, domain_code: str) -> Answer[BulkDownloadsResponse]:
    """Call ``get_bulkdownloads``: a dataset's bulk files, in upstream's order.

    Args:
        lang: ``lang``, e.g. ``"en"`` (the document's ``lang`` schema: ``en``, ``fr``,
            ``es``).
        domain_code: ``domain_code``, a dataset's code, e.g. ``"QCL"``.

    Returns:
        Core's ``Answer``: the answer, parsed, as ``payload``, and ``retrieved_at``,
        timezone-aware UTC, on a cache hit the time the entry was stored, else the time
        the answer arrived. A dataset that FAOSTAT does not have is an empty list, as
        FAOSTAT answers it. An answer that does not parse is not cached.
    """
    return await client.get_answer(
        bulkdownloads_path(lang, domain_code), parse=BulkDownloadsResponse, endpoint=ENDPOINT
    )
