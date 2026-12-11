#!/usr/bin/env python3
"""
AttackLens - Suricata Alert Parser
-----------------------------------
Reads Suricata's eve.json log file, extracts alert events, and stores
them in a SQLite database (alerts.db) for the dashboard to display.

Usage:
    python3 parser.py                        # uses default eve.json path
    python3 parser.py /path/to/eve.json      # custom path
    python3 parser.py --watch                # keep running, tail the file live

Run this on your Ubuntu victim VM where Suricata is installed.
"""

import json
import sqlite3
import sys
import os
import time
import argparse

# Default Suricata eve.json location on the victim VM
DEFAULT_EVE_PATH = "/var/log/suricata/eve.json"

# Database file - created in the same folder as this script,
# so it sits at attacklens/parser/alerts.db in your repo.
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "alerts.db")


def init_db(db_path=DB_PATH):
    """Create the alerts table if it doesn't already exist."""
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS alerts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT,
            src_ip TEXT,
            src_port INTEGER,
            dest_ip TEXT,
            dest_port INTEGER,
            proto TEXT,
            signature TEXT,
            signature_id INTEGER,
            category TEXT,
            severity INTEGER,
            raw_json TEXT,
            UNIQUE(timestamp, src_ip, dest_ip, signature_id, src_port, dest_port)
        )
    """)
    conn.commit()
    conn.close()


def parse_line(line):
    """
    Parse one line of eve.json. Returns a dict of fields if it's an
    'alert' event type, otherwise returns None (eve.json also contains
    other event types like 'flow', 'dns', 'http' that we ignore here).
    """
    line = line.strip()
    if not line:
        return None
    try:
        event = json.loads(line)
    except json.JSONDecodeError:
        return None

    if event.get("event_type") != "alert":
        return None

    alert = event.get("alert", {})
    return {
        "timestamp": event.get("timestamp"),
        "src_ip": event.get("src_ip"),
        "src_port": event.get("src_port"),
        "dest_ip": event.get("dest_ip"),
        "dest_port": event.get("dest_port"),
        "proto": event.get("proto"),
        "signature": alert.get("signature"),
        "signature_id": alert.get("signature_id"),
        "category": alert.get("category"),
        "severity": alert.get("severity"),
        "raw_json": line,
    }


def insert_alert(cur, alert):
    """Insert a parsed alert dict into the alerts table. Skips exact duplicates."""
    try:
        cur.execute("""
            INSERT OR IGNORE INTO alerts
            (timestamp, src_ip, src_port, dest_ip, dest_port, proto,
             signature, signature_id, category, severity, raw_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            alert["timestamp"], alert["src_ip"], alert["src_port"],
            alert["dest_ip"], alert["dest_port"], alert["proto"],
            alert["signature"], alert["signature_id"], alert["category"],
            alert["severity"], alert["raw_json"],
        ))
        return cur.rowcount > 0
    except sqlite3.Error as e:
        print(f"[!] DB insert error: {e}")
        return False


def process_file(eve_path, db_path=DB_PATH):
    """Read the whole eve.json file once and load all alerts found into the DB."""
    if not os.path.exists(eve_path):
        print(f"[!] File not found: {eve_path}")
        print("    Check the path, or pass it as an argument:")
        print("    python3 parser.py /var/log/suricata/eve.json")
        sys.exit(1)

    init_db(db_path)
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()

    total_lines = 0
    alerts_found = 0
    alerts_inserted = 0

    with open(eve_path, "r") as f:
        for line in f:
            total_lines += 1
            alert = parse_line(line)
            if alert:
                alerts_found += 1
                if insert_alert(cur, alert):
                    alerts_inserted += 1

    conn.commit()
    conn.close()

    print(f"[+] Processed {total_lines} log lines")
    print(f"[+] Found {alerts_found} alert events")
    print(f"[+] Inserted {alerts_inserted} new alerts into {db_path}")
    print("    (duplicates from re-running are skipped automatically)")


def watch_file(eve_path, db_path=DB_PATH):
    """
    Continuously tail eve.json and insert new alerts as they appear.
    Useful for a live demo: run this in one terminal, run attacks in
    another, and watch alerts show up here (and on the dashboard) in
    real time.
    """
    if not os.path.exists(eve_path):
        print(f"[!] File not found: {eve_path}")
        sys.exit(1)

    init_db(db_path)
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()

    print(f"[+] Watching {eve_path} for new alerts... (Ctrl+C to stop)")

    with open(eve_path, "r") as f:
        f.seek(0, os.SEEK_END)  # jump to end, only watch new lines
        while True:
            line = f.readline()
            if not line:
                time.sleep(1)
                continue
            alert = parse_line(line)
            if alert:
                if insert_alert(cur, alert):
                    conn.commit()
                    print(f"[ALERT] {alert['timestamp']} | {alert['src_ip']} -> "
                          f"{alert['dest_ip']}:{alert['dest_port']} | {alert['signature']}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="AttackLens Suricata alert parser")
    ap.add_argument("eve_path", nargs="?", default=DEFAULT_EVE_PATH,
                     help=f"Path to eve.json (default: {DEFAULT_EVE_PATH})")
    ap.add_argument("--watch", action="store_true",
                     help="Keep running and insert new alerts live as they occur")
    args = ap.parse_args()

    if args.watch:
        watch_file(args.eve_path)
    else:
        process_file(args.eve_path)
