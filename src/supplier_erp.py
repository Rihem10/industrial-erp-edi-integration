"""
supplier_erp.py — ERP B: INDUSPARTS Distribution (supplier side, SAP SD logic).

Business role: simulates the inbound processing of an ORDERS message in SD
(Order-to-Cash), as done in SAP by process code ORDE / IDOC_INPUT_ORDERS:

    1. receive the message and register it                 -> status 64
    2. translate customer data into supplier data          (mapping_engine)
    3. check availability item by item                     (simplified ATP)
    4. create the sales order                              (SAP: VA01, VBAK / VBAP)
    5. send the order confirmation ORDRSP                  (SAP: output BA00)
    6. close the inbound message                           -> status 53

If anything is wrong, NO sales order is created and the message goes to
status 51 (or 56 for an unknown partner) with the error details.
"""

from datetime import date, timedelta

import edi_generator
import error_management
from config import ARCHIVE_DIR, ERROR_DIR, OUTBOX_DIR, SYSTEMS
from db import transaction
from edi_parser import ParseError, parse_idoc
from mapping_engine import map_orders
from validation import validate_orders

SYSTEM = "supplier"
FIRST_SO_NUMBER = 1000001
ITEM_STEP = 10
MIN_LEAD_TIME_DAYS = 3          # rule RG-12: confirmed date >= today + 3 days


# ---------------------------------------------------------------------
# Availability check (simplified ATP)
# ---------------------------------------------------------------------
def check_availability(connection, item: dict) -> dict:
    """
    Rules RG-09 to RG-12 and RG-18: decide the confirmed schedule lines of one item.

    available = stock - already reserved quantity
    - available >= ordered          -> CONFIRMED, one schedule line
    - available < ordered and the material is replenished (replenishment_days):
        line 1 = available quantity at the normal date (if any)
        line 2 = remaining quantity (backorder) at today + replenishment_days
                                    -> CONFIRMED, quantity fully confirmed in two deliveries
    - available < ordered, no replenishment planned:
        0 < available               -> PARTIALLY_CONFIRMED (the rest is not confirmed)
        available = 0               -> REJECTED (quantity 0, no date)

    Quantities are confirmed in whole customer units (e.g. full boxes of 100 PC).
    Only the available part is reserved; a backorder is a promise on future stock.
    """
    stock = connection.execute(
        "SELECT stock_qty, reserved_qty, replenishment_days FROM materials WHERE material_code = ?",
        (item["supplier_material"],),
    ).fetchone()
    available = max(stock["stock_qty"] - stock["reserved_qty"], 0)

    factor = item["conversion_factor"]
    available_in_full_units = (available // factor) * factor
    confirmed_qty = min(item["supplier_qty"], available_in_full_units)
    remaining = item["supplier_qty"] - confirmed_qty

    earliest = date.today() + timedelta(days=MIN_LEAD_TIME_DAYS)
    requested = date.fromisoformat(item["requested_date"]) if item["requested_date"] else earliest
    confirmed_date = max(requested, earliest).isoformat() if confirmed_qty > 0 else None

    backorder_qty, backorder_date = 0, None
    if remaining > 0 and stock["replenishment_days"]:
        backorder_qty = remaining
        restock = date.today() + timedelta(days=stock["replenishment_days"])
        backorder_date = max(requested, restock).isoformat()

    if confirmed_qty + backorder_qty >= item["supplier_qty"]:
        status = "CONFIRMED"
    elif confirmed_qty > 0:
        status = "PARTIALLY_CONFIRMED"
    else:
        status = "REJECTED"

    return {"confirmed_qty": confirmed_qty, "confirmed_date": confirmed_date,
            "backorder_qty": backorder_qty, "backorder_date": backorder_date, "status": status}


def global_status(item_statuses: list) -> str:
    """Rule RG-14: status of the whole order from the status of its items."""
    if all(s == "CONFIRMED" for s in item_statuses):
        return "CONFIRMED"
    if all(s == "REJECTED" for s in item_statuses):
        return "REJECTED"
    return "PARTIALLY_CONFIRMED"


# ---------------------------------------------------------------------
# Sales order creation
# ---------------------------------------------------------------------
def _next_so_number(connection) -> str:
    row = connection.execute(
        "SELECT MAX(CAST(so_number AS INTEGER)) AS last_number FROM sales_orders"
    ).fetchone()
    return str(FIRST_SO_NUMBER if row["last_number"] is None else row["last_number"] + 1)


def create_sales_order(connection, mapped: dict, source_docnum: str) -> dict:
    """
    Create the sales order (VBAK / VBAP) from a mapped ORDERS message,
    reserve the confirmed stock and return the confirmation data.
    """
    so_number = _next_so_number(connection)
    lines = []
    for index, item in enumerate(mapped["items"], start=1):
        atp = check_availability(connection, item)
        lines.append((index * ITEM_STEP, item, atp))
        # reserve the confirmed quantity so the next order cannot use it
        connection.execute(
            "UPDATE materials SET reserved_qty = reserved_qty + ? WHERE material_code = ?",
            (atp["confirmed_qty"], item["supplier_material"]),
        )

    order_status = global_status([atp["status"] for _, _, atp in lines])
    connection.execute(
        "INSERT INTO sales_orders (so_number, customer_id, customer_po_number, order_date, "
        "currency, status, source_docnum) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (so_number, mapped["customer_id"], mapped["customer_po_number"],
         date.today().isoformat(), mapped["currency"] or "TND", order_status, source_docnum),
    )

    confirmation_items = []
    for item_no, item, atp in lines:
        connection.execute(
            "INSERT INTO sales_order_items (so_number, item_no, customer_item_no, material_code, "
            "customer_material, ordered_qty, confirmed_qty, unit, net_price, requested_date, "
            "confirmed_date, backorder_qty, backorder_date, status) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (so_number, item_no, item["customer_item_no"], item["supplier_material"],
             item["customer_material"], item["supplier_qty"], atp["confirmed_qty"],
             item["supplier_unit"], item["supplier_price"] / item["conversion_factor"],
             item["requested_date"], atp["confirmed_date"], atp["backorder_qty"],
             atp["backorder_date"], atp["status"]),
        )
        # Schedule lines sent back in the ORDRSP (E1EDP20), in the CUSTOMER's unit
        factor = item["conversion_factor"]
        schedule_lines = []
        if atp["confirmed_qty"] > 0:
            schedule_lines.append({"qty": atp["confirmed_qty"] / factor, "date": atp["confirmed_date"]})
        if atp["backorder_qty"] > 0:
            schedule_lines.append({"qty": atp["backorder_qty"] / factor, "date": atp["backorder_date"]})
        if not schedule_lines:                                  # rejected: one line, quantity 0
            schedule_lines.append({"qty": 0, "date": None})
        confirmation_items.append({
            "customer_item_no": item["customer_item_no"],
            "customer_material": item["customer_material"],
            "supplier_material": item["supplier_material"],
            "description": item["description"],
            "customer_qty": item["customer_qty"],
            "customer_unit": item["customer_unit"],
            # back to the customer's unit: 300 PC confirmed = 3 BOX
            "schedule_lines": schedule_lines,
            "confirmed_price": item["supplier_price"],
            "status": atp["status"],
        })

    return {"so_number": so_number, "status": order_status, "items": confirmation_items}


# ---------------------------------------------------------------------
# ORDRSP sending
# ---------------------------------------------------------------------
def send_ordrsp(connection, sales_order: dict, mapped: dict, message: dict) -> str:
    """Build and send the ORDRSP of a sales order (status 30 -> 03). Returns its DOCNUM."""
    own_system = SYSTEMS[SYSTEM]
    partner = {"logical_system": mapped["sender_partner"], "port": SYSTEMS["customer"]["port"]}

    docnum = error_management.next_docnum(connection, own_system["docnum_prefix"])
    file_name = f"ORDRSP_{docnum}.xml"
    error_management.register_message(
        connection, docnum, direction="OUTBOUND", message_type="ORDRSP",
        sender=own_system["logical_system"], receiver=partner["logical_system"],
        reference=mapped["customer_po_number"], file_name=file_name, status="30",
    )

    confirmation = {
        "so_number": sales_order["so_number"],
        "customer_po_number": mapped["customer_po_number"],
        "currency": mapped["currency"] or "TND",
        "order_date": date.today().isoformat(),
        "sold_to_number": message["partners"].get("AG", {}).get("PARTN"),
        "vendor_number": message["partners"].get("LF", {}).get("PARTN"),
        "items": sales_order["items"],
    }
    xml_root = edi_generator.build_ordrsp(confirmation, docnum, own_system, partner)
    edi_generator.write_xml(xml_root, OUTBOX_DIR / file_name)
    error_management.set_status(connection, docnum, "03", f"Data passed to port OK ({file_name})")
    return docnum


# ---------------------------------------------------------------------
# Inbound ORDERS processing (SAP: process code ORDE / IDOC_INPUT_ORDERS)
# ---------------------------------------------------------------------
def process_inbound_orders(file_path, docnum: str = None) -> dict:
    """
    Process one ORDERS file from the inbox.

    Processing order (all checks BEFORE any document creation, rule RG-16):
        1. read the XML                         -> ERR-STR-001 if unreadable
        2. register the message (status 64)     -> skipped when reprocessing
        3. duplicate check                      -> status 68, ERR-DUP-001
        4. validation (structure, qty, dates)   -> status 51
        5. mapping (partner, customer, material)-> status 56 / 51
        6. ATP + sales order + ORDRSP           -> status 53

    :param docnum: existing DOCNUM when the message is REPROCESSED (BD87),
                   None for a new message
    :return: dict with docnum, status, so_number, ordrsp_docnum, errors
    """
    own_system = SYSTEMS[SYSTEM]
    result = {"docnum": docnum, "status": None, "so_number": None,
              "ordrsp_docnum": None, "errors": []}

    # 1. Read the file
    parse_error = None
    try:
        message = parse_idoc(file_path)
    except ParseError as error:
        message, parse_error = None, str(error)
    control = message["control"] if message else {}

    # 2. Register the inbound message: status 64 (new message only)
    if docnum is None:
        with transaction(SYSTEM) as connection:
            docnum = error_management.next_docnum(connection, own_system["docnum_prefix"])
            error_management.register_message(
                connection, docnum, direction="INBOUND", message_type="ORDERS",
                sender=control.get("SNDPRN") or "UNKNOWN", receiver=own_system["logical_system"],
                reference=(message or {}).get("references", {}).get("001", {}).get("BELNR"),
                file_name=file_path.name, status="64", external_docnum=control.get("DOCNUM"),
            )
        result["docnum"] = docnum

    try:
        with transaction(SYSTEM) as connection:
            if message is None:
                error_management.record_error(connection, docnum, "ERR-STR-001", parse_error)
                error_management.set_status(connection, docnum, "51", "Structure error: " + parse_error)
                result.update(status="51", errors=[parse_error])

            # 3. Duplicate: recorded with status 68, never processed again
            elif error_management.is_duplicate(connection, control.get("SNDPRN"),
                                               control.get("DOCNUM"), docnum):
                text = (f"Message {control.get('DOCNUM')} from {control.get('SNDPRN')} "
                        "was already received.")
                error_management.record_error(connection, docnum, "ERR-DUP-001", text,
                                              "EDI_DC40", "DOCNUM", control.get("DOCNUM"))
                error_management.set_status(connection, docnum, "68", "ERR-DUP-001: " + text)
                result.update(status="68", errors=[text])

            else:
                # 4 + 5. Validation and mapping: all issues collected together
                mapped = map_orders(connection, message)
                issues = validate_orders(message) + mapped["errors"]
                if issues:
                    status = error_management.record_issues(connection, docnum, issues)
                    result.update(status=status, errors=[i.description for i in issues])
                else:
                    # 6. Sales order + ORDRSP
                    sales_order = create_sales_order(connection, mapped, docnum)
                    ordrsp_docnum = send_ordrsp(connection, sales_order, mapped, message)
                    error_management.set_status(
                        connection, docnum, "53",
                        f"Sales order {sales_order['so_number']} created ({sales_order['status']})",
                    )
                    result.update(status="53", so_number=sales_order["so_number"],
                                  ordrsp_docnum=ordrsp_docnum)
    except Exception as error:                            # unexpected technical error
        with transaction(SYSTEM) as connection:
            error_management.record_error(connection, docnum, "ERR-SYS-001", str(error))
            error_management.set_status(connection, docnum, "51", f"Technical error: {error}")
        result.update(status="51", errors=[str(error)])

    target = ARCHIVE_DIR if result["status"] == "53" else ERROR_DIR
    error_management.move_message_file(file_path, target)
    return result


# ---------------------------------------------------------------------
# Master data maintenance
# ---------------------------------------------------------------------
def create_material_mapping(customer_id: str, customer_material: str, supplier_material: str,
                            customer_unit: str = "PC", conversion_factor: float = 1) -> None:
    """
    Create a customer-material mapping (SAP: customer-material info record, VD51 / KNMT).
    Used to correct an ERR-MAT-001 error before reprocessing the message.
    """
    with transaction(SYSTEM) as connection:
        connection.execute(
            "INSERT INTO material_mapping (customer_id, customer_material, supplier_material, "
            "customer_unit, conversion_factor) VALUES (?, ?, ?, ?, ?)",
            (customer_id, customer_material, supplier_material, customer_unit, conversion_factor),
        )


def get_sales_order(so_number: str):
    """Return a sales order with its items (SAP: VA03)."""
    with transaction(SYSTEM) as connection:
        header = connection.execute(
            "SELECT so.*, c.name AS customer_name FROM sales_orders so "
            "JOIN customers c ON c.customer_id = so.customer_id WHERE so.so_number = ?",
            (so_number,),
        ).fetchone()
        if header is None:
            return None
        items = connection.execute(
            "SELECT * FROM sales_order_items WHERE so_number = ? ORDER BY item_no", (so_number,)
        ).fetchall()
    sales_order = dict(header)
    sales_order["items"] = [dict(i) for i in items]
    return sales_order
