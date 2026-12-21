#!/usr/bin/env bash
# Run HarmoniFL on credentialed eICU-CRD, ON YOUR OWN MACHINE, in your own terminal.
#
#   bash scripts/run_local_eicu.sh /path/to/eicu-crd/2.0 [private_out_dir]
#
# Rules (PhysioNet credentialed DUA):
#   - do not run this through an AI agent, remote shell or screen-sharing assistant;
#   - keep the output folder out of git and out of iCloud/Dropbox-synced folders;
#   - the only file meant to leave your machine is <out>/shareable_summary.md.
set -euo pipefail
umask 077
# SEEDS=1 for the smoke test. Use a new directory for the full study.
SEEDS="${SEEDS:-5}"
case "$SEEDS" in
  1|5) ;;
  *) echo "SEEDS must be 1 or 5" >&2; exit 2 ;;
esac

EICU_DIR="${1:?usage: run_local_eicu.sh /path/to/eicu-crd/2.0 [private_out_dir]}"
OUT="${2:-$HOME/harmonifl_private/eicu}"
REPO="$(cd "$(dirname "$0")/.." && pwd)"

OUT="$(python -c 'from pathlib import Path; import sys; print(Path(sys.argv[1]).resolve())' "$OUT")"
if [[ "$OUT" == "$REPO" || "$OUT" == "$REPO/"* || -e "$OUT" ]]; then
  echo "Choose a new private output directory outside the repository." >&2
  exit 1
fi
case "$OUT" in
  "$HOME/Desktop"*|"$HOME/Documents"*|*"Mobile Documents"*|*Dropbox*|*"Google Drive"*|*OneDrive*)
    echo "Refusing: '$OUT' may be cloud-synced. Use e.g. \$HOME/harmonifl_private/eicu" >&2; exit 1 ;;
esac
for f in hospital patient lab vitalPeriodic vitalAperiodic; do
  [ -f "$EICU_DIR/$f.csv.gz" ] || { echo "Missing $EICU_DIR/$f.csv.gz" >&2; exit 1; }
done
mkdir -p "$OUT"

echo "== 1/4 patients with stays at >1 hospital (decides whether E12 is possible)"
harmonifl crosssite-check --eicu-dir "$EICU_DIR"
echo "== 2/4 eICU -> per-hospital OMOP (staging takes a while: vitalPeriodic is large)"
harmonifl harmonize-eicu --eicu-dir "$EICU_DIR" --out "$OUT" --min-stays 500
echo "== 3/4 experiments E1-E7, E9, $SEEDS seed(s), audits disabled"
harmonifl suite --out "$OUT" --seeds "$SEEDS" --no-faults --no-audits
echo "== 4/4 shareable summary"
harmonifl share --run "$OUT"
echo
echo "Done. Shareable (aggregates only): $OUT/shareable_summary.md"
echo "Everything else under $OUT is derived credentialed data: keep it private."
