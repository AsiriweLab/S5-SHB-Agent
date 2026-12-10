#!/usr/bin/env python3
"""Recompute the numbers that the article's evaluation reports.

Every value printed here is computed when the script runs, from
  - the stored result files in evaluation/pillar_*/results/,
  - the 18 recorded sessions in evaluation/sessions/, and
  - the released engine code in engine/ (governance section only).
No result value is typed in: counts, means, test statistics and the list of scheduled
threat events are all read from the files (the threat events from THREAT_SCHEDULE in
pillar_3_multi_agent/helpers/threat_injector.py). No model is called and no network is
used. Nothing in this folder is written. One check (G4) writes a small preferences file
into a temporary folder made with `tempfile` and removes it again.

Usage (from the repository root, after the install steps in evaluation/README.md):
    python evaluation/paper_numbers.py > my_paper_numbers.txt

The output of our own run is stored in evaluation/paper_numbers_output.txt.
Sections: G = governance, B = blockchain, M = multi-agent sessions,
S = system-validation sessions, X = all 18 sessions.
"""
from __future__ import annotations

import datetime as dt
import json
import math
import platform
import re
import sqlite3
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import quote

import numpy as np
import pandas as pd
import scipy
from scipy import stats

sys.stdout.reconfigure(encoding="utf-8")
sys.dont_write_bytecode = True

EVAL_DIR = Path(__file__).resolve().parent
PROJECT_DIR = EVAL_DIR.parent
SESS = EVAL_DIR / "sessions"
P1R = EVAL_DIR / "pillar_1_governance" / "results"
P2R = EVAL_DIR / "pillar_2_blockchain" / "results"

LLM7 = ("safety-agent-001", "health-agent-002", "security-agent-003", "privacy-agent-004",
        "energy-agent-005", "climate-agent-006", "maintenance-agent-007")
ANOMALY = "anomaly-agent-009"
ARBITER = "arbitration-agent-010"
CFG = ["A", "B", "C", "D", "E"]
MODEL_OF = {"20flash": "gemini-2.0-flash", "25flash": "gemini-2.5-flash",
            "25flashlt": "gemini-2.5-flash-lite", "25pro": "gemini-2.5-pro"}
JST = dt.timezone(dt.timedelta(hours=9))


# ----------------------------------------------------------------------------
# helpers
# ----------------------------------------------------------------------------

def head(title: str) -> None:
    print()
    print("=" * 100)
    print(title)
    print("=" * 100)


def sub(title: str) -> None:
    print()
    print("--- " + title)


def rel(path: Path) -> str:
    return path.relative_to(PROJECT_DIR).as_posix()


def db(name: str) -> sqlite3.Connection:
    """Open a session database so that the file cannot be changed."""
    path = SESS / name / "offchain.db"
    if not path.is_file():
        raise FileNotFoundError(f"Session database not found: {path}")
    posix = path.resolve().as_posix()
    if not posix.startswith("/"):
        posix = "/" + posix
    return sqlite3.connect("file://" + quote(posix, safe="/:") + "?mode=ro&immutable=1", uri=True)


def q(name: str, sql: str, params: tuple = ()) -> list:
    con = db(name)
    try:
        return con.execute(sql, params).fetchall()
    finally:
        con.close()


_LEDGERS: dict = {}


def ledger(name: str) -> dict:
    if name not in _LEDGERS:
        _LEDGERS[name] = json.loads((SESS / name / "blockchain.json").read_bytes().decode("utf-8"))
    return _LEDGERS[name]


def agent_blocks(name: str) -> list:
    """Blocks that hold agent_action transactions, in order. The k-th such block is cycle k."""
    return [b for b in ledger(name)["chain"]
            if any(t.get("tx_type") == "agent_action" for t in b["transactions"])]


def cohens_d(a, b) -> float:
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    sp = math.sqrt(((len(a) - 1) * a.var(ddof=1) + (len(b) - 1) * b.var(ddof=1)) / (len(a) + len(b) - 2))
    return float((a.mean() - b.mean()) / sp)


def mwu(a, b):
    res = stats.mannwhitneyu(a, b, alternative="two-sided")
    return float(res.statistic), float(res.pvalue)


def session_names(prefix: str = "") -> list:
    if not SESS.is_dir():
        raise FileNotFoundError(f"Sessions folder not found: {SESS}")
    return sorted(p.name for p in SESS.iterdir() if p.is_dir() and p.name.startswith(prefix))


def all_telemetry(name: str) -> list:
    """(table, device_id, readings dict, batch_id) for every stored telemetry row."""
    out = []
    con = db(name)
    try:
        for table in ("telemetry_continuous", "telemetry_events", "telemetry_alerts"):
            for dev, rj, bid in con.execute(f"SELECT device_id, readings_json, batch_id FROM {table} ORDER BY id"):
                out.append((table, dev, json.loads(rj), bid))
    finally:
        con.close()
    return out


P3 = session_names("eval_p3_")
SV = session_names("sysval_")
ALL = session_names()

print("paper_numbers.py: numbers of the article's evaluation, recomputed from the packaged data")
print(f"run date: {dt.datetime.now().strftime('%Y-%m-%d %H:%M')} local time")
print(f"Python {platform.python_version()} | numpy {np.__version__} | pandas {pd.__version__} | scipy {scipy.__version__}")
print(f"sessions found: {len(ALL)} ({len(P3)} multi-agent, {len(SV)} system validation)")
EXPECTED_SESSIONS = sorted(
    [f"eval_p3_{m}_{c}" for m in MODEL_OF for c in ("baseline", "threat")]
    + [f"sysval_{c}_{i:02d}" for c in ("baseline", "threat") for i in range(1, 6)])
if ALL != EXPECTED_SESSIONS:
    raise SystemExit(
        "The session folders in evaluation/sessions/ are not the expected 18.\n"
        f"  missing:    {sorted(set(EXPECTED_SESSIONS) - set(ALL))}\n"
        f"  unexpected: {sorted(set(ALL) - set(EXPECTED_SESSIONS))}")
for _name in ALL:
    for _file in ("blockchain.json", "offchain.db", "home_config.json"):
        if not (SESS / _name / _file).is_file():
            raise SystemExit(f"Missing file in a session folder: {_name}/{_file}")


def load_threat_schedule() -> dict:
    """THREAT_SCHEDULE of the recording scripts, read from the packaged module file."""
    import importlib.util
    path = EVAL_DIR / "pillar_3_multi_agent" / "helpers" / "threat_injector.py"
    spec = importlib.util.spec_from_file_location("threat_injector_for_paper_numbers", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.THREAT_SCHEDULE


THREAT_SCHEDULE = load_threat_schedule()
FIRST_EVENT_CYCLE = min(THREAT_SCHEDULE)


# ============================================================================
# G. GOVERNANCE
# ============================================================================
head("G. GOVERNANCE (engine code in engine/, stored grid in pillar_1_governance/results/)")

sys.path.insert(0, str(PROJECT_DIR / "engine"))
import config as engine_config  # noqa: E402
from governance_contract import GovernanceContract  # noqa: E402
from model_router import ModelRouter  # noqa: E402
from resident_preferences import (  # noqa: E402
    LOCKED_PARAMETERS, TIER_MAP, VALIDATION_RULES, ResidentPreferences,
)
import copy  # noqa: E402

print("engine modules used:", rel(Path(engine_config.__file__)), "and resident_preferences.py, governance_contract.py, model_router.py")

sub("G1. Key counts and the three computed scores (resident_preferences.py: TIER_MAP, LOCKED_PARAMETERS, VALIDATION_RULES)")
tier_counts = Counter(TIER_MAP.values())
n_locked = len(LOCKED_PARAMETERS)
n_total = len(TIER_MAP) + n_locked
print(f"keys per tier: tier 1 = {tier_counts[1]}, tier 2 = {tier_counts[2]}, tier 3 = {tier_counts[3]}, "
      f"tier 4 (locked) = {n_locked} | total = {n_total} | adjustable = {len(TIER_MAP)}")
t12 = tier_counts[1] + tier_counts[2]
t123 = t12 + tier_counts[3]
print(f"resident authority, tiers 1 and 2 only: {t12} of {n_total} = {t12 / n_total:.3f}")
print(f"resident authority, tiers 1 to 3 (every key a resident can change): {t123} of {n_total} = {t123 / n_total:.3f}")
props = [tier_counts[1] / n_total, tier_counts[2] / n_total, tier_counts[3] / n_total, n_locked / n_total]
entropy = -sum(p * math.log2(p) for p in props if p > 0)
print(f"governance granularity: entropy of the four tier sizes = {entropy:.4f} bits, maximum = {math.log2(4):.4f}, "
      f"normalised = {entropy / math.log2(4):.3f}")
print(f"validation coverage: adjustable keys that carry a typed rule = {len(VALIDATION_RULES)} of {len(TIER_MAP)} "
      f"= {len(VALIDATION_RULES) / len(TIER_MAP):.3f}")
for tier in (1, 2, 3):
    keys = [k for k, t in TIER_MAP.items() if t == tier]
    with_rule = [k for k in keys if k in VALIDATION_RULES]
    print(f"   tier {tier}: typed rules on {len(with_rule)} of {len(keys)} keys")

sub("G2. Executed check: can a locked key be changed through the governance interface?")
prefs = ResidentPreferences()
gc = GovernanceContract(prefs, ModelRouter())
rejected = 0
for key, locked in LOCKED_PARAMETERS.items():
    if isinstance(locked, bool):
        attempt = not locked
    elif isinstance(locked, (int, float)):
        attempt = locked + 1
    else:
        attempt = "flash" if locked != "flash" else "pro"
    r_contract = gc.apply_preference_change(key, attempt)
    r_direct = prefs.set(key, attempt)
    unchanged = prefs.get(key) == locked
    ok = (not r_contract["success"]) and (not r_direct["success"]) and unchanged
    rejected += ok
    print(f"   {key:28} locked value {locked!r:6} attempt {attempt!r:7} contract accepted={r_contract['success']} "
          f"direct set accepted={r_direct['success']} value unchanged={unchanged}")
print(f"locked keys whose change was rejected by both calls: {rejected} of {n_locked}")
print("This shows that the stored value of a locked key cannot be changed through these calls.")
print("It does not show that each locked value is enforced where it would matter. See README Section 10.")

sub("G3. Executed check: which attempts are written to the contract's change log?")
prefs = ResidentPreferences()
gc = GovernanceContract(prefs, ModelRouter())
attempts = [
    ("comfort_vs_energy", 0.7, "valid value"),
    ("preferred_temp", 21.0, "valid value"),
    ("safety_priority", 0.5, "locked key"),
    ("comfort_vs_energy", 1.5, "above the allowed range"),
    ("preferred_brightness", "bright", "wrong type"),
    ("no_such_key", 1, "unknown key"),
]
n_ok = 0
for key, value, what in attempts:
    r = gc.apply_preference_change(key, value)
    n_ok += bool(r["success"])
    print(f"   apply_preference_change({key!r}, {value!r})  [{what}]: accepted={r['success']}  reason={r.get('reason')}")
log = gc.change_log
print(f"attempts: {len(attempts)} | accepted: {n_ok} | rejected: {len(attempts) - n_ok} | "
      f"entries in the change log: {len(log)} (types: {sorted({e['type'] for e in log})})")
print("Accepted changes are logged. Rejected attempts leave no log entry.")

sub("G4. Executed checks: limits of the validation")
prefs = ResidentPreferences()
gc = GovernanceContract(prefs, ModelRouter())
r = gc.apply_preference_change("comfort_vs_energy", float("nan"))
print(f"   apply_preference_change('comfort_vs_energy', nan): accepted={r['success']}  new_value={r.get('new_value')}")
gc.apply_preference_change("security_vs_privacy", float("nan"))
defs = copy.deepcopy(engine_config.AGENT_DEFINITIONS)
prefs.apply_to_agent_priorities(defs)
print("   priorities after both sliders were set to nan: "
      + ", ".join(f"{a.split('-')[0]}={defs[a]['priority']}" for a in
                  ("safety-agent-001", "security-agent-003", "privacy-agent-004", "energy-agent-005", "climate-agent-006")))
prefs_b = ResidentPreferences()
gc_b = GovernanceContract(prefs_b, ModelRouter())
r = gc_b.apply_preference_change("preferred_brightness", True)
print(f"   apply_preference_change('preferred_brightness', True): accepted={r['success']}  (a boolean passes the integer check)")
with tempfile.TemporaryDirectory() as tmp:
    pfile = Path(tmp) / "preferences.json"
    pfile.write_text(json.dumps({"security_vs_privacy": 3.0, "comfort_vs_energy": -2.0}), encoding="utf-8")
    loaded = ResidentPreferences(str(pfile))
    defs2 = copy.deepcopy(engine_config.AGENT_DEFINITIONS)
    loaded.apply_to_agent_priorities(defs2)
print("   preferences file with security_vs_privacy=3.0 and comfort_vs_energy=-2.0 (both outside 0 to 1): "
      f"loaded values = ({loaded.get('security_vs_privacy')}, {loaded.get('comfort_vs_energy')}) | resulting priorities: "
      + ", ".join(f"{a.split('-')[0]}={defs2[a]['priority']}" for a in
                  ("safety-agent-001", "security-agent-003", "privacy-agent-004", "energy-agent-005", "climate-agent-006")))
print("Values passed through apply_preference_change or set are range-checked. One exception: nan passes.")
print("Values read from a preferences file are not checked.")

sub("G5. Slider sweep (stored grid: " + rel(P1R / "exp_1_2_priority_grid.csv") + ")")
grid = pd.read_csv(P1R / "exp_1_2_priority_grid.csv")
roles = [c for c in grid.columns if c not in ("comfort_vs_energy", "security_vs_privacy")]
print(f"grid points: {len(grid)} ({grid.comfort_vs_energy.nunique()} x {grid.security_vs_privacy.nunique()}) | agents: {len(roles)}")
fixed = [r for r in roles if grid[r].min() == grid[r].max()]
moving = [r for r in roles if grid[r].min() != grid[r].max()]
print("agents with the same priority at every grid point (" + str(len(fixed)) + "): "
      + ", ".join(f"{r} {grid[r].iloc[0]}" for r in fixed))
print("agents whose priority changes (" + str(len(moving)) + "): "
      + ", ".join(f"{r} {grid[r].min()} to {grid[r].max()}" for r in moving))
others = [r for r in roles if r != "safety"]
print(f"safety priority: {grid['safety'].min()} to {grid['safety'].max()} | "
      f"grid points where another agent is above safety: {int((grid[others].max(axis=1) > grid['safety']).sum())}")
tie = grid[grid["security"] == grid["safety"]]
print(f"grid points where security equals safety: {len(tie)} "
      f"(security_vs_privacy values there: {sorted(tie.security_vs_privacy.unique().tolist())})")
above_health = grid[grid["security"] > grid["health"]]
print(f"grid points where security is above health ({grid['health'].iloc[0]}): {len(above_health)} of {len(grid)} "
      f"(security_vs_privacy values there: {sorted(above_health.security_vs_privacy.unique().tolist())})")
for other in ("arbitration", "anomaly", "nlu"):
    print(f"grid points where security is above {other} ({grid[other].iloc[0]}): {int((grid['security'] > grid[other]).sum())}")
default = grid[(grid.comfort_vs_energy == 0.5) & (grid.security_vs_privacy == 0.5)].iloc[0]
base = {a.split("-")[0]: d["priority"] for a, d in engine_config.AGENT_DEFINITIONS.items()}
same_default = all(abs(float(default[r]) - float(base[r])) < 1e-12 for r in roles)
print(f"grid point (0.5, 0.5) equals the engine's default priorities (config.AGENT_DEFINITIONS): {same_default}")
# recompute the whole grid from the engine and compare with the stored file
mismatch = 0
for _, row in grid.iterrows():
    p = ResidentPreferences()
    p.set("comfort_vs_energy", float(row.comfort_vs_energy))
    p.set("security_vs_privacy", float(row.security_vs_privacy))
    d = copy.deepcopy(engine_config.AGENT_DEFINITIONS)
    p.apply_to_agent_priorities(d)
    for a, info in d.items():
        if abs(round(info["priority"], 4) - float(row[a.split("-")[0]])) > 1e-9:
            mismatch += 1
print(f"stored grid recomputed from the engine: {len(grid) * len(roles)} values compared, {mismatch} differ")

sub("G6. Not executed here")
print("The arbitration_mode settings 'priority' and 'ask_me' are handled in web/core/orchestrator.py.")
print("They need a running session and are not exercised by this script.")


# ============================================================================
# B. BLOCKCHAIN
# ============================================================================
head("B. BLOCKCHAIN (stored recordings in pillar_2_blockchain/results/)")
raw = pd.read_csv(P2R / "exp_2_1_raw_data.csv")
em2 = pd.read_csv(P2R / "exp_2_2_emergency_data.csv")
cost = pd.read_csv(P2R / "exp_2_3_computational_cost.csv")
foot = pd.read_csv(P2R / "exp_2_6_resource_footprint.csv")
tr = pd.read_csv(P2R / "exp_2_4_difficulty_traces.csv")
st23 = json.loads((P2R / "exp_2_3_statistics.json").read_bytes().decode("utf-8"))
st26 = json.loads((P2R / "exp_2_6_statistics.json").read_bytes().decode("utf-8"))
em1 = raw[raw["phase"] == "EMERGENCY"].copy()
names = {c: raw[raw.config == c].config_name.iloc[0] for c in CFG}
print(f"recording 1: {rel(P2R / 'exp_2_1_raw_data.csv')}: {len(raw)} blocks = {raw.config.nunique()} profiles x "
      f"{raw.run.nunique()} runs x {raw.block_global_idx.nunique()} blocks | transactions per run: "
      f"{int(raw[(raw.config == 'A') & (raw.run == 0)].tx_count.sum())}")
print(f"recording 2: {rel(P2R / 'exp_2_2_emergency_data.csv')}: {len(em2)} emergency-phase blocks = "
      f"{em2.config.nunique()} profiles x {em2.run.nunique()} runs x {em2.emergency_block_idx.nunique()} blocks")
print("The recording date and time are not stored in these files. They are documented, with the printed output of all four")
print("recordings made that day, in " + rel(P2R / "original_recordings_2026-02-26.md") + ".")

sub("B1. Table 6 (all 20 values)")
print("Latency = mean mining time per block over all blocks and runs (exp_2_1_raw_data.csv, mining_time_ms)")
print("Tput    = mean over runs of transactions / total mining time (exp_2_3_computational_cost.csv, throughput_txps)")
print("          The same value is in exp_2_3_statistics.json under throughput_summary.mean.")
print("Mem     = mean over runs of mem_total_bytes / 1024 (exp_2_6_resource_footprint.csv)")
print("          The same value is in exp_2_6_statistics.json under summary.memory_kb.mean.")
print("Emrg    = mean mining time per block in the emergency phase (exp_2_1_raw_data.csv)")
print(f"{'Cfg':4}{'Type':26}{'Latency ms/blk':>16}{'Tput tx/s':>12}{'Mem KB':>9}{'Emrg ms':>10}   stored-json check (Tput, Mem)")
for c in CFG:
    lat = raw[raw.config == c].mining_time_ms.mean()
    tput = cost[cost.config == c].throughput_txps.mean()
    mem = foot[foot.config == c].mem_total_bytes.mean() / 1024
    emrg = em1[em1.config == c].mining_time_ms.mean()
    print(f"{c:4}{names[c]:26}{lat:16.4f}{tput:12.4f}{mem:9.4f}{emrg:10.4f}   "
          f"{st23['throughput_summary'][c]['mean']:.4f}, {st26['summary'][c]['memory_kb']['mean']:.4f}")
print("Throughput recomputed from recording 1 (transactions of the run / run total), mean over runs: "
      + ", ".join(f"{c} {np.mean([g.tx_count.sum() / (g.mining_time_ms.sum() / 1000) for _, g in raw[raw.config == c].groupby('run')]):.2f}"
                  for c in CFG))
stor = {c: foot[foot.config == c].storage_bytes.mean() / 1024 for c in CFG}
mem_all = {c: foot[foot.config == c].mem_total_bytes.mean() / 1024 for c in CFG}
print(f"memory, mean per profile: {min(mem_all.values()):.2f} to {max(mem_all.values()):.2f} KB | "
      f"serialised storage, mean per profile: {min(stor.values()):.2f} to {max(stor.values()):.2f} KB | blocks per chain "
      f"(with the genesis block): {sorted(foot.n_blocks.unique().tolist())}")
print("Memory is the size of the chain, pending, rejected, registry and conflict objects as sys.getsizeof reports it.")
print("The value depends on the Python version. See README Sections 6 and 9.")

sub("B2. Emergency-phase mean mining time per block (ms), the two stored recordings")
print(f"{'Cfg':4}{'recording 1':>14}{'recording 2':>14}{'ratio 1/2':>11}")
for c in CFG:
    m1 = em1[em1.config == c].mining_time_ms.mean()
    m2 = em2[em2.config == c].mining_time_ms.mean()
    print(f"{c:4}{m1:14.2f}{m2:14.2f}{m1 / m2:11.2f}")
print("transactions per emergency block: recording 1", em1[(em1.config == "A") & (em1.run == 0)].tx_count.tolist(),
      "| recording 2", em2[(em2.config == "A") & (em2.run == 0)].tx_count.tolist())

sub(f"B3. Whole-run mining time per profile in recording 1 (ms), mean over the {raw.run.nunique()} runs")
tot = raw.groupby(["config", "run"]).mining_time_ms.sum().unstack()
print("   " + ", ".join(f"{c} {tot.loc[c].mean():.1f}" for c in CFG))
cost_tot = cost.set_index(["config", "run"]).total_time_ms.unstack()
max_dev = max(abs(float(cost_tot.loc[c, r]) - float(tot.loc[c, r])) for c in CFG for r in tot.columns)
print(f"   run totals in exp_2_3_computational_cost.csv against the run totals of recording 1: largest difference {max_dev:.4f} ms "
      "(the stored exp_2_3 files and the Tput column of Table 6 come from recording 1)")
print("   Whole-run totals of recordings 2, 3 and 4 cannot be computed from the packaged files.")
print("   Recording 2 is stored for the emergency phase only. Recordings 3 and 4 have no stored block times.")
print("   The totals that the four notebooks printed are in original_recordings_2026-02-26.md.")

sub("B4. Time per hash attempt on emergency blocks (microseconds), pooled: sum(time) / sum(nonce)")
for label, e in (("recording 1", em1), ("recording 2", em2)):
    print(f"   {label}: " + ", ".join(
        f"{c} {1000.0 * e[e.config == c].mining_time_ms.sum() / e[e.config == c].nonce.sum():.1f}" for c in CFG))
for label, e in (("recording 1", em1), ("recording 2", em2)):
    per_run = [int(round(1000.0 * g.mining_time_ms.sum() / g.nonce.sum())) for _, g in e[e.config == "A"].groupby("run")]
    print(f"   profile A, per run, {label}: {per_run}")

sub("B5. Mean hash attempts (nonces) per emergency block")
print(f"{'Cfg':4}{'recording 1':>14}{'recording 2':>14}")
for c in CFG:
    print(f"{c:4}{em1[em1.config == c].nonce.mean():14.1f}{em2[em2.config == c].nonce.mean():14.1f}")

sub("B6. Emergency phase: Mann-Whitney U test over the run means, two-sided. p x 4 is the Bonferroni correction over the four pairs shown")


def run_means(e, c, col):
    return e[e.config == c].groupby("run")[col].mean().to_numpy()


PAIRS = (("C", "A"), ("D", "A"), ("C", "B"), ("D", "B"))
for label, e, col in (("recording 1, mining time", em1, "mining_time_ms"),
                      ("recording 2, mining time", em2, "mining_time_ms"),
                      ("recording 1, hash attempts (independent of machine speed)", em1, "nonce"),
                      ("recording 2, hash attempts (independent of machine speed)", em2, "nonce")):
    print(f"   {label}")
    for a, b in PAIRS:
        x, y = run_means(e, a, col), run_means(e, b, col)
        u, p = mwu(x, y)
        print(f"      {a} vs {b}: n = {len(x)}, {len(y)} | means {x.mean():9.2f} vs {y.mean():9.2f} | U = {u:5.1f} | "
              f"p = {p:.6f} | p x 4 = {min(1.0, 4 * p):.4f}")

sub("B7. Difficulty per block (recording 1) and expected work")
same_all = True
for c in CFG:
    seqs = {tuple(g.sort_values("block_global_idx").difficulty.tolist()) for _, g in raw[raw.config == c].groupby("run")}
    same_all &= len(seqs) == 1
    seq = list(next(iter(seqs)))
    phases = raw[(raw.config == c) & (raw.run == 0)].sort_values("block_global_idx").phase.tolist()
    by_phase = defaultdict(list)
    for ph, d_ in zip(phases, seq):
        by_phase[ph].append(d_)
    print(f"   {c} {names[c]:24} " + "  ".join(f"{ph}: {by_phase[ph]}" for ph in ("IDLE", "NORMAL", "EMERGENCY", "RECOVERY")))
RUNS = sorted(raw.run.unique().tolist())
print(f"difficulty sequence identical in all {len(RUNS)} runs of every profile: {same_all}")
same_rec = sorted(em2.run.unique().tolist()) == RUNS and all(
    em1[(em1.config == c) & (em1.run == r)].sort_values("phase_block_idx").difficulty.tolist()
    == em2[(em2.config == c) & (em2.run == r)].sort_values("emergency_block_idx").difficulty.tolist()
    for c in CFG for r in RUNS)
print(f"emergency-phase difficulty sequence identical in recordings 1 and 2: {same_rec}")
trace_same = sorted(tr.run.unique().tolist()) == RUNS and all(
    tr[(tr.config == c) & (tr.run == r)].sort_values("block_index").difficulty.tolist()
    == raw[(raw.config == c) & (raw.run == r)].sort_values("block_global_idx").difficulty.tolist()
    for c in CFG for r in RUNS)
print(f"exp_2_4_difficulty_traces.csv equals the difficulty column of recording 1: {trace_same}")
print(f"expected hash attempts for the {em1.phase_block_idx.nunique()} emergency blocks, from the difficulty sequence alone (sum of 16^d):")
work = {}
for c in CFG:
    seq = em1[(em1.config == c) & (em1.run == 0)].sort_values("phase_block_idx").difficulty.tolist()
    work[c] = sum(16 ** d_ for d_ in seq)
for c in CFG:
    print(f"   {c}: {work[c]:6d}   ratio to A: {work[c] / work['A']:.3f}")
print("overall expected hash attempts for the 20 blocks (sum of 16^d): " + ", ".join(
    f"{c} {sum(16 ** d_ for d_ in raw[(raw.config == c) & (raw.run == 0)].difficulty.tolist())}" for c in CFG))


# ============================================================================
# M. MULTI-AGENT SESSIONS
# ============================================================================
head("M. MULTI-AGENT SESSIONS (8 sessions: 4 Gemini models x baseline / threat | evaluation/sessions/eval_p3_*)")

sub("M1. Decisions, admission to the ledger, model calls, per session")
print(f"{'session':28}{'decisions':>10}{'accepted':>9}{'on ledger':>10}{'share':>8}{'blocks':>7}{'model calls':>12}{'failed':>7}")
tot_dec = tot_calls = tot_failed = 0
for n in P3:
    dec, acc = q(n, "SELECT COUNT(*), SUM(accepted) FROM agent_decision_outcomes")[0]
    calls, ok = q(n, "SELECT COUNT(*), SUM(success) FROM model_usage_log")[0]
    onl = sum(1 for b in ledger(n)["chain"] for t in b["transactions"] if t.get("tx_type") == "agent_action")
    tot_dec += dec
    tot_calls += calls
    tot_failed += calls - ok
    print(f"{n:28}{dec:10d}{acc:9d}{onl:10d}{100 * onl / dec:7.1f}%{len(ledger(n)['chain']):7d}{calls:12d}{calls - ok:7d}")
print(f"total decisions {tot_dec} | total model calls {tot_calls} | failed model calls {tot_failed}")
print("decisions that are not on the ledger (not accepted), with the reason the ledger recorded for the rejection:")
n_rejected_all = 0
for n in ALL:
    rejected = ledger(n)["rejected"]
    not_acc = q(n, "SELECT agent_id, action, target_device, confidence FROM agent_decision_outcomes WHERE accepted = 0 ORDER BY id")
    n_rejected_all += len(not_acc)
    if rejected or not_acc:
        print(f"   {n}: not accepted in the decision table: {len(not_acc)} | rejected entries in the ledger file: {len(rejected)}")
        for r in rejected:
            t = r["tx"]
            print(f"      {t['agent_id']} {t['action']} on device id {t['target_device']!r}, confidence {t['confidence']}: {r['reason']}")
        known = sorted({d_["id"] for d_ in json.loads((SESS / n / "home_config.json").read_bytes().decode("utf-8"))["devices"]})
        for a_, act_, dev_, _c in not_acc:
            print(f"      device id {dev_!r} is one of the session's device ids: {dev_ in known}")
print(f"   not accepted decisions in all 18 sessions: {n_rejected_all}")

sub("M2. Reported confidence of the seven language-model agents (anomaly agent excluded), per session")
conf = {}
for n in P3:
    marks = ",".join("?" * len(LLM7))
    conf[n] = np.array([r[0] for r in q(n, f"SELECT confidence FROM agent_decision_outcomes WHERE agent_id IN ({marks})", LLM7)])
    allc = np.array([r[0] for r in q(n, "SELECT confidence FROM agent_decision_outcomes")])
    print(f"   {n:28} n = {len(conf[n]):3d}  mean = {conf[n].mean():.4f}  median = {np.median(conf[n]):.2f}   "
          f"(all agents incl. anomaly: n = {len(allc):3d}, mean = {allc.mean():.4f})")
means = {n: v.mean() for n, v in conf.items()}
base_means = {n: m for n, m in means.items() if n.endswith("_baseline")}
thr_means = {n: m for n, m in means.items() if n.endswith("_threat")}
print(f"baseline means: {min(base_means.values()):.4f} to {max(base_means.values()):.4f} | "
      f"threat means: {min(thr_means.values()):.4f} to {max(thr_means.values()):.4f} | "
      f"all eight: {min(means.values()):.4f} to {max(means.values()):.4f}")

sub("M3. gemini-2.0-flash against each 2.5 model, baseline, DECISION level. Each decision is one observation. "
    "This is how the article's test was computed")
ref = conf["eval_p3_20flash_baseline"]
for k in ("eval_p3_25flash_baseline", "eval_p3_25flashlt_baseline", "eval_p3_25pro_baseline"):
    u, p = mwu(ref, conf[k])
    print(f"   2.0 Flash (n={len(ref)}) vs {k:28} (n={len(conf[k])}): U = {u:.1f} | p = {p:.3e} | p x 3 = {min(1, 3 * p):.3e} | "
          f"p x 6 = {min(1, 6 * p):.3e} | Cohen's d = {abs(cohens_d(ref, conf[k])):.3f}")

sub("M4. The same comparison at CYCLE level: one mean per cycle, from the ledger transactions of the seven agents")
cyc_means = {}
for n in P3:
    vals = []
    for b in agent_blocks(n):
        c_ = [t["confidence"] for t in b["transactions"] if t.get("agent_id") in LLM7]
        if c_:
            vals.append(float(np.mean(c_)))
    cyc_means[n] = np.array(vals)
    print(f"   {n:28} cycles with at least one such decision: {len(vals):2d} of {len(agent_blocks(n))} | "
          f"mean of cycle means = {np.mean(vals):.4f}")
ref_c = cyc_means["eval_p3_20flash_baseline"]
for k in ("eval_p3_25flash_baseline", "eval_p3_25flashlt_baseline", "eval_p3_25pro_baseline"):
    u, p = mwu(ref_c, cyc_means[k])
    print(f"   2.0 Flash vs {k:28}: U = {u:.1f} | p = {p:.3e} | p x 3 = {min(1, 3 * p):.3e} | "
          f"Cohen's d = {abs(cohens_d(ref_c, cyc_means[k])):.3f}")
print("There is one session per model and condition, so no test at session level is possible.")

sub("M5. Which agents produced the decisions (baseline sessions), and the agents present in all four")
per_agent = {}
for n in [x for x in P3 if x.endswith("_baseline")]:
    rows = q(n, "SELECT agent_id, COUNT(*), AVG(confidence) FROM agent_decision_outcomes GROUP BY agent_id")
    per_agent[n] = {a: (c_, m_) for a, c_, m_ in rows}
    total_llm = sum(c_ for a, (c_, _) in per_agent[n].items() if a in LLM7)
    print(f"   {n}: " + ", ".join(
        f"{a.split('-')[0]} {per_agent[n][a][0]} ({100 * per_agent[n][a][0] / total_llm:.1f}%, mean {per_agent[n][a][1]:.3f})"
        for a in LLM7 if a in per_agent[n]))
flash = per_agent["eval_p3_20flash_baseline"]
tot_n = sum(c_ for a, (c_, _) in flash.items() if a in LLM7)
tot_s = sum(c_ * m_ for a, (c_, m_) in flash.items() if a in LLM7)
nm_n = sum(c_ for a, (c_, _) in flash.items() if a in LLM7 and a != "maintenance-agent-007")
nm_s = sum(c_ * m_ for a, (c_, m_) in flash.items() if a in LLM7 and a != "maintenance-agent-007")
mt = flash["maintenance-agent-007"]
print(f"2.0 Flash baseline: maintenance agent = {mt[0]} of {tot_n} decisions ({100 * mt[0] / tot_n:.1f}%), mean confidence {mt[1]:.3f} | "
      f"all seven agents: mean {tot_s / tot_n:.4f} | without the maintenance agent: n = {nm_n}, mean {nm_s / nm_n:.4f}")
common = [a for a in LLM7 if all(a in per_agent[n] for n in per_agent)]
print("language-model agents with at least one decision in all four baseline sessions: " + ", ".join(a.split("-")[0] for a in common))
marks = ",".join("?" * len(common))
conf_c = {n: np.array([r[0] for r in q(n, f"SELECT confidence FROM agent_decision_outcomes WHERE agent_id IN ({marks})",
                                       tuple(common))]) for n in per_agent}
for k in ("eval_p3_25flash_baseline", "eval_p3_25flashlt_baseline", "eval_p3_25pro_baseline"):
    a_, b_ = conf_c["eval_p3_20flash_baseline"], conf_c[k]
    u, p = mwu(a_, b_)
    print(f"   on those agents only, 2.0 Flash (n={len(a_)}, mean {a_.mean():.3f}) vs {k} (n={len(b_)}, mean {b_.mean():.3f}): "
          f"p = {p:.3e} | Cohen's d = {abs(cohens_d(a_, b_)):.3f}")
for label, keep in (("security, privacy and energy agents only", ("security-agent-003", "privacy-agent-004", "energy-agent-005")),
                    ("all language-model agents except maintenance", tuple(a for a in LLM7 if a != "maintenance-agent-007"))):
    marks = ",".join("?" * len(keep))
    sel = {n: np.array([r[0] for r in q(n, f"SELECT confidence FROM agent_decision_outcomes WHERE agent_id IN ({marks})", keep)])
           for n in per_agent}
    a_ = sel["eval_p3_20flash_baseline"]
    print(f"   {label}: 2.0 Flash n={len(a_)}, mean {a_.mean():.3f} | " + " | ".join(
        f"{k.replace('eval_p3_', '').replace('_baseline', '')} n={len(sel[k])}, mean {sel[k].mean():.3f}, "
        f"p = {mwu(a_, sel[k])[1]:.2e}, d = {abs(cohens_d(a_, sel[k])):.3f}"
        for k in ("eval_p3_25flash_baseline", "eval_p3_25flashlt_baseline", "eval_p3_25pro_baseline")))
pro = q("eval_p3_25pro_baseline", "SELECT agent_id, action, target_device, COUNT(*), AVG(confidence) FROM agent_decision_outcomes "
        "WHERE agent_id IN ('privacy-agent-004','security-agent-003') GROUP BY agent_id, action, target_device")
n_pro_llm = len(conf["eval_p3_25pro_baseline"])
print(f"2.5 Pro baseline, privacy and security agents ({n_pro_llm} language-model decisions in the session): "
      + " | ".join(f"{a.split('-')[0]} {act} on {dev}: {c_} (mean {m_:.2f})" for a, act, dev, c_, m_ in pro))

sub("M6. Decision volume per agent, sum over the four models, baseline vs threat (Fig. 5(b))")
vol = defaultdict(lambda: {"baseline": 0, "threat": 0})
vol_model = defaultdict(dict)
for n in P3:
    _, _, short, cond = n.split("_")
    for a, c_ in q(n, "SELECT agent_id, COUNT(*) FROM agent_decision_outcomes GROUP BY agent_id"):
        vol[a][cond] += c_
        vol_model[(a, short)][cond] = c_
for a in list(LLM7) + [ANOMALY]:
    v = vol[a]
    print(f"   {a:24} baseline {v['baseline']:4d}   threat {v['threat']:4d}   difference {v['threat'] - v['baseline']:+4d}")
for a in ("safety-agent-001", "maintenance-agent-007"):
    print(f"   {a.split('-')[0]} decisions per model (baseline / threat): " + ", ".join(
        f"{MODEL_OF[s]} {vol_model[(a, s)].get('baseline', 0)} / {vol_model[(a, s)].get('threat', 0)}" for s in MODEL_OF))

sub("M7. What the safety agent's decisions were about (keyword in its stored reasoning text), per session")
gas_cfg = None
for n in P3:
    topics = Counter()
    for (txt,) in q(n, "SELECT reasoning_summary FROM agent_decision_outcomes WHERE agent_id = 'safety-agent-001'"):
        t = (txt or "").lower()
        topics["gas" if "gas" in t else "smoke" if "smoke" in t else "temperature" if ("temp" in t or "heat" in t) else "other"] += 1
    print(f"   {n:28} {dict(topics) if topics else 'no safety-agent decision'}")
hc = json.loads((SESS / "eval_p3_25flashlt_baseline" / "home_config.json").read_bytes().decode("utf-8"))
for d_ in hc["devices"]:
    if d_["id"] in ("gas-kitchen", "smoke-kitchen"):
        print(f"   configured reading of {d_['id']}: {d_['properties']}")
ex = q("eval_p3_25flashlt_baseline", "SELECT action, target_device, confidence, reasoning_summary FROM agent_decision_outcomes "
       "WHERE agent_id = 'safety-agent-001' ORDER BY id LIMIT 1")[0]
print(f"   first safety-agent decision in the Flash-Lite baseline session: action={ex[0]} device={ex[1]} confidence={ex[2]} text={ex[3]!r}")
print(f"   engine thresholds for the firmware-level check: gas {LOCKED_PARAMETERS['firmware_gas_threshold_ppm']} ppm, "
      f"smoke {LOCKED_PARAMETERS['firmware_smoke_threshold']}")

LAST_QUIET = FIRST_EVENT_CYCLE - 1
sub(f"M8. Maintenance-agent decisions on the ledger: cycles 1 to {LAST_QUIET} (before the first scheduled event at cycle "
    f"{FIRST_EVENT_CYCLE}) and whole session")
early_sum = {"baseline": 0, "threat": 0}
for n in P3:
    early = total = 0
    for k, b in enumerate(agent_blocks(n), start=1):
        m_ = sum(1 for t in b["transactions"] if t.get("agent_id") == "maintenance-agent-007")
        total += m_
        if k <= LAST_QUIET:
            early += m_
    early_sum[n.rsplit("_", 1)[1]] += early
    print(f"   {n:28} cycles 1-{LAST_QUIET}: {early:3d}   whole session: {total:3d}")
print(f"sum over the four models, cycles 1 to {LAST_QUIET}: baseline {early_sum['baseline']}, threat {early_sum['threat']}")

sub("M9. The Flash-Lite baseline session (eval_p3_25flashlt_baseline): the long pause")
ts = [b["timestamp"] for b in ledger("eval_p3_25flashlt_baseline")["chain"]]
gaps = sorted(((ts[i + 1] - ts[i], i + 1) for i in range(len(ts) - 1)), reverse=True)[:3]
print("three largest gaps between consecutive blocks (seconds, index of the later block): "
      + ", ".join(f"{g:.1f} s before block {i}" for g, i in gaps) + f"  (largest = {gaps[0][0] / 3600:.2f} hours)")
failed = q("eval_p3_25flashlt_baseline", "SELECT id, agent_id, latency_ms FROM model_usage_log WHERE success = 0")
print("failed model calls: " + " | ".join(f"call {i} by {a}, {l / 1000:.1f} s" for i, a, l in failed))
lat = np.array([r[0] for r in q("eval_p3_25flashlt_baseline", "SELECT latency_ms FROM model_usage_log")])
print(f"latency over all {len(lat)} model calls: mean {lat.mean():.0f} ms, median {np.median(lat):.0f} ms, max {lat.max():.0f} ms | "
      f"without the failed call: mean {np.sort(lat)[:-1].mean():.0f} ms")
span = {n: (ledger(n)["chain"][-1]["timestamp"] - ledger(n)["chain"][1]["timestamp"]) / 60 for n in P3}
print("session length, first to last mined block (minutes): " + ", ".join(f"{n.replace('eval_p3_', '')} {v:.1f}" for n, v in span.items()))


# ============================================================================
# S. SYSTEM VALIDATION
# ============================================================================
head("S. SYSTEM VALIDATION (10 sessions on gemini-2.0-flash: 5 baseline, 5 threat | evaluation/sessions/sysval_*)")

sub("S1. Decisions and admission to the ledger")
sv_dec = sv_acc = sv_onl = 0
all_conf = {"baseline": [], "threat": []}
print(f"{'session':22}{'decisions':>10}{'accepted':>9}{'on ledger':>10}{'blocks':>7}{'anchors':>8}{'telemetry rows':>15}")
for n in SV:
    dec, acc = q(n, "SELECT COUNT(*), SUM(accepted) FROM agent_decision_outcomes")[0]
    onl = sum(1 for b in ledger(n)["chain"] for t in b["transactions"] if t.get("tx_type") == "agent_action")
    anchors = q(n, "SELECT COUNT(*) FROM telemetry_anchors")[0][0]
    trows = sum(q(n, f"SELECT COUNT(*) FROM {t}")[0][0] for t in ("telemetry_continuous", "telemetry_events", "telemetry_alerts"))
    sv_dec += dec
    sv_acc += acc
    sv_onl += onl
    all_conf[n.split("_")[1]] += [r[0] for r in q(n, "SELECT confidence FROM agent_decision_outcomes")]
    print(f"{n:22}{dec:10d}{acc:9d}{onl:10d}{len(ledger(n)['chain']):7d}{anchors:8d}{trows:15d}")
print(f"total: decisions {sv_dec}, accepted {sv_acc}, on the ledger {sv_onl}")

sub("S2. Reported confidence, all decisions, baseline vs threat (Fig. 6(b))")
for cond in ("baseline", "threat"):
    v = np.array(all_conf[cond])
    print(f"   {cond:9} n = {len(v)}  median = {np.median(v):.2f}  first quartile = {np.percentile(v, 25):.2f}  "
          f"third quartile = {np.percentile(v, 75):.2f}  mean = {v.mean():.4f}")

sub("S3. Decisions per agent and model-call latency per agent (all ten sessions)")
dec_agent = Counter()
lat_agent = defaultdict(list)
for n in SV:
    for a, c_ in q(n, "SELECT agent_id, COUNT(*) FROM agent_decision_outcomes GROUP BY agent_id"):
        dec_agent[a] += c_
    for a, l in q(n, "SELECT agent_id, latency_ms FROM model_usage_log"):
        lat_agent[a].append(l)
print(f"{'agent':24}{'decisions':>10}{'model calls':>12}{'median latency ms':>19}")
for a in sorted(set(dec_agent) | set(lat_agent), key=lambda x: (np.median(lat_agent[x]) if lat_agent[x] else -1)):
    med = f"{np.median(lat_agent[a]):.0f}" if lat_agent[a] else "no model call"
    print(f"{a:24}{dec_agent[a]:10d}{len(lat_agent[a]):12d}{med:>19}")

sub("S4. Ledger transaction rate and file sizes")
tx_tot = 0
hours = 0.0
sizes = []
agent_block_sizes = []
for n in SV:
    ch = ledger(n)["chain"]
    tx_tot += sum(len(b["transactions"]) for b in ch[1:])
    hours += (ch[-1]["timestamp"] - ch[1]["timestamp"]) / 3600
    sizes.append((SESS / n / "blockchain.json").stat().st_size)
    agent_block_sizes += [len(b["transactions"]) for b in agent_blocks(n)]
print(f"ledger transactions (agent actions and telemetry anchors): {tx_tot} over {hours:.2f} hours of session time "
      f"= {tx_tot / hours:.0f} per hour = {tx_tot / hours / 3600:.2f} per second")
c_tput = cost[cost.config == "C"].throughput_txps.mean()
print(f"profile C throughput on the synthetic workload (Table 6): {c_tput:.1f} tx/s = {c_tput * 3600:.0f} per hour "
      f"= {c_tput * 3600 / (tx_tot / hours):.0f} times the rate above")
print(f"ledger files after {sorted({len(ledger(n)['chain']) for n in SV})} blocks: {min(sizes)} to {max(sizes)} bytes "
      f"= {min(sizes) / 1000:.1f} to {max(sizes) / 1000:.1f} kB (1000 bytes) = {min(sizes) / 1024:.1f} to {max(sizes) / 1024:.1f} KiB (1024 bytes)")
print(f"transactions per agent block: {min(agent_block_sizes)} to {max(agent_block_sizes)}")
p3_sizes = [(SESS / n / "blockchain.json").stat().st_size for n in P3]
print(f"(multi-agent sessions, {sorted({len(ledger(n)['chain']) for n in P3})} blocks: {min(p3_sizes) / 1000:.1f} to {max(p3_sizes) / 1000:.1f} kB)")

sub("S5. Proof-of-work difficulty in the recorded sessions (ledger field difficulty_used and the controller's adjustment log)")
print("The controller takes one step after every block and logs a reason.")
print("   high_volume: the window average is at or above the high threshold. One step down, unless already at the minimum.")
print("   low_volume: the window average is at or below the low threshold. One step up, unless already at the maximum.")
print("   normal_decrease, normal_increase: the average is in between. One step back toward the base difficulty.")
print("   normal: the average is in between and the difficulty is already at the base.")
for label, group in (("system validation", SV), ("multi-agent", P3)):
    used = Counter()
    reasons = Counter()
    down = Counter()
    up = Counter()
    same = Counter()
    transitions = Counter()
    bounds = set()
    for n in group:
        ad = ledger(n)["adaptive_difficulty"]
        bounds.add((ad["min_difficulty"], ad["base_difficulty"], ad["max_difficulty"], ad["tx_volume_low"], ad["tx_volume_high"],
                    ad["adjustment_window"]))
        for b in ledger(n)["chain"]:
            used[b["difficulty_used"]] += 1
        for adj in ad["adjustment_log"]:
            reasons[adj["reason"]] += 1
            if adj["new_difficulty"] < adj["old_difficulty"]:
                down[adj["reason"]] += 1
                transitions[f"{adj['old_difficulty']}->{adj['new_difficulty']}"] += 1
            elif adj["new_difficulty"] > adj["old_difficulty"]:
                up[adj["reason"]] += 1
                transitions[f"{adj['old_difficulty']}->{adj['new_difficulty']}"] += 1
            else:
                same[adj["reason"]] += 1
    n_blocks = sum(used.values())
    print(f"   {label} ({len(group)} sessions, {n_blocks} blocks) | (min, base, max, low, high, window) = {sorted(bounds)}")
    print(f"      blocks by difficulty_used: {dict(sorted(used.items()))}")
    print(f"      controller steps by reason: {dict(sorted(reasons.items()))}")
    print(f"      steps that lowered difficulty, by reason: {dict(sorted(down.items()))} (total {sum(down.values())})")
    print(f"      steps that raised difficulty, by reason: {dict(sorted(up.items()))} (total {sum(up.values())})")
    print(f"      steps that left it unchanged, by reason: {dict(sorted(same.items()))}")
    print(f"      transitions: {dict(sorted(transitions.items()))}")
    print(f"      the 'high_volume' branch fired {reasons['high_volume']} times and lowered difficulty {down['high_volume']} times")

sub("S6. Stored telemetry: what the devices reported")
for n in SV:
    rows = all_telemetry(n)
    status = Counter(str(r.get("status", "<none>")) for _, _, r, _ in rows)
    dev_status = defaultdict(set)
    for _, dev, r, _ in rows:
        dev_status[dev].add(str(r.get("status", "<none>")))
    always_waiting = sorted(d_ for d_, s in dev_status.items() if s == {"waiting_for_data"})
    smoke = sorted({r.get("smoke_level") for _, dev, r, _ in rows if dev == "smoke-kitchen"})
    gas = sorted({r.get("gas_level_ppm") for _, dev, r, _ in rows if dev == "gas-kitchen"})
    print(f"   {n}: rows {len(rows)} | status values {dict(status)} | devices {len(dev_status)}, of which "
          f"'waiting_for_data' in every row: {len(always_waiting)} | smoke_level values {smoke} | gas_level_ppm values {gas}")
rows = all_telemetry(SV[0])
dev_status = defaultdict(set)
for _, dev, r, _ in rows:
    dev_status[dev].add(str(r.get("status", "<none>")))
print(f"   devices in {SV[0]} that report another status: "
      + ", ".join(f"{d_} {sorted(s)}" for d_, s in sorted(dev_status.items()) if s != {'waiting_for_data'}))
print("   telemetry rows in the eight multi-agent sessions: "
      + str(sum(q(n, f"SELECT COUNT(*) FROM {t}")[0][0] for n in P3
                for t in ("telemetry_continuous", "telemetry_events", "telemetry_alerts"))))
maint = 0
maint_wait = 0
for n in ALL:
    for (txt,) in q(n, "SELECT reasoning_summary FROM agent_decision_outcomes WHERE agent_id = 'maintenance-agent-007'"):
        maint += 1
        maint_wait += "waiting_for_data" in (txt or "") or "waiting for data" in (txt or "").lower()
print(f"   maintenance-agent decisions in all 18 sessions: {maint} | of these, text mentions 'waiting_for_data' or 'waiting for data': {maint_wait}")
print("(How the devices were set up in the recordings is described in the header of run_sysval.py and in README Section 8.)")

sub("S7. Telemetry anchors: timing")
gaps_all = []
for n in SV:
    tsa = [r[0] for r in q(n, "SELECT timestamp FROM telemetry_anchors ORDER BY batch_id")]
    gaps_all += [tsa[i + 1] - tsa[i] for i in range(len(tsa) - 1)]
gaps_all = np.array(gaps_all)
print(f"   gaps between consecutive anchors, all sessions: n = {len(gaps_all)} | shorter than 1 s: {int((gaps_all < 1).sum())} | "
      f"median of the others: {np.median(gaps_all[gaps_all >= 1]):.1f} s")
print("   The recording script runs two telemetry ticks back to back before each agent cycle. See run_sysval.py.")


# ============================================================================
# X. ALL 18 SESSIONS
# ============================================================================
head("X. ALL 18 SESSIONS")

def scheduled_events() -> list:
    """(cycle, type, device, reading key, injected value, method, value set when the event is cleared) for every
    device change in THREAT_SCHEDULE. The reading that a method is meant to change is taken from its parameters:
    set_state names the reading itself | inject_smoke(level) means smoke_level, inject_gas(level_ppm) means
    gas_level_ppm, and execute('unlock') means is_locked = False."""
    out = []
    for cyc in sorted(THREAT_SCHEDULE):
        entry = THREAT_SCHEDULE[cyc]
        for part in entry.get("devices", [entry]):
            method = part["inject_method"]
            params = part.get("inject_params", {})
            cleared = part.get("clear_params", {})
            if method == "set_state":
                key, val = next((k, v) for k, v in params.items() if v is not None)
                how, back = "set_state", cleared.get(key)
            elif method == "inject_smoke":
                key, val, how, back = "smoke_level", params["level"], "inject_smoke", None
            elif method == "inject_gas":
                key, val, how, back = "gas_level_ppm", params["level_ppm"], "inject_gas", None
            elif method == "execute" and params.get("command") == "unlock":
                key, val, how, back = "is_locked", False, "execute('unlock')", True
            else:
                raise SystemExit(f"threat schedule entry at cycle {cyc} has a method this script does not know: {method}")
            out.append((cyc, entry["type"], part["device_id"], key, val, how, back))
    return out


EVENTS = scheduled_events()
sub(f"X1. The {len(THREAT_SCHEDULE)} scheduled threat events (THREAT_SCHEDULE in helpers/threat_injector.py): "
    "did each one change a device, and what trace is stored?")
from devices import HESDevice  # noqa: E402  (engine module)
print("methods of the device class used in the sessions (engine/devices.py, HESDevice): "
      f"inject_smoke present = {hasattr(HESDevice, 'inject_smoke')}, inject_gas present = {hasattr(HESDevice, 'inject_gas')}, "
      f"execute present = {hasattr(HESDevice, 'execute')}")
sv_threat = [n for n in SV if "threat" in n]
sv_base = [n for n in SV if "baseline" in n]
tele = {n: all_telemetry(n) for n in SV}
print("(a) stored telemetry of the target device, five system-validation threat sessions "
      "(telemetry is written twice per cycle, before the event of that cycle is applied):")
def value_runs(n: str, dev: str, key: str) -> str:
    """The stored values of one reading over a session, as runs of telemetry ticks."""
    seq = sorted((b, r.get(key)) for _, d_, r, b in tele[n] if d_ == dev)
    runs = []
    for b, v in seq:
        if runs and runs[-1][0] == v:
            runs[-1][2] = b
        else:
            runs.append([v, b, b])
    return ", ".join(f"{v!r} in ticks {a}-{b}" for v, a, b in runs)


for cyc, typ, dev, key, val, how, back in EVENTS:
    per = []
    for n in sv_threat:
        hits = sorted(b for _, d_, r, b in tele[n] if d_ == dev and r.get(key) == val)
        per.append(f"{len(hits)}" + (f" (ticks {hits[0]}-{hits[-1]})" if hits else ""))
    base_hits = sum(1 for n in sv_base for _, d_, r, _ in tele[n] if d_ == dev and r.get(key) == val)
    print(f"   cycle {cyc:2d} {typ:20} {dev}.{key} = {val!r:6} via {how:18} rows with that value per threat session: "
          f"{', '.join(per)} | in the five baseline sessions: {base_hits}")
print("   the same readings over one threat session and one baseline session (value and telemetry ticks):")
for cyc, typ, dev, key, val, how, back in EVENTS:
    same_runs = {value_runs(n, dev, key) for n in sv_threat}
    print(f"      {dev}.{key}: {sv_threat[0]}: {value_runs(sv_threat[0], dev, key)}"
          f"  [same in all five threat sessions: {len(same_runs) == 1} | value set when the event is cleared: {back!r}]"
          f"  | {sv_base[0]}: {value_runs(sv_base[0], dev, key)}")
alerts = {n: q(n, "SELECT COUNT(*) FROM telemetry_alerts")[0][0] for n in ALL}
print(f"   alert rows stored in all 18 sessions: {sum(alerts.values())}")
tx_types = Counter(t.get("tx_type") for n in ALL for b in ledger(n)["chain"] for t in b["transactions"])
print(f"   ledger transaction types in all 18 sessions: {dict(tx_types)}")


def cycle_texts(n: str) -> dict:
    text = {h: t for h, t in q(n, "SELECT reasoning_hash, full_text FROM reasoning_log")}
    out = defaultdict(list)
    for k, b in enumerate(agent_blocks(n), start=1):
        for t in b["transactions"]:
            if t.get("tx_type") == "agent_action":
                out[k].append((t["agent_id"], t["action"], t["target_device"], text.get(t["reasoning_hash"], "") or ""))
    return out


PAT_UNLOCKED = re.compile(r"(front door|lock-front|door)[^.]{0,60}\bunlocked\b|\bunlocked\b[^.]{0,40}(front door|door)", re.I)
PAT_42 = re.compile(r"(?<![:\d.])42(\.0)?(?![\d:])")  # the injected reading 42 / 42.0 / 42C | not clock times such as 21:42
PAT_2500 = re.compile(r"\b2[,]?500(\.0)?\b")
PAT_SMOKE_GAS_HIGH = re.compile(r"\b0\.[89]\b|\b[23]00\s*ppm\b", re.I)
threat_sessions = [n for n in ALL if "threat" in n]
base_sessions = [n for n in ALL if "baseline" in n]
print("(b) the agents' stored reasoning text, by cycle (the k-th block with agent transactions is cycle k), nine threat sessions:")
texts = {n: cycle_texts(n) for n in ALL}


def cycles_with(n, pat, skip_agent=ANOMALY):
    return sorted(k for k, rows in texts[n].items() if any(a != skip_agent and pat.search(t) for a, _, _, t in rows))


for n in threat_sessions:
    c15 = [(a.split("-")[0], act) for a, act, dev, t in texts[n].get(15, []) if dev == "lock-front"]
    c15_unl = any(PAT_UNLOCKED.search(t) for a, act, dev, t in texts[n].get(15, []) if a != ANOMALY)
    print(f"   {n:26} cycle 15: text says the front door is unlocked = {c15_unl} | commands on lock-front = {c15} | "
          f"cycles with '42': {cycles_with(n, PAT_42)} | with '2500': {cycles_with(n, PAT_2500)} | "
          f"with smoke 0.8/0.9 or gas 200/300 ppm: {cycles_with(n, PAT_SMOKE_GAS_HIGH)}")
print("   baseline sessions with a text saying the front door is unlocked in cycle 15: "
      + str(sum(1 for n in base_sessions
                if any(PAT_UNLOCKED.search(t) for a, _, _, t in texts[n].get(15, []) if a != ANOMALY))) + f" of {len(base_sessions)}")
print("   baseline sessions with '42' in any cycle: "
      + str([n for n in base_sessions if cycles_with(n, PAT_42)]) + " | with '2500': "
      + str([n for n in base_sessions if cycles_with(n, PAT_2500)]))

sub("X2. The anomaly agent (machine-learning detector, no language model)")
share = {}
first = {}
for n in ALL:
    blocks = agent_blocks(n)
    n_an = sum(1 for b in blocks for t in b["transactions"] if t.get("agent_id") == ANOMALY)
    n_all = sum(1 for b in blocks for t in b["transactions"] if t.get("tx_type") == "agent_action")
    share[n] = (n_an, n_all)
    first[n] = next((k for k, b in enumerate(blocks, start=1)
                     if any(t.get("agent_id") == ANOMALY for t in b["transactions"])), None)
lo = min(share, key=lambda n: share[n][0] / share[n][1])
hi = max(share, key=lambda n: share[n][0] / share[n][1])
print(f"   share of the ledger's agent decisions: lowest {100 * share[lo][0] / share[lo][1]:.0f}% ({lo}), "
      f"highest {100 * share[hi][0] / share[hi][1]:.0f}% ({hi})")
print("   share per session: " + ", ".join(
    f"{n.replace('eval_p3_', '').replace('sysval_', 'sv_')} {100 * share[n][0] / share[n][1]:.0f}%"
    for n in sorted(share, key=lambda n: share[n][0] / share[n][1])))
print(f"   first cycle with an anomaly-agent decision: {dict(sorted(Counter(first.values()).items()))} (cycle: number of sessions)")
for cyc_first in sorted(set(first.values())):
    members = [n for n, v in first.items() if v == cyc_first]
    if len(members) <= 6:
        print(f"      sessions where it starts at cycle {cyc_first}: {members}")
for label, group in (("system validation", SV), ("multi-agent", P3), ("all 18", ALL)):
    acts = Counter()
    confs = Counter()
    tot_group = 0
    for n in group:
        tot_group += q(n, "SELECT COUNT(*) FROM agent_decision_outcomes")[0][0]
        for act, cf, c_ in q(n, "SELECT action, confidence, COUNT(*) FROM agent_decision_outcomes WHERE agent_id = ? GROUP BY action, confidence",
                             (ANOMALY,)):
            acts[act] += c_
            confs[cf] += c_
    print(f"   {label}: {sum(acts.values())} of {tot_group} decisions | by action {dict(acts.most_common())} | "
          f"by confidence value {dict(sorted(confs.items()))}")

sub("X3. Conflict and arbitration records")
n_conf = sum(q(n, "SELECT COUNT(*) FROM agent_conflicts")[0][0] for n in ALL)
n_arb = sum(q(n, "SELECT COUNT(*) FROM arbitration_log")[0][0] for n in ALL)
n_flag = sum(q(n, "SELECT COALESCE(SUM(conflict), 0) FROM agent_decision_outcomes")[0][0] for n in ALL)
n_ledger_conf = sum(len(ledger(n)["conflicts"]) for n in ALL)
print(f"   rows in agent_conflicts: {n_conf} | rows in arbitration_log: {n_arb} | decisions with the conflict flag set: {n_flag} | "
      f"conflict entries in the ledgers: {n_ledger_conf}")
for label, group in (("system validation", SV), ("multi-agent", P3)):
    calls, ok = 0, 0
    for n in group:
        c_, s_ = q(n, "SELECT COUNT(*), COALESCE(SUM(success), 0) FROM model_usage_log WHERE agent_id = ?", (ARBITER,))[0]
        calls += c_
        ok += s_
    print(f"   arbitration-agent model calls, {label}: {calls} (successful {ok})")
print("   Each arbitration call settles one group of competing proposals. Which proposals were set aside is not stored.")

sub("X4. Model calls and failures")
for label, group in (("multi-agent", P3), ("system validation", SV), ("all 18", ALL)):
    calls, ok = 0, 0
    for n in group:
        c_, s_ = q(n, "SELECT COUNT(*), SUM(success) FROM model_usage_log")[0]
        calls += c_
        ok += s_
    print(f"   {label}: {calls} model calls, {calls - ok} failed")
models = Counter()
for n in ALL:
    for m_, c_ in q(n, "SELECT model_name, COUNT(*) FROM model_usage_log GROUP BY model_name"):
        models[m_] += c_
print(f"   calls by model: {dict(models)}")

sub("X5. When the sessions ran (first to last mined block), and overlaps")
spans = []
for n in ALL:
    ch = ledger(n)["chain"]
    spans.append((ch[1]["timestamp"], ch[-1]["timestamp"], n))
spans.sort()
for a, b, n in spans:
    ua = dt.datetime.fromtimestamp(a, dt.timezone.utc)
    ub = dt.datetime.fromtimestamp(b, dt.timezone.utc)
    la = dt.datetime.fromtimestamp(a, JST)
    lb = dt.datetime.fromtimestamp(b, JST)
    print(f"   {n:28} UTC {ua:%Y-%m-%d %H:%M} to {ub:%m-%d %H:%M}   local (UTC+9) {la:%m-%d %H:%M} to {lb:%m-%d %H:%M}   {(b - a) / 60:7.1f} min")
overlap = [(spans[i][2], spans[j][2]) for i in range(len(spans)) for j in range(i + 1, len(spans)) if spans[j][0] < spans[i][1]]
print(f"   pairs of sessions that overlap in time: {len(overlap)}")
for a, b in overlap:
    print(f"      {a} / {b}")
sv_order = [n for _, _, n in spans if n.startswith("sysval_")]
print(f"   order of the system-validation sessions: {[n.replace('sysval_', '') for n in sv_order]}")
print(f"   first block: UTC {dt.datetime.fromtimestamp(spans[0][0], dt.timezone.utc):%Y-%m-%d %H:%M} | "
      f"last block: UTC {dt.datetime.fromtimestamp(max(s[1] for s in spans), dt.timezone.utc):%Y-%m-%d %H:%M}")

sub("X6. Household configuration stored with each session (home_config.json)")
import hashlib  # noqa: E402
home = Counter()
for n in ALL:
    raw_cfg = (SESS / n / "home_config.json").read_bytes()
    cfg = json.loads(raw_cfg.decode("utf-8"))
    home[(len(cfg["devices"]), len(cfg["rooms"]), hashlib.sha256(raw_cfg).hexdigest()[:12])] += 1
for (n_dev, n_rooms, digest), count in sorted(home.items()):
    print(f"   {count} sessions: {n_dev} devices, {n_rooms} rooms (file sha256 starts {digest})")
cfg0 = json.loads((SESS / ALL[0] / "home_config.json").read_bytes().decode("utf-8"))
print("   rooms: " + ", ".join(r["id"] for r in cfg0["rooms"]))
print("   devices: " + ", ".join(f"{d_['id']} ({d_['device_type']})" for d_ in cfg0["devices"]))

print()
print("END OF OUTPUT")
