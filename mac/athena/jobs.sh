#!/usr/bin/env bash
# List or open Athena's background jobs.
#   jobs.sh            list jobs
#   jobs.sh open N     show job N in this Terminal
#   jobs.sh show N     open job N in TextEdit
#   jobs.sh cancel N   ask Athena to cancel job N
set -euo pipefail

_here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib/load-conf.sh
source "${_here}/lib/load-conf.sh"

J="${ATHENA_HOME}/run/jobs.json"

need_number() {
  if [[ ! "${1:-}" =~ ^[0-9]+$ ]]; then
    echo "Give a job number. Example: jobs.sh cancel 2" >&2
    exit 1
  fi
}

job_path() {
  ATHENA_JOBS_FILE="${J}" ATHENA_JOB_N="$1" python3 - <<'PY'
import json, os, sys
path = os.environ["ATHENA_JOBS_FILE"]
n = int(os.environ["ATHENA_JOB_N"])
try:
    data = json.load(open(path))
except OSError:
    sys.exit(0)
for job in data.get("jobs", []):
    if job.get("n") == n and job.get("path"):
        from pathlib import Path
        root = Path(path).parent.parent / "results"
        target = Path(job["path"])
        if (target.parent == root and not root.is_symlink() and not target.is_symlink()
                and target.is_file() and target.match("athena-job-*.txt")):
            print(target)
        break
PY
}

cmd="${1:-list}"
case "${cmd}" in
  ""|list)
    if [[ ! -f "${J}" ]]; then
      echo "No jobs yet."
      exit 0
    fi
    ATHENA_JOBS_FILE="${J}" python3 - <<'PY'
import json, os, time
path = os.environ["ATHENA_JOBS_FILE"]
data = json.load(open(path))
print(f"GX10 jobs (up to {data.get('max_jobs')} at once; the GX10 runs {data.get('parallel')} at a time)")
now = time.time()
for job in data.get("jobs", []):
    state = job.get("state", "")
    extra = ""
    if state == "running" and job.get("started"):
        extra = f"{int(now - job['started'])}s / ~{job.get('eta')}s"
    elif job.get("finished"):
        extra = time.strftime("%H:%M", time.localtime(job["finished"]))
    title = (job.get("title") or "")[:40]
    print(f"  #{job.get('n', '?'):<3} {state:<10} {job.get('kind', ''):<7} {title:<40} {extra}")
    if job.get("path"):
        print(f"        {job['path']}")
PY
    ;;
  open)
    need_number "${2:-}"
    p="$(job_path "$2")"
    if [[ -n "${p}" ]]; then
      LESSSECURE=1 less -- "${p}"
    else
      echo "Job $2 has no result yet."
    fi
    ;;
  show)
    need_number "${2:-}"
    p="$(job_path "$2")"
    if [[ -z "${p}" ]]; then
      echo "Job $2 has no result yet."
    elif [[ "$(uname -s)" != "Darwin" ]]; then
      echo "TextEdit is only on the Mac. The file is: ${p}"
    else
      open -e "${p}"
    fi
    ;;
  cancel)
    need_number "${2:-}"
    mkdir -p "${ATHENA_HOME}/run"
    printf '%s\n' "$2" > "${ATHENA_HOME}/run/cancel_job"
    echo "Asked Athena to cancel job $2."
    ;;
  *)
    sed -n '2,6p' "$0"
    ;;
esac
