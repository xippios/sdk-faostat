"""``GET /{lang}/data/{domain_code}``: ``get_data``, a domain's data.

Reference: ``docs/upstream/openapi/faostat_openapi.yaml``, path ``/{lang}/data/{domain_code}``,
operation ``get_data`` ("FAOSTAT data."): the path parameters ``lang`` and
``domain_code``, and among its query parameters ``area``, ``item``, ``element`` and
``year``, each "Alias for <dimension> dimension codes", and ``output_type`` (``objects``
or ``csv``). The answer is the document's ``DataResponse`` as the recorded answers spell
it (``models.DataResponse``; ``docs/upstream/samples/data_QCL_231_2510_15_2015-2021.json``).

The document does not list the other parameters this wrapper sends, which
``docs/upstream/OBSERVED.md`` notes: ``page_size`` with ``page_number``,
which page the answer; ``area_cs`` and ``item_cs``, the coding system of the codes sent;
``show_codes``, ``show_unit``, ``show_flags``, ``show_notes`` and ``null_values``, the
options the portal sends; and ``filters``, the other dimensions' filters, each under the
dimension's id as ``get_dimensions`` names it (``month=7001``), the parameter that FAOSTAT
filters by. Each filter is a comma list of codes, as upstream takes it
(``year=2015,2016``). The document's ``List1Codes`` to ``List9Codes`` are not wrapped, since
FAOSTAT ignores them where a filter stands beside them and refuses a query by them alone as
one without a filter, nor its ``datasource``, which has one value, the ``PRODUCTION`` that
every answer's ``metadata`` names.

``get_data_no_records`` sends the same request with ``no_records=true``, which the document
names under ``post_datasize`` alone and which FAOSTAT answers on this path with one row, the
number of rows that the query has (``models.NoRecordsResponse``; ``docs/upstream/OBSERVED.md``).

Refusals are mapped once in ``_client.classify``: a query without a filter
(``InvalidRequestError``) and an unknown domain (``NotFoundError``), both HTTP 500
upstream; neither wrapper inspects a status.
"""

from collections.abc import Mapping
from typing import Literal
from urllib.parse import quote

from xippios.core import Answer

from xippios.faostat._client import client
from xippios.faostat.models import DataResponse, NoRecordsResponse

__all__ = ["ENDPOINT", "data_path", "get_data", "get_data_no_records"]

ENDPOINT = "get_data"
"""The operation's ``operationId``."""


def data_path(lang: str, domain_code: str) -> str:
    """``get_data``'s path under ``BASE_URL``, e.g. ``"/en/data/QCL"``."""
    return f"/{quote(lang, safe='')}/data/{quote(domain_code, safe='')}"


def _flag(value: bool | None) -> str | None:
    """A boolean option as upstream takes it, ``"true"`` or ``"false"``; ``None`` unsent."""
    return None if value is None else str(value).lower()


async def get_data(
    lang: str,
    domain_code: str,
    *,
    area: str | None = None,
    item: str | None = None,
    element: str | None = None,
    year: str | None = None,
    filters: Mapping[str, str] | None = None,
    area_cs: str | None = None,
    item_cs: str | None = None,
    page_size: int | None = None,
    page_number: int | None = None,
    show_codes: bool | None = None,
    show_unit: bool | None = None,
    show_flags: bool | None = None,
    show_notes: bool | None = None,
    null_values: bool | None = None,
    output_type: Literal["objects"] | None = None,
) -> Answer[DataResponse]:
    """Call ``get_data``: one domain's rows for the codes given.

    A parameter left ``None`` is not sent.

    Args:
        lang: ``lang``, e.g. ``"en"`` (the document's ``lang`` schema: ``en``, ``fr``,
            ``es``).
        domain_code: ``domain_code``, e.g. ``"QCL"``.
        area: ``area``, area codes as a comma list, e.g. ``"231"``.
        item: ``item``, item codes as a comma list, e.g. ``"15"``.
        element: ``element``, element codes of ``codes/element/{domain_code}`` as a
            comma list, e.g. ``"2510"``.
        year: ``year``, years as a comma list, e.g. ``"2015,2016"``.
        filters: The other dimensions' codes, each a comma list under the dimension's id,
            e.g. ``{"month": "7001"}`` for PP or ``{"survey": "024_2024"}`` for MDDW; not
            in the document, which names ``List1Codes`` to ``List9Codes`` instead. An id
            that names another parameter of this wrapper is the caller's to refuse.
        area_cs: ``area_cs``, the coding system of ``area``, e.g. ``"FAO"`` or ``"M49"``;
            not in the document. The answer then prints the codes under ``Area Code
            (<system>)`` (``Area Code (FAO)`` and ``Area Code (M49)`` recorded).
        item_cs: ``item_cs``, the coding system of ``item``, e.g. ``"FAO"``; not in the
            document. The answer then prints the codes under ``Item Code (<system>)``
            (``Item Code (FAO)`` recorded).
        page_size: ``page_size``, rows per page, e.g. ``2``; not in the document.
        page_number: ``page_number``, the page, from 1, e.g. ``2``; not in the document.
            FAOSTAT answers ``0`` with every row, and the task refuses one below 1.
        show_codes: ``show_codes``; not in the document.
        show_unit: ``show_unit``; not in the document.
        show_flags: ``show_flags``; not in the document.
        show_notes: ``show_notes``; not in the document.
        null_values: ``null_values``; listed in the document under ``post_datasize`` only.
        output_type: ``output_type``, ``"objects"``, the JSON this wrapper parses; the
            document's other value, ``csv``, is no JSON and is not offered.

    Returns:
        Core's ``Answer``: the answer, parsed, as ``payload``, and ``retrieved_at``,
        timezone-aware UTC, on a cache hit the time the entry was stored, else the time
        the answer arrived. An answer that does not parse is not cached.

    Raises:
        InvalidRequestError: No filter was sent (upstream's HTTP 500).
        NotFoundError: No such domain (upstream's HTTP 500).
        UpstreamError: FAOSTAT failed, as it does with HTTP 500 on ``page_number=-1``, after
            the client's tries.
    """
    sent = {
        "area": area,
        "area_cs": area_cs,
        "element": element,
        "item": item,
        "item_cs": item_cs,
        "year": year,
        **(filters or {}),
        "page_size": page_size,
        "page_number": page_number,
        "show_codes": _flag(show_codes),
        "show_unit": _flag(show_unit),
        "show_flags": _flag(show_flags),
        "show_notes": _flag(show_notes),
        "null_values": _flag(null_values),
        "output_type": output_type,
    }
    params = {name: value for name, value in sent.items() if value is not None}
    return await client.get_answer(
        data_path(lang, domain_code), params=params, parse=DataResponse, endpoint=ENDPOINT
    )


async def get_data_no_records(
    lang: str,
    domain_code: str,
    *,
    area: str | None = None,
    item: str | None = None,
    element: str | None = None,
    year: str | None = None,
    filters: Mapping[str, str] | None = None,
    show_codes: bool | None = None,
    show_unit: bool | None = None,
    show_flags: bool | None = None,
    show_notes: bool | None = None,
    null_values: bool | None = None,
    output_type: Literal["objects"] | None = None,
) -> Answer[NoRecordsResponse]:
    """Call ``get_data`` with ``no_records=true``: the number of rows the query has.

    The parameters are ``get_data``'s, each left ``None`` unsent, but the paging and the
    coding systems, which choose a page and the codes printed, not the rows; ``no_records``
    goes after ``filters``, so a filter of that name cannot take its place.

    Args:
        lang: ``lang``, e.g. ``"en"``.
        domain_code: ``domain_code``, e.g. ``"QCL"``.
        area: ``area``, area codes as a comma list, e.g. ``"231"``.
        item: ``item``, item codes as a comma list, e.g. ``"15"``.
        element: ``element``, element codes as a comma list, e.g. ``"2510"``.
        year: ``year``, years as a comma list, e.g. ``"2015,2016"``.
        filters: The other dimensions' codes, each a comma list under the dimension's id,
            as ``get_data`` takes them.
        show_codes: ``show_codes``; not in the document.
        show_unit: ``show_unit``; not in the document.
        show_flags: ``show_flags``; not in the document.
        show_notes: ``show_notes``; not in the document.
        null_values: ``null_values``, which counts the rows of which FAOSTAT holds nothing
            too; listed in the document under ``post_datasize`` only.
        output_type: ``output_type``, ``"objects"``.

    Returns:
        Core's ``Answer``: the count's answer, parsed, as ``payload``, and ``retrieved_at``,
        as ``get_data`` returns them.

    Raises:
        InvalidRequestError: No filter was sent (upstream's HTTP 500).
        NotFoundError: No such domain (upstream's HTTP 500).
    """
    sent = {
        "area": area,
        "element": element,
        "item": item,
        "year": year,
        **(filters or {}),
        "no_records": _flag(True),
        "show_codes": _flag(show_codes),
        "show_unit": _flag(show_unit),
        "show_flags": _flag(show_flags),
        "show_notes": _flag(show_notes),
        "null_values": _flag(null_values),
        "output_type": output_type,
    }
    params = {name: value for name, value in sent.items() if value is not None}
    return await client.get_answer(
        data_path(lang, domain_code), params=params, parse=NoRecordsResponse, endpoint=ENDPOINT
    )
