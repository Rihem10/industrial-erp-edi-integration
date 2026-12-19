"""
edi_parser.py — Reads an ORDERS05-inspired XML message into a Python dict.

Business role: in SAP, the inbound function module (e.g. IDOC_INPUT_ORDERS)
reads the IDoc data records segment by segment. This module does the same:
it turns the XML file into a structure the ERP can work with.

The parser does NOT check business rules: it only extracts what is present.
Missing fields are returned as None, so that validation.py (Day 5) can report
them with a precise error code instead of crashing.
"""

import xml.etree.ElementTree as ET
from pathlib import Path


class ParseError(Exception):
    """The file is not readable XML or has no IDOC element (structure error)."""


def _fields(segment) -> dict:
    """Return the simple fields of a segment: {'CURCY': 'TND', 'BELNR': '4500000001'}."""
    if segment is None:
        return {}
    return {child.tag: (child.text or "").strip() for child in segment if len(child) == 0}


def parse_idoc(source) -> dict:
    """
    Parse an ORDERS / ORDRSP message.

    :param source: path of the XML file (str or Path)
    :return: dict with keys control, header, dates, partners, references, items
    """
    try:
        root = ET.parse(Path(source)).getroot()
    except (ET.ParseError, OSError) as error:
        raise ParseError(f"Unreadable XML message: {error}") from error

    idoc = root.find("IDOC")
    if idoc is None:
        raise ParseError("Segment IDOC not found: not an IDoc-like message.")

    message = {
        "basic_type": root.tag,                                # ORDERS05
        "control": _fields(idoc.find("EDI_DC40")),             # EDI_DC40
        "header": _fields(idoc.find("E1EDK01")),               # E1EDK01
        "organisation": {},                                    # E1EDK14 by qualifier
        "dates": {},                                           # E1EDK03 by qualifier
        "partners": {},                                        # E1EDKA1 by partner function
        "references": {},                                      # E1EDK02 by qualifier
        "items": [],                                           # E1EDP01 (+ children)
    }

    for segment in idoc.findall("E1EDK14"):
        fields = _fields(segment)
        message["organisation"][fields.get("QUALF")] = fields.get("ORGID")

    for segment in idoc.findall("E1EDK03"):
        fields = _fields(segment)
        message["dates"][fields.get("IDDAT")] = fields.get("DATUM")

    for segment in idoc.findall("E1EDKA1"):
        fields = _fields(segment)
        message["partners"][fields.get("PARVW")] = fields

    for segment in idoc.findall("E1EDK02"):
        fields = _fields(segment)
        message["references"][fields.get("QUALF")] = fields

    for item_segment in idoc.findall("E1EDP01"):
        item = _fields(item_segment)
        item["schedule_lines"] = [_fields(s) for s in item_segment.findall("E1EDP20")]
        item["identifications"] = {
            _fields(s).get("QUALF"): _fields(s) for s in item_segment.findall("E1EDP19")
        }
        message["items"].append(item)

    return message
