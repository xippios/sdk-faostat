"""``GET /{lang}/definitions/domain/{domain_code}``: ``get_definitions_domain``, its types.

Reference: ``docs/upstream/openapi/faostat_openapi.yaml``, path
``/{lang}/definitions/domain/{domain_code}``, operation ``get_definitions_domain``
("definitions domain", "FAOSTAT domain definitions."): the path parameters ``lang`` and
``domain_code``, and the query parameters ``datasource`` and ``domain_code`` once more. The
document gives the answer as a bare object, so ``models.DefinitionTypesResponse`` mirrors the
recorded one (``tests/fixtures/get_definitions_domain/QCL.json``).

The answer lists the types of definitions that the dataset has, not the definitions, which
``get_definitions_domain_by_type`` answers for each. The list is the dataset's own: it can
name types that ``get_definitions_types`` lacks and lack some that it names
(``docs/upstream/OBSERVED.md``). The path is sent without a query, as recorded:
``datasource`` is left out, since the answer's ``metadata`` names one, ``PRODUCTION``, and the
query's ``domain_code``, since it repeats the path's and FAOSTAT answers without it.
"""

from urllib.parse import quote

from xippios.core import Answer

from xippios.faostat._client import client
from xippios.faostat.models import DefinitionTypesResponse

__all__ = ["ENDPOINT", "definitions_domain_path", "get_definitions_domain"]

ENDPOINT = "get_definitions_domain"
"""The operation's ``operationId``."""


def definitions_domain_path(lang: str, domain_code: str) -> str:
    """The operation's path under ``BASE_URL``, e.g. ``"/en/definitions/domain/QCL"``."""
    return f"/{quote(lang, safe='')}/definitions/domain/{quote(domain_code, safe='')}"


async def get_definitions_domain(lang: str, domain_code: str) -> Answer[DefinitionTypesResponse]:
    """Call ``get_definitions_domain``: a dataset's types of definitions, in upstream's order.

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
        definitions_domain_path(lang, domain_code),
        parse=DefinitionTypesResponse,
        endpoint=ENDPOINT,
    )
