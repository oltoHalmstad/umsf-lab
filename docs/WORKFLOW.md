# How the releases fit together, and the complete workflow

## Roles

| Release | Role | Input | Output | Who needs it |
|---|---|---|---|---|
| **UMSF Incident Lab** (`incident-lab/`) | Core: validates, deduplicates and stores records, and labels every source as current, stale, missing or unknown at a receipt-time cutoff | JSONL records, gateway text lines or binary frames; a roster | SQLite store; CSV/JSONL export with SHA-256 manifest; quarantine and reject logs; as-of states; window summaries | Everyone. It is the only release needed to study evidence-state rules |
| **UMSF Incident AI Agent Lab** (`agent-lab/`) | Optional downstream module: deterministic rule-based decision support | A dataset directory in the Incident Lab format | Decision packages (proposals), approval records, hash-chained audit log, report | Users who study rescue assignment, service continuity and repair scheduling rules |
| **UMSF Firmware Lab** (`firmware-lab/`) | Auxiliary: host-side tests of the reference node firmware and protocol vectors | Firmware sources | Native test report; protocol test vectors, decoded by Incident Lab | Users who build or change node firmware |
| **UMSF Bench Prototype** (`bench-prototype/`) | Provenance: the ESP32 bench setup that motivated the record semantics | Hardware or the simulator | Local dashboard | Users who rebuild the bench setup |

The releases share record semantics (protocol v1.0) and exchange files, not run-time calls. The
contract between Incident Lab and Agent Lab is the dataset directory.

```
records (JSONL / gateway lines / frames)
        │
        ▼
UMSF Incident Lab ── validate ─► store ─► as-of evidence states ─► export (dataset directory)
        ▲                                                              │
        │ protocol vectors                                             ▼
UMSF Firmware Lab                                  UMSF Incident AI Agent Lab ─► proposals ─► human approval ─► audit log
```

## Input formats

* Records: one JSON object per line. Schemas `physio 1.0`, `st-1.0` (stationary nodes), `ev-1.0`
  (events) in `incident-lab/src/umsf_dataset/schemas/`; field lists in
  `incident-lab/docs/DATASET_FORMAT.md`. Every record carries `measured_at` and `received_at`
  (ISO-8601 UTC), `data_origin`, and the identity `(site_id, device_id, boot_id, sequence)`.
  Missing values are `null`. Records with `data_origin = measured` are rejected unless
  `--allow-measured` is given.
* Gateway text lines and binary frames: `incident-lab/docs/PROTOCOL_v1.0.md`.
* Roster: `roster.json` (expected personnel devices per site and zone; the coverage denominator).
* Agent Lab additionally reads `assets.json` (services, capacities, mandatory set), `teams.json`
  (teams, competencies, access authorisations) and an optional `policy.json` with thresholds and
  approval roles: `agent-lab/umsf-incident-ai-agent/docs/INPUT_FORMAT.md`.

## Complete workflow

`sh scripts/run_workflow.sh [OUTPUT_DIR]` runs all steps on the synthetic incident scenario:

1. `umsf_dataset synth-incident --out DIR` writes a dataset directory. With your own data, write the
   same files instead (see Input formats).
2. `umsf_dataset validate FILES` checks the records; `umsf_dataset ingest --db store.sqlite FILES`
   stores them; `umsf_eval.asof.physio_current_state_indexed` (or
   `umsf_dataset.summaries.physio_current_state`) gives the evidence state of every rostered
   device at a cutoff; `umsf_dataset export` writes the validated dataset.
3. `umsf_agent run --data DIR --out OUT` writes decision packages (proposals), a report and an
   audit log. `umsf_agent replay` does the same over successive cutoffs.
4. `umsf_agent approve|reject --out OUT --package ID --role ROLE --by NAME --reason TEXT` records a
   human decision; `umsf_agent verify-audit --audit OUT/audit.jsonl` checks the chain.

The notebooks (`*.ipynb`) run the same code on the embedded data without installation.
