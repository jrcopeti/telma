"""Prints the job ids her cron ledger has claimed or running, as a JSON list on the last line.
Runs as agent, read-only: python3 -I - <executions.db> (Hermes cron/executions.py's ledger).
A ledger file that does not exist yet (a fresh host, no job has run) means no running jobs;
one that exists but can't be read is an error."""
import json
import os
import sqlite3
import sys

try:
    os.stat(sys.argv[1])
except FileNotFoundError:
    print("[]")
    sys.exit(0)
db = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
rows = db.execute("SELECT job_id FROM executions WHERE status IN ('claimed', 'running')")
print(json.dumps([job_id for (job_id,) in rows]))
