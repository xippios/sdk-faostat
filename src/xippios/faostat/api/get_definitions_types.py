"""``GET /{lang}/definitions/types``: ``get_definitions_types``, the types of definitions.

Reference: ``docs/upstream/openapi/faostat_openapi.yaml``, path ``/{lang}/definitions/types``,
operation ``get_definitions_types`` ("definitions types", "FAOSTAT definitions types."): the
path parameter ``lang`` and the query parameter ``datasource``. The document gives the answer
as a bare object, so ``models.DefinitionTypesResponse`` mirrors the recorded one
(``tests/fixtures/get_definitions_types/all.json``).

These are the types of all of FAOSTAT's data, each of which ``get_definitions_by_type`` takes.
A dataset has a list of its own, ``get_definitions_domain``'s, which can name others
(``docs/upstream/OBSERVED.md``). The path is sent without a query, as recorded:
``datasource`` is left out, since the answer's ``metadata`` names one, ``PRODUCTION``.
"""

from urllib.parse import quote

from xippios.core import Answer

from xippios.faostat._client import client
from xippios.faostat.models import DefinitionTypesResponse

__all__ = ["ENDPOINT", "definitions_types_path", "get_definitions_types"]

ENDPOINT = "get_definitions_types"
"""The operation's ``operationId``."""


def definitions_types_path(lang: str) -> str:
    """``get_definitions_types``'s path under ``BASE_URL``, e.g. ``"/en/definitions/types"``."""
    return f"/{quote(lang, safe='')}/definitions/types"


async def get_definitions_types(lang: str) -> Answer[DefinitionTypesResponse]:
    """Call ``get_definitions_types``: the types of all data's definitions, in upstream's order.

    Args:
        lang: ``lang``, e.g. ``"en"`` (the document's ``lang`` schema: ``en``, ``fr``,
            ``es``).

    Returns:
        Core's ``Answer``: the answer, parsed, as ``payload``, and ``retrieved_at``,
        timezone-aware UTC, on a cache hit the time the entry was stored, else the time
        the answer arrived. An answer that does not parse is not cached.
    """
    return await client.get_answer(
        definitions_types_path(lang), parse=DefinitionTypesResponse, endpoint=ENDPOINT
    )
