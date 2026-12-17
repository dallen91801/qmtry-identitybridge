from pathlib import Path

import pandas as pd

from identitybridge.pipeline import IdentityPipeline, run_identitybridge


# Helper to find the tests/sample_data directory
HERE = Path(__file__).parent
SAMPLE_DATA = HERE / "sample_data"


def test_identity_pipeline_smoke(tmp_path):
    """
    Smoke test: run the full IdentityBridge pipeline on a tiny Dentrix sample.

    This should:
      - load the legacy file
      - standardize / block / match / resolve
      - map to Epic
      - write an Epic identity flat file
    without throwing exceptions.
    """
    input_path = SAMPLE_DATA / "dentrix_sample.csv"
    output_path = tmp_path / "epic_identity_test.txt"

    pipeline = IdentityPipeline(
        input_path=str(input_path),
        output_path=str(output_path),
        export=True,
    )

    artifacts = pipeline.run()

    # 1) We loaded and processed something
    assert isinstance(artifacts.raw_df, pd.DataFrame)
    assert len(artifacts.raw_df) > 0

    # 2) We produced Epic-ready rows
    assert isinstance(artifacts.epic_ready, pd.DataFrame)
    assert len(artifacts.epic_ready) > 0

    # 3) Export wrote a file
    assert output_path.exists()
    assert output_path.stat().st_size > 0

    # 4) QA summary has the expected basic keys
    qa = artifacts.qa_summary
    assert "epic_ready_records" in qa
    assert qa["epic_ready_records"] == len(artifacts.epic_ready)


def test_run_identitybridge_helper(tmp_path):
    """
    Test the functional wrapper run_identitybridge() for convenience use.
    """
    input_path = SAMPLE_DATA / "dentrix_sample.csv"
    output_path = tmp_path / "epic_identity_helper.txt"

    artifacts = run_identitybridge(
        input_path=str(input_path),
        output_path=str(output_path),
    )

    # Basic correctness
    assert len(artifacts.epic_ready) > 0
    assert output_path.exists()


def test_pipeline_handles_minimal_dataset(tmp_path):
    """
    Optional: make sure the pipeline doesn't explode on very small inputs
    (e.g., a single record), which can break naive indexing in matching logic.
    """
    # Create a tiny 1-row CSV on the fly
    tiny_csv = tmp_path / "tiny.csv"
    tiny_csv.write_text(
        "record_id,mrn,first_name,last_name,dob,sex,address1,city,state,zip\n"
        "1,123456,John,Doe,1980-01-01,M,123 Main St,Los Angeles,CA,90001\n",
        encoding="utf-8",
    )

    out_path = tmp_path / "epic_identity_tiny.txt"

    pipeline = IdentityPipeline(
        input_path=str(tiny_csv),
        output_path=str(out_path),
        export=True,
    )

    artifacts = pipeline.run()

    assert len(artifacts.epic_ready) == 1
    assert out_path.exists()
    
def test_pipeline_with_json_loader(tmp_path):
    input_path = SAMPLE_DATA / "allscripts_sample.json"
    output_path = tmp_path / "epic_identity_json.txt"

    artifacts = run_identitybridge(str(input_path), str(output_path))

    assert len(artifacts.epic_ready) > 0
    assert output_path.exists()

