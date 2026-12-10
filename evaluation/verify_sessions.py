#!/usr/bin/env python3
"""Check the 18 recorded sessions from their stored data.

The script first checks that evaluation/sessions/ holds exactly the 18 expected
session folders, each with its six files. It stops with an error if a folder or
a file is missing or if there is an extra folder.

For every session it then checks the following. No stored hash is trusted.

  1. block order    The block indices are 0, 1, 2 and so on, with no gap and no repeat.
  2. hash links     Each block names the hash of the block before it.
  3. block hashes   Every block hash is computed again from the block content.
  4. proof of work  Every hash starts with as many zeros as the block's difficulty_used.
  5. signatures     Every agent transaction has an Ed25519 signature. It is verified
                    with the public key of that agent in the ledger's registry.
  6. anchors        For every telemetry anchor on the ledger, each telemetry row is
                    hashed again from its stored readings. The Merkle root is built
                    again from those hashes. It is compared with the root on the
                    ledger and with the root in the off-chain anchor table.
  7. decisions      Every accepted row of agent_decision_outcomes is compared with
                    its ledger transaction: agent, action, device and confidence.
                    Rows that were not accepted are compared with the ledger's list
                    of rejected transactions.
  8. reasoning text The sha256 of every stored reasoning text equals its stored
                    reasoning_hash. Every ledger transaction has such a text.

The hash and signature definitions are the released engine's own functions in
engine/blockchain.py and engine/offchain.py. The release's own checks do less.
Its chain validator checks hash links and block hashes, but not proof of work or
signatures. Its anchor check compares stored record hashes with an off-chain copy
of the root.

What the checks cover. A block hash covers the index, the previous hash, the
nonce, the timestamp and the transactions of the block. A transaction is covered
by its signature: agent, action, device, parameters, confidence, reasoning hash,
type and timestamp. The device, readings and timestamp of every telemetry row are
covered by the anchors. Check 7 covers the agent, action, device and confidence
of every decision row and whether it was accepted. Check 8 covers the reasoning
texts.

What no check covers. These items sit outside every hash and signature:
  - in the ledger file: difficulty_used of a block, the adaptive-difficulty log,
    the conflicts list, permissions, priorities, the reason stored with a
    rejected transaction, and registry entries that check 5 does not use
  - in the database: the tables model_usage_log, arbitration_log,
    agent_conflicts, anomaly_log, conversation_log, governance_log and
    mcp_health_log; in telemetry_anchors every column other than the batch id,
    the root and the block index; the columns reasoning_summary, conflict and
    timestamp of agent_decision_outcomes; the columns of reasoning_log other
    than the text and its hash
  - the files home_config.json, model_assignments.json, preferences.json and
    session_meta.json
A change in one of them is not found. Anything not named under "What the checks
cover" is not covered. One exception: a difficulty_used value set higher than
the leading zeros of the block hash fails check 4.

A pass means the checked content is consistent with itself. It does not protect
against someone who rewrites a whole ledger. The proof of work is light, and the
agents' private keys were stored unencrypted next to the sessions. Those key
files are not part of this package.

Nothing is written. No model is called. Exit code 0 if every check passes, 1 otherwise.

Usage, from the repository root:
    python evaluation/verify_sessions.py
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.dont_write_bytecode = True

EVAL_DIR = Path(__file__).resolve().parent
PROJECT_DIR = EVAL_DIR.parent
SESS = EVAL_DIR / "sessions"

sys.path.insert(0, str(PROJECT_DIR / "engine"))
from blockchain import Block, verify_signature  # noqa: E402
from offchain import classify_device, hash_row, merkle_root  # noqa: E402

TELEMETRY_TABLES = ("telemetry_continuous", "telemetry_events", "telemetry_alerts")
EXPECTED_SESSIONS = sorted(
    [f"eval_p3_{model}_{cond}" for model in ("20flash", "25flash", "25flashlt", "25pro") for cond in ("baseline", "threat")]
    + [f"sysval_{cond}_{rep:02d}" for cond in ("baseline", "threat") for rep in range(1, 6)])
SESSION_FILES = ("blockchain.json", "offchain.db", "home_config.json", "model_assignments.json",
                 "preferences.json", "session_meta.json")
ERROR_KEYS = ("index_errors", "link_errors", "hash_errors", "pow_errors", "sig_bad", "sig_missing",
              "row_hash_errors", "merkle_bad", "offchain_root_mismatch", "block_link_mismatch",
              "anchors_only_offchain", "decision_mismatch", "text_hash_errors", "tx_without_text")


def open_readonly(path: Path) -> sqlite3.Connection:
    if not path.is_file():
        raise FileNotFoundError(f"Session database not found: {path}")
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)


def row_label(table: str, device_type: str, readings_json: str) -> str:
    """The label the engine hashed the row with.

    The engine hashes a row with the class of its device: continuous, alert or
    event. It does not use the name of the table. A smoke or gas detector with no
    active alert is stored in telemetry_events and hashed with the label alert.
    """
    if table == "telemetry_continuous":
        return "continuous"
    if table == "telemetry_alerts":
        return "alert"
    return "alert" if classify_device(device_type, json.loads(readings_json)) == "alert" else "event"


def check_session(folder: Path) -> dict:
    bc = json.loads((folder / "blockchain.json").read_bytes().decode("utf-8"))
    chain = bc["chain"]
    registry = bc["registry"]
    res = {key: 0 for key in ERROR_KEYS}
    res.update({"blocks": len(chain), "agent_tx": 0, "sig_ok": 0, "anchors_on_ledger": 0, "anchors_unsigned": 0,
                "rows": 0, "merkle_ok": 0, "decisions": 0, "texts": 0})
    onchain = {}
    ledger_tx = []
    for i, bd in enumerate(chain):
        if bd["index"] != i:
            res["index_errors"] += 1
        if i > 0 and bd["previous_hash"] != chain[i - 1]["hash"]:
            res["link_errors"] += 1
        block = Block.from_dict(bd)
        if block.compute_hash() != bd["hash"]:
            res["hash_errors"] += 1
        if not bd["hash"].startswith("0" * bd["difficulty_used"]):
            res["pow_errors"] += 1
        for tx_obj, tx in zip(block.transactions, bd["transactions"]):
            if tx["tx_type"] == "telemetry_anchor":
                res["anchors_on_ledger"] += 1
                if not tx["signature"]:
                    res["anchors_unsigned"] += 1
                onchain[tx["params"]["batch_id"]] = (tx["params"]["merkle_root"], bd["index"])
                continue
            res["agent_tx"] += 1
            ledger_tx.append(tx)
            pub = registry.get(tx["agent_id"])
            if not tx["signature"] or pub is None:
                res["sig_missing"] += 1
            elif verify_signature(bytes.fromhex(pub), bytes.fromhex(tx["signature"]), tx_obj.payload_bytes()):
                res["sig_ok"] += 1
            else:
                res["sig_bad"] += 1

    con = open_readonly(folder / "offchain.db")
    try:
        recomputed = {}
        for table in TELEMETRY_TABLES:
            for dev, dtype, rj, ts, stored, bid in con.execute(
                    f"SELECT device_id, device_type, readings_json, timestamp, data_hash, batch_id FROM {table} ORDER BY id"):
                res["rows"] += 1
                h = hash_row(row_label(table, dtype, rj), dev, rj, ts)
                if h != stored:
                    res["row_hash_errors"] += 1
                recomputed.setdefault(bid, {t: [] for t in TELEMETRY_TABLES})[table].append(h)
        offchain = {bid: (root, blk) for bid, root, blk in con.execute(
            "SELECT batch_id, merkle_root, block_index FROM telemetry_anchors")}
        accepted = con.execute(
            "SELECT agent_id, action, target_device, confidence FROM agent_decision_outcomes "
            "WHERE accepted = 1 ORDER BY id").fetchall()
        not_accepted = con.execute(
            "SELECT agent_id, action, target_device, confidence FROM agent_decision_outcomes "
            "WHERE accepted != 1 ORDER BY id").fetchall()
        texts = con.execute("SELECT reasoning_hash, full_text FROM reasoning_log ORDER BY id").fetchall()
    finally:
        con.close()

    # 6. anchors
    for bid, (root, block_index) in onchain.items():
        hashes = []
        for table in TELEMETRY_TABLES:
            hashes += recomputed.get(bid, {}).get(table, [])
        if merkle_root(hashes) == root:
            res["merkle_ok"] += 1
        else:
            res["merkle_bad"] += 1
        if bid not in offchain or offchain[bid][0] != root:
            res["offchain_root_mismatch"] += 1
        if bid not in offchain or offchain[bid][1] != block_index:
            res["block_link_mismatch"] += 1
    res["anchors_only_offchain"] = len(set(offchain) - set(onchain))

    # 7. decision rows against the ledger, in order
    res["decisions"] = len(accepted) + len(not_accepted)
    on_ledger = [(t["agent_id"], t["action"], t["target_device"], t["confidence"]) for t in ledger_tx]
    rejected = [(r["tx"]["agent_id"], r["tx"]["action"], r["tx"]["target_device"], r["tx"]["confidence"])
                for r in bc["rejected"]]
    for rows, ledger_rows in ((accepted, on_ledger), (not_accepted, rejected)):
        res["decision_mismatch"] += abs(len(rows) - len(ledger_rows))
        res["decision_mismatch"] += sum(1 for a, b in zip(rows, ledger_rows) if tuple(a) != b)

    # 8. reasoning texts
    res["texts"] = len(texts)
    stored_hashes = set()
    for stored_hash, full_text in texts:
        stored_hashes.add(stored_hash)
        if hashlib.sha256((full_text or "").encode()).hexdigest() != stored_hash:
            res["text_hash_errors"] += 1
    res["tx_without_text"] = sum(1 for t in ledger_tx if t["reasoning_hash"] not in stored_hashes)

    res["passed"] = all(res[key] == 0 for key in ERROR_KEYS)
    return res


def main() -> int:
    if not SESS.is_dir():
        raise FileNotFoundError(f"Sessions folder not found: {SESS}")
    found = sorted(p.name for p in SESS.iterdir() if p.is_dir())
    missing = sorted(set(EXPECTED_SESSIONS) - set(found))
    extra = sorted(set(found) - set(EXPECTED_SESSIONS))
    missing_files = [f"{name}/{fname}" for name in found if name in EXPECTED_SESSIONS
                     for fname in SESSION_FILES if not (SESS / name / fname).is_file()]
    print(f"session folders found: {len(found)} | expected: {len(EXPECTED_SESSIONS)}")
    if missing or extra or missing_files:
        print("FAILED: the session folders are not the expected set.")
        print(f"  missing folders:    {missing}")
        print(f"  unexpected folders: {extra}")
        print(f"  missing files:      {missing_files}")
        return 1

    print(f"{'session':28}{'blocks':>7}{'index':>6}{'link':>5}{'hash':>5}{'pow':>4}{'agent tx':>9}{'sig ok':>7}"
          f"{'sig bad':>8}{'no sig':>7}{'anchors':>8}{'rows':>6}{'row hash':>9}{'root ok':>8}{'root bad':>9}"
          f"{'decisions':>10}{'dec diff':>9}{'texts':>6}{'text diff':>10}  result")
    print("Error counts: index, link, hash, pow, sig bad, no sig, row hash, root bad, dec diff, text diff. A pass needs 0 in each.")
    total = {"blocks": 0, "agent_tx": 0, "sig_ok": 0, "anchors_on_ledger": 0, "rows": 0, "merkle_ok": 0,
             "anchors_unsigned": 0, "decisions": 0, "decision_mismatch": 0, "texts": 0, "text_hash_errors": 0,
             "tx_without_text": 0}
    passed = 0
    for name in EXPECTED_SESSIONS:
        r = check_session(SESS / name)
        passed += r["passed"]
        for key in total:
            total[key] += r[key]
        print(f"{name:28}{r['blocks']:7d}{r['index_errors']:6d}{r['link_errors']:5d}{r['hash_errors']:5d}"
              f"{r['pow_errors']:4d}{r['agent_tx']:9d}{r['sig_ok']:7d}{r['sig_bad']:8d}{r['sig_missing']:7d}"
              f"{r['anchors_on_ledger']:8d}{r['rows']:6d}{r['row_hash_errors']:9d}{r['merkle_ok']:8d}{r['merkle_bad']:9d}"
              f"{r['decisions']:10d}{r['decision_mismatch']:9d}{r['texts']:6d}{r['text_hash_errors'] + r['tx_without_text']:10d}  "
              f"{'PASS' if r['passed'] else 'FAIL'}")
    print()
    print(f"ledgers that pass every check: {passed} of {len(EXPECTED_SESSIONS)}")
    print(f"blocks checked: {total['blocks']}")
    print(f"agent signatures verified: {total['sig_ok']} of {total['agent_tx']} agent transactions")
    print(f"telemetry rows hashed again: {total['rows']}")
    print(f"anchor roots built again from the readings and matched on the ledger: {total['merkle_ok']} of {total['anchors_on_ledger']}")
    print(f"anchor transactions without a signature, as the engine writes them: {total['anchors_unsigned']} of {total['anchors_on_ledger']}")
    print(f"decision rows compared with the ledger: {total['decisions']} | differences: {total['decision_mismatch']}")
    print(f"reasoning texts hashed again: {total['texts']} | differences: {total['text_hash_errors']} | "
          f"ledger transactions without a stored text: {total['tx_without_text']}")
    return 0 if passed == len(EXPECTED_SESSIONS) else 1


if __name__ == "__main__":
    sys.exit(main())
