# IdentityBridge Templates

This folder contains **output templates** for all target systems. They are rendered with Jinja2 using cleaned + mapped data from the IdentityBridge pipeline.

## Layout

- `epic_flatfile/`
  - `epic_identity_flatfile.txt.j2` – One line per patient (identity/EID + demographics).
  - `epic_guarantor_flatfile.txt.j2` – One line per guarantor, linked back to PAT_ID.
  - `epic_contact_flatfile.txt.j2` – Emergency/next-of-kin contacts per patient.

- `HL7_v2_templates/`
  - `hl7_adt_a28_patient.er7.j2` – ADT^A28 (add new patient) message.
  - `hl7_adt_a31_update.er7.j2` – ADT^A31 (update existing patient) message.

- `FHIR_templates/`
  - `fhir_patient_bundle.json.j2` – Single-patient FHIR Bundle (one Patient resource).
  - `fhir_patient_batch.json.j2` – Multi-patient FHIR Bundle (batch of Patient resources).

- `examples/`
  - Contains sample rendered outputs for quick reference and unit tests.

## Rendering

Templates are loaded with Jinja2 via the `identitybridge.export.*` modules. Typical pattern:

```python
from jinja2 import Environment, PackageLoader
from identitybridge.mapping import epic_mapper

env = Environment(
    loader=PackageLoader("identitybridge.mapping", "templates"),
    autoescape=False,
)

template = env.get_template("epic_flatfile/epic_identity_flatfile.txt.j2")

for _, row in df_epic.iterrows():
    line = template.render(**row.to_dict())
    # write line to .txt
