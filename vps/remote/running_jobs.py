"""Prints the job ids her cron ledger has claimed or running, as a JSON list on the last line
(a line before it may carry a note that starts with "ledger-note:").
Runs as agent, read-only: python3 -I - <executions.db> (Hermes cron/executions.py's ledger).
A ledger file that does not exist yet (a fresh host, no job has run) means no running jobs, but
only when its own folder (cron/) is a real folder; any other missing path (cron/ gone or a dangling
link) and a ledger that exists but can't be read is an error. If Hermes ever moves the ledger inside
cron/, this reads it as "no jobs": the note below is then the only sign."""
import json
import os
import sqlite3
import sys

try:
    os.lstat(sys.argv[1])  # lstat: a dangling symlink is not "no ledger yet"
except FileNotFoundError:
    cron_dir = os.path.dirname(sys.argv[1])
    if not os.path.isdir(cron_dir):  # isdir follows links: a dangling cron/ is not a folder
        sys.exit(f"{sys.argv[1]}: no such file, and {cron_dir} is not a folder either")
    print("ledger-note: no ledger yet (no job has run on this host), so no job is running")
    print("[]")
    sys.exit(0)
except OSError as e:
    sys.exit(f"{sys.argv[1]}: {e}")
db = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
rows = db.execute("SELECT job_id FROM executions WHERE status IN ('claimed', 'running')")
print(json.dumps([job_id for (job_id,) in rows]))
