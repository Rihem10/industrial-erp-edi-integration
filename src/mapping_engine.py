"""
mapping_engine.py — Converts the customer's data into the supplier's data (ERP B side).

Business role: an inbound ORDERS message contains the CUSTOMER's view
(customer number at the supplier, customer material codes, customer units).
Before creating a sales order, ERP B must translate it into ITS OWN data.

    Customer data in the message           ->  Supplier data         SAP equivalent
    -------------------------------------      ------------------    ---------------------
    sender logical system (SNDPRN)         ->  EDI partner           partner profile WE20
    E1EDKA1 AG partner number              ->  customer (sold-to)    table EDPAR
    E1EDP19 001 customer material          ->  supplier material     KNMT (VD51)
    quantity in customer unit (BOX)        ->  quantity in PC        unit conversion
    date YYYYMMDD                          ->  date YYYY-MM-DD       date conversion

All mapping data is read from the supplier database (no value in the code).
All errors of a message are collected, so the monitor shows them all at once.
"""

from dataclasses import dataclass


@dataclass
class MappingError:
    """One mapping problem, with enough detail to be corrected by the support team."""
    code: str          # e.g. ERR-MAT-001
    segment: str       # e.g. E1EDP19
    field: str         # e.g. IDTNR
    value: str         # the value that could not be mapped
    description: str
    status: str = "51" # 51 = application error, 56 = partner error


# ---------------------------------------------------------------------
# Format conversions
# ---------------------------------------------------------------------
def iso_date(sap_date):
    """'20270102' -> '2027-01-02'. Returns None if the value is missing or malformed."""
    if not sap_date or len(sap_date) != 8 or not sap_date.isdigit():
        return None
    return f"{sap_date[0:4]}-{sap_date[4:6]}-{sap_date[6:8]}"


def to_number(text):
    """'100' -> 100.0 ; 'abc' or None -> None (validation reports it later)."""
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------------
# Partner mapping
# ---------------------------------------------------------------------
def find_edi_partner(connection, sender: str):
    """Is the sender a known and active EDI partner? (SAP: partner profile WE20)"""
    return connection.execute(
        "SELECT * FROM edi_partners WHERE partner_id = ? AND active = 1", (sender,)
    ).fetchone()


def find_customer(connection, sender: str, external_number: str):
    """Convert the partner number received in E1EDKA1 into an internal customer (SAP: EDPAR)."""
    return connection.execute(
        "SELECT c.* FROM partner_mapping pm "
        "JOIN customers c ON c.customer_id = pm.customer_id "
        "WHERE pm.sender_partner = ? AND pm.external_number = ?",
        (sender, external_number),
    ).fetchone()


# ---------------------------------------------------------------------
# Material mapping
# ---------------------------------------------------------------------
def find_material(connection, customer_id: str, customer_material: str):
    """Convert a customer material code into the supplier material (SAP: KNMT / VD51)."""
    return connection.execute(
        "SELECT mm.supplier_material, mm.customer_unit, mm.conversion_factor, "
        "       m.description, m.base_unit, m.unit_price "
        "FROM material_mapping mm "
        "JOIN materials m ON m.material_code = mm.supplier_material "
        "WHERE mm.customer_id = ? AND mm.customer_material = ?",
        (customer_id, customer_material),
    ).fetchone()


# ---------------------------------------------------------------------
# Complete ORDERS mapping
# ---------------------------------------------------------------------
def map_orders(connection, message: dict) -> dict:
    """
    Translate a parsed ORDERS message into the supplier's view.

    :param connection: open connection to the SUPPLIER database
    :param message: dict returned by edi_parser.parse_idoc()
    :return: dict with the mapped order and the list of MappingError
    """
    control = message["control"]
    sender = control.get("SNDPRN")
    sold_to = message["partners"].get("AG", {}).get("PARTN")
    errors = []

    mapped = {
        "sender_partner": sender,
        "external_docnum": control.get("DOCNUM"),
        "customer_id": None,
        "customer_name": None,
        "customer_po_number": message["references"].get("001", {}).get("BELNR"),
        "order_date": iso_date(message["dates"].get("012")),
        "currency": message["header"].get("CURCY"),
        "items": [],
        "errors": errors,
    }

    # 1. Sender = known EDI partner?  (otherwise status 56, nothing else can be checked)
    if find_edi_partner(connection, sender) is None:
        errors.append(MappingError("ERR-PRT-001", "EDI_DC40", "SNDPRN", sender,
                                   f"Sender {sender} is not a known EDI partner.", status="56"))
        return mapped

    # 2. Sold-to party -> internal customer
    customer = find_customer(connection, sender, sold_to)
    if customer is None:
        errors.append(MappingError("ERR-PRT-002", "E1EDKA1", "PARTN", sold_to,
                                   f"Partner number {sold_to} (AG) has no customer mapping."))
        return mapped
    mapped["customer_id"] = customer["customer_id"]
    mapped["customer_name"] = customer["name"]

    # 3. Items: material, unit, quantity, price, date
    for item in message["items"]:
        customer_material = item["identifications"].get("001", {}).get("IDTNR")
        schedule = item["schedule_lines"][0] if item["schedule_lines"] else {}
        customer_qty = to_number(item.get("MENGE"))
        customer_price = to_number(item.get("VPREI"))

        material = find_material(connection, customer["customer_id"], customer_material)
        if material is None:
            errors.append(MappingError("ERR-MAT-001", "E1EDP19", "IDTNR", customer_material,
                                       f"Item {item.get('POSEX')}: no supplier material for "
                                       f"customer material {customer_material}."))
            continue

        factor = material["conversion_factor"]
        mapped["items"].append({
            "customer_item_no": int(item["POSEX"]) if (item.get("POSEX") or "").isdigit() else None,
            "customer_material": customer_material,
            "supplier_material": material["supplier_material"],
            "description": material["description"],
            "customer_qty": customer_qty,
            "customer_unit": item.get("MENEE"),
            "supplier_qty": customer_qty * factor if customer_qty is not None else None,
            "supplier_unit": material["base_unit"],
            "conversion_factor": factor,
            "requested_date": iso_date(schedule.get("EDATU")),
            # prices compared per CUSTOMER unit (what the customer will see in ORDRSP)
            "customer_price": customer_price,
            "supplier_price": round(material["unit_price"] * factor, 3),
        })

    return mapped


# ---------------------------------------------------------------------
# Demonstration: python src/mapping_engine.py
# Reads the latest ORDERS file of the outbox and maps it with ERP B's data.
# ---------------------------------------------------------------------
if __name__ == "__main__":
    import copy

    from config import OUTBOX_DIR
    from db import transaction
    from edi_parser import parse_idoc

    files = sorted(OUTBOX_DIR.glob("ORDERS_*.xml"))
    if not files:
        raise SystemExit("No ORDERS file in messages/outbox. Run: python src/customer_erp.py")

    message = parse_idoc(files[-1])
    print(f"Message read : {files[-1].name}")
    print(f"Sender       : {message['control']['SNDPRN']}  |  AG partner: {message['partners']['AG']['PARTN']}")

    with transaction("supplier") as connection:
        result = map_orders(connection, message)

        print(f"Customer     : {result['customer_id']} - {result['customer_name']}")
        print(f"Customer PO  : {result['customer_po_number']}\n")
        print(f"{'Item':<6}{'Customer material':<19}{'->':<3}{'Supplier material':<18}"
              f"{'Qty client':>11}{'Qty supplier':>14}  {'Delivery':<10}")
        print("-" * 85)
        for item in result["items"]:
            print(f"{item['customer_item_no']:<6}{item['customer_material']:<19}{'->':<3}"
                  f"{item['supplier_material']:<18}"
                  f"{item['customer_qty']:>7g} {item['customer_unit']:<3}"
                  f"{item['supplier_qty']:>10g} {item['supplier_unit']:<3}  {item['requested_date']}")
        print(f"Errors: {len(result['errors'])}")

        # Error demonstration on a COPY of the message (the file is not modified)
        print("\nSimulation: same message with the new material MEC-FLT-H10 (no mapping yet)")
        test_message = copy.deepcopy(message)
        test_message["items"][0]["identifications"]["001"]["IDTNR"] = "MEC-FLT-H10"
        for error in map_orders(connection, test_message)["errors"]:
            print(f"  [{error.status}] {error.code} {error.segment}-{error.field}: {error.description}")

        # Unit conversion demonstration: 3 BOX of O-rings at the customer = 300 PC at the supplier
        print("\nSimulation: 3 BOX of MEC-JNT-T25 (customer unit BOX, supplier unit PC)")
        test_message = copy.deepcopy(message)
        test_message["items"] = [copy.deepcopy(message["items"][0])]
        test_message["items"][0]["identifications"]["001"]["IDTNR"] = "MEC-JNT-T25"
        test_message["items"][0]["MENGE"] = "3"
        test_message["items"][0]["MENEE"] = "BOX"
        item = map_orders(connection, test_message)["items"][0]
        print(f"  {item['customer_qty']:g} {item['customer_unit']} {item['customer_material']}"
              f"  ->  {item['supplier_qty']:g} {item['supplier_unit']} {item['supplier_material']}"
              f"  (factor {item['conversion_factor']:g})")
