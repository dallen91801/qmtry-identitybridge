import time
from pathlib import Path

import pandas as pd
import streamlit as st

# ---------------------------------------------------------------------
# App Config
# ---------------------------------------------------------------------
st.set_page_config(
    page_title="QMTRY IdentityBridge™",
    page_icon="⭐",
    layout="wide",
    initial_sidebar_state="collapsed",
)


# ---------------------------------------------------------------------
# Session State
# ---------------------------------------------------------------------
def initialize_state() -> None:
    if "current_job" not in st.session_state:
        st.session_state.current_job = {
            "file_name": None,
            "file_path": None,
            "raw_df": None,
            "profile_report": None,
            "field_mapping": {},
            "run_complete": False,
            "results": None,
            "qa_summary": None,
        }
    if "page" not in st.session_state:
        st.session_state.page = "page_1_upload"


initialize_state()


# ---------------------------------------------------------------------
# Placeholder backend functions (replace with real IdentityPipeline later)
# ---------------------------------------------------------------------
def _safe_missing(df: pd.DataFrame, col: str):
    return int(df[col].isna().sum()) if col in df.columns else None


def _safe_dupes(df: pd.DataFrame, col: str):
    return int(df[col].duplicated().sum()) if col in df.columns else None


def _safe_top_values(df: pd.DataFrame, col: str, n: int = 5):
    if col not in df.columns:
        return {}
    return df[col].value_counts().head(n).to_dict()


def run_profiler(df: pd.DataFrame) -> dict:
    """Simulated profiler; later you can call identitybridge.profiling.profile_dataset."""
    time.sleep(1.5)
    return {
        "total_records": len(df),
        "missing_dob": _safe_missing(df, "DOB"),
        "missing_ssn": _safe_missing(df, "SSN"),
        "duplicate_mrns": _safe_dupes(df, "MRN"),
        "common_last_names": _safe_top_values(df, "LastName"),
    }


def run_full_pipeline(df: pd.DataFrame, mapping: dict) -> tuple[pd.DataFrame, dict]:
    """
    Simulated full pipeline; later replace with IdentityPipeline(input_path,...).run().

    For now this just:
    - Adds confidence labels
    - Adds composite scores
    - Produces a simple QA summary
    """
    time.sleep(3)

    results_df = df.copy()
    n = len(results_df)

    # Confidence labels
    results_df["confidence"] = "HIGH"
    if n >= 2:
        results_df.iloc[1:min(4, n), results_df.columns.get_loc("confidence")] = "MEDIUM"
    if n >= 5:
        results_df.iloc[4, results_df.columns.get_loc("confidence")] = "LOW (ERROR)"

    # Composite scores
    base_scores = [98, 91, 89, 90, 45][:n]
    pad_scores = [99] * max(0, n - len(base_scores))
    results_df["composite_score"] = base_scores + pad_scores

    # Suggested actions
    results_df["suggested_action"] = "AUTO-MERGE"
    if n >= 2:
        results_df.iloc[1:min(4, n), results_df.columns.get_loc("suggested_action")] = "REVIEW"
    if n >= 5:
        results_df.iloc[4, results_df.columns.get_loc("suggested_action")] = "REJECT"

    summary = {
        "total_processed": int(n),
        "auto_merged_high": int((results_df["confidence"] == "HIGH").sum()),
        "needs_review_medium": int((results_df["confidence"] == "MEDIUM").sum()),
        "errors_low": int((results_df["confidence"] == "LOW (ERROR)").sum()),
    }

    return results_df, summary


@st.cache_data
def generate_flat_file(data: pd.DataFrame) -> str:
    """Simulate Epic identity flat-file generation."""
    time.sleep(1)
    return data.to_csv(index=False, sep="|")


@st.cache_data
def generate_hl7(data: pd.DataFrame) -> str:
    """Simulate HL7 batch file generation."""
    time.sleep(1)
    return "MSH|^~\\&|QMTRY_BRIDGE|...PID|...NK1|...\nMSH|^~\\&|QMTRY_BRIDGE|...PID|...NK1|..."


@st.cache_data
def generate_fhir(data: pd.DataFrame) -> str:
    """Simulate FHIR Bundle generation."""
    time.sleep(1)
    return '{"resourceType": "Bundle", "type": "transaction", "entry": [...]}'

# ---------------------------------------------------------------------
# PAGE 1 – Upload & Profile
# ---------------------------------------------------------------------
def page_1_upload() -> None:
    st.title("Step 1: Upload & Profile")
    st.markdown(
        "Upload your legacy patient file (CSV, XLSX). "
        "IdentityBridge will auto-profile data quality issues *before* conversion."
    )

    uploaded_file = st.file_uploader("Upload Legacy Patient Data", type=["csv", "xlsx"])

    if uploaded_file is None:
        return

    job = st.session_state.current_job
    job["file_name"] = uploaded_file.name

    staging_path = Path("/tmp") / uploaded_file.name
    job["file_path"] = str(staging_path)

    try:
        if uploaded_file.name.lower().endswith(".csv"):
            raw_df = pd.read_csv(uploaded_file, nrows=1000)
        else:
            raw_df = pd.read_excel(uploaded_file, nrows=1000)

        job["raw_df"] = raw_df

        st.success(
            f"File `{uploaded_file.name}` uploaded and staged. "
            "Loaded first 1,000 rows for preview and profiling."
        )

        with st.spinner("🚀 Analyzing file with Sparky (GPU Profiler)..."):
            profile_report = run_profiler(raw_df)
            job["profile_report"] = profile_report

        st.subheader("Data Quality Profile")
        rep = job["profile_report"]
        cols = st.columns(4)
        cols[0].metric("Total Records", rep["total_records"])
        cols[1].metric("Missing DOBs", rep["missing_dob"] or "N/A")
        cols[2].metric("Missing SSNs", rep["missing_ssn"] or "N/A")
        cols[3].metric("Duplicate MRNs", rep["duplicate_mrns"] or "N/A")

        st.subheader("Data Preview")
        st.dataframe(raw_df.head(10), use_container_width=True)

        if st.button("Next: Configure Mapping →", type="primary"):
            st.session_state.current_job = job
            st.session_state.page = "page_2_configure_mapping"
            st.rerun()

    except Exception as exc:
        st.error(f"Failed to read file: {exc}")
        initialize_state()


# ---------------------------------------------------------------------
# PAGE 2 – Mapping Configuration
# ---------------------------------------------------------------------
def page_2_configure_mapping() -> None:
    st.title("Step 2: Configure Field Mapping")
    st.markdown("Map your source columns to the required Epic Identity fields.")

    job = st.session_state.current_job
    if job.get("raw_df") is None:
        st.warning("Please upload a file on Step 1 first.")
        if st.button("← Back to Upload"):
            st.session_state.page = "page_1_upload"
            st.rerun()
        return

    st.subheader("Field Mapping")
    st.markdown(f"**Source File:** `{job['file_name']}`")

    df = job["raw_df"]
    source_columns = list(df.columns)
    source_options = [None] + source_columns

    # Keep names aligned with epic_mapping.yaml
    epic_fields = [
        "PAT_NAME_LAST",
        "PAT_NAME_FIRST",
        "PAT_BIRTH_DATE",
        "PAT_SEX",
        "PAT_MRN_ID",
        "PAT_SSN",
        "PAT_ADDRESS1",
        "PAT_CITY",
        "PAT_STATE",
        "PAT_ZIP",
        "PAT_PHONE_HOME",
    ]

    mapping: dict[str, str | None] = {}
    cols = st.columns(3)

    for i, field in enumerate(epic_fields):
        auto_guess = next(
            (
                col
                for col in source_columns
                if field.lower().replace("_", "") in col.lower().replace("_", "")
                or col.lower().replace("_", "") in field.lower().replace("_", "")
            ),
            None,
        )
        guess_index = source_options.index(auto_guess) if auto_guess in source_options else 0

        with cols[i % 3]:
            mapping[field] = st.selectbox(
                field,
                options=source_options,
                index=guess_index,
                key=f"map_{field}",
            )

    job["field_mapping"] = mapping
    st.session_state.current_job = job

    st.divider()

    st.subheader("Validation")
    mandatory_fields = ["PAT_NAME_LAST", "PAT_NAME_FIRST", "PAT_BIRTH_DATE"]
    missing_maps = [f for f in mandatory_fields if not mapping.get(f)]

    if missing_maps:
        st.error(
            "Mapping incomplete. Please map all mandatory fields: "
            + ", ".join(missing_maps)
        )
    else:
        st.success("All mandatory fields are mapped.")
        if st.button("Next: Run Matching & Review →", type="primary"):
            st.session_state.page = "page_3_run_and_review"
            st.rerun()

    if st.button("← Back to Upload"):
        st.session_state.page = "page_1_upload"
        st.rerun()


# ---------------------------------------------------------------------
# PAGE 3 – Run Pipeline & Review
# ---------------------------------------------------------------------
def page_3_run_and_review() -> None:
    st.title("Step 3: Run Matching & Review")
    st.markdown(
        "Run the full identity pipeline. High-confidence matches are auto-merged; "
        "medium-confidence records appear below for manual review."
    )

    job = st.session_state.current_job
    if not job.get("field_mapping"):
        st.warning("Please configure mapping on Step 2 first.")
        if st.button("← Back to Mapping"):
            st.session_state.page = "page_2_configure_mapping"
            st.rerun()
        return

    if not job.get("run_complete"):
        if st.button("🚀 Start Full Identity Pipeline", type="primary"):
            with st.spinner("Running pipeline... (GPU/CPU intensive)"):
                results, summary = run_full_pipeline(job["raw_df"], job["field_mapping"])
                job["results"] = results
                job["qa_summary"] = summary
                job["run_complete"] = True
                st.session_state.current_job = job
                st.rerun()

    if not job.get("run_complete"):
        return

    st.success("Pipeline run complete!")

    results_df: pd.DataFrame = job["results"]
    review_df = results_df[results_df["confidence"] == "MEDIUM"].copy()

    if len(review_df) > 0:
        st.subheader("Needs Review (Medium Confidence)")
        st.markdown(
            "The system could not auto-merge these records. "
            "Review and tag each as approved or rejected."
        )

        if "user_decision" not in review_df.columns:
            review_df["user_decision"] = "PENDING"

        edited_df = st.data_editor(
            review_df,
            column_config={
                "user_decision": st.column_config.SelectboxColumn(
                    "Your Decision",
                    options=["PENDING", "APPROVE MERGE", "REJECT (NEW EID)"],
                    required=True,
                )
            },
            use_container_width=True,
            num_rows="dynamic",
        )

        if st.button("Save Reviews & Proceed →", type="primary"):
            job["results"].loc[edited_df.index, "user_decision"] = edited_df["user_decision"]
            st.session_state.current_job = job
            st.success("Review decisions saved.")
            st.session_state.page = "page_4_summary_and_qa"
            st.rerun()
    else:
        st.info("No medium-confidence records found for review.")
        if st.button("Next: View Summary →", type="primary"):
            st.session_state.page = "page_4_summary_and_qa"
            st.rerun()

    if st.button("← Back to Mapping"):
        st.session_state.page = "page_2_configure_mapping"
        st.rerun()


# ---------------------------------------------------------------------
# PAGE 4 – Summary & QA
# ---------------------------------------------------------------------
def page_4_summary_and_qa() -> None:
    st.title("Step 4: Conversion Summary & QA")
    st.markdown("Review the final run summary and QA snapshots before exporting.")

    job = st.session_state.current_job
    if not job.get("run_complete"):
        st.warning("Please run the pipeline on Step 3 first.")
        if st.button("← Back to Run & Review"):
            st.session_state.page = "page_3_run_and_review"
            st.rerun()
        return

    summary = job["qa_summary"]

    st.subheader("Run Summary")
    cols = st.columns(4)
    cols[0].metric("Total Processed", summary["total_processed"])
    cols[1].metric("Auto-Merged (High)", summary["auto_merged_high"])
    cols[2].metric("Needs Review (Medium)", summary["needs_review_medium"])
    cols[3].metric("Errors / Rejects (Low)", summary["errors_low"], delta_color="inverse")

    st.subheader("QA Reports")
    tab1, tab2, tab3 = st.tabs(["✅ Final Merged Data", "⚠️ Errors & Rejects", "📊 Distributions"])

    with tab1:
        st.markdown("Final cleaned and merged records (excluding hard errors).")
        st.dataframe(
            job["results"][job["results"]["confidence"] != "LOW (ERROR)"].head(50),
            use_container_width=True,
        )

    with tab2:
        st.markdown("Records that failed validation or scored too low to be matched.")
        st.dataframe(
            job["results"][job["results"]["confidence"] == "LOW (ERROR)"],
            use_container_width=True,
        )

    with tab3:
        st.markdown("Sanity check on post-conversion confidence distribution.")
        st.bar_chart(job["results"]["confidence"].value_counts())

    st.divider()

    if st.button("Next: Export to Epic →", type="primary"):
        st.session_state.page = "page_5_export"
        st.rerun()

    if st.button("← Back to Review"):
        st.session_state.page = "page_3_run_and_review"
        st.rerun()


# ---------------------------------------------------------------------
# PAGE 5 – Export
# ---------------------------------------------------------------------
def page_5_export() -> None:
    st.title("Step 5: Export to Epic")
    st.markdown("Generate final artifacts for loading into your Epic environment.")

    job = st.session_state.current_job
    if not job.get("run_complete"):
        st.warning("Please run the pipeline on Step 3 first.")
        if st.button("← Back to Run & Review"):
            st.session_state.page = "page_3_run_and_review"
            st.rerun()
        return

    st.subheader("Export Options")
    export_format = st.selectbox(
        "Select Export Format",
        ("Epic Identity Flat File", "HL7 ADT A28/A31 Batch", "FHIR Patient Bundles"),
    )

    st.divider()

    if export_format == "Epic Identity Flat File":
        st.info("Generates a pipe-delimited .txt file for Epic identity import.")
        txt_data = generate_flat_file(job["results"])
        st.download_button(
            label="Download Epic Identity File (.txt)",
            data=txt_data,
            file_name="epic_identity_load.txt",
            mime="text/plain",
            type="primary",
        )

    elif export_format == "HL7 ADT A28/A31 Batch":
        st.info("Generates a .hl7 file containing ADT messages (A28/A31) per record.")
        hl7_data = generate_hl7(job["results"])
        st.download_button(
            label="Download HL7 Batch File (.hl7)",
            data=hl7_data,
            file_name="epic_adt_batch.hl7",
            mime="application/edi-hl7",
            type="primary",
        )

    elif export_format == "FHIR Patient Bundles":
        st.info("Generates a JSON FHIR Bundle of Patient resources.")
        fhir_bundle = generate_fhir(job["results"])
        st.download_button(
            label="Download FHIR Bundle (.json)",
            data=fhir_bundle,
            file_name="epic_fhir_bundle.json",
            mime="application/json",
            type="primary",
        )

    st.divider()

    st.subheader("Direct Interface (Simulated)")
    st.text_input("SFTP Endpoint", "sftp.epic-interface-engine.myhospital.org")
    st.text_input("SFTP Username", "qmtry_bridge_svc")
    st.text_input("SFTP Password", type="password")
    if st.button("SFTP to Epic Interface"):
        with st.spinner("Connecting and transferring..."):
            time.sleep(2)
            st.success("File successfully transferred to Epic inbound directory (simulated).")

    if st.button("← Back to Summary"):
        st.session_state.page = "page_4_summary_and_qa"
        st.rerun()


# ---------------------------------------------------------------------
# Main router
# ---------------------------------------------------------------------
if __name__ == "__main__":
    page = st.session_state.get("page", "page_1_upload")

    if page == "page_1_upload":
        page_1_upload()
    elif page == "page_2_configure_mapping":
        page_2_configure_mapping()
    elif page == "page_3_run_and_review":
        page_3_run_and_review()
    elif page == "page_4_summary_and_qa":
        page_4_summary_and_qa()
    elif page == "page_5_export":
        page_5_export()
