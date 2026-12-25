"""Pydantic models mirroring upstream's payloads, one ``UpstreamModel`` per object.

Conventions §3 and ``/add-endpoint`` give the rules.

The names come from the OpenAPI document (``docs/upstream/openapi/faostat_openapi.yaml``)
where its schemas match the answers, and from the recorded answers where they do not
(``docs/upstream/OBSERVED.md``: the answers' field names differ from the document's
schemas). ``Auth`` and ``AuthenticationResult`` are ``auth_login``'s answer, the
document's ``Auth`` schema; ``DataResponse`` with ``DataMetadata``, ``DsdColumn`` and
``DataRecord`` is ``get_data``'s, the document's ``DataResponse`` schema as the recorded
answers spell it (``docs/upstream/samples/data_QCL_231_2510_15_2015-2021.json``), and
``NoRecordsResponse`` with ``NoRecords`` its answer to ``no_records=true``, a parameter
that the document names under ``post_datasize`` alone, whose schema there is not the
answer's (``tests/fixtures/get_data/QCL_2510_no_records.json``);
``GroupsAndDomainsResponse`` with ``Metadata`` and ``Domain`` is
``get_groupsanddomains``'s, the document's ``GroupsAndDomainsResponse`` and
``DomainMetadata`` schemas (``docs/upstream/samples/groupsanddomains.json``);
``CodeResponse`` with ``CodeItem`` is ``getCodeList``'s, the document's ``CodeResponse``
and ``CodeItem`` schemas (``docs/upstream/samples/codes_element_QCL.json``);
``DimensionsResponse`` with ``Dimension``, ``Subdimension`` and ``Options`` is
``get_dimensions``'s, the document's schemas of the same names
(``tests/fixtures/get_dimensions/QCL.json``, and ``QCL_full.json`` with ``full=true``);
``UpdatesResponse`` with ``HistoryUpdate`` is ``get_updates``'s, whose rows the document
describes under no schema name of their own and no recorded answer holds
(``tests/fixtures/get_updates/XXX_unknown_domain.json``, an empty list);
``DefinitionTypesResponse`` with ``DefinitionType`` is the answer of
``get_definitions_types`` and ``get_definitions_domain``, and ``DefinitionsResponse`` with
``Definition`` that of ``get_definitions_by_type`` and ``get_definitions_domain_by_type``, four
operations whose answers the document describes as bare objects, so their fields are those
that the recorded answers print (``tests/fixtures/get_definitions_domain/QCL.json``,
``tests/fixtures/get_definitions_by_type/unit.json``), and ``definitions_in`` reads the
second in another language than English by the places of its columns;
``MetadataResponse`` with ``MetadataEntry`` is ``get_metadata``'s, a bare object in the
document too, its fields those of the recorded answers
(``tests/fixtures/get_metadata/QCL.json``);
``BulkDownloadsResponse`` with ``BulkDownload`` is ``get_bulkdownloads``'s, whose recorded
rows hold other keys than the document's (``tests/fixtures/get_bulkdownloads/QCL.json``).
``Lang`` is the document's ``lang`` and ``Section`` its ``section``. Each field is upstream's
name snake_cased, the upstream spelling accepted with ``validation_alias``, so every output
surface stays snake_case.

Three models mirror the bulk downloads, which are files on ``bulks-faostat.fao.org``, not
answers of the API: ``DatasetsCatalogue`` with ``Datasets`` and ``BulkDataset`` is the
catalogue ``datasets_E.json`` (``docs/upstream/bulk/datasets_E.json``),
``BulkRecord`` one row of a dataset's normalized CSV, ``<Name>_E_All_Data_(Normalized).csv``
in its ZIP, and ``BulkCode`` one row of a code list beside it, ``<Name>_E_Flags.csv`` say,
the fields the files' headers snake_cased (sdk-core ADR-0020, decision 2).
"""

import re
from collections.abc import Mapping, Sequence
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from functools import partial
from typing import Annotated, Any, cast

from pydantic import (
    BeforeValidator,
    Field,
    SecretStr,
    SerializerFunctionWrapHandler,
    computed_field,
    model_serializer,
    model_validator,
)
from xippios.core import NamedBy, UpstreamModel, parse_decimal

__all__ = [
    "Auth",
    "AuthenticationResult",
    "BulkCode",
    "BulkDataset",
    "BulkDownload",
    "BulkDownloadsResponse",
    "BulkRecord",
    "CodeItem",
    "CodeResponse",
    "DataMetadata",
    "DataRecord",
    "DataResponse",
    "Datasets",
    "DatasetsCatalogue",
    "Definition",
    "DefinitionType",
    "DefinitionTypesResponse",
    "DefinitionsResponse",
    "Dimension",
    "DimensionsResponse",
    "Domain",
    "DsdColumn",
    "GroupsAndDomainsResponse",
    "HistoryUpdate",
    "Lang",
    "Metadata",
    "MetadataEntry",
    "MetadataResponse",
    "NoRecords",
    "NoRecordsResponse",
    "Section",
    "Subdimension",
    "UpdatesResponse",
]


class _KeepsColumns(UpstreamModel):
    """A model that keeps every column no field of its own names in its ``columns``.

    ``DataRecord``, ``CodeItem``, ``DefinitionType``, ``Definition``, ``MetadataEntry``,
    ``HistoryUpdate``, ``BulkRecord`` and ``BulkCode`` share it: each declares ``columns``
    itself, last, and the validator below fills it with the keys that no field and no
    ``validation_alias`` names, under upstream's names, as sent and in the record's order
    (sdk-core ADR-0028: nothing dropped), so a named column is never there too.
    """

    @model_validator(mode="before")
    @classmethod
    def _other_columns(cls, data: Any) -> Any:
        """``data`` with the keys no field names gathered into ``columns``.

        A mapping that carries ``columns`` already (a record dumped by field name) is
        taken as it is.
        """
        if not isinstance(data, Mapping) or "columns" in data:
            return data
        named = set(cls.model_fields)
        named |= {
            field.validation_alias
            for field in cls.model_fields.values()
            if isinstance(field.validation_alias, str)
        }
        others = {header: value for header, value in data.items() if header not in named}
        return {**data, "columns": others}


class _LeavesOutUnprinted(UpstreamModel):
    """A model whose dump leaves out every field that the record does not print.

    ``Definition``, ``Dimension`` and ``Subdimension`` share it: their fields depend on what
    was asked for, so one that is absent is ``None`` in Python, or its default, and no key of
    the served JSON, which holds the record's own keys alone.
    """

    # No return annotation, on purpose: pydantic then reads the schema of a dump from the
    # fields, each an optional property, where ``-> Any`` would make it a dump of any shape.
    @model_serializer(mode="wrap")
    def _printed_columns(self, handler: SerializerFunctionWrapHandler):  # type: ignore[no-untyped-def]  # noqa: ANN202
        """The dump, each field left out that the record does not print."""
        dumped = handler(self)
        if isinstance(dumped, dict):
            for name in type(self).model_fields:
                if name not in self.model_fields_set:
                    dumped.pop(name, None)
        return dumped


class AuthenticationResult(UpstreamModel):
    """The tokens of a login: ``auth_login``'s ``AuthenticationResult``, issued by Cognito.

    The three tokens are ``SecretStr``, masked in every ``repr`` and dump; the package
    keeps the access token alone (``_client.LoginAuth``).

    Attributes:
        access_token: The token a request sends as ``Authorization: Bearer <token>``;
            upstream's ``AccessToken``.
        expires_in: Seconds the access token lives, e.g. ``3600``; upstream's ``ExpiresIn``.
        id_token: The identity token, which carries the account's e-mail; upstream's
            ``IdToken``. Never kept.
        refresh_token: Upstream's ``RefreshToken``; never kept.
        token_type: The kind of token, e.g. ``"Bearer"``; upstream's ``TokenType``.
    """

    access_token: SecretStr = Field(validation_alias="AccessToken")
    expires_in: int = Field(validation_alias="ExpiresIn")
    id_token: SecretStr = Field(validation_alias="IdToken")
    refresh_token: SecretStr = Field(validation_alias="RefreshToken")
    token_type: str = Field(validation_alias="TokenType")


class Auth(UpstreamModel):
    """``auth_login``'s answer: the document's ``Auth`` schema.

    Attributes:
        authentication_result: The tokens; upstream's ``AuthenticationResult``.
        challenge_parameters: Upstream's ``ChallengeParameters``, an object the document
            leaves untyped, empty in the recorded login.
    """

    authentication_result: AuthenticationResult = Field(validation_alias="AuthenticationResult")
    challenge_parameters: Mapping[str, Any] = Field(
        default_factory=dict, validation_alias="ChallengeParameters"
    )


class DsdColumn(UpstreamModel):
    """One column of a data answer's structure, ``metadata.dsd``.

    Attributes:
        label: The column's header, e.g. ``"Area Code"``.
        type: What the column holds, e.g. ``"code"``, ``"label"``, ``"unit"``,
            ``"value"``, ``"flag"`` or ``"flag_label"``.
        key: The record's key for the column, e.g. ``"Area Code"``.
        dimension_id: The dimension the column belongs to, e.g. ``"area"``; ``None`` for
            ``Domain Code``, ``Domain`` and ``Note``, which name none.
        data_type: The column's data type, e.g. ``"string"`` (every column of the
            recorded answers, ``Value`` included).
    """

    label: str
    type: str
    key: str
    dimension_id: str | None = None
    data_type: str


class Metadata(UpstreamModel):
    """An answer's ``metadata``: the document's ``Metadata`` schema.

    Attributes:
        processing_time: Milliseconds upstream took, e.g. ``89``; changes on every request.
        datasource: The database answered from, e.g. ``"PRODUCTION"``.
        output_type: The answer's form, e.g. ``"OBJECTS"``.
    """

    processing_time: int
    datasource: str
    output_type: str


class DataMetadata(Metadata):
    """A data answer's ``metadata``: ``Metadata`` and the answer's columns.

    Attributes:
        dsd: The answer's columns in order, e.g. ``Domain Code`` first and ``Note`` last.
    """

    dsd: list[DsdColumn] = Field(default_factory=list)


class DataRecord(_KeepsColumns):
    """One row of a data answer: one value with the columns of its dataset's dimensions.

    The named fields are the columns of QCL's rows and PP's, each snake_cased: ``Domain
    Code``, ``Domain``, ``Area Code``, ``Area``, ``Element Code``, ``Element``, ``Item
    Code``, ``Item``, ``Year Code``, ``Year``, ``Unit``, ``Value``, ``Flag``, ``Flag
    Description``, ``Note``, and PP's ``Months Code`` and ``Months``. A dataset prints the
    columns of its own dimensions, as ``docs/upstream/OBSERVED.md`` tables them for the 69, so
    each field but ``domain_code`` and ``domain`` is ``None`` in a row without its column:
    MDDW prints no area, item or year, TCLI no element, WCAD no year, and TM, FT and RFM
    print their reporter and partner countries, FA and EA their recipient country, in place
    of an area. A row without a value has no ``Value`` (RY's, flagged ``O``), and with
    ``null_values=true`` a row of which FAOSTAT holds nothing has no ``Unit``, ``Flag`` or
    ``Flag Description`` either (``tests/fixtures/get_data/RY_page_size_2.json``,
    ``FS_6_null_values.json``). Every column the row prints beyond the named ones, the
    countries of TM and FA among them, is kept in ``columns`` under upstream's header, so
    nothing is dropped or renamed (sdk-core ADR-0028); a named column is never there
    too. A query with ``area_cs`` or ``item_cs`` renames the code column: the recorded
    answer to ``area_cs=FAO`` and ``item_cs=FAO`` prints ``Area Code (FAO)`` and ``Item
    Code (FAO)`` (``tests/fixtures/get_data/QCL_231_FAO_15_FAO_2510_2020.json``), and
    the one to ``area_cs=M49`` names ``Area Code (M49)`` in its ``metadata.dsd``
    (``tests/fixtures/get_data/QCL_840_M49_15_2510_2020.json``, no rows); such a row has
    ``area_code`` or ``item_code`` ``None`` and its coded column in ``columns``. The
    OpenAPI document's ``DataResponse`` spells the two columns ``Area Code (M49)`` and
    ``Item Code (CPC)``; a query without ``area_cs`` and ``item_cs`` prints ``Area Code`` and
    ``Item Code`` (``docs/upstream/OBSERVED.md``). Every value is text as printed, ``value``
    too, with its reading as a number beside it in ``value_number`` (conventions §3).
    ``area_code`` is named by ``area``, the name FAOSTAT sends beside it
    (``NamedBy("area")``, conventions §4).

    ``element_code`` is the code the answer prints, which is not the code a query filters
    by: a query with ``element=2510`` (Production Quantity in ``codes/element/QCL``)
    answers rows with ``element_code`` ``"5510"`` (Production), and nothing is translated
    (sdk-core ADR-0028); ``list_codes(domain_code, "element")`` lists the filter codes.

    Attributes:
        domain_code: The domain, e.g. ``"QCL"``; upstream's ``Domain Code``.
        domain: The domain's name, e.g. ``"Crops and livestock products"``.
        area_code: The area's FAO code, e.g. ``"231"``; upstream's ``Area Code``. ``None``
            where a query with ``area_cs`` prints the codes under another header
            (``Area Code (M49)``), which ``columns`` keeps, and in a dataset without an
            area (MDDW, TM).
        area: The area's name, e.g. ``"United States of America"``; ``None`` in a dataset
            without an area.
        element_code: The element's code as the answer prints it, e.g. ``"5510"``;
            upstream's ``Element Code``. ``None`` in a dataset without an element (AE,
            TCLI).
        element: The element's name, e.g. ``"Production"``; ``None`` likewise.
        item_code: The item's FAO code, e.g. ``"15"``; upstream's ``Item Code``. ``None``
            where a query with ``item_cs`` prints the codes under another header
            (``Item Code (FAO)``), which ``columns`` keeps, and in a dataset without an
            item (MDDW, PE).
        item: The item's name, e.g. ``"Wheat"``; ``None`` in a dataset without an item.
        year_code: The year's code, e.g. ``"2020"``, or a period's in FS,
            ``"19992001"``; upstream's ``Year Code``. ``None`` in a dataset without a year
            (MDDW, WCAD).
        year: The year, e.g. ``"2020"``, or FS's period, ``"1999-2001"``; ``None``
            likewise.
        months_code: The period's code, e.g. ``"7021"``; upstream's ``Months Code``,
            printed by PP; ``None`` in a domain without the column.
        months: The period, e.g. ``"Annual value"``; upstream's ``Months``, printed by
            PP; ``None`` in a domain without the column.
        unit: The value's unit as printed, e.g. ``"t"``; ``None`` in a row without it,
            which ``null_values=true`` adds.
        value: The value as printed, e.g. ``"49751180"`` or ``"3769.9"``; ``None`` where
            the row has no ``Value``, as FAOSTAT prints a missing value. Upstream's
            ``Value``.
        flag: The value's flag, e.g. ``"A"``, or ``"O"`` for a missing value; ``None`` in
            a row without it, which ``null_values=true`` adds.
        flag_description: The flag's meaning, e.g. ``"Official value"``; upstream's
            ``Flag Description``; ``None`` likewise.
        note: The value's note as printed, ``""`` when it has none; ``None`` for ``null``
            and in a domain without the column (PP).
        columns: The row's other columns, under upstream's headers, as sent, in the
            row's order, e.g. ``{"Area Code (M49)": ...}`` for a query with
            ``area_cs=M49``, or ``{"Reporter Country Code": "231", ...}`` in TM; ``{}``
            in the recorded QCL and PP rows, whose columns are all named.
    """

    domain_code: str = Field(validation_alias="Domain Code")
    domain: str = Field(validation_alias="Domain")
    area_code: Annotated[str | None, NamedBy("area")] = Field(
        default=None, validation_alias="Area Code"
    )
    area: str | None = Field(default=None, validation_alias="Area")
    element_code: str | None = Field(default=None, validation_alias="Element Code")
    element: str | None = Field(default=None, validation_alias="Element")
    item_code: str | None = Field(default=None, validation_alias="Item Code")
    item: str | None = Field(default=None, validation_alias="Item")
    year_code: str | None = Field(default=None, validation_alias="Year Code")
    year: str | None = Field(default=None, validation_alias="Year")
    months_code: str | None = Field(default=None, validation_alias="Months Code")
    months: str | None = Field(default=None, validation_alias="Months")
    unit: str | None = Field(default=None, validation_alias="Unit")
    value: str | None = Field(default=None, validation_alias="Value")
    flag: str | None = Field(default=None, validation_alias="Flag")
    flag_description: str | None = Field(default=None, validation_alias="Flag Description")
    note: str | None = Field(default=None, validation_alias="Note")
    columns: Mapping[str, Any] = Field(default_factory=dict)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def value_number(self) -> Decimal | None:
        """``value`` read as a number, e.g. ``Decimal("49751180")``; ``None`` where it is none.

        A JSON integer over MCP and HTTP where it has no fraction, ``49751180``.
        """
        return None if self.value is None else parse_decimal(self.value)


COLUMN_HEADERS: Mapping[tuple[str, str], str] = {
    ("code", "area"): "Area Code",
    ("label", "area"): "Area",
    ("code", "element"): "Element Code",
    ("label", "element"): "Element",
    ("code", "item"): "Item Code",
    ("label", "item"): "Item",
    ("code", "year"): "Year Code",
    ("label", "year"): "Year",
    ("code", "year3"): "Year Code",
    ("label", "year3"): "Year",
    ("code", "month"): "Months Code",
    ("label", "month"): "Months",
    ("unit", "unit"): "Unit",
    ("value", "value"): "Value",
    ("flag", "flag"): "Flag",
    ("flag_label", "flag"): "Flag Description",
}
"""The English header of each column that a field of ``DataRecord`` reads, by the column's
``type`` and ``dimension_id`` in ``metadata.dsd``, which no language changes; FS's ``year3``
prints ``Year Code`` and ``Year`` (``docs/upstream/OBSERVED.md``)."""

UNDIMENSIONED_HEADERS: tuple[str, ...] = ("Domain Code", "Domain", "Note")
"""The English headers of the columns that ``metadata.dsd`` gives no ``dimension_id``, in
the order it lists them: the domain's code and name, then the note where the dataset prints
one."""

CODING_SYSTEM = re.compile(r"\s\([^()]+\)$")
"""A header that ends in a coding system, ``Area Code (M49)``, as ``area_cs`` and ``item_cs``
make a code column print: such a column keeps its header in ``columns``."""


def english_headers(dsd: Any) -> dict[str, str]:
    """Each row key that ``dsd`` describes, to the English header of its column.

    ``dsd`` is an answer's ``metadata.dsd`` as sent, and a key it does not describe is left
    out. The columns without a ``dimension_id`` take ``UNDIMENSIONED_HEADERS`` by their place, the
    others ``COLUMN_HEADERS`` by their ``type`` and ``dimension_id``. A code column whose
    header names a coding system, and a column of a dimension that no field reads, keep
    their headers.
    """
    headers: dict[str, str] = {}
    undimensioned = iter(UNDIMENSIONED_HEADERS)
    for column in dsd if isinstance(dsd, list) else []:
        if not isinstance(column, Mapping) or not isinstance(column.get("key"), str):
            continue
        key = column["key"]
        dimension = column.get("dimension_id")
        if dimension is None:
            header = next(undimensioned, None)
        elif CODING_SYSTEM.search(key):
            header = None
        else:
            header = COLUMN_HEADERS.get((str(column.get("type")), str(dimension)))
        if header is not None:
            headers[key] = header
    return headers


class DataResponse(UpstreamModel):
    """``get_data``'s answer: its metadata and its rows.

    FAOSTAT prints a row's headers in the language asked for, ``Code zone`` and ``Valeur`` in
    French where English has ``Area Code`` and ``Value``, so each row is read by its columns'
    descriptions in ``metadata.dsd``: a column whose ``type`` and ``dimension_id`` a field of
    ``DataRecord`` reads takes that field, the columns of the domain and the note, which have
    no ``dimension_id``, by their place among those without one
    (``tests/fixtures/get_data/QCL_231_2510_15_2020_fr.json``). In English that renames
    nothing. A code column whose header names a coding system (``Area Code (M49)``), a column
    of a dimension that no field reads (``Reporter Country Code``) and a key that
    ``metadata.dsd`` does not describe (FA's ``Element Code``) keep their headers, so they
    stay in ``columns`` as printed, or take the field whose English header they are.

    Attributes:
        metadata: Processing time, datasource, output type and the columns.
        data: The rows, ``[]`` when no row matches the query (an unknown code too).
    """

    metadata: DataMetadata
    data: list[DataRecord]

    @model_validator(mode="before")
    @classmethod
    def _english_headers(cls, data: Any) -> Any:
        """``data`` with each row's keys read as the English headers of their columns."""
        if not isinstance(data, Mapping):
            return data
        metadata, rows = data.get("metadata"), data.get("data")
        if not isinstance(metadata, Mapping) or not isinstance(rows, list):
            return data
        headers = english_headers(metadata.get("dsd"))
        read = [
            {headers.get(key, key): value for key, value in row.items()}
            if isinstance(row, Mapping)
            else row
            for row in rows
        ]
        return {**data, "data": read}


class NoRecords(UpstreamModel):
    """The one row of ``get_data``'s answer to ``no_records=true``: ``{"NoRecords": 7}``.

    Attributes:
        no_records: The number of rows that the query has, e.g. ``7``. FAOSTAT prints a large
            count with a fraction part, ``1643610.0``, which reads as the whole number it is;
            a count whose fraction is not zero does not parse (``docs/upstream/OBSERVED.md``).
    """

    no_records: int = Field(validation_alias="NoRecords")


class NoRecordsResponse(UpstreamModel):
    """``get_data``'s answer to ``no_records=true``: its metadata and one row, the count.

    The metadata carries no ``dsd``, since the answer prints no column of the data
    (``tests/fixtures/get_data/QCL_231_2510_15_no_records.json``).

    Attributes:
        metadata: Processing time, datasource and output type.
        data: The one row, the count; an answer with none or several does not parse.
    """

    metadata: Metadata
    data: list[NoRecords] = Field(min_length=1, max_length=1)


class Domain(UpstreamModel):
    """One row of ``groupsanddomains``: a domain (a dataset) or a subgroup, with its group.

    The fields as the answer prints them, in its order. ``date_update`` is a date, as FAOSTAT
    prints it (``2025-12-31``), read into ``datetime.date``, which keeps all of it; the
    other dates are text as printed, since ``release_current`` and ``release_next`` hold more
    than a date (``"2026-01-09 / 2026-10-09"``, ``"2026-12"``, ``""``). A subgroup's row
    (``subgroup_flag`` ``"1"``, ``domain_level`` 1, ``"RN"`` Land) has no dates, no
    release fields and no focal point: those are ``None`` there.

    Attributes:
        group_code: The group, e.g. ``"Q"``.
        group_name: The group's name, e.g. ``"Production"``.
        subgroup_code: The subgroup of a domain at level 3, e.g. ``"RN"``; ``None`` elsewhere.
        subgroup_name: The subgroup's name, e.g. ``"Land"``; ``None`` elsewhere.
        domain_code: The domain, e.g. ``"QCL"``: ``get_data``'s ``domain_code``.
        domain_name: The domain's name, e.g. ``"Crops and livestock products"``.
        date_update: The domain's last update, e.g. ``date(2025, 12, 31)`` for the
            printed ``2025-12-31``.
        note_update: A note on the update, e.g. ``"minor revision"``, or ``""``.
        release_current: The current release as printed, e.g. ``"2025-12-31"`` or
            ``"2026-01-09 / 2026-10-09"``.
        state_current: The current release's state, e.g. ``"final"``.
        year_current: The latest year of the current release, e.g. ``"2024"``.
        release_next: The next release as printed, e.g. ``"2026-12"``, or ``""``.
        state_next: The next release's state, e.g. ``"final"``.
        year_next: The latest year of the next release, e.g. ``"2025"``.
        release_note: E.g. ``"update"`` or ``"revision"``.
        release_note_expiry: As printed, e.g. ``"2026-02-28"``, or ``""``.
        subgroup_flag: ``"1"`` for a subgroup's row, else ``"0"``.
        subdomain_flag: As printed, e.g. ``"0"``.
        domain_level: The row's level in the tree: 1 a subgroup, 2 or 3 a domain.
        sdg_flag: ``"1"`` where the domain serves a Sustainable Development Goal, else ``"0"``.
        sdg_text: As printed, e.g. ``""``.
        focal_point: The domain's contact address, e.g. ``"FAOSTAT@fao.org"``;
            upstream's ``FocalPoint``.
    """

    group_code: str
    group_name: str
    subgroup_code: str | None = None
    subgroup_name: str | None = None
    domain_code: str
    domain_name: str
    date_update: date | None = None
    note_update: str | None = None
    release_current: str | None = None
    state_current: str | None = None
    year_current: str | None = None
    release_next: str | None = None
    state_next: str | None = None
    year_next: str | None = None
    release_note: str | None = None
    release_note_expiry: str | None = None
    subgroup_flag: str | None = None
    subdomain_flag: str | None = None
    domain_level: int
    sdg_flag: str | None = None
    sdg_text: str | None = None
    focal_point: str | None = Field(default=None, validation_alias="FocalPoint")


class GroupsAndDomainsResponse(UpstreamModel):
    """``get_groupsanddomains``'s answer: its metadata and one row per domain or subgroup.

    Attributes:
        metadata: Processing time, datasource and output type.
        data: The rows, group by group, e.g. 78 in the recorded answer.
    """

    metadata: Metadata
    data: list[Domain]


class CodeItem(_KeepsColumns):
    """One code of a domain's dimension, as ``getCodeList`` lists it: the document's ``CodeItem``.

    The codes a data query filters by: ``codes/area/QCL`` lists the areas QCL's
    ``area`` takes (``"231"`` United States of America), ``codes/element/QCL`` its
    elements (``"2510"`` Production Quantity), ``codes/item/QCL`` its items (``"15"``
    Wheat). An element code here is a filter code, which the data rows do not print: a
    query with ``element=2510`` answers rows whose ``element_code`` is ``"5510"``
    (Production), and nothing is translated between the two (sdk-core ADR-0028). The
    document's schema names ``code``, ``label`` and ``aggregate_type``; some lists carry
    ``parent`` as well, which ``docs/upstream/OBSERVED.md`` names list by list and this
    model names, and every other field a list carries is kept in ``columns`` under
    upstream's name, so nothing is dropped. A list may name a code twice (QCL's item list
    its five top groups, ``QC>`` among them), as upstream sends it.

    Attributes:
        code: The code, as a data query sends it, e.g. ``"231"``, ``"2510"``, ``"15"``,
            or ``"5000>"`` (World > (List)).
        label: The code's name as printed, e.g. ``"United States of America"``,
            ``"Production Quantity"``, ``"Wheat"`` or ``"World + (Total)"``.
        parent: The code above it in the list's tree as printed, e.g. ``"QC>"`` (Crops,
            primary > (List)) or ``"#"`` at the top; ``None`` for a record without the
            field, every record of an area list among them, as
            ``docs/upstream/OBSERVED.md`` notes list by list.
        aggregate_type: As printed: ``"0"`` in the recorded lists for a single code,
            ``"+"`` for a code whose label ends ``+ (Total)`` and ``">"`` for one whose
            code and label end ``>`` and ``> (List)``; ``None`` where the field is absent.
        columns: The code's other fields, under upstream's names, as sent; ``{}`` in the
            recorded lists, whose fields are all named.
    """

    code: str
    label: str
    parent: str | None = None
    aggregate_type: str | None = None
    columns: Mapping[str, Any] = Field(default_factory=dict)

    def dump_upstream(self) -> dict[str, Any]:
        """This code as upstream sent it (conventions §3).

        The named fields the list carried, under upstream's names, which are the
        fields' own, then ``columns`` as sent: a named field the list lacked
        (``parent`` in an area list) is left out, so the record is upstream's.

        Returns:
            E.g. ``{"code": "231", "label": "United States of America",
            "aggregate_type": "0"}``.
        """
        dumped = super().dump_upstream()
        sent = {
            name: dumped[name]
            for name in type(self).model_fields
            if name != "columns" and name in self.model_fields_set
        }
        return {**sent, **self.columns}


class CodeResponse(UpstreamModel):
    """``getCodeList``'s answer: the document's ``CodeResponse``, its metadata and its codes.

    Attributes:
        metadata: Processing time, datasource and output type.
        data: The codes in upstream's order, e.g. 5 for ``codes/element/QCL`` in its
            recording.
    """

    metadata: Metadata
    data: list[CodeItem]


# Lang and Section are written by hand from the OpenAPI document's schemas lang and
# section, since no endpoint lists their values; tests/test_structure.py holds Lang to the
# document and tests/test_filters.py Section, and tests/test_structure.py holds the fetch date
# in each docstring to the document's row of docs/upstream/FETCHED.md. The adapters publish
# each docstring as the schema's description, so it names no file of the repository
# (conventions §8): what the three sections list, docs/upstream/OBSERVED.md notes with its
# probe.


class Lang(StrEnum):
    """The language of the labels: "en" (English, the default), "fr" (French) or "es" (Spanish).

    The values of ``lang`` in FAOSTAT's OpenAPI document (fetched 2026-11-25), "Language of
    the data retrieved", ``en`` the default.
    """

    EN = "en"
    """English, the default."""
    FR = "fr"
    """French."""
    ES = "es"
    """Spanish."""


class Section(StrEnum):
    """The portal's section a list of domains serves: "download", "browse" or "compare".

    The values of ``section`` in FAOSTAT's OpenAPI document (fetched 2026-11-25), "Name code
    of the FAOSTAT website section": ``download`` lists every domain and subgroup, as a list
    without the parameter does, ``browse`` leaves the subgroups out, and ``compare`` some
    datasets too.
    """

    DOWNLOAD = "download"
    """Every domain and subgroup."""
    BROWSE = "browse"
    """The domains without the subgroups."""
    COMPARE = "compare"
    """The domains that the portal compares."""


class Options(UpstreamModel):
    """What the portal's form does with a part of a dimension: the document's ``Options``.

    ``get_dimensions`` prints it with ``full=true`` alone, and no request of the package
    takes any of it. The document names the first three and describes none.

    Attributes:
        select_type: ``selectType``, how many codes the form takes, ``"multi"`` in every
            recorded part.
        type: How the form shows the codes, ``"list"`` or ``"tree"``.
        visible: Whether the form shows the part, ``false`` in some, as in MDDW's
            ``elements`` and SXS's ``geolevel``; ``docs/upstream/OBSERVED.md`` names each.
        select_default: ``selectDefault``, which the document does not name, ``true`` in some
            parts of AE, AF and SXS, as in AE's ``costs``, and ``false`` in the others.
    """

    select_type: str = Field(validation_alias="selectType")
    type: str
    visible: bool
    select_default: bool = Field(validation_alias="selectDefault")


class Subdimension(_LeavesOutUnprinted):
    """A part of a dimension, as ``get_dimensions`` names it: the document's ``Subdimension``.

    A list of codes of its own, which ``list_codes`` takes as its ``dimension_id`` too:
    QCL's ``area`` has the parts ``countries``, ``regions`` and ``specialgroups``.

    Attributes:
        id: The part's id, e.g. ``"countries"``, ``"itemsagg"`` or ``"years3"``.
        label: Its name as printed, e.g. ``"Countries"``.
        href: The path of its code list as printed, e.g. ``"/codes/countries/"``.
        coding_systems: The coding systems its codes come in, e.g. ``["M49", "FAO",
            "ISO2", "ISO3"]`` for QCL's countries; ``[]`` where it names none.
        parameter: With ``full=true``, its dimension's ``parameter``, e.g. ``"List1Codes"``;
            ``None`` without it, and then left out of the served JSON.
        options: With ``full=true``, what the portal's form does with the part; ``None``
            and left out likewise.
    """

    id: str
    label: str
    href: str
    coding_systems: list[str] = Field(default_factory=list)
    parameter: str | None = None
    options: Options | None = None


class Dimension(_LeavesOutUnprinted):
    """One dimension of a dataset, as ``get_dimensions`` answers it: the document's ``Dimension``.

    The id is the name to filter the dataset's data by, ``month`` in PP or ``survey`` in
    MDDW, and the ``dimension_id`` that ``list_codes`` takes. FAOSTAT names dimensions by
    dataset: FS has ``year3`` and no ``year``, EA ``recipientarea`` and ``donor``.

    Attributes:
        id: The dimension's id, e.g. ``"area"``, ``"element"``, ``"item"``, ``"year"``
            or ``"year3"``.
        href: The path of its code list as printed, e.g. ``"/codes/area/"``.
        subdimensions: Its parts, each a code list of its own, e.g. ``countries``,
            ``regions`` and ``specialgroups`` under ``area``.
        parameter: With ``full=true``, the parameter of FAOSTAT's procedure that stands for
            the dimension, ``"List1Codes"`` for the first, and no name to filter by: the data
            query ignores it beside another filter (``docs/upstream/OBSERVED.md``). ``None``
            without it, and then left out of the served JSON.
    """

    id: str
    href: str
    subdimensions: list[Subdimension] = Field(default_factory=list)
    parameter: str | None = None


class DimensionsResponse(UpstreamModel):
    """``get_dimensions``'s answer: the document's ``DimensionsResponse``.

    Attributes:
        metadata: Processing time, datasource and output type.
        data: The dataset's dimensions in upstream's order, e.g. ``area``, ``element``,
            ``item`` and ``year`` for QCL.
    """

    metadata: Metadata
    data: list[Dimension]


class DefinitionType(_KeepsColumns):
    """One type of definitions, as ``get_definitions_types`` and ``get_definitions_domain`` list it.

    The types of all of FAOSTAT's data print ``code`` and ``label`` alone, and a dataset's
    own ``id`` and ``subdimension_id`` too. The document describes no field of either.

    Attributes:
        code: The type's code, which ``list_definitions`` takes, e.g. ``"area"``,
            ``"itemgroup"`` or ``"unit"``.
        label: Its name in the language asked for, e.g. ``"Country/Region"``.
        id: What the type belongs to, as printed, ``"item"`` for ``itemfactor`` say, most often
            the dataset's dimension; ``None`` in the list of all data.
        subdimension_id: As printed, the same text as ``id`` in the recorded list; ``None``
            likewise.
        columns: Every key that the row prints and no field names, under upstream's name, as
            sent; ``{}`` in the recorded lists.
    """

    code: str
    label: str
    id: str | None = None
    subdimension_id: str | None = None
    columns: Mapping[str, Any] = Field(default_factory=dict)


class DefinitionTypesResponse(UpstreamModel):
    """The answer of ``get_definitions_types`` and of ``get_definitions_domain``: the types.

    Attributes:
        metadata: Processing time, datasource and output type.
        data: The types in upstream's order, none for a dataset that FAOSTAT does not have.
    """

    metadata: Metadata
    data: list[DefinitionType]


class Definition(_LeavesOutUnprinted, _KeepsColumns):
    """One definition: what a code, a group's member, a flag or a unit of FAOSTAT stands for.

    A row of ``get_definitions_by_type`` or ``get_definitions_domain_by_type``. Each type
    prints columns of its own, ``Unit Name`` and ``Description`` for ``unit`` say, which
    ``docs/upstream/OBSERVED.md`` notes type by type, so every field may be absent: it is
    ``None`` in Python where the row does not print it, and left out of the served JSON, so a
    row names the columns of its own type alone. A column that FAOSTAT prints without a text
    is ``""``. Every column that no field names stays in ``columns`` under upstream's
    header, so nothing is dropped or renamed (sdk-core ADR-0028). FAOSTAT translates the headers
    in French and Spanish, as it does a data row's, and a row has the same fields there, read by
    its columns' places (``definitions_in``).

    The codes of a country, a donor and their groups are named by the text beside them
    (``NamedBy``, conventions §4); the M49 and the ISO codes stand beside a country in one
    type and beside a donor in another, so they carry no mark.

    Attributes:
        domain_code: The dataset's code, e.g. ``"QCL"``, which the definitions of all data
            print for the types ``element``, ``indicator``, ``item`` and ``itemgroup``, and a
            dataset's own definitions do not.
        domain: The dataset's name, e.g. ``"Bioenergy"``, printed beside its code.
        abbreviation: An abbreviation, e.g. ``"AAAID"``.
        definition: What the abbreviation stands for.
        country_group_code: A group of countries' FAO code, e.g. ``"5100"``.
        country_group: The group's name, e.g. ``"Africa"``.
        group_m49_code: The group's M49 code, e.g. ``"002"``, ``""`` where it has none.
        country_code: An area's FAO code, e.g. ``"231"``, the one that ``area`` filters by.
        country: The area's name, e.g. ``"United States of America"``.
        donor_group_code: A group of donors' code, e.g. ``"702"``.
        donor_group: The group's name, e.g. ``"All Donors"``.
        donor_code: A donor's code, e.g. ``"1001"``.
        donor: The donor's name, e.g. ``"Adaptation Fund"``.
        m49_code: The M49 code of the country or the donor in the row, e.g. ``"004"``.
        iso2_code: Its two-letter ISO code, e.g. ``"AF"``; ``"F1001"``, no ISO code, for the
            donor Adaptation Fund.
        iso3_code: Its three-letter ISO code, e.g. ``"AFG"``, likewise.
        start_year: The first year printed for an area, e.g. ``"1992"``, else ``""``.
        end_year: The last year printed for an area, e.g. ``"1999"``, else ``""``.
        element_code: An element's code as the data rows print it, e.g. ``"5510"``, not the code
            that ``element`` filters by, ``"2510"``, which ``list_codes`` lists.
        element: The element's name, e.g. ``"Production"``.
        unit: The element's unit, e.g. ``"ha"``.
        indicator_code: An indicator's code, e.g. ``"8006"``.
        indicator: The indicator's name.
        item_group_code: A group of items' code, e.g. ``"QC"``.
        item_group: The group's name, e.g. ``"Crops, primary"``.
        item_code: An item's FAO code, e.g. ``"15"``, the one that ``item`` filters by.
        item: The item's name, e.g. ``"Wheat"``.
        factor: The factor printed beside the item in its group, e.g. ``Decimal("0.35")``,
            the one column that FAOSTAT prints as a number.
        cpc_code: The item's code in the Central Product Classification, e.g. ``"01929.07"``.
        hs_code: Its codes in the Harmonized System, a text of one or several, e.g.
            ``"470321, 470329"``, or ``""``.
        hs07_code: Its codes in the Harmonized System of 2007, likewise.
        hs12_code: Its codes in the Harmonized System of 2012, likewise.
        purpose_group_code: A group of purposes' code, e.g. ``"311"``.
        purpose_group: The group's name, e.g. ``"Agriculture"``.
        purpose_code: A purpose's code, e.g. ``"31164"``.
        purpose: The purpose's name, e.g. ``"Agrarian reform"``.
        flag: A flag, e.g. ``"A"``.
        flags: The flag's meaning, e.g. ``"Official figure"``.
        unit_name: A unit as the rows print it, e.g. ``"An"``, its meaning in ``description``.
        glossary_code: A term's code, e.g. ``"99090"``.
        glossary: The term, e.g. ``"Area sown"``, its meaning in ``description``.
        year_code: A year's code, e.g. ``"1961"``.
        year: The year, e.g. ``"1961"``.
        description: What the element, the indicator, the item, the purpose, the term or the unit
            means, or ``""`` where FAOSTAT prints none.
        columns: Every column that the row prints and no field names, under upstream's
            header, as sent; ``{}`` in the recorded answers, whose columns are all named. In
            French and Spanish the whole row, where the answer has other columns than the
            type's English one, or a header such as ``Description`` at another place, or where
            the type is none that was recorded.
    """

    domain_code: str | None = Field(default=None, validation_alias="Domain Code")
    domain: str | None = Field(default=None, validation_alias="Domain")
    abbreviation: str | None = Field(default=None, validation_alias="Abbreviation")
    definition: str | None = Field(default=None, validation_alias="Definition")
    country_group_code: Annotated[str | None, NamedBy("country_group")] = Field(
        default=None, validation_alias="Country Group Code"
    )
    country_group: str | None = Field(default=None, validation_alias="Country Group")
    group_m49_code: str | None = Field(default=None, validation_alias="Group M49 Code")
    country_code: Annotated[str | None, NamedBy("country")] = Field(
        default=None, validation_alias="Country Code"
    )
    country: str | None = Field(default=None, validation_alias="Country")
    donor_group_code: Annotated[str | None, NamedBy("donor_group")] = Field(
        default=None, validation_alias="Donor Group Code"
    )
    donor_group: str | None = Field(default=None, validation_alias="Donor Group")
    donor_code: Annotated[str | None, NamedBy("donor")] = Field(
        default=None, validation_alias="Donor Code"
    )
    donor: str | None = Field(default=None, validation_alias="Donor")
    m49_code: str | None = Field(default=None, validation_alias="M49 Code")
    iso2_code: str | None = Field(default=None, validation_alias="ISO2 Code")
    iso3_code: str | None = Field(default=None, validation_alias="ISO3 Code")
    start_year: str | None = Field(default=None, validation_alias="Start Year")
    end_year: str | None = Field(default=None, validation_alias="End Year")
    element_code: str | None = Field(default=None, validation_alias="Element Code")
    element: str | None = Field(default=None, validation_alias="Element")
    unit: str | None = Field(default=None, validation_alias="Unit")
    indicator_code: str | None = Field(default=None, validation_alias="Indicator Code")
    indicator: str | None = Field(default=None, validation_alias="Indicator")
    item_group_code: str | None = Field(default=None, validation_alias="Item Group Code")
    item_group: str | None = Field(default=None, validation_alias="Item Group")
    item_code: str | None = Field(default=None, validation_alias="Item Code")
    item: str | None = Field(default=None, validation_alias="Item")
    factor: Decimal | None = Field(default=None, validation_alias="Factor")
    cpc_code: str | None = Field(default=None, validation_alias="CPC Code")
    hs_code: str | None = Field(default=None, validation_alias="HS Code")
    hs07_code: str | None = Field(default=None, validation_alias="HS07 Code")
    hs12_code: str | None = Field(default=None, validation_alias="HS12 Code")
    purpose_group_code: str | None = Field(default=None, validation_alias="Purpose Group Code")
    purpose_group: str | None = Field(default=None, validation_alias="Purpose Group")
    purpose_code: str | None = Field(default=None, validation_alias="Purpose Code")
    purpose: str | None = Field(default=None, validation_alias="Purpose")
    flag: str | None = Field(default=None, validation_alias="Flag")
    flags: str | None = Field(default=None, validation_alias="Flags")
    unit_name: str | None = Field(default=None, validation_alias="Unit Name")
    glossary_code: str | None = Field(default=None, validation_alias="Glossary Code")
    glossary: str | None = Field(default=None, validation_alias="Glossary")
    year_code: str | None = Field(default=None, validation_alias="Year Code")
    year: str | None = Field(default=None, validation_alias="Year")
    description: str | None = Field(default=None, validation_alias="Description")
    columns: Mapping[str, Any] = Field(default_factory=dict)


class DefinitionsResponse(UpstreamModel):
    """The answer of ``get_definitions_by_type`` and of ``get_definitions_domain_by_type``.

    It names neither the type nor its columns, so the wrappers, which know the type, parse it
    with ``definitions_in``.

    Attributes:
        metadata: Processing time, datasource and output type.
        data: The type's definitions in upstream's order.
    """

    metadata: Metadata
    data: list[Definition]


DEFINITION_HEADERS: Mapping[str, tuple[str, ...]] = {
    "abbreviation": ("Abbreviation", "Definition"),
    "area": (
        "Country Code",
        "Country",
        "M49 Code",
        "ISO2 Code",
        "ISO3 Code",
        "Start Year",
        "End Year",
    ),
    "areagroup": (
        "Country Group Code",
        "Country Group",
        "Group M49 Code",
        "Country Code",
        "Country",
        "M49 Code",
        "ISO2 Code",
        "ISO3 Code",
    ),
    "donor": ("Donor Code", "Donor", "M49 Code", "ISO2 Code", "ISO3 Code"),
    "donorgroup": (
        "Donor Group Code",
        "Donor Group",
        "Donor Code",
        "Donor",
        "M49 Code",
        "ISO2 Code",
        "ISO3 Code",
    ),
    "element": ("Domain Code", "Domain", "Element Code", "Element", "Unit", "Description"),
    "flag": ("Flag", "Flags"),
    "glossary": ("Glossary Code", "Glossary", "Description"),
    "indicator": ("Domain Code", "Domain", "Indicator Code", "Indicator", "Description"),
    "item": (
        "Domain Code",
        "Domain",
        "Item Code",
        "Item",
        "Description",
        "CPC Code",
        "HS Code",
        "HS07 Code",
        "HS12 Code",
    ),
    "itemfactor": (
        "Item Group Code",
        "Item Group",
        "Item Code",
        "Item",
        "Element Code",
        "Element",
        "Factor",
    ),
    "itemgroup": (
        "Domain Code",
        "Domain",
        "Item Group Code",
        "Item Group",
        "Item Code",
        "Item",
        "Factor",
        "CPC Code",
        "HS Code",
        "HS07 Code",
        "HS12 Code",
    ),
    "purpose": ("Purpose Code", "Purpose", "Description"),
    "purposegroup": ("Purpose Group Code", "Purpose Group", "Purpose Code", "Purpose"),
    "unit": ("Unit Name", "Description"),
    "year": ("Year Code", "Year"),
}
"""The English headers of each type of definitions, in the order of its columns, as the
recorded answers print them (``docs/upstream/OBSERVED.md``): those of all data, and for
``glossary``, ``itemfactor`` and ``year``, which only a dataset lists, the dataset's own."""

OF_THE_DATASET: frozenset[str] = frozenset({"Domain Code", "Domain"})
"""The headers of the two columns that name a row's dataset, which the definitions of all data
print for some types and a dataset's own leave out."""


def definition_headers(type: str, *, dataset: bool) -> tuple[str, ...]:
    """The English headers of a type's columns, in their order.

    Args:
        type: The type's code, e.g. ``"element"``.
        dataset: ``True`` for a dataset's own definitions, which print the type's columns
            without the dataset's code and name; ``False`` for those of all data.

    Returns:
        The headers, or ``()`` for a type that ``DEFINITION_HEADERS`` does not hold.
    """
    headers = DEFINITION_HEADERS.get(type, ())
    if not dataset:
        return headers
    return tuple(header for header in headers if header not in OF_THE_DATASET)


def _in_their_places(headers: Sequence[str], printed: Sequence[str]) -> bool:
    """Whether ``printed``, a translated answer's headers, can be ``headers`` in their order.

    They are as many, and one that reads the same in both languages, as ``Description`` does in
    French, stands at its own place: at another it shows that the order changed.
    """
    return len(printed) == len(headers) and all(
        header not in headers or header == here
        for here, header in zip(headers, printed, strict=True)
    )


def _read_by_place(headers: Sequence[str], answer: Any) -> Any:
    """``answer`` with each row's values under ``headers``, the type's English ones, by place.

    Where the rows do not all print the same columns, or not in the places of ``headers``
    (``_in_their_places``), a place tells nothing, so each row goes into its ``columns`` whole,
    as printed.
    """
    rows = answer.get("data") if isinstance(answer, Mapping) else None
    if not isinstance(rows, list) or not all(isinstance(row, Mapping) for row in rows):
        return answer
    printed = {tuple(row) for row in rows}
    if len(printed) == 1 and _in_their_places(headers, printed.pop()):
        read = [dict(zip(headers, row.values(), strict=True)) for row in rows]
    else:
        read = [{"columns": row} for row in rows]
    return {**answer, "data": read}


def definitions_in(lang: str, headers: Sequence[str]) -> type[DefinitionsResponse]:
    """The type into which an answer of definitions in ``lang`` is parsed.

    An English row is read by its headers, which are the fields' own. In another language
    FAOSTAT translates the headers and keeps the order of the columns. The answer has no
    ``metadata.dsd``, by which ``DataResponse`` reads a translated data row, and the words of a
    header do not tell its column: ``area``'s year columns print one header in the wrong language
    and with the other's meaning (``docs/upstream/OBSERVED.md``). So a row is read by its
    columns' places. Another order is noticed where a header that reads the same in both
    languages shows it, as ``Description`` can in French and no recorded header in Spanish.

    Args:
        lang: The language asked for, e.g. ``"fr"``.
        headers: The English headers of the type's columns, ``definition_headers``'s.

    Returns:
        ``DefinitionsResponse``, for another language than English with ``_read_by_place``
        before it.
    """
    if lang == Lang.EN:
        return DefinitionsResponse
    by_place = BeforeValidator(partial(_read_by_place, headers))
    return cast("type[DefinitionsResponse]", Annotated[DefinitionsResponse, by_place])


class MetadataEntry(_KeepsColumns):
    """One entry of a dataset's metadata: a numbered text with its label and its group.

    FAOSTAT prints the keys in English in every language recorded, and translates the labels
    (``tests/fixtures/get_metadata/QCL_fr.json``). Each code is named by the label beside it
    (``NamedBy``, conventions §4).

    Attributes:
        domain_code: The dataset's code, e.g. ``"QCL"``.
        metadata_group_code: The number of the entry's group, e.g. ``"3"``.
        metadata_group_label: The group's name in the language asked for, e.g. ``"Contacts"``.
        metadata_code: The entry's number, e.g. ``"3.1"``, or ``"6.0"`` where the group has one
            entry alone.
        metadata_label: The entry's name in the language asked for, e.g. ``"Contact
            organization"``.
        metadata_text: The text as printed, the HTML of a link or a line break in it included,
            e.g. ``"Calendar year"``; ``None`` where FAOSTAT prints the entry without one.
        ord: The number that FAOSTAT orders the entries by, e.g. ``310``.
        columns: Every key that the entry prints and no field names, under upstream's name, as
            sent; ``{}`` in the recorded answers.
    """

    domain_code: str
    metadata_group_code: Annotated[str, NamedBy("metadata_group_label")]
    metadata_group_label: str
    metadata_code: Annotated[str, NamedBy("metadata_label")]
    metadata_label: str
    metadata_text: str | None = None
    ord: int
    columns: Mapping[str, Any] = Field(default_factory=dict)


class MetadataResponse(UpstreamModel):
    """``get_metadata``'s answer: its metadata and the entries of the dataset's metadata.

    Attributes:
        metadata: Processing time, datasource and output type of the answer.
        data: The entries in upstream's order, none for a dataset that FAOSTAT does not have.
    """

    metadata: Metadata
    data: list[MetadataEntry]


class HistoryUpdate(_KeepsColumns):
    """One update of a dataset, as the document describes it: a "FAOSTAT History Update".

    FAOSTAT was not seen to answer one (``docs/upstream/OBSERVED.md``), so the four fields are
    the document's, each text and ``None`` where a row leaves it out, and any other key stays
    in ``columns``, since other answers of FAOSTAT print other names than the document's.

    Attributes:
        date_update: The document's "Date of update.", as sent, since the document states no
            form that a date could be read by; upstream's ``Date_Update``.
        domain_code: The dataset's code; upstream's ``DomainCode``.
        note: The document's "Note"; upstream's ``Note``.
        update_type: The document's "Type of the update"; upstream's ``Update_Type``.
        columns: Every key that the row prints and no field names, under upstream's name, as
            sent.
    """

    date_update: str | None = Field(default=None, validation_alias="Date_Update")
    domain_code: str | None = Field(default=None, validation_alias="DomainCode")
    note: str | None = Field(default=None, validation_alias="Note")
    update_type: str | None = Field(default=None, validation_alias="Update_Type")
    columns: Mapping[str, Any] = Field(default_factory=dict)


class UpdatesResponse(UpstreamModel):
    """``get_updates``'s answer: its metadata and a dataset's updates.

    The document types ``metadata`` as text, and FAOSTAT answers the object that its other
    answers carry.

    Attributes:
        metadata: Processing time, datasource and output type.
        data: The updates in upstream's order, none for a dataset that FAOSTAT does not have.
    """

    metadata: Metadata
    data: list[HistoryUpdate]


class BulkDownload(UpstreamModel):
    """One bulk file of a dataset, a ZIP, as ``get_bulkdownloads`` lists it.

    The fields as the recorded answer prints them, in its order, upstream's PascalCase names
    snake_cased: the document names others for a row, ``code``, ``content``, ``date``,
    ``filename`` and ``label`` (``docs/upstream/OBSERVED.md``).

    Attributes:
        domain_code: The dataset's code, e.g. ``"QCL"``; upstream's ``DomainCode``.
        source: The dataset's group and name as printed, e.g. ``"Production/Crops and
            livestock products"``; upstream's ``Source``.
        file_name: The ZIP's name, e.g. ``"Production_Crops_Livestock_E_Africa.zip"``;
            upstream's ``FileName``.
        file_content: What the ZIP holds, e.g. ``"All Data"``, ``"All Data Normalized"``,
            ``"All Area Groups"`` or a region, ``"Africa"``; upstream's ``FileContent``.
        created_date: When the file was created, a time without a zone, since FAOSTAT prints
            none, e.g. ``datetime(2025, 12, 23, 18, 15, 5, 100000)`` for
            ``2025-12-23 18:15:05.1``; upstream's ``CreatedDate``.
        file_size: The ZIP's size in ``file_size_unit``, e.g. ``24550``; upstream's
            ``FileSize``.
        file_size_unit: The size's unit, e.g. ``"KB"``; upstream's ``FileSizeUnit``.
        type: What the ZIP covers: ``"All"``, ``"AllNorm"`` for the normalized ZIP that the
            catalogue names (``BulkDataset.file_location``), ``"Group"`` for the area groups
            or ``"Region"``; upstream's ``Type``.
        url: The ZIP's URL, e.g.
            ``"https://bulks-faostat.fao.org/production/Production_Crops_Livestock_E_Africa.zip"``;
            upstream's ``URL``.
    """

    domain_code: str = Field(validation_alias="DomainCode")
    source: str = Field(validation_alias="Source")
    file_name: str = Field(validation_alias="FileName")
    file_content: str = Field(validation_alias="FileContent")
    created_date: datetime = Field(validation_alias="CreatedDate")
    file_size: int = Field(validation_alias="FileSize")
    file_size_unit: str = Field(validation_alias="FileSizeUnit")
    type: str = Field(validation_alias="Type")
    url: str = Field(validation_alias="URL")


class BulkDownloadsResponse(UpstreamModel):
    """``get_bulkdownloads``'s answer: its metadata and a dataset's bulk files.

    The document types ``metadata`` as text, and FAOSTAT answers the object that its other
    answers carry.

    Attributes:
        metadata: Processing time, datasource and output type.
        data: The files in upstream's order, none for a dataset that FAOSTAT does not have.
    """

    metadata: Metadata
    data: list[BulkDownload]


class BulkDataset(UpstreamModel):
    """One dataset of FAOSTAT's bulk downloads, as the catalogue ``datasets_E.json`` lists it.

    The catalogue names one ZIP of each dataset, its normalized one, under
    ``https://bulks-faostat.fao.org/production/``; ``BulkDownload`` is any of a dataset's
    ZIPs. Every one that the catalogue names is a ``zip`` of ``csv``
    (``docs/upstream/OBSERVED.md``), whose normalized table is one member
    ``<Name>_E_All_Data_(Normalized).csv`` beside small code lists
    (``docs/upstream/bulk/datasets_E.json``). ``dataset_code`` is the code the
    API takes as its domain (``"QCL"``, ``"RL"``). The fields as the catalogue prints them,
    in its order, upstream's PascalCase names snake_cased; ``date_update`` is a time without
    a zone, as the catalogue prints it, ``file_size`` text as printed and ``file_rows`` a
    number.

    Attributes:
        dataset_code: The dataset's code, e.g. ``"QCL"``, ``"RL"`` or ``"MDDW"``, the
            API's domain code; upstream's ``DatasetCode``.
        dataset_name: The dataset's name, e.g. ``"Production: Crops and livestock
            products"``; upstream's ``DatasetName``.
        topic: What the dataset covers, as printed, e.g. ``"Women of reproductive age
            (15-49 years) from 30 countries, ..."`` (MDDW); ``None`` where the catalogue
            prints ``null`` (12 datasets in the recorded catalogue). Upstream's ``Topic``.
        dataset_description: The dataset's description as printed; ``None`` where the
            catalogue prints ``null`` (3 datasets). Upstream's ``DatasetDescription``.
        contact: The team responsible, e.g. ``"Food and Agriculture Organization of the
            United Nations (FAO): Statistics Division (ESS), Environment Statistics
            Team"``; upstream's ``Contact``.
        email: The contact's address as printed, e.g. ``"faostat@fao.org"``, at times two
            separated by ``; ``; ``None`` where the catalogue prints ``null`` (3
            datasets). Upstream's ``Email``.
        date_update: The dataset's last update, a time without a zone, since the catalogue
            prints none, e.g. ``datetime(2026, 10, 2)`` for ``2026-10-02T00:00:00``;
            upstream's ``DateUpdate``.
        compression_format: The file's compression, ``"zip"`` for every dataset
            (``docs/upstream/OBSERVED.md``); upstream's ``CompressionFormat``.
        file_type: The format inside it, ``"csv"`` for every dataset;
            upstream's ``FileType``.
        file_size: The ZIP's size as printed, in kilobytes, e.g. ``"2902KB"`` (RL),
            ``"12KB"`` (MDDW) or ``"267104KB"`` (TCL); upstream's ``FileSize``.
        file_rows: The rows of the normalized table as the catalogue counts them, e.g.
            ``421850`` (RL); upstream's ``FileRows``.
        file_location: The ZIP's URL, e.g.
            ``"https://bulks-faostat.fao.org/production/Inputs_LandUse_E_All_Data_(Normalized).zip"``;
            upstream's ``FileLocation``.
    """

    dataset_code: str = Field(validation_alias="DatasetCode")
    dataset_name: str = Field(validation_alias="DatasetName")
    topic: str | None = Field(default=None, validation_alias="Topic")
    dataset_description: str | None = Field(default=None, validation_alias="DatasetDescription")
    contact: str | None = Field(default=None, validation_alias="Contact")
    email: str | None = Field(default=None, validation_alias="Email")
    date_update: datetime = Field(validation_alias="DateUpdate")
    compression_format: str = Field(validation_alias="CompressionFormat")
    file_type: str = Field(validation_alias="FileType")
    file_size: str = Field(validation_alias="FileSize")
    file_rows: int = Field(validation_alias="FileRows")
    file_location: str = Field(validation_alias="FileLocation")


class Datasets(UpstreamModel):
    """The catalogue's ``Datasets`` object: its list of datasets.

    The object also carries ``-xmlns:xsi``, an XML namespace left over from the XML the
    catalogue was converted from (``"http://www.w3.org/2001/XMLSchema-instance"``), which
    names no dataset and is not kept.

    Attributes:
        dataset: The datasets in the catalogue's order, by code, e.g. 69 in its recording;
            upstream's ``Dataset``.
    """

    dataset: list[BulkDataset] = Field(validation_alias="Dataset")


class DatasetsCatalogue(UpstreamModel):
    """The bulk downloads' catalogue, ``datasets_E.json``: one object, ``Datasets``.

    Attributes:
        datasets: The catalogue's ``Datasets``, its list of datasets under ``dataset``.
    """

    datasets: Datasets = Field(validation_alias="Datasets")


class BulkRecord(_KeepsColumns):
    """One row of a bulk dataset's normalized table, as its CSV prints it.

    The file is the member ``<Name>_E_All_Data_(Normalized).csv`` of the dataset's ZIP:
    one header row, then one row per value, comma-separated, every cell quoted text but
    an empty one, lines ending in CRLF (sdk-core ADR-0020, decision 2: the model mirrors
    the file). The named fields are the columns of RL's header
    (``docs/upstream/OBSERVED.md``), ``Area Code``, ``Area Code (M49)``, ``Area``,
    ``Item Code``, ``Item``, ``Element Code``, ``Element``, ``Year Code``, ``Year``,
    ``Unit``, ``Value``, ``Flag``, ``Note``, and ``Item Code (CPC)``, which the OpenAPI
    document's ``DataResponse`` names beside ``Area Code (M49)`` and TCLI's table prints
    after ``Item Code`` (``tests/fixtures/files/bulk-csv/TCLI_first_rows.zip``); each header
    snake_cased, the parenthesised system a suffix. Each is ``None`` in a dataset
    that does not print the column: the normalized table is the dataset's own, not one
    table. MDDW's prints ``Survey Code``, ``Survey``, ``Food Group Code``, ``Food
    Group``, ``Indicator Code``, ``Indicator``, ``Geographic Level Code``, ``Geographic
    Level``, ``Element Code``, ``Element``, ``Unit``, ``Value`` and ``Flag``: its rows
    have ``element_code``, ``element``, ``unit``, ``value`` and ``flag``, the rest under
    their headers in ``columns``. Every column the row prints beyond the named ones is
    kept there, so nothing is dropped (sdk-core ADR-0028). Every value is text as
    printed, an empty cell ``""``, ``value`` too, with its reading beside it in
    ``value_number``. ``area_code`` and ``area_code_m49`` are named by ``area``, the name
    the file prints beside them (``NamedBy("area")``). ``DataRecord`` stays the API's row:
    the files print other columns (no ``Domain Code`` or ``Flag Description``) and other
    forms (``Value`` with six decimals).

    Attributes:
        area_code: The area's FAO code, e.g. ``"2"`` (Afghanistan); upstream's ``Area
            Code``.
        area_code_m49: The area's M49 code as printed, with a leading apostrophe, e.g.
            ``"'004"``; upstream's ``Area Code (M49)``.
        area: The area's name, e.g. ``"Afghanistan"``.
        item_code: The item's FAO code, e.g. ``"6600"`` (Country area); upstream's
            ``Item Code``.
        item_code_cpc: The item's CPC code as printed, with a leading apostrophe, e.g.
            ``"'01341"`` (Apples, in TCLI); upstream's ``Item Code (CPC)``. ``None`` in RL
            and MDDW, which do not print it.
        item: The item's name, e.g. ``"Country area"``.
        element_code: The element's code as the file prints it, e.g. ``"5110"``;
            upstream's ``Element Code``.
        element: The element's name, e.g. ``"Area"``.
        year_code: The year's code, e.g. ``"1961"``; upstream's ``Year Code``.
        year: The year, e.g. ``"1961"``.
        unit: The value's unit as printed, e.g. ``"1000 ha"`` or ``"%"``.
        value: The value as printed, e.g. ``"65286.000000"``, ``""`` for an empty cell
            (RL's 85 values flagged ``L``, "Missing value",
            ``docs/upstream/OBSERVED.md``). Upstream's ``Value``.
        flag: The value's flag, e.g. ``"A"`` (Official value) or ``"E"`` (Estimated
            value); the ZIP's ``..._Flags.csv`` lists them, which ``parse_bulk_codes`` reads.
        note: The value's note as printed, ``""`` when it has none (every row of RL);
            ``None`` in a dataset without the column (MDDW).
        columns: The row's other columns, under upstream's headers, as printed, in the
            row's order, e.g. ``{"Survey Code": "076_2014", "Survey": "Brazil - 2014",
            ...}`` in MDDW; ``{}`` in RL, whose columns are all named.
    """

    area_code: Annotated[str | None, NamedBy("area")] = Field(
        default=None, validation_alias="Area Code"
    )
    area_code_m49: Annotated[str | None, NamedBy("area")] = Field(
        default=None, validation_alias="Area Code (M49)"
    )
    area: str | None = Field(default=None, validation_alias="Area")
    item_code: str | None = Field(default=None, validation_alias="Item Code")
    item_code_cpc: str | None = Field(default=None, validation_alias="Item Code (CPC)")
    item: str | None = Field(default=None, validation_alias="Item")
    element_code: str | None = Field(default=None, validation_alias="Element Code")
    element: str | None = Field(default=None, validation_alias="Element")
    year_code: str | None = Field(default=None, validation_alias="Year Code")
    year: str | None = Field(default=None, validation_alias="Year")
    unit: str | None = Field(default=None, validation_alias="Unit")
    value: str | None = Field(default=None, validation_alias="Value")
    flag: str | None = Field(default=None, validation_alias="Flag")
    note: str | None = Field(default=None, validation_alias="Note")
    columns: Mapping[str, str] = Field(default_factory=dict)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def value_number(self) -> Decimal | None:
        """``value`` read as a number, e.g. ``Decimal("65286.000000")``, its decimals kept.

        ``None`` for an empty cell and where the dataset prints no ``Value``.
        """
        return None if self.value is None else parse_decimal(self.value)


class BulkCode(_KeepsColumns):
    """One row of a code list beside a bulk dataset's normalized table, as its CSV prints it.

    The file is a member of the dataset's ZIP, ``<Name>_E_<List>.csv``: one header row, then
    one row per code (sdk-core ADR-0020, decision 2: the model mirrors the file, whose name
    stays on the record). Which lists a ZIP holds, and so which columns, is the dataset's own.
    The named fields are the columns of the four lists that RL's ZIP holds, as the ZIPs of MDDW
    and TCLI print them (``docs/upstream/OBSERVED.md``): ``Area Code``, ``M49 Code`` and
    ``Area`` of ``..._AreaCodes.csv``, ``Item Code``, ``CPC Code`` and ``Item`` of
    ``..._ItemCodes.csv``, ``Element Code`` and ``Element`` of ``..._Elements.csv``, and
    ``Flag`` and ``Description`` of ``..._Flags.csv``. A header that the table prints too has
    its field of ``BulkRecord``; the M49 and the CPC code, which the table heads otherwise,
    are ``m49_code`` and ``cpc_code`` here. Each is ``None`` in a list that does not print the
    column, and every other column is kept under its header in ``columns``, as MDDW's
    ``Survey Code`` and ``Survey``, which its rows print there too, so nothing is dropped
    (sdk-core ADR-0028). A header reads without the outer space that some lists print with
    it, and every value is text as printed, an empty cell ``""``.

    Attributes:
        member: The list's name in the ZIP as the archive prints it, e.g.
            ``"Minimum_Dietary_Diversity_for_Women_(MDD-W)_Food_and_Diet_E_Flags.csv"``.
        area_code: The area's FAO code, e.g. ``"41"``; upstream's ``Area Code``.
        m49_code: The area's M49 code as printed, with a leading apostrophe, e.g.
            ``"'156"``; upstream's ``M49 Code``, which the table prints as ``Area Code
            (M49)``, ``BulkRecord``'s ``area_code_m49``.
        area: The area's name, e.g. ``"China; mainland"``, a semicolon where the table prints
            a comma.
        item_code: The item's FAO code, e.g. ``"515"``; upstream's ``Item Code``.
        cpc_code: The item's CPC code as printed, with a leading apostrophe, e.g.
            ``"'01341"``; upstream's ``CPC Code``, which the table prints as ``Item Code
            (CPC)``, ``BulkRecord``'s ``item_code_cpc``.
        item: The item's name, e.g. ``"Apples"``, a semicolon where the table prints a comma.
        element_code: The element's code, e.g. ``"6121"``; upstream's ``Element Code``.
        element: The element's name, e.g. ``"Value"``.
        flag: The flag, e.g. ``"A"``.
        description: What the flag means, e.g. ``"Official figure"``.
        columns: The row's other columns, under upstream's headers, as printed, in the
            row's order, e.g. ``{"Survey Code": "076_2014", "Survey": "Brazil - 2014"}`` in
            MDDW's ``..._Surveys.csv``; ``{}`` in a list whose columns are all named.
    """

    member: str
    area_code: Annotated[str | None, NamedBy("area")] = Field(
        default=None, validation_alias="Area Code"
    )
    m49_code: Annotated[str | None, NamedBy("area")] = Field(
        default=None, validation_alias="M49 Code"
    )
    area: str | None = Field(default=None, validation_alias="Area")
    item_code: str | None = Field(default=None, validation_alias="Item Code")
    cpc_code: str | None = Field(default=None, validation_alias="CPC Code")
    item: str | None = Field(default=None, validation_alias="Item")
    element_code: str | None = Field(default=None, validation_alias="Element Code")
    element: str | None = Field(default=None, validation_alias="Element")
    flag: str | None = Field(default=None, validation_alias="Flag")
    description: str | None = Field(default=None, validation_alias="Description")
    columns: Mapping[str, str] = Field(default_factory=dict)
