"""
edi_transport.py — Simulated EDI communication layer between ERP A and ERP B.

Business role: in a real landscape, IDocs travel through a port (tRFC, file)
or a middleware (SAP Integration Suite, PI/PO). Here, the "network" is a
folder move:

    sender writes into  messages/outbox/
    transport moves to  messages/inbox/
    receiver reads from messages/inbox/  -> archive/ (53) or error/ (51/56/68)

The inbox is processed by message type, like the partner profile (WE20)
tells SAP which process code handles which inbound message:
    ORDERS -> ERP B (supplier_erp)  ~ process code ORDE
    ORDRSP -> ERP A (customer_erp)  ~ process code ORDR

It also offers the reprocessing of messages in error (SAP: transaction BD87).
"""

import xml.etree.ElementTree as ET

import customer_erp
import supplier_erp
import error_management
from config import ERROR_DIR, INBOX_DIR, OUTBOX_DIR
from db import transaction
from error_management import move_message_file

INBOUND_HANDLERS = {
    "ORDERS": supplier_erp.process_inbound_orders,     # received by the supplier
    "ORDRSP": customer_erp.process_inbound_ordrsp,     # received by the customer
}


def transfer_messages() -> list:
    """Move every file from the outbox to the inbox (the 'network'). Returns the file names."""
    moved = []
    for file_path in sorted(OUTBOX_DIR.glob("*.xml")):
        move_message_file(file_path, INBOX_DIR)
        moved.append(file_path.name)
    return moved


def _message_type(file_path) -> str:
    """Read MESTYP in the control record; fall back on the file name if the XML is broken."""
    try:
        mestyp = ET.parse(file_path).getroot().findtext("IDOC/EDI_DC40/MESTYP")
        if mestyp:
            return mestyp
    except ET.ParseError:
        pass
    return file_path.name.split("_")[0]          # "ORDERS_100....xml" -> "ORDERS"


def process_inbox() -> list:
    """Process every file of the inbox with the right ERP. Returns the processing results."""
    results = []
    for file_path in sorted(INBOX_DIR.glob("*.xml")):
        message_type = _message_type(file_path)
        handler = INBOUND_HANDLERS.get(message_type)
        if handler is None:
            results.append({"file": file_path.name, "status": "skipped",
                            "errors": [f"No inbound handler for message type {message_type}"]})
            continue
        result = handler(file_path)
        result.update(file=file_path.name, message_type=message_type)
        results.append(result)
    return results


# ---------------------------------------------------------------------
# Reprocessing (SAP: BD87)
# ---------------------------------------------------------------------
REPROCESSABLE_STATUSES = {"51", "56"}
SYSTEM_OF_TYPE = {"ORDERS": "supplier", "ORDRSP": "customer"}


class ReprocessingError(Exception):
    """The message cannot be reprocessed (wrong status, file missing...)."""


def reprocess_message(system: str, docnum: str) -> dict:
    """
    Reprocess an inbound message in error, after the cause has been corrected.

    SAP equivalent: BD87. The SAME message (same DOCNUM) is processed again:
        - only statuses 51 and 56 can be reprocessed (68 = never, 53 = already done)
        - the file goes back from error/ to inbox/
        - retry counter + 1, old errors marked as resolved, status 64
        - the inbound function of the ERP runs again -> 53 or 51

    :param system: "customer" or "supplier" (the system that RECEIVED the message)
    """
    with transaction(system) as connection:
        message = error_management.get_message(connection, docnum)
        if message is None or message["direction"] != "INBOUND":
            raise ReprocessingError(f"Inbound message {docnum} not found in {system} system.")
        if message["current_status"] not in REPROCESSABLE_STATUSES:
            raise ReprocessingError(
                f"Message {docnum} has status {message['current_status']}: "
                "only statuses 51 and 56 can be reprocessed."
            )
        error_file = ERROR_DIR / message["file_name"]
        if not error_file.exists():
            raise ReprocessingError(f"File {message['file_name']} not found in messages/error.")

        retry = message["retry_count"] + 1
        connection.execute("UPDATE edi_messages SET retry_count = ? WHERE docnum = ?", (retry, docnum))
        error_management.resolve_errors(connection, docnum)
        error_management.set_status(connection, docnum, "64", f"Reprocessing requested (attempt {retry})")

    inbox_file = move_message_file(error_file, INBOX_DIR)
    result = INBOUND_HANDLERS[message["message_type"]](inbox_file, docnum=docnum)
    result["retry_count"] = retry
    return result


def correct_and_resend(docnum: str) -> dict:
    """
    Rule RG-19: the error comes from the SENDER (quantity, date, sender identification).

    Reprocessing the same message would fail again, because its content is wrong.
    So the refused ORDERS is closed (status 68, kept for the audit trail) and
    ERP A sends a new ORDERS with a new DOCNUM, built from the purchase order.

    :param docnum: DOCNUM of the refused ORDERS in the SUPPLIER system
    :return: dict of the new outbound message (docnum, file_path)
    """
    with transaction("supplier") as connection:
        message = error_management.get_message(connection, docnum)
        if message is None or message["message_type"] != "ORDERS" or message["direction"] != "INBOUND":
            raise ReprocessingError(f"Inbound ORDERS {docnum} not found.")
        if message["current_status"] not in REPROCESSABLE_STATUSES:
            raise ReprocessingError(
                f"Message {docnum} has status {message['current_status']}: nothing to correct."
            )
        po_number = message["reference_number"]
        if customer_erp.get_purchase_order(po_number) is None:
            raise ReprocessingError(f"Purchase order {po_number} not found in ERP A.")
        error_management.resolve_errors(connection, docnum)
        error_management.set_status(connection, docnum, "68", "Closed: replaced by a corrected ORDERS")
    return customer_erp.resend_purchase_order(po_number)
