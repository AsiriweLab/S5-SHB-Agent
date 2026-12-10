"""
Session data loader for Pillar 3 evaluation notebooks.

Provides reusable functions to discover sessions, load off-chain SQLite
tables, parse blockchain JSON files, and aggregate data across sessions.
All notebooks import from here to ensure consistent data access.

The recorded sessions are read from evaluation/sessions/. Databases are opened
read-only. A missing folder, session, file or table raises an error. No loader
returns an empty result in its place.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

# ---------------------------------------------------------------------------
# Default sessions directory
# ---------------------------------------------------------------------------

# The recorded evaluation sessions are shipped in evaluation/sessions/.
# The application and the recording scripts write new sessions to engine/sessions/.
DEFAULT_SESSIONS_DIR = Path(__file__).resolve().parents[2] / "sessions"


def connect_readonly(db_path: Path) -> sqlite3.Connection:
    """Open a session database so that the file cannot be changed.

    Raises FileNotFoundError if the file does not exist.
    """
    db_path = Path(db_path)
    if not db_path.is_file():
        raise FileNotFoundError(f"Session database not found: {db_path}")
    return sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)


# ---------------------------------------------------------------------------
# Session discovery
# ---------------------------------------------------------------------------

def discover_sessions(
    sessions_dir: Optional[Path] = None,
) -> List[Dict[str, Any]]:
    """List all sessions with basic metadata.

    Returns a list of dicts with keys: name, path, has_db, has_blockchain,
    block_count, device_mode, created.
    """
    sd = Path(sessions_dir) if sessions_dir else DEFAULT_SESSIONS_DIR
    if not sd.is_dir():
        raise FileNotFoundError(
            f"Sessions folder not found: {sd}. The recorded sessions are "
            "expected in evaluation/sessions/."
        )
    sessions = []

    for child in sorted(sd.iterdir()):
        if not child.is_dir():
            continue

        info: Dict[str, Any] = {
            "name": child.name,
            "path": child,
            "has_db": (child / "offchain.db").exists(),
            "has_blockchain": (child / "blockchain.json").exists(),
            "block_count": 0,
            "device_mode": "unknown",
            "created": "",
        }

        meta_path = child / "session_meta.json"
        if meta_path.exists():
            with open(meta_path, encoding="utf-8") as f:
                meta = json.load(f)
            # session_meta.json stores the number of blocks under "blocks"
            info["block_count"] = meta.get("blocks", meta.get("block_count", 0))
            info["device_mode"] = meta.get("device_mode", "unknown")
            info["created"] = meta.get("created", "")

        sessions.append(info)

    return sessions


# ---------------------------------------------------------------------------
# Off-chain table loading
# ---------------------------------------------------------------------------

def load_offchain_table(
    db_path: Path,
    table: str,
) -> pd.DataFrame:
    """Read an entire off-chain SQLite table into a DataFrame.

    The database is opened read-only. A missing database file raises
    FileNotFoundError. A missing table raises the database error. An empty
    DataFrame is returned only for a table that exists and has no rows.
    """
    conn = connect_readonly(db_path)
    try:
        return pd.read_sql_query(f"SELECT * FROM {table}", conn)
    finally:
        conn.close()


def load_all_decisions(
    sessions_dir: Optional[Path] = None,
) -> pd.DataFrame:
    """Load and merge agent_decision_outcomes from all sessions.

    Adds a 'session' column identifying the source session.
    """
    sessions = discover_sessions(sessions_dir)
    frames = []

    for sess in sessions:
        db_path = sess["path"] / "offchain.db"  # a missing file raises in load_offchain_table
        df = load_offchain_table(db_path, "agent_decision_outcomes")
        if not df.empty:
            df["session"] = sess["name"]
            frames.append(df)

    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True)


def load_all_conflicts(
    sessions_dir: Optional[Path] = None,
) -> pd.DataFrame:
    """Load and merge agent_conflicts from all sessions."""
    sessions = discover_sessions(sessions_dir)
    frames = []

    for sess in sessions:
        db_path = sess["path"] / "offchain.db"  # a missing file raises in load_offchain_table
        df = load_offchain_table(db_path, "agent_conflicts")
        if not df.empty:
            df["session"] = sess["name"]
            frames.append(df)

    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True)


# ---------------------------------------------------------------------------
# Blockchain loading
# ---------------------------------------------------------------------------

def load_blockchain(bc_path: Path) -> Dict[str, Any]:
    """Parse a blockchain.json file.

    Returns a dict with keys: difficulty, adaptive_difficulty, chain, rejected,
    registry, permissions, priorities, conflicts.
    Raises FileNotFoundError if the file does not exist.
    """
    bc_path = Path(bc_path)
    if not bc_path.is_file():
        raise FileNotFoundError(f"Ledger file not found: {bc_path}")

    with open(bc_path, encoding="utf-8") as f:
        return json.load(f)


def load_all_blockchains(
    sessions_dir: Optional[Path] = None,
) -> Dict[str, Dict[str, Any]]:
    """Load blockchain.json from all sessions.

    Returns a dict mapping session_name -> parsed blockchain data.
    """
    sessions = discover_sessions(sessions_dir)
    result = {}

    for sess in sessions:
        bc_path = sess["path"] / "blockchain.json"  # a missing file raises in load_blockchain
        data = load_blockchain(bc_path)
        if data:
            result[sess["name"]] = data

    return result


# ---------------------------------------------------------------------------
# Adaptive difficulty log
# ---------------------------------------------------------------------------

def load_adaptive_log(
    bc_path: Path,
) -> pd.DataFrame:
    """Extract adaptive difficulty adjustment_log from a blockchain.json file.

    Returns a DataFrame with columns: block_index, timestamp, old_difficulty,
    new_difficulty, reason, tx_count, mining_time_ms.
    """
    data = load_blockchain(bc_path)
    if not data:
        return pd.DataFrame()

    adj_log = data.get("adaptive_difficulty", {}).get("adjustment_log", [])
    if not adj_log:
        return pd.DataFrame()

    return pd.DataFrame(adj_log)


def load_all_adaptive_logs(
    sessions_dir: Optional[Path] = None,
) -> pd.DataFrame:
    """Load and merge adaptive difficulty logs from all sessions.

    Adds a 'session' column.
    """
    sessions = discover_sessions(sessions_dir)
    frames = []

    for sess in sessions:
        bc_path = sess["path"] / "blockchain.json"  # a missing file raises in load_blockchain
        df = load_adaptive_log(bc_path)
        if not df.empty:
            df["session"] = sess["name"]
            frames.append(df)

    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True)


# ---------------------------------------------------------------------------
# Transaction extraction
# ---------------------------------------------------------------------------

def extract_transactions(
    bc_data: Dict[str, Any],
) -> pd.DataFrame:
    """Extract all transactions from a parsed blockchain into a DataFrame.

    Returns columns: block_index, tx_type, agent_id, action, target_device,
    confidence, timestamp.
    """
    chain = bc_data.get("chain", [])
    rows = []

    for block in chain:
        block_idx = block.get("index", 0)
        block_ts = block.get("timestamp", 0)
        for tx in block.get("transactions", []):
            rows.append({
                "block_index": block_idx,
                "block_timestamp": block_ts,
                "tx_type": tx.get("tx_type", "unknown"),
                "agent_id": tx.get("agent_id", ""),
                "action": tx.get("action", ""),
                "target_device": tx.get("target_device", ""),
                "confidence": tx.get("confidence", 0.0),
                "timestamp": tx.get("timestamp", 0.0),
            })

    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows)


def extract_blocks(
    bc_data: Dict[str, Any],
) -> pd.DataFrame:
    """Extract block-level metadata from a parsed blockchain.

    Returns columns: index, timestamp, hash, previous_hash, nonce,
    tx_count, difficulty. The difficulty is the one the block was mined at.
    The ledger stores it as difficulty_used.
    """
    chain = bc_data.get("chain", [])
    rows = []

    for block in chain:
        rows.append({
            "index": block.get("index", 0),
            "timestamp": block.get("timestamp", 0),
            "hash": block.get("hash", ""),
            "previous_hash": block.get("previous_hash", ""),
            "nonce": block.get("nonce", 0),
            "tx_count": len(block.get("transactions", [])),
            "difficulty": block["difficulty_used"],
        })

    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Off-chain stats (all table counts)
# ---------------------------------------------------------------------------

OFFCHAIN_TABLES = [
    "telemetry_continuous",
    "telemetry_events",
    "telemetry_alerts",
    "agent_decision_outcomes",
    "agent_conflicts",
    "anomaly_log",
    "arbitration_log",
    "model_usage_log",
    "governance_log",
]


def load_offchain_stats(
    db_path: Path,
) -> Dict[str, int]:
    """Get row counts for all known off-chain tables.

    Returns a dict mapping table_name -> row_count. The count is -1 for a table
    that does not exist. A missing database file raises FileNotFoundError.
    """
    conn = connect_readonly(db_path)
    try:
        existing = {r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'")}
        counts = {}
        for table in OFFCHAIN_TABLES:
            if table in existing:
                counts[table] = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            else:
                counts[table] = -1
    finally:
        conn.close()

    return counts


# ---------------------------------------------------------------------------
# Pillar 3 evaluation session helpers
# ---------------------------------------------------------------------------

MODEL_SHORT_MAP: Dict[str, str] = {
    "25pro": "gemini-2.5-pro",
    "25flash": "gemini-2.5-flash",
    "20flash": "gemini-2.0-flash",
    "25flashlt": "gemini-2.5-flash-lite",
}

MODEL_DISPLAY_NAMES: Dict[str, str] = {
    "gemini-2.5-pro": "Gemini 2.5 Pro",
    "gemini-2.5-flash": "Gemini 2.5 Flash",
    "gemini-2.0-flash": "Gemini 2.0 Flash",
    "gemini-2.5-flash-lite": "Gemini 2.5 Flash Lite",
}

# Consistent ordering for plots (highest to lowest tier)
MODEL_ORDER = [
    "gemini-2.5-pro",
    "gemini-2.5-flash",
    "gemini-2.0-flash",
    "gemini-2.5-flash-lite",
]

# The eight recorded multi-agent sessions: four models, baseline and threat
EXPECTED_EVAL_SESSIONS = sorted(
    f"eval_p3_{short}_{condition}"
    for short in MODEL_SHORT_MAP
    for condition in ("baseline", "threat")
)


def require_sessions(sessions: List[Dict[str, Any]], expected: List[str], what: str) -> None:
    """Stop unless exactly the expected sessions are present, each with its database and ledger."""
    found = sorted(s["name"] for s in sessions)
    if found != expected:
        raise FileNotFoundError(
            f"The {what} session folders are not the expected {len(expected)}. "
            f"Missing: {sorted(set(expected) - set(found))}. "
            f"Unexpected: {sorted(set(found) - set(expected))}."
        )
    for sess in sessions:
        for key, fname in (("has_db", "offchain.db"), ("has_blockchain", "blockchain.json")):
            if not sess[key]:
                raise FileNotFoundError(f"Missing file in a session folder: {sess['name']}/{fname}")


def parse_session_name(name: str) -> Dict[str, str]:
    """Parse an eval session name into components.

    Example: 'eval_p3_25pro_baseline' -> {
        'model': 'gemini-2.5-pro',
        'model_short': '25pro',
        'condition': 'baseline',
        'display_name': 'Gemini 2.5 Pro',
    }
    """
    parts = name.split("_")
    # Expected: eval_p3_{model_short}_{condition}
    if len(parts) < 4 or parts[0] != "eval" or parts[1] != "p3":
        return {"model": "unknown", "model_short": "unknown",
                "condition": "unknown", "display_name": "Unknown"}

    model_short = parts[2]
    condition = parts[3]
    model = MODEL_SHORT_MAP.get(model_short, "unknown")
    display_name = MODEL_DISPLAY_NAMES.get(model, model)

    return {
        "model": model,
        "model_short": model_short,
        "condition": condition,
        "display_name": display_name,
    }


def filter_eval_sessions(
    sessions_dir: Optional[Path] = None,
) -> List[Dict[str, Any]]:
    """Return only Pillar 3 evaluation sessions (eval_p3_* pattern).

    Each dict includes standard discover_sessions() keys plus parsed
    model/condition metadata.

    Raises FileNotFoundError unless exactly the eight expected sessions are
    present, each with its database and its ledger file.
    """
    all_sessions = discover_sessions(sessions_dir)
    eval_sessions = []

    for sess in all_sessions:
        if sess["name"].startswith("eval_p3_"):
            parsed = parse_session_name(sess["name"])
            sess.update(parsed)
            eval_sessions.append(sess)

    require_sessions(eval_sessions, EXPECTED_EVAL_SESSIONS, "multi-agent")
    return eval_sessions


def load_model_usage(
    sessions_dir: Optional[Path] = None,
) -> pd.DataFrame:
    """Load and merge model_usage_log from all eval_p3_* sessions.

    Adds session, model, condition columns.
    """
    sessions = filter_eval_sessions(sessions_dir)
    frames = []

    for sess in sessions:
        db_path = sess["path"] / "offchain.db"  # a missing file raises in load_offchain_table
        df = load_offchain_table(db_path, "model_usage_log")
        if not df.empty:
            df["session"] = sess["name"]
            df["model"] = sess["model"]
            df["condition"] = sess["condition"]
            frames.append(df)

    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True)


def load_all_reasoning(
    sessions_dir: Optional[Path] = None,
) -> pd.DataFrame:
    """Load and merge reasoning_log from all eval_p3_* sessions."""
    sessions = filter_eval_sessions(sessions_dir)
    frames = []

    for sess in sessions:
        db_path = sess["path"] / "offchain.db"  # a missing file raises in load_offchain_table
        df = load_offchain_table(db_path, "reasoning_log")
        if not df.empty:
            df["session"] = sess["name"]
            df["model"] = sess["model"]
            df["condition"] = sess["condition"]
            frames.append(df)

    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True)


def load_all_alerts(
    sessions_dir: Optional[Path] = None,
) -> pd.DataFrame:
    """Load and merge telemetry_alerts from all eval_p3_* sessions."""
    sessions = filter_eval_sessions(sessions_dir)
    frames = []

    for sess in sessions:
        db_path = sess["path"] / "offchain.db"  # a missing file raises in load_offchain_table
        df = load_offchain_table(db_path, "telemetry_alerts")
        if not df.empty:
            df["session"] = sess["name"]
            df["model"] = sess["model"]
            df["condition"] = sess["condition"]
            frames.append(df)

    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True)


def load_eval_decisions(
    sessions_dir: Optional[Path] = None,
) -> pd.DataFrame:
    """Load decisions from eval_p3_* sessions only, with model/condition columns."""
    sessions = filter_eval_sessions(sessions_dir)
    frames = []

    for sess in sessions:
        db_path = sess["path"] / "offchain.db"  # a missing file raises in load_offchain_table
        df = load_offchain_table(db_path, "agent_decision_outcomes")
        if not df.empty:
            df["session"] = sess["name"]
            df["model"] = sess["model"]
            df["condition"] = sess["condition"]
            df["display_name"] = sess["display_name"]
            frames.append(df)

    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True)


def load_eval_conflicts(
    sessions_dir: Optional[Path] = None,
) -> pd.DataFrame:
    """Load conflicts from eval_p3_* sessions only, with model/condition columns."""
    sessions = filter_eval_sessions(sessions_dir)
    frames = []

    for sess in sessions:
        db_path = sess["path"] / "offchain.db"  # a missing file raises in load_offchain_table
        df = load_offchain_table(db_path, "agent_conflicts")
        if not df.empty:
            df["session"] = sess["name"]
            df["model"] = sess["model"]
            df["condition"] = sess["condition"]
            frames.append(df)

    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True)


def load_eval_blockchains(
    sessions_dir: Optional[Path] = None,
) -> Dict[str, Dict[str, Any]]:
    """Load blockchain data from eval_p3_* sessions only."""
    sessions = filter_eval_sessions(sessions_dir)
    result = {}

    for sess in sessions:
        bc_path = sess["path"] / "blockchain.json"  # a missing file raises in load_blockchain
        data = load_blockchain(bc_path)
        if data:
            result[sess["name"]] = data

    return result
