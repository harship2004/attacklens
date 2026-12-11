#!/usr/bin/env python3
"""
AttackLens - Flask Dashboard
------------------------------
Reads alerts.db (built by parser/parser.py) and displays them as a
web dashboard: a table of alerts, a severity breakdown, and a chart
of alert counts per attack type.

Usage:
    python3 app.py
Then open http://<ubuntu-vm-ip>:5000 in a browser (or http://127.0.0.1:5000
if you're browsing from inside the Ubuntu VM itself).
"""

import sqlite3
import os
from flask import Flask, render_template, g

DB_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "parser", "alerts.db"
)
DB_PATH = os.path.abspath(DB_PATH)

app = Flask(__name__)


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


@app.route("/")
def index():
    if not os.path.exists(DB_PATH):
        return (
            "<h2>No alerts.db found yet.</h2>"
            "<p>Run the parser first:</p>"
            "<pre>cd ../parser && python3 parser.py</pre>",
            200,
        )

    db = get_db()

    # All alerts, most recent first
    alerts = db.execute(
        "SELECT * FROM alerts ORDER BY timestamp DESC LIMIT 500"
    ).fetchall()

    # Count of alerts per signature (for the chart + summary table)
    by_signature = db.execute(
        """
        SELECT signature, COUNT(*) as count
        FROM alerts
        GROUP BY signature
        ORDER BY count DESC
        LIMIT 8
        """
    ).fetchall()

    # Count of alerts per severity level
    by_severity = db.execute(
        """
        SELECT severity, COUNT(*) as count
        FROM alerts
        GROUP BY severity
        ORDER BY severity ASC
        """
    ).fetchall()

    # Top source IPs (useful for pointing out "this is the attacker")
    by_src = db.execute(
        """
        SELECT src_ip, COUNT(*) as count
        FROM alerts
        GROUP BY src_ip
        ORDER BY count DESC
        LIMIT 10
        """
    ).fetchall()

    total_alerts = len(alerts)

    return render_template(
        "dashboard.html",
        alerts=alerts,
        by_signature=by_signature,
        by_severity=by_severity,
        by_src=by_src,
        total_alerts=total_alerts,
    )


if __name__ == "__main__":
    # host="0.0.0.0" so you can view it from your host machine's browser
    # too (not just inside the VM), as long as the VM network allows it.
    app.run(host="0.0.0.0", port=5000, debug=True)
