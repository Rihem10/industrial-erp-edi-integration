"""
validation.py — Structure and business-rule checks of inbound messages.

Business role: the receiving system NEVER trusts the sender. Even if ERP A
refuses a zero quantity, a badly configured partner or middleware could send
one. SAP's inbound function modules check the data before posting; this
module does the same, BEFORE any mapping or document creation.

Rules (see functional specifications, section 7):
    RG-01  mandatory segments present                  -> ERR-STR-001
    RG-06  quantity numeric and > 0                    -> ERR-QTY-001
    RG-07  delivery date present                       -> ERR-DAT-001
    RG-08  delivery date not in the past               -> ERR-DAT-002

All problems are collected (not only the first one).
"""

from datetime import date

from mapping_engine import MappingError as Issue, iso_date, to_number


def validate_structure(message: dict, expected_type: str) -> list:
    """RG-01: the envelope and the mandatory segments must be present."""
    issues = []
    control = message["control"]

    for field in ("DOCNUM", "MESTYP", "SNDPRN", "RCVPRN"):
        if not control.get(field):
            issues.append(Issue("ERR-STR-001", "EDI_DC40", field, None,
                                f"Control record field {field} is missing."))
    if control.get("MESTYP") and control["MESTYP"] != expected_type:
        issues.append(Issue("ERR-STR-001", "EDI_DC40", "MESTYP", control["MESTYP"],
                            f"Message type {control['MESTYP']} received, {expected_type} expected."))
    if not message["header"]:
        issues.append(Issue("ERR-STR-001", "E1EDK01", None, None, "Header segment E1EDK01 is missing."))
    if "001" not in message["references"]:
        issues.append(Issue("ERR-STR-001", "E1EDK02", "QUALF", None,
                            "Reference 001 (purchase order number) is missing."))
    if not message["items"]:
        issues.append(Issue("ERR-STR-001", "E1EDP01", None, None, "The message contains no item."))
    return issues


def validate_orders(message: dict) -> list:
    """Complete validation of an inbound ORDERS message. Returns a list of issues."""
    issues = validate_structure(message, "ORDERS")

    if "AG" not in message["partners"]:
        issues.append(Issue("ERR-STR-001", "E1EDKA1", "PARVW", None,
                            "Sold-to party (E1EDKA1 AG) is missing."))

    today = date.today().isoformat()
    for item in message["items"]:
        position = item.get("POSEX") or "?"

        if not item["identifications"].get("001", {}).get("IDTNR"):
            issues.append(Issue("ERR-STR-001", "E1EDP19", "IDTNR", None,
                                f"Item {position}: customer material number is missing."))

        quantity = to_number(item.get("MENGE"))
        if quantity is None or quantity <= 0:
            issues.append(Issue("ERR-QTY-001", "E1EDP01", "MENGE", item.get("MENGE"),
                                f"Item {position}: quantity must be a number greater than 0."))

        schedule = item["schedule_lines"][0] if item["schedule_lines"] else {}
        raw_date = schedule.get("EDATU")
        delivery = iso_date(raw_date)
        if not raw_date:
            issues.append(Issue("ERR-DAT-001", "E1EDP20", "EDATU", None,
                                f"Item {position}: delivery date is missing."))
        elif delivery is None:
            issues.append(Issue("ERR-DAT-001", "E1EDP20", "EDATU", raw_date,
                                f"Item {position}: delivery date {raw_date} is not a valid YYYYMMDD date."))
        elif delivery < today:
            issues.append(Issue("ERR-DAT-002", "E1EDP20", "EDATU", raw_date,
                                f"Item {position}: delivery date {delivery} is in the past."))
    return issues


def validate_ordrsp(message: dict) -> list:
    """Validation of an inbound ORDRSP message (structure + confirmed quantities)."""
    issues = validate_structure(message, "ORDRSP")
    for item in message["items"]:
        for schedule in item["schedule_lines"] or [{}]:      # one or several schedule lines
            confirmed = to_number(schedule.get("WMENG"))
            if confirmed is None or confirmed < 0:
                issues.append(Issue("ERR-QTY-001", "E1EDP20", "WMENG", schedule.get("WMENG"),
                                    f"Item {item.get('POSEX')}: confirmed quantity is invalid."))
    return issues
