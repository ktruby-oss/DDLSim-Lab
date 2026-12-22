#!/usr/bin/env bash
# Run on demand from any directory. This script does not schedule runs or use Git.
set -euo pipefail

if (( $# > 1 )); then
    printf 'Usage: %s [config.json]\n' "$0" >&2
    exit 2
fi

repo_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
python_bin="${PYTHON:-python}"
log_root="${DDLSIM_LOG_ROOT:-$repo_dir/logs}"
mkdir -p -- "$log_root"
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
run_dir="$(mktemp -d "$log_root/daily-$stamp-XXXXXX")"
console_log="$run_dir/console.log"
args=(--run-dir "$run_dir/workers")
if (( $# == 1 )); then
    args+=(--config "$1")
fi

exit_code=0
"$python_bin" "$repo_dir/auto_run_ddlsim.py" "${args[@]}" >"$console_log" 2>&1 || exit_code=$?

{
    printf '# DDLSim local run\n\n'
    printf 'Started (UTC): `%s`\n\n' "$stamp"
    printf 'Process exit code: `%s`\n\n' "$exit_code"
    printf 'See [console.log](console.log) for standard output and errors.\n'
    if [[ -f "$run_dir/workers/config.json" ]]; then
        printf 'See [effective settings](workers/config.json) and per-rank logs in `workers/`.\n'
    fi
} >"$run_dir/report.md"

cat -- "$console_log"
printf 'Local report: %s\n' "$run_dir/report.md"
exit "$exit_code"
