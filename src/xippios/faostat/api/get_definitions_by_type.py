"""``GET /{lang}/definitions/types/{type}``: ``get_definitions_by_type``, one type's definitions.

Reference: ``docs/upstream/openapi/faostat_openapi.yaml``, path
``/{lang}/definitions/types/{type}``, operation ``get_definitions_by_type`` ("definitions by
type", "FAOSTAT definitions by type."): the path parameters ``lang`` and ``type``, and the
query parameters ``datasource`` and ``type`` once more. The document gives the answer as a
bare object, and each type prints columns of its own (``docs/upstream/OBSERVED.md``), which
``models.Definition`` holds (``tests/fixtures/get_definitions_by_type/``). In French and
Spanish FAOSTAT translates the headers, so ``models.definitions_in`` reads those rows by the
places of the type's columns.

The definitions are those of all of FAOSTAT's data: where a type differs by dataset, as
``element`` and ``item`` do, each row names its dataset. ``get_definitions_domain_by_type``
answers those of one dataset. The path is sent without a query, as recorded: ``datasource`` is
left out, since the answer's ``metadata`` names one, ``PRODUCTION``, and the query's ``type``,
since it repeats the path's and FAOSTAT answers without it.

FAOSTAT answers a type that it does not have with HTTP 500 and no body, which
``_client.classify`` maps to ``NotFoundError``, so the client does not ask again.
"""

from urllib.parse import quote

from xippios.core import Answer

from xippios.faostat._client import client
from xippios.faostat.models import DefinitionsResponse, definition_headers, definitions_in

__all__ = ["ENDPOINT", "definitions_by_type_path", "get_definitions_by_type"]

ENDPOINT = "get_definitions_by_type"
"""The operation's ``operationId``."""


def definitions_by_type_path(lang: str, type: str) -> str:
    """The operation's path under ``BASE_URL``, e.g. ``"/en/definitions/types/unit"``."""
    return f"/{quote(lang, safe='')}/definitions/types/{quote(type, safe='')}"


async def get_definitions_by_type(lang: str, type: str) -> Answer[DefinitionsResponse]:
    """Call ``get_definitions_by_type``: one type's definitions, in upstream's order.

    Args:
        lang: ``lang``, e.g. ``"en"`` (the document's ``lang`` schema: ``en``, ``fr``,
            ``es``).
        type: ``type``, a code that ``get_definitions_types`` lists, e.g. ``"unit"``.

    Returns:
        Core's ``Answer``: the answer, parsed, as ``payload``, and ``retrieved_at``,
        timezone-aware UTC, on a cache hit the time the entry was stored, else the time
        the answer arrived. An answer that does not parse is not cached.

    Raises:
        NotFoundError: FAOSTAT answered HTTP 500 with no body, as it answers a type that it
            does not have; one request, not tried again.
    """
    return await client.get_answer(
        definitions_by_type_path(lang, type),
        parse=definitions_in(lang, definition_headers(type, dataset=False)),
        endpoint=ENDPOINT,
    )
