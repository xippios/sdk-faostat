"""``GET /{lang}/codes/{dimension_id}/{domain_code}``: ``getCodeList``, a dimension's codes.

Reference: ``docs/upstream/openapi/faostat_openapi.yaml``, path
``/{lang}/codes/{dimension_id}/{domain_code}``, operation ``getCodeList`` ("Returns
FAOSTAT code list": "Get the code list (e.g. countries, regions, or special groups),
used to describe a selected dimension (dimension_id) of a given domain (domain_code)"):
the path parameters ``lang``, ``dimension_id`` (the document's example ``countries``)
and ``domain_code`` (``QCL``), and the query parameter ``show_lists``, a boolean, "When
true (default), it includes details about which lists (e.g., M49, FAO, ISO3) the codes
belong to". The answer is the document's ``CodeResponse`` (``models.CodeResponse``;
``docs/upstream/samples/codes_element_QCL.json``).

``dimension_id`` takes the ids ``get_dimensions`` answers for a domain: the dimensions
``area``, ``element``, ``item`` and ``year`` of QCL, which the data endpoint's filters
are named after, and their subdimensions, ``countries``, ``regions`` and
``specialgroups`` under ``area`` (``docs/upstream/samples/dimensions_QCL.json``).
Other datasets name other dimensions: PP adds ``month``, MDDW has ``survey`` and no
``item``, FS ``year3`` and no ``year``. Recorded under ``tests/fixtures/get_code_list/``:
QCL's ``area``, ``element``, ``item``, ``countries`` and ``year``, its ``element`` in
French and its ``area`` with ``show_lists=false``, and PP's ``month``, MDDW's ``survey``
and FS's ``year3``.

FAOSTAT answers an unknown dataset, an unknown dimension and a dimension that the dataset
lacks alike, with HTTP 500 and no body (``docs/upstream/OBSERVED.md``), which
``_client.classify`` maps to ``NotFoundError``, so the client does not ask again.

The document's other operation on codes, ``get_codes`` (``/{lang}/codes/{id}/{domain_code}/``),
is not wrapped, since it repeats this one: its path is this path with a closing slash, and it
answered QCL's ``area`` with the same records in the same order (``docs/upstream/OBSERVED.md``).
Its query parameters ``report_code``, ``whitelist`` and ``blacklist``, which this one lacks,
stand in the document without a description.
"""

from urllib.parse import quote

from xippios.core import Answer

from xippios.faostat._client import client
from xippios.faostat.models import CodeResponse

__all__ = ["ENDPOINT", "code_list_path", "get_code_list"]

ENDPOINT = "getCodeList"
"""The operation's ``operationId``."""


def code_list_path(lang: str, dimension_id: str, domain_code: str) -> str:
    """``getCodeList``'s path under ``BASE_URL``, e.g. ``"/en/codes/element/QCL"``."""
    return (
        f"/{quote(lang, safe='')}/codes/{quote(dimension_id, safe='')}"
        f"/{quote(domain_code, safe='')}"
    )


async def get_code_list(
    lang: str, dimension_id: str, domain_code: str, *, show_lists: bool | None = None
) -> Answer[CodeResponse]:
    """Call ``getCodeList``: the codes of one dimension of a domain, in upstream's order.

    A parameter left ``None`` is not sent, so upstream's default applies.

    Args:
        lang: ``lang``, e.g. ``"en"`` (the document's ``lang`` schema: ``en``, ``fr``,
            ``es``).
        dimension_id: ``dimension_id``, a dimension or subdimension id of the domain as
            ``get_dimensions`` lists it, e.g. ``"area"``, ``"element"``, ``"item"`` or
            ``"countries"``.
        domain_code: ``domain_code``, e.g. ``"QCL"``.
        show_lists: ``show_lists``, sent as ``"true"`` or ``"false"``; the document's
            default is true.

    Returns:
        Core's ``Answer``: the answer, parsed, as ``payload``, and ``retrieved_at``,
        timezone-aware UTC, on a cache hit the time the entry was stored, else the time
        the answer arrived. An answer that does not parse is not cached.

    Raises:
        NotFoundError: FAOSTAT answered HTTP 500 with no body, as it answers an unknown
            dataset, an unknown dimension and a dimension that the dataset lacks; one
            request, not tried again.
    """
    params = {} if show_lists is None else {"show_lists": str(show_lists).lower()}
    path = code_list_path(lang, dimension_id, domain_code)
    return await client.get_answer(
        path, params=params or None, parse=CodeResponse, endpoint=ENDPOINT
    )
