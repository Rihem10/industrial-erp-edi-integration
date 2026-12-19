"""
error_management.py — EDI message monitoring: numbering, statuses, errors.

Business role: simulates the SAP IDoc monitoring layer.
    - DOCNUM assignment                       (SAP: IDoc number)
    - message header record                   (SAP: table EDIDC)
    - status history                          (SAP: table EDIDS, transaction WE02)

    - error details                           (SAP: status record texts)
    - moving message files between the simulated ports

    - duplicate detection                     (rule RG-02)

Reprocessing (SAP: BD87) is in edi_transport.reprocess_message(), because it
must call the inbound function of the right ERP.

All functions receive an open connection, so they run inside the caller's
transaction: if the business step fails, the status change is rolled back too.
"""

import shutil
from pathlib import Path

from config import STATUS_TEXTS

DOCNUM_LENGTH = 16          # SAP DOCNUM is 16 digits long


def next_docnum(connection, prefix: str) -> str:
    """
    Return the next free DOCNUM of a system, e.g. "1000000000000001".

    :param prefix: "1" for ERP A, "2" for ERP B (each system numbers its own messages)
    """
    row = connection.execute(
        "SELECT MAX(CAST(docnum AS INTEGER)) AS last_docnum FROM edi_messages WHERE docnum LIKE ?",
        (prefix + "%",),
    ).fetchone()
    if row["last_docnum"] is None:
        return prefix + "1".zfill(DOCNUM_LENGTH - len(prefix))
    return str(row["last_docnum"] + 1)


def set_status(connection, docnum: str, status: str, status_text: str = None) -> None:
    """Change the current status of a message and append it to the history (EDIDS)."""
    if status not in STATUS_TEXTS:
        raise ValueError(f"Unknown status '{status}'")
    text = status_text or STATUS_TEXTS[status]
    connection.execute(
        "UPDATE edi_messages SET current_status = ?, updated_at = datetime('now', 'localtime') "
        "WHERE docnum = ?",
        (status, docnum),
    )
    connection.execute(
        "INSERT INTO message_status_log (docnum, status, status_text) VALUES (?, ?, ?)",
        (docnum, status, text),
    )


def register_message(connection, docnum: str, direction: str, message_type: str,
                     sender: str, receiver: str, reference: str, file_name: str,
                     status: str, external_docnum: str = None) -> None:
    """Create the header record of a message (EDIDC) with its first status."""
    connection.execute(
        "INSERT INTO edi_messages (docnum, external_docnum, direction, message_type, "
        "sender_partner, receiver_partner, reference_number, file_name, current_status) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (docnum, external_docnum, direction, message_type, sender, receiver,
         reference, file_name, status),
    )
    connection.execute(
        "INSERT INTO message_status_log (docnum, status, status_text) VALUES (?, ?, ?)",
        (docnum, status, STATUS_TEXTS[status]),
    )


def get_status_history(connection, docnum: str) -> list:
    """Return the status history of a message, oldest first (like WE02 status records)."""
    rows = connection.execute(
        "SELECT status, status_text, created_at FROM message_status_log "
        "WHERE docnum = ? ORDER BY log_id",
        (docnum,),
    ).fetchall()
    return [dict(row) for row in rows]


def record_error(connection, docnum: str, code: str, description: str,
                 segment: str = None, field: str = None, value: str = None) -> None:
    """Store the detail of one error or warning of a message (code, segment, field, value)."""
    connection.execute(
        "INSERT INTO integration_errors (docnum, error_code, segment, field_name, field_value, description) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (docnum, code, segment, field, None if value is None else str(value), description),
    )


def move_message_file(file_path: Path, target_dir: Path) -> Path:
    """Move a message file to another port folder (inbox -> archive / error...)."""
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / Path(file_path).name
    shutil.move(str(file_path), str(target))
    return target


def list_messages(connection) -> list:
    """Return all messages of a system, newest first (like the WE02 list)."""
    rows = connection.execute(
        "SELECT docnum, external_docnum, direction, message_type, sender_partner, "
        "receiver_partner, reference_number, current_status, retry_count, updated_at "
        "FROM edi_messages ORDER BY docnum"
    ).fetchall()
    return [dict(row) for row in rows]


def get_errors(connection, docnum: str) -> list:
    """Return the errors and warnings recorded for a message."""
    rows = connection.execute(
        "SELECT error_code, segment, field_name, field_value, description, resolved "
        "FROM integration_errors WHERE docnum = ? ORDER BY error_id",
        (docnum,),
    ).fetchall()
    return [dict(row) for row in rows]


def is_duplicate(connection, sender: str, external_docnum: str, current_docnum: str) -> bool:
    """
    Rule RG-02: has this sender already sent a message with this DOCNUM?

    The current message is excluded, so that reprocessing the SAME message
    (same local DOCNUM) is not seen as a duplicate.
    """
    if not external_docnum:
        return False
    row = connection.execute(
        "SELECT 1 FROM edi_messages WHERE direction = 'INBOUND' AND sender_partner = ? "
        "AND external_docnum = ? AND docnum <> ?",
        (sender, external_docnum, current_docnum),
    ).fetchone()
    return row is not None


def record_issues(connection, docnum: str, issues: list) -> str:
    """
    Store a list of issues (validation / mapping) and set the message status.

    :return: the status set: 56 if a partner is unknown, otherwise 51
    """
    status = "56" if any(issue.status == "56" for issue in issues) else "51"
    for issue in issues:
        record_error(connection, docnum, issue.code, issue.description,
                     issue.segment, issue.field, issue.value)
    codes = sorted({issue.code for issue in issues})
    set_status(connection, docnum, status, f"{len(issues)} error(s): {', '.join(codes)}")
    return status


def get_message(connection, docnum: str):
    row = connection.execute("SELECT * FROM edi_messages WHERE docnum = ?", (docnum,)).fetchone()
    return dict(row) if row else None


def resolve_errors(connection, docnum: str) -> None:
    """Mark the open errors of a message as resolved (before a reprocessing)."""
    connection.execute(
        "UPDATE integration_errors SET resolved = 1 WHERE docnum = ? AND resolved = 0", (docnum,)
    )
