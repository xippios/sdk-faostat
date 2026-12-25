"""``GET /{lang}/metadata/{domain_code}``: ``get_metadata``, a dataset's metadata.

Reference: ``docs/upstream/openapi/faostat_openapi.yaml``, path
``/{lang}/metadata/{domain_code}``, operation ``get_metadata`` ("metadata", "FAOSTAT
metadata."): the path parameters ``lang`` and ``domain_code``, and the query parameter
``datasource``. The document gives the answer as a bare object, so ``models.MetadataResponse``
mirrors the recorded ones (``tests/fixtures/get_metadata/QCL.json``).

The path is sent without a query, as recorded: ``datasource`` is left out, since the answer's
``metadata`` names one, ``PRODUCTION``.
"""

from urllib.parse import quote

from xippios.core import Answer

from xippios.faostat._client import client
from xippios.faostat.models import MetadataResponse

__all__ = ["ENDPOINT", "get_metadata", "metadata_path"]

ENDPOINT = "get_metadata"
"""The operation's ``operationId``."""


def metadata_path(lang: str, domain_code: str) -> str:
    """``get_metadata``'s path under ``BASE_URL``, e.g. ``"/en/metadata/QCL"``."""
    return f"/{quote(lang, safe='')}/metadata/{quote(domain_code, safe='')}"


async def get_metadata(lang: str, domain_code: str) -> Answer[MetadataResponse]:
    """Call ``get_metadata``: the entries of a dataset's metadata, in upstream's order.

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
        metadata_path(lang, domain_code), parse=MetadataResponse, endpoint=ENDPOINT
    )
