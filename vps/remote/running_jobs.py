"""Prints the job ids her cron ledger has claimed or running, as a JSON list on the last line
(a line before it may carry a note that starts with "note:").
Runs as agent, read-only: python3 -I - <executions.db> (Hermes cron/executions.py's ledger).
A ledger file that does not exist yet (a fresh host, no job has run) means no running jobs, but
only when Hermes's home (the folder above cron/) exists; any other missing path, and a ledger that
exists but can't be read, is an error."""
import json
import os
import sqlite3
import sys

try:
    os.lstat(sys.argv[1])  # lstat: a dangling symlink is not "no ledger yet"
except FileNotFoundError:
    hermes_home = os.path.dirname(os.path.dirname(sys.argv[1]))
    if not os.path.isdir(hermes_home):
        sys.exit(f"{sys.argv[1]}: no such file, and {hermes_home} does not exist either")
    print("note: no ledger yet (no job has run on this host), so no job is running")
    print("[]")
    sys.exit(0)
except OSError as e:
    sys.exit(f"{sys.argv[1]}: {e}")
db = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
rows = db.execute("SELECT job_id FROM executions WHERE status IN ('claimed', 'running')")
print(json.dumps([job_id for (job_id,) in rows]))
