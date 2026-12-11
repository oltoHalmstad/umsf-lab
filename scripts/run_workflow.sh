#!/bin/sh
# End-to-end workflow of the UMSF Incident Lab suite (synthetic data only).
#   1. Incident Lab writes a dataset directory (here: the synthetic incident scenario).
#   2. Incident Lab validates and stores it and reports the evidence state of every device at a cutoff.
#   3. Incident AI Agent Lab reads the dataset directory and writes decision packages (proposals).
#   4. A human approves or rejects a package; the decision enters the hash-chained audit log.
# Usage: sh scripts/run_workflow.sh [OUTPUT_DIR]
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
OUT=${1:-"$ROOT/workflow_out"}
mkdir -p "$OUT"
OUT=$(cd "$OUT" && pwd)   # absolute, because later steps run from the release folders
IL="$ROOT/incident-lab"
AG="$ROOT/agent-lab/umsf-incident-ai-agent"

echo "== 1. dataset directory"
(cd "$IL" && PYTHONPATH=src python3 -m umsf_dataset synth-incident --out "$OUT/dataset" > "$OUT/01_synth.json")

echo "== 2. validate and ingest; evidence states at 08:20 Kyiv (05:20 UTC)"
(cd "$IL" && PYTHONPATH=src python3 -m umsf_dataset validate "$OUT/dataset/physio.jsonl" "$OUT/dataset/station.jsonl" "$OUT/dataset/events.jsonl" > "$OUT/02_validate.txt")
(cd "$IL" && PYTHONPATH=src python3 -m umsf_dataset ingest --db "$OUT/store.sqlite" "$OUT/dataset/physio.jsonl" "$OUT/dataset/station.jsonl" "$OUT/dataset/events.jsonl" > "$OUT/02_ingest.json")
(cd "$IL" && PYTHONPATH=src python3 - "$OUT" <<'PY'
import json, sys
from umsf_dataset.store import Store
from umsf_dataset.synth import incident as inc
from umsf_eval.asof import physio_current_state_indexed
out = sys.argv[1]
st = Store(out + "/store.sqlite")
res = {s: physio_current_state_indexed(st, r, "2026-10-14T05:20:00Z") for s, r in inc.rosters().items()}
json.dump(res, open(out + "/02_states_0520.json", "w"), indent=1)
for s, r in res.items():
    print(s, {d: v["status"] for d, v in r["devices"].items()})
PY
)

echo "== 3. decision support (proposals only)"
(cd "$AG" && PYTHONPATH=src python3 -m umsf_agent run --data "$OUT/dataset" --out "$OUT/agent")

echo "== 4. verify the audit chain"
(cd "$AG" && PYTHONPATH=src python3 -m umsf_agent verify-audit --audit "$OUT/agent/audit.jsonl")
echo "Outputs in $OUT. Approve or reject a package with: umsf-agent approve|reject --out $OUT/agent --package <ID> --role <ROLE> --by <NAME> --reason <TEXT>"
