"""
monitor.py — HTML monitoring dashboard of the EDI messages (inspired by SAP WE02 / WE05).

Business role: the EDI support team needs ONE screen to answer:
    - how many messages were processed, how many are in error?
    - which message failed, why, and on which segment / field?
    - what did the message contain, and what is its status history?

Output: reports/monitor.html (static page, opens in any browser, no dependency).

Usage (from the project root):
    python src/monitor.py
"""

import html
import webbrowser
from datetime import datetime

import error_management
from config import ARCHIVE_DIR, BASE_DIR, ERROR_DIR, INBOX_DIR, OUTBOX_DIR, STATUS_TEXTS, SYSTEMS
from db import transaction

REPORT_FILE = BASE_DIR / "reports" / "monitor.html"

STATUS_CLASS = {"53": "ok", "03": "ok", "30": "info", "64": "info",
                "51": "error", "56": "error", "68": "neutral"}


def _find_message_file(file_name: str):
    """Find the XML file of a message in the simulated ports."""
    for folder in (ARCHIVE_DIR, ERROR_DIR, INBOX_DIR, OUTBOX_DIR):
        if file_name and (folder / file_name).exists():
            return folder / file_name
    return None


def _collect(system: str) -> dict:
    """Read messages, histories, errors and documents of one system."""
    with transaction(system) as connection:
        messages = error_management.list_messages(connection)
        for message in messages:
            message["history"] = error_management.get_status_history(connection, message["docnum"])
            message["errors"] = error_management.get_errors(connection, message["docnum"])
            file_name = connection.execute(
                "SELECT file_name FROM edi_messages WHERE docnum = ?", (message["docnum"],)
            ).fetchone()["file_name"]
            message["file_name"] = file_name
            message["file"] = _find_message_file(file_name)

        if system == "customer":
            documents = connection.execute(
                "SELECT po.po_number AS number, po.status, po.order_date AS date, "
                "COUNT(i.item_no) AS items, ROUND(SUM(i.quantity * i.net_price), 3) AS value "
                "FROM purchase_orders po LEFT JOIN purchase_order_items i ON i.po_number = po.po_number "
                "GROUP BY po.po_number ORDER BY po.po_number"
            ).fetchall()
        else:
            documents = connection.execute(
                "SELECT so.so_number AS number, so.status, so.order_date AS date, "
                "so.customer_po_number AS reference, COUNT(i.item_no) AS items, "
                "ROUND(SUM(i.confirmed_qty * i.net_price), 3) AS value "
                "FROM sales_orders so LEFT JOIN sales_order_items i ON i.so_number = so.so_number "
                "GROUP BY so.so_number ORDER BY so.so_number"
            ).fetchall()
    return {"messages": messages, "documents": [dict(d) for d in documents]}


def _badge(status: str) -> str:
    css = STATUS_CLASS.get(status, "neutral")
    return f'<span class="badge {css}" title="{html.escape(STATUS_TEXTS.get(status, ""))}">{status}</span>'


def _doc_badge(status: str) -> str:
    css = {"CONFIRMED": "ok", "PARTIALLY_CONFIRMED": "warn", "REJECTED": "error",
           "SENT": "info", "CREATED": "neutral"}.get(status, "neutral")
    return f'<span class="badge {css}">{status.replace("_", " ")}</span>'


def _message_rows(messages: list) -> str:
    rows = []
    for m in messages:
        history = "".join(
            f"<li>{_badge(h['status'])} <span class='muted'>{h['created_at']}</span> "
            f"{html.escape(h['status_text'])}</li>" for h in m["history"]
        )
        errors = "".join(
            f"<tr><td><code>{html.escape(e['error_code'])}</code></td>"
            f"<td>{html.escape(e['segment'] or '-')}{'-' + html.escape(e['field_name']) if e['field_name'] else ''}</td>"
            f"<td><code>{html.escape(e['field_value'] or '')}</code></td>"
            f"<td>{html.escape(e['description'])}</td>"
            f"<td>{'resolved' if e['resolved'] else ('warning' if e['error_code'].startswith('WRN') else 'open')}</td></tr>"
            for e in m["errors"]
        )
        errors_block = (f"<h4>Errors and warnings</h4><table class='inner'><tr><th>Code</th><th>Segment</th>"
                        f"<th>Value</th><th>Description</th><th>State</th></tr>{errors}</table>") if errors else ""
        xml_block = ""
        if m["file"]:
            xml_text = m["file"].read_text(encoding="utf-8")
            xml_block = (f"<h4>Message content <span class='muted'>({html.escape(m['file'].parent.name)}/"
                         f"{html.escape(m['file'].name)})</span></h4><pre>{html.escape(xml_text)}</pre>")

        warning_flag = " ⚠" if any(e["error_code"].startswith("WRN") for e in m["errors"]) else ""
        rows.append(f"""
        <tr class="row-{STATUS_CLASS.get(m['current_status'], 'neutral')}">
          <td><code>{m['docnum']}</code></td>
          <td>{'⬆ OUT' if m['direction'] == 'OUTBOUND' else '⬇ IN'}</td>
          <td><b>{m['message_type']}</b></td>
          <td>{html.escape(m['sender_partner'])} → {html.escape(m['receiver_partner'])}</td>
          <td>{html.escape(m['reference_number'] or '-')}</td>
          <td>{_badge(m['current_status'])}{warning_flag}</td>
          <td>{m['retry_count'] or ''}</td>
          <td class="muted">{m['updated_at']}</td>
        </tr>
        <tr class="details"><td colspan="8"><details><summary>Details</summary>
          <h4>Status history</h4><ul class="history">{history}</ul>{errors_block}{xml_block}
        </details></td></tr>""")
    return "".join(rows) or "<tr><td colspan='8' class='muted'>No message.</td></tr>"


def _document_rows(documents: list, system: str) -> str:
    rows = []
    for d in documents:
        reference = f"<td>{html.escape(d.get('reference') or '')}</td>" if system == "supplier" else ""
        rows.append(f"<tr><td><code>{d['number']}</code></td>{reference}<td>{d['date']}</td>"
                    f"<td>{d['items']}</td><td class='num'>{(d['value'] or 0):,.3f}</td>"
                    f"<td>{_doc_badge(d['status'])}</td></tr>")
    span = 6 if system == "supplier" else 5
    return "".join(rows) or f"<tr><td colspan='{span}' class='muted'>No document.</td></tr>"


def _kpis(all_messages: list) -> str:
    total = len(all_messages)
    ok = sum(1 for m in all_messages if m["current_status"] in ("53", "03"))
    errors = sum(1 for m in all_messages if m["current_status"] in ("51", "56"))
    duplicates = sum(1 for m in all_messages if m["current_status"] == "68")
    warnings = sum(1 for m in all_messages if any(e["error_code"].startswith("WRN") for e in m["errors"]))
    retried = sum(1 for m in all_messages if m["retry_count"])
    cards = [("Messages", total, ""), ("Processed / sent", ok, "ok"), ("Open errors (51/56)", errors, "error"),
             ("Duplicates (68)", duplicates, "neutral"), ("With warnings", warnings, "warn"),
             ("Reprocessed", retried, "info")]
    return "".join(f'<div class="kpi {css}"><div class="value">{value}</div><div class="label">{label}</div></div>'
                   for label, value, css in cards)


def generate_monitor(open_browser: bool = True):
    """Build reports/monitor.html from both systems and optionally open it."""
    data = {system: _collect(system) for system in SYSTEMS}
    all_messages = data["customer"]["messages"] + data["supplier"]["messages"]

    sections = ""
    for system, label_docs, doc_headers in (
        ("customer", "Purchase orders (ME2L)", "<th>PO</th><th>Date</th><th>Items</th><th>Value TND</th><th>Status</th>"),
        ("supplier", "Sales orders (VA05)", "<th>Sales order</th><th>Customer PO</th><th>Date</th><th>Items</th>"
                                            "<th>Confirmed value TND</th><th>Status</th>"),
    ):
        cfg = SYSTEMS[system]
        sections += f"""
        <section>
          <h2>{html.escape(cfg['label'])} <span class="muted">· logical system {cfg['logical_system']}</span></h2>
          <h3>EDI messages</h3>
          <table><tr><th>DOCNUM</th><th>Dir.</th><th>Type</th><th>Sender → Receiver</th><th>Reference</th>
          <th>Status</th><th>Retries</th><th>Last update</th></tr>{_message_rows(data[system]['messages'])}</table>
          <h3>{label_docs}</h3>
          <table class="docs"><tr>{doc_headers}</tr>{_document_rows(data[system]['documents'], system)}</table>
        </section>"""

    legend = "".join(f"<span>{_badge(code)} {html.escape(text)}</span>" for code, text in STATUS_TEXTS.items())

    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>EDI Monitor - ORDERS / ORDRSP</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
  :root {{ --bg:#f5f7fa; --card:#fff; --text:#1f2933; --muted:#7b8794; --line:#e4e7eb;
          --ok:#1f9d55; --error:#d64545; --warn:#c77d02; --info:#2f6fde; --neutral:#7b8794; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; font-family:"Segoe UI",system-ui,sans-serif; background:var(--bg); color:var(--text); }}
  header {{ background:#102a43; color:#fff; padding:22px 32px; }}
  header h1 {{ margin:0; font-size:22px; font-weight:600; }}
  header p {{ margin:6px 0 0; color:#bcccdc; font-size:13px; }}
  main {{ padding:24px 32px 48px; max-width:1400px; margin:auto; }}
  .kpis {{ display:grid; grid-template-columns:repeat(6,1fr); gap:14px; margin-bottom:22px; }}
  .kpi {{ background:var(--card); border-radius:10px; padding:16px; border-top:4px solid var(--text);
          box-shadow:0 1px 3px rgba(0,0,0,.06); }}
  .kpi .value {{ font-size:30px; font-weight:700; }} .kpi .label {{ color:var(--muted); font-size:13px; }}
  .kpi.ok {{ border-color:var(--ok); }} .kpi.error {{ border-color:var(--error); }} .kpi.warn {{ border-color:var(--warn); }}
  .kpi.info {{ border-color:var(--info); }} .kpi.neutral {{ border-color:var(--neutral); }}
  section {{ background:var(--card); border-radius:10px; padding:20px 24px; margin-bottom:22px;
             box-shadow:0 1px 3px rgba(0,0,0,.06); }}
  h2 {{ margin:0 0 6px; font-size:18px; }} h3 {{ font-size:14px; margin:20px 0 8px; color:#334e68; }}
  h4 {{ margin:14px 0 6px; font-size:13px; }}
  table {{ width:100%; border-collapse:collapse; font-size:13px; }}
  th {{ text-align:left; color:var(--muted); font-weight:600; border-bottom:2px solid var(--line); padding:8px; }}
  td {{ border-bottom:1px solid var(--line); padding:8px; vertical-align:top; }}
  tr.details td {{ padding:0 8px 6px; border-bottom:1px solid var(--line); }}
  tr.row-error td:first-child {{ border-left:3px solid var(--error); }}
  details summary {{ cursor:pointer; color:var(--info); font-size:12px; padding:4px 0; }}
  .badge {{ display:inline-block; padding:2px 9px; border-radius:20px; font-size:12px; font-weight:600; color:#fff; }}
  .badge.ok {{ background:var(--ok); }} .badge.error {{ background:var(--error); }} .badge.warn {{ background:var(--warn); }}
  .badge.info {{ background:var(--info); }} .badge.neutral {{ background:var(--neutral); }}
  .muted {{ color:var(--muted); font-weight:400; }} .num {{ text-align:right; }}
  code {{ font-family:Consolas,monospace; font-size:12px; }}
  pre {{ background:#0f1720; color:#d9e2ec; padding:14px; border-radius:8px; overflow:auto; max-height:340px; font-size:12px; }}
  ul.history {{ list-style:none; padding:0; margin:0; }} ul.history li {{ padding:3px 0; }}
  table.inner th, table.inner td {{ padding:5px 8px; }}
  .legend {{ display:flex; flex-wrap:wrap; gap:14px; font-size:12px; color:var(--muted); }}
  footer {{ color:var(--muted); font-size:12px; text-align:center; }}
</style></head>
<body>
<header>
  <h1>EDI Monitor · Intercompany ORDERS / ORDRSP</h1>
  <p>MECATECH Industries (ERP A · SAP MM logic) ⇄ INDUSPARTS Distribution (ERP B · SAP SD logic) ·
     generated {datetime.now():%Y-%m-%d %H:%M:%S} · educational simulation inspired by SAP WE02</p>
</header>
<main>
  <div class="kpis">{_kpis(all_messages)}</div>
  {sections}
  <section><h3 style="margin-top:0">Status legend (inspired by SAP IDoc statuses)</h3><div class="legend">{legend}</div></section>
  <footer>Educational simulation — not a real SAP system. Messages are XML files inspired by the ORDERS05 basic type.</footer>
</main></body></html>"""

    REPORT_FILE.parent.mkdir(exist_ok=True)
    REPORT_FILE.write_text(page, encoding="utf-8")
    if open_browser:
        webbrowser.open(REPORT_FILE.as_uri())
    return REPORT_FILE


if __name__ == "__main__":
    print(f"Monitor written to: {generate_monitor()}")
