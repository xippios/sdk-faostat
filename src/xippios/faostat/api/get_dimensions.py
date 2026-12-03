"""``GET /{lang}/dimensions/{domain_code}``: ``get_dimensions``, a dataset's structure.

Reference: ``docs/upstream/openapi/faostat_openapi.yaml``, path
``/{lang}/dimensions/{domain_code}/``, operation ``get_dimensions`` ("Domain Structure",
"Definition of FAOSTAT domain"): the path parameters ``lang`` and ``domain_code``, and the
query parameters ``datasource``, ``report_code``, ``domain_code`` once more and ``full``, a
boolean, "Returns the full dimension object", false by default. The document gives the
answer as a list of strings; the answer is its ``DimensionsResponse`` schema
(``models.DimensionsResponse``; ``tests/fixtures/get_dimensions/QCL.json``).

The path is sent without the document's closing slash and without a query, as recorded.
The query parameters are left out: ``full`` adds names of FAOSTAT's procedure
(``List1Codes``) that the data query ignores and the portal's form options, ``report_code``
belongs to the report tables, which the package does not wrap, and ``datasource`` and the
query's ``domain_code`` repeat what the path and the default say. An unknown dataset is
answered with HTTP 500 and no body, which ``_client.classify`` maps to ``NotFoundError``.
"""

from urllib.parse import quote

from xippios.core import Answer

from xippios.faostat._client import client
from xippios.faostat.models import DimensionsResponse

__all__ = ["ENDPOINT", "dimensions_path", "get_dimensions"]

ENDPOINT = "get_dimensions"
"""The operation's ``operationId``."""


def dimensions_path(lang: str, domain_code: str) -> str:
    """``get_dimensions``'s path under ``BASE_URL``, e.g. ``"/en/dimensions/QCL"``."""
    return f"/{quote(lang, safe='')}/dimensions/{quote(domain_code, safe='')}"


async def get_dimensions(lang: str, domain_code: str) -> Answer[DimensionsResponse]:
    """Call ``get_dimensions``: a dataset's dimensions and their parts, in upstream's order.

    Args:
        lang: ``lang``, e.g. ``"en"`` (the document's ``lang`` schema: ``en``, ``fr``,
            ``es``).
        domain_code: ``domain_code``, a dataset's code, e.g. ``"QCL"``.

    Returns:
        Core's ``Answer``: the answer, parsed, as ``payload``, and ``retrieved_at``,
        timezone-aware UTC, on a cache hit the time the entry was stored, else the time
        the answer arrived. An answer that does not parse is not cached.
    """
    return await client.get_answer(
        dimensions_path(lang, domain_code), parse=DimensionsResponse, endpoint=ENDPOINT
    )
