# Agentic Differential Diagnosis System — Normalized-Only Synthetic Dataset

This package contains structured/normalized synthetic data for 50,000 synthetic patients.

## Included tables (CSV and JSON Lines)
- patients
- encounters
- symptoms_normalized
- vitals
- medical_history
- lab_results
- medications
- reference_diagnoses
- differential_candidates
- provenance
- timeline

## Excluded
- `raw_intake` is deliberately excluded. This package is intended as the normalized/structured dataset only.

## Important
- All records are synthetic.
- Project-local codes (e.g. `SYM-*`, `SYN-*`) are not official SNOMED CT, LOINC, ICD-10 or UCUM codes.
- Differential candidate scores are illustrative and not calibrated probabilities.
- Reference labels are synthetic scenario labels, not clinically validated diagnoses.
- Medication/plan labels are examples, not prescriptions.
- For software development and demonstration only; not for clinical use or model performance claims.
