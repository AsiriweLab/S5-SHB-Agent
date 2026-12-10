"""
Session data loader for System Validation notebooks.

Provides functions to discover sysval_* sessions, load telemetry tables,
verify Merkle anchors, and extract blockchain integrity data.
Reuses core loading functions from the P3 session loader where possible.

The recorded sessions are read from evaluation/sessions/ and are never written to.
A missing session, database or ledger raises an error.
evaluation/verify_sessions.py runs a fuller check of the ledgers. It verifies the
signatures and builds the Merkle roots again from the readings.
"""

from __future__ import annotations

import json
import shutil
import sqlite3
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

# ---------------------------------------------------------------------------
# Default sessions directory
# ---------------------------------------------------------------------------

# The recorded evaluation sessions are shipped in evaluation/sessions/.
DEFAULT_SESSIONS_DIR = Path(__file__).resolve().parents[2] / "sessions"

# The ten recorded system-validation sessions: five baseline, five threat
EXPECTED_SV_SESSIONS = sorted(
    f"sysval_{condition}_{rep:02d}"
    for condition in ("baseline", "threat")
    for rep in range(1, 6)
)

# Reuse generic helpers from P3 loader
from evaluation.pillar_3_multi_agent.helpers.session_loader import (
    connect_readonly,
    require_sessions,
    discover_sessions,
    load_offchain_table,
    load_blockchain,
    extract_transactions,
    extract_blocks,
    load_offchain_stats,
)


# ---------------------------------------------------------------------------
# Session name parsing
# ---------------------------------------------------------------------------

def parse_sv_session_name(name: str) -> Dict[str, str]:
    """Parse a system validation session name.

    Example: 'sysval_baseline_01' -> {
        'condition': 'baseline',
        'replicate': '01',
        'replicate_int': 1,
    }
    """
    parts = name.split("_")
    if len(parts) < 3 or parts[0] != "sysval":
        return {"condition": "unknown", "replicate": "0", "replicate_int": 0}

    condition = parts[1]
    replicate = parts[2]

    return {
        "condition": condition,
        "replicate": replicate,
        "replicate_int": int(replicate),
    }


def filter_sv_sessions(
    sessions_dir: Optional[Path] = None,
) -> List[Dict[str, Any]]:
    """Return only system validation sessions (sysval_* pattern).

    Each dict includes standard discover_sessions() keys plus parsed metadata.

    Raises FileNotFoundError unless exactly the ten expected sessions are
    present, each with its database and its ledger file.
    """
    all_sessions = discover_sessions(sessions_dir)
    sv_sessions = []

    for sess in all_sessions:
        if sess["name"].startswith("sysval_"):
            parsed = parse_sv_session_name(sess["name"])
            sess.update(parsed)
            sv_sessions.append(sess)

    require_sessions(sv_sessions, EXPECTED_SV_SESSIONS, "system-validation")
    return sv_sessions


# ---------------------------------------------------------------------------
# Telemetry loading
# ---------------------------------------------------------------------------

def load_sv_telemetry(
    sessions_dir: Optional[Path] = None,
) -> Dict[str, pd.DataFrame]:
    """Load telemetry tables from all sysval sessions.

    Returns a dict with keys 'continuous', 'events', 'alerts', each a DataFrame
    with an added 'session' and 'condition' column.
    """
    sessions = filter_sv_sessions(sessions_dir)
    result = {"continuous": [], "events": [], "alerts": []}
    table_map = {
        "continuous": "telemetry_continuous",
        "events": "telemetry_events",
        "alerts": "telemetry_alerts",
    }

    for sess in sessions:
        db_path = sess["path"] / "offchain.db"  # a missing file raises in load_offchain_table
        for key, table in table_map.items():
            df = load_offchain_table(db_path, table)
            if not df.empty:
                df["session"] = sess["name"]
                df["condition"] = sess["condition"]
                result[key].append(df)

    return {
        k: pd.concat(v, ignore_index=True) if v else pd.DataFrame()
        for k, v in result.items()
    }


# ---------------------------------------------------------------------------
# Anchor loading and verification
# ---------------------------------------------------------------------------

def load_sv_anchors(
    sessions_dir: Optional[Path] = None,
) -> pd.DataFrame:
    """Load telemetry_anchors from all sysval sessions.

    Adds session, condition columns.
    """
    sessions = filter_sv_sessions(sessions_dir)
    frames = []

    for sess in sessions:
        db_path = sess["path"] / "offchain.db"  # a missing file raises in load_offchain_table
        df = load_offchain_table(db_path, "telemetry_anchors")
        if not df.empty:
            df["session"] = sess["name"]
            df["condition"] = sess["condition"]
            frames.append(df)

    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True)


def verify_all_anchors(
    sessions_dir: Optional[Path] = None,
) -> pd.DataFrame:
    """Run the engine's verify_anchor() for every anchor in every sysval session.

    This is the audit check of the released engine. It builds the Merkle root
    from the record hashes stored in the database. It compares that root with
    the root stored in the off-chain anchor table. It does not hash the readings
    again and it does not read the ledger. evaluation/verify_sessions.py does both.

    The engine's store opens a database for writing. Each database is therefore
    copied to a temporary folder first, and the copy is checked. The shipped
    files are not touched. Errors are raised. They are not recorded as failed
    anchors.

    Returns a DataFrame with columns: session, condition, batch_id, verified,
    record_count, stored_root, recomputed_root, reason.
    """
    from engine.offchain import OffChainStore

    sessions = filter_sv_sessions(sessions_dir)
    rows = []

    with tempfile.TemporaryDirectory() as tmp:
        for sess in sessions:
            work_dir = Path(tmp) / sess["name"]
            work_dir.mkdir()
            db_copy = work_dir / "offchain.db"
            shutil.copyfile(sess["path"] / "offchain.db", db_copy)
            store = OffChainStore(str(db_copy))
            try:
                anchors = store.conn.execute(
                    "SELECT batch_id FROM telemetry_anchors ORDER BY batch_id"
                ).fetchall()
                for row in anchors:
                    bid = row["batch_id"] if isinstance(row, sqlite3.Row) else row[0]
                    result = store.verify_anchor(bid)
                    rows.append({
                        "session": sess["name"],
                        "condition": sess["condition"],
                        "batch_id": bid,
                        "verified": result.get("verified", False),
                        "record_count": result.get("record_count", 0),
                        "stored_root": result.get("stored_root", ""),
                        "recomputed_root": result.get("recomputed_root", ""),
                        "reason": result.get("reason", ""),
                    })
            finally:
                store.conn.close()

    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Decision and cost loading
# ---------------------------------------------------------------------------

def load_sv_decisions(
    sessions_dir: Optional[Path] = None,
) -> pd.DataFrame:
    """Load agent_decision_outcomes from all sysval sessions."""
    sessions = filter_sv_sessions(sessions_dir)
    frames = []

    for sess in sessions:
        db_path = sess["path"] / "offchain.db"  # a missing file raises in load_offchain_table
        df = load_offchain_table(db_path, "agent_decision_outcomes")
        if not df.empty:
            df["session"] = sess["name"]
            df["condition"] = sess["condition"]
            frames.append(df)

    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True)


def load_sv_model_usage(
    sessions_dir: Optional[Path] = None,
) -> pd.DataFrame:
    """Load model_usage_log from all sysval sessions."""
    sessions = filter_sv_sessions(sessions_dir)
    frames = []

    for sess in sessions:
        db_path = sess["path"] / "offchain.db"  # a missing file raises in load_offchain_table
        df = load_offchain_table(db_path, "model_usage_log")
        if not df.empty:
            df["session"] = sess["name"]
            df["condition"] = sess["condition"]
            frames.append(df)

    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True)


# ---------------------------------------------------------------------------
# Blockchain integrity helpers
# ---------------------------------------------------------------------------

def load_sv_blockchains(
    sessions_dir: Optional[Path] = None,
) -> Dict[str, Dict[str, Any]]:
    """Load blockchain.json from all sysval sessions."""
    sessions = filter_sv_sessions(sessions_dir)
    result = {}

    for sess in sessions:
        bc_path = sess["path"] / "blockchain.json"  # a missing file raises in load_blockchain
        data = load_blockchain(bc_path)
        if data:
            result[sess["name"]] = data

    return result


def verify_chain_integrity(bc_data: Dict[str, Any]) -> Dict[str, Any]:
    """Check block order, hash links, block hashes and proof of work of a ledger.

    For every block four things are checked. The index continues the sequence.
    previous_hash equals the hash of the block before it. The hash computed
    again from the block content with the engine's Block.compute_hash equals
    the stored hash. The hash starts with as many zeros as difficulty_used.
    Transaction signatures are not checked here. evaluation/verify_sessions.py
    checks them.

    Returns dict with: chain_valid, blocks_checked, pow_valid_count,
    hash_chain_valid_count, hash_recomputed_count, index_valid_count, details.
    """
    from engine.blockchain import Block

    chain = bc_data.get("chain", [])
    if not chain:
        return {"chain_valid": False, "blocks_checked": 0,
                "pow_valid_count": 0, "hash_chain_valid_count": 0,
                "hash_recomputed_count": 0, "index_valid_count": 0, "details": []}

    details = []
    hash_chain_ok = 0
    pow_ok = 0
    hash_ok = 0
    index_ok = 0

    for i, block in enumerate(chain):
        block_hash = block["hash"]
        difficulty = block["difficulty_used"]

        link_ok = True if i == 0 else block["previous_hash"] == chain[i - 1]["hash"]
        if i > 0 and link_ok:
            hash_chain_ok += 1

        block_pow_ok = block_hash.startswith("0" * difficulty)
        pow_ok += block_pow_ok

        recomputed_ok = Block.from_dict(block).compute_hash() == block_hash
        hash_ok += recomputed_ok

        block_index_ok = block["index"] == i
        index_ok += block_index_ok

        details.append({
            "index": block["index"],
            "index_ok": block_index_ok,
            "hash_chain_ok": link_ok,
            "hash_recomputed_ok": recomputed_ok,
            "pow_ok": block_pow_ok,
            "tx_count": len(block.get("transactions", [])),
        })

    all_valid = (
        hash_chain_ok == len(chain) - 1
        and pow_ok == len(chain)
        and hash_ok == len(chain)
        and index_ok == len(chain)
    )

    return {
        "chain_valid": all_valid,
        "blocks_checked": len(chain),
        "pow_valid_count": pow_ok,
        "hash_chain_valid_count": hash_chain_ok + 1,  # +1 for genesis
        "hash_recomputed_count": hash_ok,
        "index_valid_count": index_ok,
        "details": details,
    }


# ---------------------------------------------------------------------------
# Anchor coverage helpers
# ---------------------------------------------------------------------------

def compute_anchor_coverage(
    sessions_dir: Optional[Path] = None,
) -> pd.DataFrame:
    """Compute per-session telemetry anchor coverage stats.

    Returns DataFrame with: session, condition, total_rows, anchored_rows,
    coverage_pct, total_anchors, linked_anchors, linkage_pct.
    """
    sessions = filter_sv_sessions(sessions_dir)
    rows = []

    for sess in sessions:
        db_path = sess["path"] / "offchain.db"
        conn = connect_readonly(db_path)
        try:
            total_rows = 0
            anchored_rows = 0
            for table in ("telemetry_continuous", "telemetry_events", "telemetry_alerts"):
                total = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                anch = conn.execute(
                    f"SELECT COUNT(*) FROM {table} WHERE batch_id IS NOT NULL"
                ).fetchone()[0]
                total_rows += total
                anchored_rows += anch

            total_anchors = conn.execute(
                "SELECT COUNT(*) FROM telemetry_anchors"
            ).fetchone()[0]
            linked_anchors = conn.execute(
                "SELECT COUNT(*) FROM telemetry_anchors WHERE block_index IS NOT NULL"
            ).fetchone()[0]
        finally:
            conn.close()

        rows.append({
            "session": sess["name"],
            "condition": sess["condition"],
            "total_rows": total_rows,
            "anchored_rows": anchored_rows,
            "coverage_pct": 100.0 * anchored_rows / total_rows if total_rows > 0 else 0.0,
            "total_anchors": total_anchors,
            "linked_anchors": linked_anchors,
            "linkage_pct": 100.0 * linked_anchors / total_anchors if total_anchors > 0 else 0.0,
        })

    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows)
