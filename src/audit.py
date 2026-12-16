
import json
import hashlib
from pathlib import Path
from datetime import datetime, timezone

PROJECT_ROOT = Path(__file__).resolve().parent.parent
AUDIT_DIR = PROJECT_ROOT / "logs"
AUDIT_FILE = AUDIT_DIR / "audit.log"

# Separate, permanent record of every failed integrity check.
ALERT_FILE = AUDIT_DIR / "security_alerts.log"

# First record starts with this fixed value.
GENESIS_HASH = "0" * 64


def calculate_hash(record):
    """Calculate SHA-256 hash of an audit record."""
    record_data = {
        key: value
        for key, value in record.items()
        if key != "record_hash"
    }

    canonical_json = json.dumps(
        record_data,
        sort_keys=True,
        separators=(",", ":")
    )

    return hashlib.sha256(canonical_json.encode("utf-8")).hexdigest()


def log_event(event, username="system", status="SUCCESS", details=None):
    """Append an audit record linked to the previous record."""

    AUDIT_DIR.mkdir(parents=True, exist_ok=True)

    previous_hash = GENESIS_HASH

    # Link this record to the last record in the file.
    if AUDIT_FILE.exists():
        with AUDIT_FILE.open("r", encoding="utf-8") as file:
            for line in file:
                try:
                    previous_record = json.loads(line)
                    previous_hash = previous_record.get(
                        "record_hash",
                        GENESIS_HASH
                    )
                except json.JSONDecodeError:
                    continue

    audit_record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "username": username,
        "event": event,
        "status": status,
        "details": details or {},
        "previous_hash": previous_hash
    }

    audit_record["record_hash"] = calculate_hash(audit_record)

    with AUDIT_FILE.open("a", encoding="utf-8") as file:
        file.write(json.dumps(audit_record) + "\n")

    return audit_record


def verify_audit_log():
    """Verify the main audit log."""
    return verify_log_file(AUDIT_FILE)


def verify_log_file(log_file):
    """
    Verify every record in a hash-chained log file.

    The whole file is checked, so every tampered record is reported,
    not only the first one.
    """

    log_file = Path(log_file)

    if not log_file.exists():
        return {
            "valid": True,
            "message": "No audit log exists yet.",
            "records_checked": 0,
            "problems": []
        }

    problems = []
    expected_previous_hash = GENESIS_HASH
    records_checked = 0

    with log_file.open("r", encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):

            if not line.strip():
                continue

            records_checked += 1

            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                problems.append({
                    "line": line_number,
                    "problem": "Invalid JSON (record damaged)"
                })
                # The chain cannot be followed through a damaged line.
                expected_previous_hash = None
                continue

            if "record_hash" not in record or "previous_hash" not in record:
                problems.append({
                    "line": line_number,
                    "problem": "Missing hash-chain fields"
                })
                expected_previous_hash = None
                continue

            reasons = []

            # 1. Was this record's content changed?
            if calculate_hash(record) != record["record_hash"]:
                reasons.append("Record content changed")

            # 2. Is this record still linked to the one before it?
            #    (detects deleted, added or reordered records)
            if (
                expected_previous_hash is not None
                and record["previous_hash"] != expected_previous_hash
            ):
                reasons.append("Hash-chain broken (record added, deleted or moved)")

            if reasons:
                problems.append({
                    "line": line_number,
                    "problem": "; ".join(reasons)
                })

            expected_previous_hash = record["record_hash"]

    if not problems:
        return {
            "valid": True,
            "message": "Audit log integrity verified.",
            "records_checked": records_checked,
            "problems": []
        }

    lines = ", ".join(f"line {item['line']}" for item in problems)

    return {
        "valid": False,
        "message": (
            f"Tampering detected in {len(problems)} record(s): {lines}."
        ),
        "records_checked": records_checked,
        "line": problems[0]["line"],
        "problems": problems
    }


# --------------------------------
# Security alerts (permanent record of detected tampering)
# --------------------------------

def record_security_alert(username, integrity_result):
    """
    Permanently record a failed integrity check in a separate log.

    The alert stays even if the attacker later restores the original
    audit records. The alert log is hash-chained like the audit log.
    """

    AUDIT_DIR.mkdir(parents=True, exist_ok=True)

    previous_hash = GENESIS_HASH

    if ALERT_FILE.exists():
        with ALERT_FILE.open("r", encoding="utf-8") as file:
            for line in file:
                try:
                    previous_hash = json.loads(line).get(
                        "record_hash",
                        GENESIS_HASH
                    )
                except json.JSONDecodeError:
                    continue

    problems = integrity_result.get("problems", [])

    alert = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "username": username,
        "event": "INTEGRITY_CHECK_FAILED",
        "status": "ALERT",
        "tampered_lines": ", ".join(str(item["line"]) for item in problems),
        "details": {
            "records_checked": integrity_result.get("records_checked", 0),
            "problems": problems
        },
        "previous_hash": previous_hash
    }

    alert["record_hash"] = calculate_hash(alert)

    with ALERT_FILE.open("a", encoding="utf-8") as file:
        file.write(json.dumps(alert) + "\n")

    return alert


def load_security_alerts():
    """Return all recorded security alerts (oldest first)."""

    alerts = []

    if not ALERT_FILE.exists():
        return alerts

    with ALERT_FILE.open("r", encoding="utf-8") as file:
        for line in file:
            try:
                alerts.append(json.loads(line))
            except json.JSONDecodeError:
                continue

    return alerts


def verify_alert_log():
    """Verify that the security alert log itself was not changed."""
    return verify_log_file(ALERT_FILE)

