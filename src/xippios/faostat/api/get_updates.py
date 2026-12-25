"""``GET /{lang}/updates/{domain_code}/``: ``get_updates``, a dataset's history of updates.

Reference: ``docs/upstream/openapi/faostat_openapi.yaml``, path
``/{lang}/updates/{domain_code}/``, operation ``get_updates`` ("History Updates", "Domain
History Updates."): the path parameters ``lang`` and ``domain_code``, and the query
parameters ``datasource`` and ``domain_code`` once more. The answer is a list of updates,
each with ``Date_Update``, ``DomainCode``, ``Note`` and ``Update_Type``
(``models.UpdatesResponse``).

FAOSTAT refused the history of each of its datasets that it was asked for, with HTTP 500 and
no body, and answered an unknown dataset with an empty list (``docs/upstream/OBSERVED.md``).
So no task calls this wrapper, and the task waits for the day FAOSTAT answers a history
(https://github.com/xippios/sdk-faostat/issues/39). Since the unknown dataset is the empty
list, the refusal is no ``NotFoundError``, as the same answer is for a structure or a code
list: ``_client.classify`` leaves it to core's mapping, ``UpstreamError``.

The path is sent with the document's closing slash and without a query, as recorded.
``datasource`` is left out, since the answer's ``metadata`` names one, ``PRODUCTION``, and
the query's ``domain_code``, since it repeats the path's.
"""

from urllib.parse import quote

from xippios.core import Answer

from xippios.faostat._client import client
from xippios.faostat.models import UpdatesResponse

__all__ = ["ENDPOINT", "get_updates", "updates_path"]

ENDPOINT = "get_updates"
"""The operation's ``operationId``."""


def updates_path(lang: str, domain_code: str) -> str:
    """``get_updates``'s path under ``BASE_URL``, e.g. ``"/en/updates/QCL/"``."""
    return f"/{quote(lang, safe='')}/updates/{quote(domain_code, safe='')}/"


async def get_updates(lang: str, domain_code: str) -> Answer[UpdatesResponse]:
    """Call ``get_updates``: a dataset's updates, in upstream's order.

    Args:
        lang: ``lang``, e.g. ``"en"`` (the document's ``lang`` schema: ``en``, ``fr``,
            ``es``).
        domain_code: ``domain_code``, a dataset's code, e.g. ``"QCL"``.

    Returns:
        Core's ``Answer``: the answer, parsed, as ``payload``, and ``retrieved_at``,
        timezone-aware UTC, on a cache hit the time the entry was stored, else the time
        the answer arrived. A dataset that FAOSTAT does not have is an empty list, as
        FAOSTAT answers it. An answer that does not parse is not cached.

    Raises:
        UpstreamError: FAOSTAT answered HTTP 500 with no body, as it answered for each of
            its datasets that it was asked for; core's client has then sent the request
            four times, as it does any read after a 5xx.
    """
    return await client.get_answer(
        updates_path(lang, domain_code), parse=UpdatesResponse, endpoint=ENDPOINT
    )
