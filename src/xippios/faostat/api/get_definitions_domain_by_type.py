"""``GET /{lang}/definitions/domain/{domain_code}/{type}``: ``get_definitions_domain_by_type``.

Reference: ``docs/upstream/openapi/faostat_openapi.yaml``, path
``/{lang}/definitions/domain/{domain_code}/{type}``, operation
``get_definitions_domain_by_type`` ("definitions domain by type", "FAOSTAT domain definitions
by type."): the path parameters ``lang``, ``domain_code`` and ``type``, and the query
parameters ``datasource``, ``output_type`` and, once more, ``domain_code`` and ``type``. The
document gives the answer as a bare object, and each type prints columns of its own
(``docs/upstream/OBSERVED.md``), which ``models.Definition`` holds
(``tests/fixtures/get_definitions_domain_by_type/``). They are the columns that
``get_definitions_by_type`` prints for the type, without the dataset's code and name, and
``models.definitions_in`` reads them in French and Spanish by their places likewise.

The path is sent without a query, as recorded: ``datasource`` is left out, since the answer's
``metadata`` names one, ``PRODUCTION``, the query's ``domain_code`` and ``type``, since they
repeat the path's and FAOSTAT answers without them, and ``output_type``, for which the document
gives neither a value nor a description, since FAOSTAT answers objects without it.

FAOSTAT answers a type that the dataset lacks with HTTP 500 and no body, which
``_client.classify`` maps to ``NotFoundError``, so the client does not ask again.
"""

from urllib.parse import quote

from xippios.core import Answer

from xippios.faostat._client import client
from xippios.faostat.models import DefinitionsResponse, definition_headers, definitions_in

__all__ = ["ENDPOINT", "definitions_domain_by_type_path", "get_definitions_domain_by_type"]

ENDPOINT = "get_definitions_domain_by_type"
"""The operation's ``operationId``."""


def definitions_domain_by_type_path(lang: str, domain_code: str, type: str) -> str:
    """The operation's path under ``BASE_URL``, e.g. ``"/en/definitions/domain/QCL/unit"``."""
    return (
        f"/{quote(lang, safe='')}/definitions/domain/{quote(domain_code, safe='')}"
        f"/{quote(type, safe='')}"
    )


async def get_definitions_domain_by_type(
    lang: str, domain_code: str, type: str
) -> Answer[DefinitionsResponse]:
    """Call ``get_definitions_domain_by_type``: one type's definitions of a dataset.

    Args:
        lang: ``lang``, e.g. ``"en"`` (the document's ``lang`` schema: ``en``, ``fr``,
            ``es``).
        domain_code: ``domain_code``, a dataset's code, e.g. ``"QCL"``.
        type: ``type``, a code that ``get_definitions_domain`` lists for the dataset, e.g.
            ``"unit"``.

    Returns:
        Core's ``Answer``: the answer, parsed, as ``payload``, in upstream's order, and
        ``retrieved_at``, timezone-aware UTC, on a cache hit the time the entry was stored,
        else the time the answer arrived. An answer that does not parse is not cached.

    Raises:
        NotFoundError: FAOSTAT answered HTTP 500 with no body, as it answers a type that the
            dataset lacks; one request, not tried again.
    """
    return await client.get_answer(
        definitions_domain_by_type_path(lang, domain_code, type),
        parse=definitions_in(lang, definition_headers(type, dataset=True)),
        endpoint=ENDPOINT,
    )
