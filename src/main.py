"""
main.py — Entry point of the intercompany EDI simulator.

    ERP A (MM)                    EDI layer                     ERP B (SD)
    purchase order  -- ORDERS -->  outbox -> inbox  -- ORDERS -->  sales order + ATP
    PO confirmed   <-- ORDRSP --  inbox <- outbox  <-- ORDRSP --  order confirmation

Usage (from the project root):
    python src/main.py            interactive menu
    python src/main.py demo       end-to-end demonstration (one purchase order)
    python src/main.py scenarios  load all business scenarios + open the HTML monitor
"""

import shutil
import sys
import xml.etree.ElementTree as ET
from datetime import date, timedelta

import customer_erp
import edi_transport
import error_management
import monitor
import supplier_erp
from config import ARCHIVE_DIR, INBOX_DIR, MESSAGES_DIR, SYSTEMS
from db import init_database, transaction

SUPPLIER = "300045"


# ---------------------------------------------------------------------
# Common helpers
# ---------------------------------------------------------------------
def reset_environment() -> None:
    """Fresh start: recreate both databases and empty the message folders."""
    for system in SYSTEMS:
        init_database(system, reset=True)
    for folder in ("outbox", "inbox", "archive", "error"):
        for file_path in (MESSAGES_DIR / folder).glob("*.xml"):
            file_path.unlink()


def title(text: str) -> None:
    print(f"\n{'=' * 78}\n{text}\n{'=' * 78}")


def run_edi_cycle() -> list:
    """Transfer + process until the outbox and the inbox are empty (ORDERS then ORDRSP)."""
    all_results = []
    while True:
        moved = edi_transport.transfer_messages()
        results = edi_transport.process_inbox()
        all_results.extend(results)
        if not moved and not results:
            return all_results


def print_results(results: list) -> None:
    for r in results:
        line = f"  {r['file']:<30} status {r['status']}"
        if r.get("so_number"):
            line += f" | sales order {r['so_number']} | ORDRSP {r['ordrsp_docnum']}"
        if r.get("po_status"):
            line += f" | PO {r['po_number']} -> {r['po_status']}"
        print(line)
        for error in r.get("errors", []):
            print(f"      [error] {error}")
        for warning in r.get("warnings", []):
            print(f"      [warning] {warning}")
    if not results:
        print("  Nothing to process.")


def print_monitor() -> None:
    """Message list of both systems (simplified WE02 view in the console)."""
    for system in SYSTEMS:
        with transaction(system) as connection:
            messages = error_management.list_messages(connection)
        print(f"\n{SYSTEMS[system]['label']}")
        print(f"  {'DOCNUM':<18}{'Dir':<9}{'Type':<8}{'Sender':<12}{'Reference':<12}{'Status':<7}{'Retry'}")
        for m in messages:
            print(f"  {m['docnum']:<18}{m['direction']:<9}{m['message_type']:<8}{m['sender_partner']:<12}"
                  f"{m['reference_number'] or '':<12}{m['current_status']:<7}{m['retry_count'] or ''}")
        if not messages:
            print("  No message.")


def print_so_item(i: dict) -> None:
    """One sales order item with its schedule lines (available now + backorder)."""
    lines = f"{i['confirmed_qty']:g} on {i['confirmed_date']}" if i["confirmed_qty"] else "0"
    if i["backorder_qty"]:
        lines += f" + {i['backorder_qty']:g} on {i['backorder_date']} (backorder)"
    print(f"    {i['item_no']:<4}{i['material_code']:<15}ordered {i['ordered_qty']:>5g} {i['unit']:<3} "
          f"confirmed {lines:<54}{i['status']}")


def print_confirmations(po_number: str) -> None:
    po = customer_erp.get_purchase_order(po_number)
    if po is None:
        print(f"  Purchase order {po_number} not found.")
        return
    customer_erp.print_purchase_order(po_number)
    confirmations = customer_erp.get_confirmations(po_number)
    if confirmations:
        print("\n  Vendor confirmations (EKES)")
        print(f"  {'Item':<6}{'Material':<15}{'Ordered':>8}{'Confirmed':>11}  {'Date':<11}{'Price':>9}  Status")
        for c in confirmations:
            print(f"  {c['item_no']:<6}{c['material_code']:<15}{c['ordered_qty']:>8g}{c['confirmed_qty']:>11g}  "
                  f"{c['confirmed_date'] or '-':<11}{(c['confirmed_price'] or 0):>9.3f}  {c['item_status']}")


# ---------------------------------------------------------------------
# Demonstrations
# ---------------------------------------------------------------------
def run_end_to_end() -> None:
    """One purchase order through the complete flow, step by step."""
    delivery = (date.today() + timedelta(days=14)).isoformat()

    title("0. Fresh start (databases + message folders)")
    reset_environment()

    title("1. ERP A - create purchase order (ME21N)")
    po_number = customer_erp.create_purchase_order(SUPPLIER, [
        {"material_code": "MEC-RLT-6205", "quantity": 100, "requested_date": delivery},  # stock 500
        {"material_code": "MEC-MOT-075",  "quantity": 8,   "requested_date": delivery},  # stock 5
        {"material_code": "MEC-CPT-IND8", "quantity": 10,  "requested_date": delivery},  # price gap
    ])
    customer_erp.print_purchase_order(po_number)

    title("2. ERP A - send ORDERS (output NEU, status 30 -> 03)")
    sent = customer_erp.send_purchase_order(po_number)
    print(f"  ORDERS DOCNUM {sent['docnum']} -> {sent['file_path'].name}")

    title("3. EDI layer - transfer outbox -> inbox")
    print("  moved:", edi_transport.transfer_messages())

    title("4. ERP B - process ORDERS: validation, mapping, ATP, sales order, ORDRSP")
    for r in edi_transport.process_inbox():
        print_results([r])
        so = supplier_erp.get_sales_order(r["so_number"])
        print(f"\n  Sales order {so['so_number']} for {so['customer_name']} "
              f"(customer PO {so['customer_po_number']}) - {so['status']}")
        for i in so["items"]:
            print_so_item(i)

    title("5. EDI layer - transfer outbox -> inbox")
    print("  moved:", edi_transport.transfer_messages())

    title("6. ERP A - process ORDRSP: vendor confirmations (EKES)")
    print_results(edi_transport.process_inbox())

    title("7. ERP A - purchase order after confirmation (ME23N)")
    print_confirmations(po_number)

    title("8. Monitoring (simplified WE02)")
    print_monitor()


def load_scenarios() -> None:
    """
    Load a realistic day of EDI traffic, to show every case in the monitor:
    full / split / partial / rejected confirmation, unit conversion, price and date warnings,
    missing mapping (51) corrected and reprocessed, duplicate (68), invalid quantity (51).
    """
    delivery = (date.today() + timedelta(days=10)).isoformat()
    reset_environment()

    def order(items, requested=delivery):
        po = customer_erp.create_purchase_order(
            SUPPLIER, [{"material_code": m, "quantity": q, "requested_date": requested} for m, q in items])
        return po, customer_erp.send_purchase_order(po)

    print("  1. Motors split in 2 deliveries (5 now + 3 backorder) + price warning on sensors")
    order([("MEC-RLT-6205", 100), ("MEC-MOT-075", 8), ("MEC-CPT-IND8", 10)])
    print("  2. Rejected order (V-belts, stock 0)")
    order([("MEC-CRR-A40", 20)])
    print("  3. Unit conversion (3 BOX = 300 PC), urgent date tomorrow -> confirmed later, date warning")
    order([("MEC-JNT-T25", 3)], requested=(date.today() + timedelta(days=1)).isoformat())
    print("  4. Partial confirmation: 50 cylinders, stock 40, no replenishment planned")
    order([("MEC-VRN-D50", 50)])
    print("  5. New material without mapping (hydraulic filter) -> status 51")
    order([("MEC-FLT-H10", 10)])
    print("  6. Invalid quantity injected in the XML -> status 51")
    _, sent = order([("MEC-VRN-D50", 4)])
    tree = ET.parse(sent["file_path"])
    tree.getroot().find("IDOC/E1EDP01/MENGE").text = "0"
    tree.write(sent["file_path"], encoding="utf-8", xml_declaration=True)

    run_edi_cycle()

    print("  7. Duplicate: the first ORDERS is received a second time -> status 68")
    first_file = sorted(ARCHIVE_DIR.glob("ORDERS_*.xml"))[0]
    shutil.copy(first_file, INBOX_DIR / first_file.name)
    run_edi_cycle()

    print("  8. Correction: mapping MEC-FLT-H10 -> IND-FLT-H10 created (VD51), message reprocessed (BD87)")
    supplier_erp.create_material_mapping("100210", "MEC-FLT-H10", "IND-FLT-H10")
    with transaction("supplier") as connection:
        failed = connection.execute(
            "SELECT m.docnum FROM edi_messages m JOIN integration_errors e ON e.docnum = m.docnum "
            "WHERE m.current_status = '51' AND e.error_code = 'ERR-MAT-001'"
        ).fetchone()
    edi_transport.reprocess_message("supplier", failed["docnum"])
    run_edi_cycle()

    print_monitor()
    print(f"\n  HTML monitor: {monitor.generate_monitor()}")


# ---------------------------------------------------------------------
# Interactive menu
# ---------------------------------------------------------------------
def ask(prompt: str, default: str = "") -> str:
    value = input(f"{prompt}{f' [{default}]' if default else ''}: ").strip()
    return value or default


def menu_create_po() -> None:
    with transaction("customer") as connection:
        materials = connection.execute("SELECT * FROM materials ORDER BY material_code").fetchall()
    print("\n  Materials of ERP A:")
    for index, m in enumerate(materials, start=1):
        print(f"   {index}. {m['material_code']:<14} {m['description']:<36} {m['base_unit']:<4} {m['purchase_price']:>9.3f}")

    items = []
    while True:
        choice = ask("  Material number (empty = finish)")
        if not choice:
            break
        if not choice.isdigit() or not 1 <= int(choice) <= len(materials):
            print("  Invalid choice.")
            continue
        quantity = ask("  Quantity", "10")
        days = ask("  Delivery in how many days", "14")
        try:
            items.append({"material_code": materials[int(choice) - 1]["material_code"],
                          "quantity": float(quantity),
                          "requested_date": (date.today() + timedelta(days=int(days))).isoformat()})
        except ValueError:
            print("  Quantity and days must be numbers.")

    if not items:
        print("  No item: purchase order not created.")
        return
    try:
        po_number = customer_erp.create_purchase_order(SUPPLIER, items)
        customer_erp.print_purchase_order(po_number)
    except customer_erp.PurchaseOrderError as error:
        print(f"  [refused] {error}")


def menu_send_po() -> None:
    open_pos = [po for po in customer_erp.list_purchase_orders() if po["status"] == "CREATED"]
    if not open_pos:
        print("  No purchase order with status CREATED.")
        return
    for po in open_pos:
        print(f"   {po['po_number']}  {po['item_count']} item(s)  {po['total_value']:.3f} TND")
    po_number = ask("  Purchase order to send", open_pos[-1]["po_number"])
    try:
        result = customer_erp.send_purchase_order(po_number)
        print(f"  ORDERS {result['docnum']} written to outbox ({result['file_path'].name}), status 03.")
    except customer_erp.PurchaseOrderError as error:
        print(f"  [refused] {error}")


def menu_purchase_orders() -> None:
    pos = customer_erp.list_purchase_orders()
    for po in pos:
        print(f"   {po['po_number']}  {po['status']:<20} {po['item_count']} item(s)  {po['total_value']:>10.3f} TND")
    if pos:
        po_number = ask("  Purchase order to display (empty = back)")
        if po_number:
            print_confirmations(po_number)
    else:
        print("  No purchase order.")


def menu_sales_orders() -> None:
    with transaction("supplier") as connection:
        orders = connection.execute("SELECT so_number FROM sales_orders ORDER BY so_number").fetchall()
    if not orders:
        print("  No sales order.")
        return
    for row in orders:
        so = supplier_erp.get_sales_order(row["so_number"])
        print(f"\n  Sales order {so['so_number']} - customer PO {so['customer_po_number']} - {so['status']}")
        for i in so["items"]:
            print_so_item(i)


def menu_message_errors() -> None:
    system = "customer" if ask("  System: 1 = ERP A (customer), 2 = ERP B (supplier)", "2") == "1" else "supplier"
    docnum = ask("  DOCNUM")
    with transaction(system) as connection:
        message = error_management.get_message(connection, docnum)
        if message is None:
            print("  Message not found.")
            return
        print(f"\n  {message['message_type']} {docnum} - status {message['current_status']} "
              f"- retries {message['retry_count']}")
        print("  Status history:")
        for h in error_management.get_status_history(connection, docnum):
            print(f"    {h['created_at']}  {h['status']}  {h['status_text']}")
        errors = error_management.get_errors(connection, docnum)
        if errors:
            print("  Errors:")
            for e in errors:
                state = "resolved" if e["resolved"] else "open"
                print(f"    {e['error_code']:<12}{(e['segment'] or ''):<9}{(e['field_name'] or ''):<8}"
                      f"{(e['field_value'] or ''):<14}{state:<9}{e['description']}")


def menu_reprocess() -> None:
    system = "customer" if ask("  System: 1 = ERP A (customer), 2 = ERP B (supplier)", "2") == "1" else "supplier"
    with transaction(system) as connection:
        candidates = connection.execute(
            "SELECT docnum, message_type, reference_number, current_status FROM edi_messages "
            "WHERE direction = 'INBOUND' AND current_status IN ('51', '56') ORDER BY docnum"
        ).fetchall()
    if not candidates:
        print("  No message in status 51 / 56.")
        return
    for c in candidates:
        print(f"   {c['docnum']}  {c['message_type']}  ref {c['reference_number']}  status {c['current_status']}")
    docnum = ask("  DOCNUM to reprocess", candidates[0]["docnum"])
    try:
        result = edi_transport.reprocess_message(system, docnum)
        result.setdefault("file", docnum)
        print_results([result])
    except edi_transport.ReprocessingError as error:
        print(f"  [refused] {error}")


def menu_correct_and_resend() -> None:
    print("  Error at the source: close the refused ORDERS (68) and send a corrected one (new DOCNUM)")
    with transaction("supplier") as connection:
        candidates = connection.execute(
            "SELECT docnum, reference_number, current_status FROM edi_messages "
            "WHERE direction = 'INBOUND' AND message_type = 'ORDERS' "
            "AND current_status IN ('51', '56') ORDER BY docnum"
        ).fetchall()
    if not candidates:
        print("  No ORDERS in status 51 / 56.")
        return
    for c in candidates:
        print(f"   {c['docnum']}  PO {c['reference_number']}  status {c['current_status']}")
    docnum = ask("  DOCNUM to replace", candidates[0]["docnum"])
    try:
        sent = edi_transport.correct_and_resend(docnum)
        print(f"  New ORDERS {sent['docnum']} in the outbox. Run the EDI cycle (option 3).")
    except (edi_transport.ReprocessingError, customer_erp.PurchaseOrderError) as error:
        print(f"  [refused] {error}")


def menu_create_mapping() -> None:
    print("  Create a customer-material mapping in ERP B (like VD51)")
    customer_material = ask("  Customer material", "MEC-FLT-H10")
    supplier_material = ask("  Supplier material", "IND-FLT-H10")
    unit = ask("  Customer unit", "PC")
    factor = ask("  Conversion factor (1 customer unit = n supplier units)", "1")
    try:
        supplier_erp.create_material_mapping("100210", customer_material, supplier_material, unit, float(factor))
        print("  Mapping created. Reprocess the messages in error (option 9).")
    except Exception as error:
        print(f"  [refused] {error}")


MENU = [
    ("1", "ERP A  - Create purchase order (ME21N)", menu_create_po),
    ("2", "ERP A  - Send purchase order by EDI (ORDERS)", menu_send_po),
    ("3", "EDI    - Run EDI cycle (transfer + process ORDERS / ORDRSP)", lambda: print_results(run_edi_cycle())),
    ("4", "ERP A  - Purchase orders and confirmations (ME23N)", menu_purchase_orders),
    ("5", "ERP B  - Sales orders (VA03)", menu_sales_orders),
    ("6", "Monitor - Message list (WE02)", print_monitor),
    ("7", "Monitor - Message details: statuses and errors", menu_message_errors),
    ("8", "Monitor - Open HTML monitor", lambda: print(f"  {monitor.generate_monitor()}")),
    ("9", "Support - Reprocess a message in error (BD87)", menu_reprocess),
    ("10", "Support - Create material mapping (VD51)", menu_create_mapping),
    ("11", "Demo   - End-to-end demonstration", run_end_to_end),
    ("12", "Demo   - Load all business scenarios", load_scenarios),
    ("13", "Reset  - Fresh start (databases + messages)", reset_environment),
    ("14", "Support - Correct at the source and resend an ORDERS", menu_correct_and_resend),
]


def interactive_menu() -> None:
    actions = {key: action for key, _, action in MENU}
    while True:
        print(f"\n{'=' * 64}\n  INTERCOMPANY EDI SIMULATOR - ORDERS / ORDRSP\n"
              f"  MECATECH (ERP A, MM)  <->  INDUSPARTS (ERP B, SD)\n{'=' * 64}")
        for key, label, _ in MENU:
            print(f"  {key:>2}. {label}")
        print("   0. Quit")
        choice = input("\nChoice: ").strip()
        if choice == "0":
            print("Goodbye.")
            return
        action = actions.get(choice)
        if action is None:
            print("  Invalid choice.")
            continue
        try:
            action()
        except Exception as error:                     # keep the menu alive
            print(f"  [error] {error}")
        input("\nPress Enter to continue...")


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else "menu"
    if command == "demo":
        run_end_to_end()
    elif command == "scenarios":
        load_scenarios()
    else:
        interactive_menu()
