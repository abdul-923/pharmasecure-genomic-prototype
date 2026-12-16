
import streamlit as st
from pathlib import Path
import sys
import tempfile
import json
import pandas as pd

# --------------------------------
# Project configuration
# --------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.storage import upload_genomic_file
from src.auth import authenticate_user
from src.validation import validate_fastq
from src.pseudonymization import pseudonymize_fastq
from src.audit import (
    log_event,
    verify_audit_log,
    record_security_alert,
    load_security_alerts,
    verify_alert_log
)

# --------------------------------
# Audit log configuration
# --------------------------------

AUDIT_FILE = PROJECT_ROOT / "logs" / "audit.log"


def load_audit_events():
    events = []

    if not AUDIT_FILE.exists():
        return events

    with AUDIT_FILE.open("r", encoding="utf-8") as file:
        for line in file:
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                continue

    return events


def read_audit_line(line_number):
    """Return one line of the audit log as a record (or raw text)."""

    if not AUDIT_FILE.exists():
        return None

    with AUDIT_FILE.open("r", encoding="utf-8") as file:
        for current, line in enumerate(file, start=1):
            if current == line_number:
                try:
                    return json.loads(line)
                except json.JSONDecodeError:
                    return line.strip()

    return None


# --------------------------------
# Streamlit configuration
# --------------------------------

st.set_page_config(
    page_title="PharmaSecure Genomic Prototype",
    layout="wide"
)

# --------------------------------
# Visual style (look only)
# --------------------------------

st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

    html, body, [class*="css"], .stMarkdown, .stButton button,
    .stTextInput input, .stSelectbox, .stDataFrame {
        font-family: 'Inter', system-ui, sans-serif;
    }

    .block-container {
        max-width: 1200px;
        padding-top: 2.2rem;
        padding-bottom: 3rem;
    }

    h1 { font-size: 1.5rem !important; font-weight: 700 !important; margin-bottom: 0 !important; }
    h2 { font-size: 1.15rem !important; font-weight: 600 !important; }
    h3 { font-size: 1rem !important; font-weight: 600 !important; }

    .ps-sub { color: #52525B; font-size: 0.9rem; margin-top: 0.15rem; }

    .ps-badge {
        display: inline-block;
        padding: 4px 12px;
        border-radius: 999px;
        background: #CCFBF1;
        color: #115E59;
        font-size: 0.8rem;
        font-weight: 600;
    }

    .ps-row {
        display: flex;
        justify-content: space-between;
        gap: 12px;
        padding: 8px 0;
        border-bottom: 1px solid #F4F4F5;
        font-size: 0.9rem;
    }
    .ps-row span:first-child { color: #52525B; }
    .ps-row span:last-child { font-weight: 600; }

    .stButton button, .stDownloadButton button {
        border-radius: 8px;
        font-weight: 600;
    }

    footer { visibility: hidden; }
    </style>
    """,
    unsafe_allow_html=True
)


def result_row(label, value):
    """One line of the result list: label on the left, value on the right."""
    st.markdown(
        f'<div class="ps-row"><span>{label}</span><span>{value}</span></div>',
        unsafe_allow_html=True
    )


# --------------------------------
# Authentication session
# --------------------------------

if "authenticated_user" not in st.session_state:
    st.session_state.authenticated_user = None


# --------------------------------
# Login
# --------------------------------

if st.session_state.authenticated_user is None:

    left, middle, right = st.columns([1, 1.2, 1])

    with middle:

        st.markdown("# PharmaSecure")

        st.markdown(
            '<div class="ps-sub">Genomic data security and precision medicine</div>',
            unsafe_allow_html=True
        )

        st.write("")

        with st.form("login_form"):

            st.markdown("### Sign in")

            username = st.text_input("Username")

            password = st.text_input(
                "Password",
                type="password"
            )

            login_button = st.form_submit_button(
                "Sign in",
                type="primary",
                use_container_width=True
            )

        if login_button:

            user = authenticate_user(username, password)

            if user is not None:

                log_event(
                    event="LOGIN",
                    username=user["username"],
                    status="SUCCESS"
                )

                st.session_state.authenticated_user = user

                st.success("Authentication successful.")

                st.rerun()

            else:

                log_event(
                    event="LOGIN",
                    username=username or "unknown",
                    status="FAILED"
                )

                st.error("Invalid username or password.")

    st.stop()


# --------------------------------
# Authenticated dashboard: header
# --------------------------------

user = st.session_state.authenticated_user

header_left, header_right = st.columns([5, 1])

with header_left:

    st.markdown("# PharmaSecure")

    st.markdown(
        f'<div class="ps-sub">Signed in as <b>{user["username"]}</b> '
        f'· Role: {user["role"]}</div>',
        unsafe_allow_html=True
    )

with header_right:

    st.write("")

    if st.button("Sign out", use_container_width=True):

        log_event(
            event="LOGOUT",
            username=user["username"],
            status="SUCCESS"
        )

        st.session_state.authenticated_user = None

        st.rerun()

st.write("")

upload_tab, audit_tab = st.tabs(["Upload", "Audit log"])


# --------------------------------
# TAB 1: Genomic file upload
# --------------------------------

with upload_tab:

    st.markdown("## Upload a genomic sequencing file")

    # --------------------------------
    # Upload authorization
    # --------------------------------

    if user["role"] == "researcher":

        st.caption("Upload permission granted · synthetic data only")

        uploaded_file = st.file_uploader(
            "Select a synthetic FASTQ or BAM file",
            type=["fastq", "fq", "bam"]
        )

        if uploaded_file is not None:

            st.markdown(
                f'<div class="ps-sub">Selected file: <b>{uploaded_file.name}</b> '
                f'· File size: {uploaded_file.size:,} bytes</div>',
                unsafe_allow_html=True
            )

            st.write("")

            if st.button(
                "Validate, Protect and Upload",
                type="primary"
            ):

                validation_passed = False
                pseudonymization_passed = False

                # --------------------------------
                # Permanent pseudonymized output
                # --------------------------------

                output_dir = (
                    PROJECT_ROOT
                    / "data"
                    / "pseudonymized"
                )

                output_dir.mkdir(
                    parents=True,
                    exist_ok=True
                )

                original_name = Path(uploaded_file.name)

                pseudonymized_filename = (
                    f"{original_name.stem}_pseudonymized.fastq"
                )

                pseudonymized_path = (
                    output_dir / pseudonymized_filename
                )

                # --------------------------------
                # Temporary original file
                # --------------------------------

                with tempfile.TemporaryDirectory() as temp_dir:

                    original_path = (
                        Path(temp_dir)
                        / Path(uploaded_file.name).name
                    )

                    original_path.write_bytes(
                        uploaded_file.getvalue()
                    )

                    st.markdown("### Security processing")

                    # --------------------------------
                    # FASTQ validation
                    # --------------------------------

                    if uploaded_file.name.lower().endswith(
                        (".fastq", ".fq")
                    ):

                        try:

                            validation_result = validate_fastq(
                                original_path
                            )

                            validation_passed = (
                                validation_result.get("valid", False)
                            )

                            if validation_passed:

                                st.success(
                                    "FASTQ validation completed"
                                )

                                log_event(
                                    event="FASTQ_VALIDATION",
                                    username=user["username"],
                                    status="SUCCESS",
                                    details={
                                        "records": validation_result.get(
                                            "records", 0
                                        )
                                    }
                                )

                            else:

                                st.error(
                                    "FASTQ validation failed. "
                                    "Upload rejected."
                                )

                                log_event(
                                    event="FASTQ_VALIDATION",
                                    username=user["username"],
                                    status="FAILED"
                                )

                            with st.expander("FASTQ validation details"):
                                st.json(validation_result)

                        except Exception as error:

                            st.error(
                                f"FASTQ validation failed: {error}"
                            )

                            log_event(
                                event="FASTQ_VALIDATION",
                                username=user["username"],
                                status="FAILED",
                                details={
                                    "error": str(error)
                                }
                            )

                        # --------------------------------
                        # Pseudonymization
                        # --------------------------------

                        if validation_passed:

                            try:

                                pseudonymization_result = (
                                    pseudonymize_fastq(
                                        original_path,
                                        pseudonymized_path
                                    )
                                )

                                pseudonymization_passed = (
                                    pseudonymization_result.get(
                                        "success", False
                                    )
                                )

                                if pseudonymization_passed:

                                    st.success(
                                        "FASTQ identifier pseudonymization "
                                        "completed · Records pseudonymized: "
                                        f"{pseudonymization_result['records_processed']}"
                                    )

                                    log_event(
                                        event="PSEUDONYMIZATION",
                                        username=user["username"],
                                        status="SUCCESS",
                                        details={
                                            "records_processed":
                                                pseudonymization_result[
                                                    "records_processed"
                                                ]
                                        }
                                    )

                                else:

                                    st.error(
                                        "Pseudonymization failed."
                                    )

                                    log_event(
                                        event="PSEUDONYMIZATION",
                                        username=user["username"],
                                        status="FAILED"
                                    )

                            except Exception as error:

                                st.error(
                                    f"Pseudonymization failed: {error}"
                                )

                                log_event(
                                    event="PSEUDONYMIZATION",
                                    username=user["username"],
                                    status="FAILED",
                                    details={
                                        "error": str(error)
                                    }
                                )

                    else:

                        st.warning(
                            "BAM upload is not supported by the "
                            "current pseudonymization pipeline. "
                            "Please use a FASTQ file."
                        )

                        log_event(
                            event="UNSUPPORTED_FILE_TYPE",
                            username=user["username"],
                            status="REJECTED",
                            details={
                                "file_type": "BAM"
                            }
                        )

                    # --------------------------------
                    # AWS secure upload
                    # --------------------------------

                    if (
                        validation_passed
                        and pseudonymization_passed
                    ):

                        try:

                            with st.spinner(
                                "Uploading pseudonymized data "
                                "and verifying AWS security..."
                            ):

                                result = upload_genomic_file(
                                    pseudonymized_path
                                )

                            st.success(
                                "Pseudonymized file uploaded "
                                "and AWS verification completed."
                            )

                            log_event(
                                event="AWS_UPLOAD",
                                username=user["username"],
                                status="SUCCESS",
                                details={
                                    "bucket": result.get("bucket"),
                                    "object_key": result.get("object_key"),
                                    "integrity_status": result.get(
                                        "integrity_status"
                                    ),
                                    "encryption": result.get(
                                        "encryption"
                                    ),
                                    "object_lock": result.get(
                                        "object_lock"
                                    )
                                }
                            )

                            # --------------------------------
                            # Result summary
                            # --------------------------------

                            with st.container(border=True):

                                title_col, badge_col = st.columns([3, 1])

                                with title_col:
                                    st.markdown("### Security verification checklist")

                                with badge_col:
                                    st.markdown(
                                        '<div style="text-align:right">'
                                        '<span class="ps-badge">All checks passed</span></div>',
                                        unsafe_allow_html=True
                                    )

                                col_a, col_b = st.columns(2, gap="large")

                                with col_a:
                                    result_row("Researcher authentication", "Passed")
                                    result_row("Role-based upload authorization", "Passed")
                                    result_row("FASTQ validation", "Passed")
                                    result_row("FASTQ identifier pseudonymization", "Passed")

                                with col_b:
                                    result_row("AWS S3 upload", "Passed")
                                    result_row(
                                        "KMS metadata verification",
                                        result.get("encryption", "Not reported")
                                    )
                                    result_row(
                                        "Object Lock verification",
                                        result.get("object_lock", "Not reported")
                                    )
                                    result_row(
                                        "SHA-256 verification",
                                        result.get("hashes_match", "Not reported")
                                    )

                            st.markdown("### AWS security verification")

                            st.json(result)

                        except Exception as error:

                            st.error(
                                f"Upload or verification failed: {error}"
                            )

                            log_event(
                                event="AWS_UPLOAD",
                                username=user["username"],
                                status="FAILED",
                                details={
                                    "error": str(error)
                                }
                            )

                    elif not validation_passed:

                        st.error(
                            "Upload cancelled because FASTQ "
                            "validation failed."
                        )

                    elif not pseudonymization_passed:

                        st.error(
                            "Upload cancelled because "
                            "pseudonymization failed."
                        )

    elif user["role"] != "admin":

        log_event(
            event="UNAUTHORIZED_UPLOAD_ATTEMPT",
            username=user["username"],
            status="DENIED",
            details={
                "role": user["role"]
            }
        )

        st.error(
            "Access denied. Your account does not "
            "have permission to upload genomic data."
        )

    else:

        st.info("Administrators can review the audit log but do not upload genomic data.")


# --------------------------------
# TAB 2: Audit Log Viewer
# --------------------------------

with audit_tab:

    if user["role"] in ["admin", "researcher"]:

        title_col, verify_col, refresh_col = st.columns([4, 1.6, 1.2])

        with title_col:
            st.markdown("## Audit log")
            st.caption("Review security events recorded by PharmaSecure.")

        with verify_col:
            st.write("")
            verify_clicked = st.button(
                "Verify Audit Log Integrity",
                type="primary",
                use_container_width=True
            )

        with refresh_col:
            st.write("")
            if st.button("Refresh Audit Logs", use_container_width=True):
                st.rerun()

        # --------------------------------
        # Audit Log Integrity Verification
        # --------------------------------

        if verify_clicked:

            integrity_result = verify_audit_log()

            if integrity_result["valid"]:

                st.success(
                    "Real audit log is intact: "
                    f"{integrity_result['message']} "
                    f"Records checked: {integrity_result['records_checked']}"
                )

            else:

                st.error(integrity_result["message"])

                # Permanent record: stays even if the words are restored later.
                record_security_alert(user["username"], integrity_result)

                problems = integrity_result.get("problems", [])

                tampered_rows = []

                for item in problems:

                    record = read_audit_line(item["line"])

                    row = {
                        "line": item["line"],
                        "problem": item["problem"]
                    }

                    if isinstance(record, dict):
                        row.update(record)
                    elif record:
                        row["raw_text"] = record

                    tampered_rows.append(row)

                if tampered_rows:

                    st.markdown("**Tampered records:**")

                    st.dataframe(
                        pd.DataFrame(tampered_rows),
                        use_container_width=True,
                        hide_index=True
                    )

                st.caption(
                    f"Records checked: {integrity_result['records_checked']}"
                )

        # --------------------------------
        # Security alerts (permanent history of detected tampering)
        # --------------------------------

        st.write("")

        with st.container(border=True):

            st.markdown("### Security alerts")

            st.caption(
                "Every failed integrity check is recorded permanently in a "
                "separate log. Alerts stay even if the records are restored later."
            )

            security_alerts = load_security_alerts()

            if not security_alerts:

                st.success("No tampering has been detected so far.")

            else:

                latest_alert = security_alerts[-1]

                st.warning(
                    f"Tampering has been detected {len(security_alerts)} time(s). "
                    f"Latest: {latest_alert['timestamp']} · "
                    f"line(s) {latest_alert['tampered_lines']} · "
                    f"checked by {latest_alert['username']}"
                )

                alerts_df = pd.DataFrame(list(reversed(security_alerts)))

                st.dataframe(
                    alerts_df,
                    use_container_width=True,
                    hide_index=True
                )

                alert_log_check = verify_alert_log()

                if alert_log_check["valid"]:
                    st.caption(
                        "Alert log integrity verified · "
                        f"{alert_log_check['records_checked']} alert(s) checked"
                    )
                else:
                    st.error(
                        "The security alert log itself has been changed: "
                        f"{alert_log_check['message']}"
                    )

        st.write("")

        # --------------------------------
        # Load Audit Events
        # --------------------------------

        audit_events = load_audit_events()

        if not audit_events:

            st.info("No audit events have been recorded yet.")

        else:

            # Newest events first
            audit_events.reverse()

            audit_df = pd.DataFrame(audit_events)

            # --------------------------------
            # Filters
            # --------------------------------

            event_types = sorted(
                audit_df["event"].dropna().unique().tolist()
            )

            statuses = sorted(
                audit_df["status"].dropna().unique().tolist()
            )

            filter_event_col, filter_status_col = st.columns(2)

            with filter_event_col:
                selected_event = st.selectbox(
                    "Filter by event",
                    ["All Events"] + event_types
                )

            with filter_status_col:
                selected_status = st.selectbox(
                    "Filter by status",
                    ["All Statuses"] + statuses
                )

            filtered_df = audit_df.copy()

            if selected_event != "All Events":

                filtered_df = filtered_df[
                    filtered_df["event"] == selected_event
                ]

            if selected_status != "All Statuses":

                filtered_df = filtered_df[
                    filtered_df["status"] == selected_status
                ]

            # --------------------------------
            # Display audit events (all columns, full hashes)
            # --------------------------------

            st.caption(
                f"Audit events displayed: {len(filtered_df)}"
            )

            st.dataframe(
                filtered_df,
                use_container_width=True,
                hide_index=True
            )

            # --------------------------------
            # Download audit logs
            # --------------------------------

            audit_json = json.dumps(
                filtered_df.to_dict(orient="records"),
                indent=2
            )

            st.download_button(
                label="Download displayed audit logs",
                data=audit_json,
                file_name="pharmasecure_audit_logs.json",
                mime="application/json"
            )


# --------------------------------
# Footer
# --------------------------------

st.divider()

st.caption(
    "PharmaSecure Educational Prototype | "
    "Synthetic data only | "
    "Not intended for real patient information"
)

