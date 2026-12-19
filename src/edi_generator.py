"""
edi_generator.py — Builds XML messages inspired by the SAP IDoc basic type ORDERS05.

Business role: in SAP, the output of a purchase order (message type NEU,
medium 6 = EDI) creates an outbound IDoc ORDERS / ORDERS05. This module
builds the equivalent XML structure.

IMPORTANT: the XML reproduces the ORDERS05 segment logic for learning purposes.
It is NOT validated against an official SAP schema.

Segments used:
    EDI_DC40  control record: DOCNUM, message type, sender, receiver
    E1EDK01   header general data: currency, document number
    E1EDK14   header organisational data (qualifier 008 = sales organisation)
    E1EDK03   header dates (012 = document date, 002 = requested delivery date)
    E1EDKA1   header partners (AG = sold-to party, LF = vendor)
    E1EDK02   header references (001 = customer purchase order)
    E1EDP01   item: item number, quantity, unit, price
      E1EDP20 item schedule line: quantity, delivery date
      E1EDP19 item object identification (001 = customer material, 002 = supplier material)

ORDRSP uses the SAME basic type ORDERS05, with message type ORDRSP.
"""

import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

SUPPLIER_SALES_ORG = "IND1"      # sales organisation of INDUSPARTS (simulated)


# ---------------------------------------------------------------------
# Format helpers (SAP formats)
# ---------------------------------------------------------------------
def sap_date(iso_date: str) -> str:
    """'2027-01-02' -> '20270102' (SAP date format YYYYMMDD)."""
    return iso_date.replace("-", "") if iso_date else ""


def sap_number(value) -> str:
    """100.0 -> '100' ; 4.85 -> '4.850' (quantities without useless decimals, amounts with 3)."""
    value = float(value)
    return str(int(value)) if value.is_integer() else f"{value:.3f}"


def _add(parent: ET.Element, tag: str, text=None) -> ET.Element:
    """Add a child element (a field or a segment) and return it."""
    element = ET.SubElement(parent, tag)
    if text is not None:
        element.text = str(text)
    return element


def _segment(parent: ET.Element, name: str, **fields) -> ET.Element:
    """Add a segment with its fields, e.g. _segment(idoc, 'E1EDK01', CURCY='TND')."""
    segment = ET.SubElement(parent, name, SEGMENT="1")
    for field_name, value in fields.items():
        _add(segment, field_name, value)
    return segment


# ---------------------------------------------------------------------
# Control record
# ---------------------------------------------------------------------
def build_control_record(idoc: ET.Element, docnum: str, message_type: str,
                         sender: dict, receiver: dict) -> None:
    """
    EDI_DC40: identifies the message (who sends what to whom).

    :param sender / receiver: dicts with 'port' and 'logical_system'
    """
    now = datetime.now()
    _segment(
        idoc, "EDI_DC40",
        TABNAM="EDI_DC40",
        DOCNUM=docnum,
        DIRECT="1",                         # 1 = outbound from the sender's point of view
        IDOCTYP="ORDERS05",                 # basic type (same for ORDERS and ORDRSP)
        MESTYP=message_type,                # ORDERS or ORDRSP
        SNDPOR=sender["port"],
        SNDPRT="LS",                        # partner type LS = logical system
        SNDPRN=sender["logical_system"],
        RCVPOR=receiver["port"],
        RCVPRT="LS",
        RCVPRN=receiver["logical_system"],
        CREDAT=now.strftime("%Y%m%d"),
        CRETIM=now.strftime("%H%M%S"),
    )


# ---------------------------------------------------------------------
# ORDERS (purchase order -> supplier)
# ---------------------------------------------------------------------
def build_orders(purchase_order: dict, docnum: str, sender: dict, receiver: dict) -> ET.Element:
    """
    Build the ORDERS message of a purchase order.

    :param purchase_order: dict returned by customer_erp.get_purchase_order()
    :return: root XML element <ORDERS05>
    """
    root = ET.Element("ORDERS05")
    idoc = ET.SubElement(root, "IDOC", BEGIN="1")

    build_control_record(idoc, docnum, "ORDERS", sender, receiver)

    po = purchase_order
    earliest_date = min(item["requested_date"] for item in po["items"])

    _segment(idoc, "E1EDK01", CURCY=po["currency"], BELNR=po["po_number"])
    _segment(idoc, "E1EDK14", QUALF="008", ORGID=SUPPLIER_SALES_ORG)
    _segment(idoc, "E1EDK03", IDDAT="012", DATUM=sap_date(po["order_date"]))
    _segment(idoc, "E1EDK03", IDDAT="002", DATUM=sap_date(earliest_date))
    # AG = sold-to party: our customer number AT THE SUPPLIER (vendor master field EIKTO)
    _segment(idoc, "E1EDKA1", PARVW="AG", PARTN=po["our_account_number"], NAME1="MECATECH Industries")
    # LF = vendor: the supplier number in OUR system
    _segment(idoc, "E1EDKA1", PARVW="LF", PARTN=po["supplier_id"], NAME1=po["supplier_name"])
    _segment(idoc, "E1EDK02", QUALF="001", BELNR=po["po_number"], DATUM=sap_date(po["order_date"]))

    for item in po["items"]:
        item_segment = _segment(
            idoc, "E1EDP01",
            POSEX=str(item["item_no"]).zfill(6),              # customer item number: 000010
            MENGE=sap_number(item["quantity"]),
            MENEE=item["unit"],
            VPREI=f"{item['net_price']:.3f}",                  # net price per unit
            PEINH="1",                                         # price unit
            NETWR=f"{item['quantity'] * item['net_price']:.3f}",
        )
        _segment(item_segment, "E1EDP20",
                 WMENG=sap_number(item["quantity"]),
                 EDATU=sap_date(item["requested_date"]))
        _segment(item_segment, "E1EDP19",
                 QUALF="001",                                  # 001 = customer material number
                 IDTNR=item["material_code"],
                 KTEXT=item["description"])
    return root


# ---------------------------------------------------------------------
# ORDRSP (order confirmation -> customer)
# ---------------------------------------------------------------------
def build_ordrsp(confirmation: dict, docnum: str, sender: dict, receiver: dict) -> ET.Element:
    """
    Build the ORDRSP message sent by the supplier after the sales order creation.

    SAP equivalent: output type BA00 (medium 6 = EDI) of the sales order,
    message type ORDRSP, basic type ORDERS05.

    :param confirmation: dict built by supplier_erp with keys:
        so_number, customer_po_number, currency, order_date,
        sold_to_number, vendor_number, items (see supplier_erp)
    """
    root = ET.Element("ORDERS05")
    idoc = ET.SubElement(root, "IDOC", BEGIN="1")

    build_control_record(idoc, docnum, "ORDRSP", sender, receiver)

    c = confirmation
    _segment(idoc, "E1EDK01", CURCY=c["currency"], BELNR=c["so_number"])
    _segment(idoc, "E1EDK03", IDDAT="012", DATUM=sap_date(c["order_date"]))
    _segment(idoc, "E1EDKA1", PARVW="AG", PARTN=c["sold_to_number"])
    _segment(idoc, "E1EDKA1", PARVW="LF", PARTN=c["vendor_number"], NAME1="INDUSPARTS Distribution")
    # 001 = customer purchase order (lets the customer find its document)
    _segment(idoc, "E1EDK02", QUALF="001", BELNR=c["customer_po_number"])
    # 002 = supplier order number (the sales order created at the supplier)
    _segment(idoc, "E1EDK02", QUALF="002", BELNR=c["so_number"], DATUM=sap_date(c["order_date"]))

    for item in c["items"]:
        item_segment = _segment(
            idoc, "E1EDP01",
            POSEX=str(item["customer_item_no"]).zfill(6),     # customer item number, echoed back
            MENGE=sap_number(item["customer_qty"]),           # ordered quantity (customer unit)
            MENEE=item["customer_unit"],
            VPREI=f"{item['confirmed_price']:.3f}",            # confirmed price per customer unit
            PEINH="1",
        )
        # One E1EDP20 per confirmed schedule line: e.g. 5 PC now + 3 PC later (backorder)
        for line in item["schedule_lines"]:
            _segment(item_segment, "E1EDP20",
                     WMENG=sap_number(line["qty"]),            # CONFIRMED quantity (0 = rejected)
                     EDATU=sap_date(line["date"]))             # CONFIRMED date (empty if rejected)
        _segment(item_segment, "E1EDP19", QUALF="001", IDTNR=item["customer_material"])
        _segment(item_segment, "E1EDP19", QUALF="002", IDTNR=item["supplier_material"],
                 KTEXT=item["description"])
    return root


# ---------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------
def to_xml_string(root: ET.Element) -> str:
    """Return the XML as an indented string (readable in VS Code and on GitHub)."""
    ET.indent(root, space="  ")
    return ET.tostring(root, encoding="unicode", xml_declaration=True)


def write_xml(root: ET.Element, file_path: Path) -> Path:
    """Write the message into a file (the simulated EDI port)."""
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_text(to_xml_string(root), encoding="utf-8")
    return file_path
