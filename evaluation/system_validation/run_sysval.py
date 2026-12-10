#!/usr/bin/env python3
"""
System Validation: End-to-End Pipeline Integrity Evaluation.

Runs 10 sessions (5 baseline + 5 threat) through the FULL engine pipeline:
  telemetry bridge (store + Merkle anchor) + agent cycles (LLM decisions)
interleaved sequentially (2 bridge ticks per agent cycle, matching 10s/20s ratio).

Unlike the Pillar 3 runner (which only calls _run_single_agent_cycle), this
runner also calls store_telemetry_batch, create_anchor, mine_pending and
update_anchor_block, in that order.

Sessions are saved to engine/sessions/sysval_* for analysis by notebooks.

Usage:
    python run_sysval.py                    # Full run: 10 sessions, 30 cycles
    python run_sysval.py --test             # Test: 1 baseline session, 3 cycles
    python run_sysval.py --cycles 15        # Custom cycle count
    python run_sysval.py --reps 3           # 3 reps per condition (6 total)
    python run_sysval.py --conditions baseline  # Baseline only

Note for the public release
---------------------------
This script recorded the ten sysval_* sessions in evaluation/sessions/ on 28 February 2026.
It is published as the record of how those sessions were made.
These things were changed for the release.
The script no longer deletes a session folder that already exists.
It checks all target folders before the first session starts.
The help text of --resume says so.
Three docstring lines were reworded.
This note was added.

Read this before you use the script.
  - It calls the Google Gemini API. It needs GOOGLE_API_KEY in engine/.env.
  - The provider has retired gemini-2.0-flash, the model used here. The model was
    reported as no longer available on 2026-11-28. The recorded sessions
    cannot be recorded again as they were.
  - The 16 devices come from the fixed list in evaluation/common/config.py.
    No S5-HES simulator is connected. A device reading changes only when an
    agent command or a scheduled threat event changes it.
  - The system-validation sessions store telemetry. In those sessions, 14 of
    the 16 devices report the status "waiting_for_data" in every stored row.
  - The threat schedule in helpers/threat_injector.py has 7 events.
    Four of them changed a device: the door unlock at cycle 15, the
    temperature spike at 17, the motion event at 19 and the power surge at 21.
    The smoke, gas and combined events at cycles 11, 13 and 23 changed
    nothing. The device class used here, HESDevice, has no inject_smoke or
    inject_gas method. The injector then only logs a warning.
    `threats_injected` below still counts 7.
  - New sessions are written to engine/sessions/. The analysis notebooks read
    evaluation/sessions/.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
import time
from pathlib import Path

# ---------------------------------------------------------------------------
# Path setup (must come before any engine/web imports)
# ---------------------------------------------------------------------------

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_DIR = SCRIPT_DIR.parent.parent  # s5-shb-agent/
ENGINE_DIR = PROJECT_DIR / "engine"

sys.path.insert(0, str(PROJECT_DIR))
sys.path.insert(0, str(ENGINE_DIR))

os.chdir(str(PROJECT_DIR))

from loguru import logger

logger.remove()
logger.add(sys.stderr, level="DEBUG")

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

MODEL_NAME = "gemini-2.0-flash"   # Fixed model (P3 already compares models)
MODEL_SHORT = "20flash"

CONDITIONS = ["baseline", "threat"]
DEFAULT_CYCLES = 30
DEFAULT_REPS = 5   # 5 reps per condition = 10 sessions total

# Home device/room configuration -- shared with Pillar 3 runner
from evaluation.common.config import HOME_DEVICES, HOME_ROOMS

MAX_RETRIES = 3
CYCLE_TIMEOUT_S = 180
CYCLE_DELAY_S = 3.0

# 9 LLM-using agents (anomaly-agent-009 is ML-only)
LLM_AGENTS = [
    "safety-agent-001",
    "health-agent-002",
    "security-agent-003",
    "privacy-agent-004",
    "energy-agent-005",
    "climate-agent-006",
    "maintenance-agent-007",
    "nlu-agent-008",
    "arbitration-agent-010",
]


# ---------------------------------------------------------------------------
# Registry and constraint setup (reused from P3 runner)
# ---------------------------------------------------------------------------

def register_gemini_model():
    """Ensure gemini-2.0-flash is in MODEL_REGISTRY."""
    from engine.model_router import MODEL_REGISTRY
    if MODEL_NAME not in MODEL_REGISTRY:
        MODEL_REGISTRY[MODEL_NAME] = {
            "tier": "flash", "cost_per_1k": 0.00015,
            "provider": "google", "privacy": "cloud",
        }
        logger.info(f"Registered model: {MODEL_NAME}")


def override_tier_constraints():
    """Relax all agents to flash tier for evaluation."""
    from engine.model_router import MODEL_CONSTRAINTS
    for agent_id in MODEL_CONSTRAINTS:
        MODEL_CONSTRAINTS[agent_id]["min_tier"] = "flash"
    logger.info("Tier constraints overridden: all agents accept flash-tier models")


# ---------------------------------------------------------------------------
# Cost record flushing (same as P3)
# ---------------------------------------------------------------------------

def flush_cost_records(state):
    """Flush ModelRouter CostTracker records to off-chain model_usage_log."""
    if not state.model_router or not state.store:
        return
    tracker = state.model_router.cost_tracker
    records = list(tracker._records)
    tracker._records.clear()
    for rec in records:
        state.store.store_model_usage(
            agent_id=rec.agent_id,
            model_name=rec.model_name,
            provider=rec.provider,
            tokens_approx=rec.tokens_approx,
            cost_approx=rec.cost_approx,
            latency_ms=rec.latency_ms,
            success=rec.success,
        )


# ---------------------------------------------------------------------------
# Telemetry bridge tick (extracted from orchestrator.telemetry_bridge_loop)
# ---------------------------------------------------------------------------

def run_bridge_tick(state, tick_num: int) -> dict:
    """Execute one telemetry bridge tick synchronously.

    Reads telemetry, stores it off-chain, creates a Merkle anchor and mines a block.

    Returns dict with counts and anchor info.
    """
    telemetry = state.mcp.get_all_telemetry()
    counts = state.store.store_telemetry_batch(telemetry)

    anchor_info = None
    anchor = state.store.create_anchor()
    if anchor:
        state.chain.record_telemetry_anchor(
            anchor["merkle_root"],
            anchor["batch_id"],
            anchor["record_count"],
        )
        block = state.chain.mine_pending()
        if block:
            state.store.update_anchor_block(anchor["batch_id"], block.index)
            anchor_info = {
                "batch_id": anchor["batch_id"],
                "record_count": anchor["record_count"],
                "block_index": block.index,
            }

    return {
        "tick": tick_num,
        "continuous": counts.get("continuous", 0),
        "events": counts.get("events", 0),
        "alerts": counts.get("alerts", 0),
        "anchor": anchor_info,
    }


# ---------------------------------------------------------------------------
# Single session runner
# ---------------------------------------------------------------------------

async def run_single_session(
    session_name: str,
    is_threat: bool,
    num_cycles: int,
) -> dict:
    """Run a single system validation session.

    Interleaves telemetry bridge ticks and agent cycles sequentially:
      2 bridge ticks + 1 agent cycle per iteration (matches 10s/20s ratio).
    """
    from web.core.bridge import setup_fresh_session, save_current_session
    from web.core.orchestrator import _run_single_agent_cycle
    from engine.mcp_server import get_device_layer
    from evaluation.pillar_3_multi_agent.helpers.threat_injector import (
        inject_threat, clear_threats, reset_tracker,
    )

    condition = "threat" if is_threat else "baseline"
    logger.info(f"\n{'=' * 70}")
    logger.info(f"SESSION: {session_name}")
    logger.info(f"  Condition: {condition}")
    logger.info(f"  Model: {MODEL_NAME}")
    logger.info(f"  Cycles: {num_cycles}")
    logger.info(f"  Bridge ticks: {num_cycles * 2}")
    logger.info(f"{'=' * 70}")

    reset_tracker()

    # Create fresh session
    home_config = {"devices": HOME_DEVICES, "rooms": HOME_ROOMS}
    state, mapping_report = setup_fresh_session(
        session_name=session_name,
        home_devices=HOME_DEVICES,
        home_rooms=HOME_ROOMS,
        home_config=home_config,
    )
    logger.info(f"Session created: {mapping_report['mapped_devices']} devices mapped")

    # Assign model to all LLM agents
    for agent_id in LLM_AGENTS:
        result = state.model_router.assign_model(agent_id, MODEL_NAME)
        if not result.get("success", False):
            logger.warning(f"Failed to assign {MODEL_NAME} to {agent_id}")

    # Tracking
    total_decisions = 0
    total_errors = 0
    total_blocks = 0
    total_arbitrations = 0
    total_bridge_ticks = 0
    total_anchors = 0
    threats_injected = 0
    t_start = time.time()

    for cycle in range(1, num_cycles + 1):
        # --- Telemetry bridge tick 1 ---
        total_bridge_ticks += 1
        tick1 = run_bridge_tick(state, total_bridge_ticks)
        if tick1["anchor"]:
            total_anchors += 1

        # --- Telemetry bridge tick 2 ---
        total_bridge_ticks += 1
        tick2 = run_bridge_tick(state, total_bridge_ticks)
        if tick2["anchor"]:
            total_anchors += 1

        # --- Threat injection (before agent cycle, so agents see the threat) ---
        threat_info = None
        if is_threat:
            device_layer = get_device_layer()
            threat_info = inject_threat(device_layer, cycle)
            if threat_info:
                threats_injected += 1

        # --- Agent cycle with retry + timeout ---
        result = None
        for attempt in range(MAX_RETRIES):
            try:
                result = await asyncio.wait_for(
                    _run_single_agent_cycle(state, f"#{cycle}"),
                    timeout=CYCLE_TIMEOUT_S,
                )
                break
            except asyncio.TimeoutError:
                logger.warning(
                    f"Cycle {cycle} attempt {attempt + 1} timed out "
                    f"after {CYCLE_TIMEOUT_S}s"
                )
                if attempt == MAX_RETRIES - 1:
                    logger.error(f"Cycle {cycle} failed: timeout after {MAX_RETRIES} attempts")
                    result = {"decisions": 0, "errors": 1, "block": None,
                              "anomaly_decisions": 0, "arbitrations": 0}
                else:
                    wait = CYCLE_DELAY_S * (attempt + 2)
                    await asyncio.sleep(wait)
            except Exception as e:
                if attempt == MAX_RETRIES - 1:
                    logger.error(f"Cycle {cycle} failed after {MAX_RETRIES} attempts: {e}")
                    result = {"decisions": 0, "errors": 1, "block": None,
                              "anomaly_decisions": 0, "arbitrations": 0}
                else:
                    wait = CYCLE_DELAY_S * (attempt + 1)
                    logger.warning(f"Cycle {cycle} attempt {attempt + 1} failed: {e}. Retrying in {wait}s...")
                    await asyncio.sleep(wait)

        # --- Cost flush ---
        flush_cost_records(state)

        # --- Clear expired threats ---
        if is_threat:
            device_layer = get_device_layer()
            clear_threats(device_layer, cycle)

        # --- Accumulate stats ---
        if result:
            total_decisions += result.get("decisions", 0)
            total_errors += result.get("errors", 0)
            if result.get("block") is not None:
                total_blocks += 1
            total_arbitrations += result.get("arbitrations", 0)

        # --- Progress log ---
        bridge_summary = (
            f"B[{tick1['continuous']}C+{tick1['events']}E+{tick1['alerts']}A"
            f"|{tick2['continuous']}C+{tick2['events']}E+{tick2['alerts']}A]"
        )
        threat_mark = f" | THREAT: {threat_info['type']}" if threat_info else ""
        logger.info(
            f"  Cycle {cycle:02d}/{num_cycles}: "
            f"{bridge_summary} "
            f"D={result.get('decisions', 0)} "
            f"E={result.get('errors', 0)} "
            f"blk={'#' + str(result.get('block')) if result.get('block') else '-'}"
            f"{threat_mark}"
        )

        # Rate limiting
        await asyncio.sleep(CYCLE_DELAY_S)

    elapsed = time.time() - t_start

    # Save session
    logger.info(f"Saving session '{session_name}'...")
    save_result = await asyncio.to_thread(save_current_session)
    logger.info(f"Session saved: {save_result}")

    # Cost summary
    cost_summary = state.model_router.cost_tracker.summary()

    summary = {
        "session_name": session_name,
        "condition": condition,
        "model": MODEL_NAME,
        "cycles": num_cycles,
        "bridge_ticks": total_bridge_ticks,
        "anchors_created": total_anchors,
        "total_decisions": total_decisions,
        "total_errors": total_errors,
        "total_blocks": total_blocks,
        "total_arbitrations": total_arbitrations,
        "threats_injected": threats_injected,
        "elapsed_seconds": round(elapsed, 1),
        "api_cost": cost_summary.get("total_cost", 0),
        "api_calls": cost_summary.get("total_calls", 0),
    }

    logger.info(f"\nSession Summary: {session_name}")
    logger.info(f"  Decisions:     {total_decisions}")
    logger.info(f"  Errors:        {total_errors}")
    logger.info(f"  Blocks:        {total_blocks}")
    logger.info(f"  Arbitrations:  {total_arbitrations}")
    logger.info(f"  Bridge ticks:  {total_bridge_ticks}")
    logger.info(f"  Anchors:       {total_anchors}")
    logger.info(f"  Threats:       {threats_injected}")
    logger.info(f"  Time:          {elapsed:.1f}s")
    logger.info(f"  Cost:          ${cost_summary.get('total_cost', 0):.4f} "
                f"({cost_summary.get('total_calls', 0)} calls)")

    return summary


# ---------------------------------------------------------------------------
# Session completeness check
# ---------------------------------------------------------------------------

def _session_is_complete(session_name: str, min_cycles: int) -> bool:
    """Check if a session already has sufficient data."""
    import sqlite3
    sessions_dir = ENGINE_DIR / "sessions" / session_name
    db_path = sessions_dir / "offchain.db"
    bc_path = sessions_dir / "blockchain.json"

    if not db_path.exists() or not bc_path.exists():
        return False

    try:
        conn = sqlite3.connect(str(db_path))
        cur = conn.cursor()
        # System validation requires BOTH telemetry anchors AND decisions
        cur.execute("SELECT COUNT(*) FROM telemetry_anchors")
        anchor_count = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM agent_decision_outcomes")
        decision_count = cur.fetchone()[0]
        conn.close()
        return anchor_count >= min_cycles and decision_count >= min_cycles * 3
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Run all sessions
# ---------------------------------------------------------------------------

async def run_all_sessions(
    conditions: list[str],
    num_cycles: int,
    num_reps: int,
    resume: bool = False,
) -> list[dict]:
    """Run all system validation sessions sequentially."""
    all_summaries = []
    total = len(conditions) * num_reps
    idx = 0

    # Check all target folders before the first session starts. Added for the
    # public release. A run must not make model calls and then stop at a folder
    # that already exists.
    in_the_way = []
    for condition in conditions:
        for rep in range(1, num_reps + 1):
            name = f"sysval_{condition}_{rep:02d}"
            if resume and _session_is_complete(name, num_cycles):
                continue
            if (ENGINE_DIR / "sessions" / name).exists():
                in_the_way.append(name)
    if in_the_way:
        raise SystemExit(
            "These session folders already exist under engine/sessions/: "
            + ", ".join(in_the_way) + "\n"
            "This script does not overwrite or delete session folders. "
            "No session was started. Move the folders away by hand, or pass "
            "--resume to skip sessions that are already complete."
        )

    for condition in conditions:
        is_threat = (condition == "threat")
        for rep in range(1, num_reps + 1):
            idx += 1
            session_name = f"sysval_{condition}_{rep:02d}"

            if resume and _session_is_complete(session_name, num_cycles):
                logger.info(
                    f"\n[{idx}/{total}] SKIP (resume): {session_name} "
                    f"already has sufficient data"
                )
                continue

            # A recording script must never delete recorded data. The original
            # removed an existing folder here. Changed for the public release.
            session_dir = ENGINE_DIR / "sessions" / session_name
            if session_dir.exists():
                raise SystemExit(
                    f"Session folder already exists: {session_dir}\n"
                    "This script does not overwrite or delete session folders. "
                    "Move the folder away by hand, or pass --resume to skip "
                    "sessions that are already complete."
                )

            logger.info(f"\n[{idx}/{total}] Starting: {session_name}")

            summary = await run_single_session(
                session_name=session_name,
                is_threat=is_threat,
                num_cycles=num_cycles,
            )
            all_summaries.append(summary)

            # Pause between sessions
            if idx < total:
                logger.info("Pausing 5s before next session...")
                await asyncio.sleep(5)

    return all_summaries


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="System Validation: End-to-End Pipeline Integrity Evaluation"
    )
    parser.add_argument(
        "--test", action="store_true",
        help="Test mode: 1 baseline session, 3 cycles"
    )
    parser.add_argument(
        "--cycles", type=int, default=DEFAULT_CYCLES,
        help=f"Number of cycles per session (default: {DEFAULT_CYCLES})"
    )
    parser.add_argument(
        "--reps", type=int, default=DEFAULT_REPS,
        help=f"Repetitions per condition (default: {DEFAULT_REPS})"
    )
    parser.add_argument(
        "--conditions", nargs="*", default=None,
        help="Conditions to run (baseline, threat). Default: both."
    )
    parser.add_argument(
        "--resume", action="store_true",
        help="Skip sessions that already have sufficient data. An existing "
             "session folder is never deleted. An incomplete one stops the run."
    )
    args = parser.parse_args()

    if args.test:
        conditions_to_run = ["baseline"]
        num_cycles = 3
        num_reps = 1
        logger.info("TEST MODE: 1 baseline session, 3 cycles")
    else:
        conditions_to_run = args.conditions or CONDITIONS
        num_cycles = args.cycles
        num_reps = args.reps

    total_sessions = len(conditions_to_run) * num_reps
    total_bridge_ticks = total_sessions * num_cycles * 2
    total_agent_cycles = total_sessions * num_cycles
    total_api_calls = total_agent_cycles * len(LLM_AGENTS)

    logger.info(f"\nSystem Validation Runner")
    logger.info(f"{'=' * 50}")
    logger.info(f"Model:          {MODEL_NAME}")
    logger.info(f"Conditions:     {conditions_to_run}")
    logger.info(f"Reps/condition: {num_reps}")
    logger.info(f"Cycles/session: {num_cycles}")
    logger.info(f"Sessions:       {total_sessions}")
    logger.info(f"Bridge ticks:   {total_bridge_ticks}")
    logger.info(f"Agent cycles:   {total_agent_cycles}")
    logger.info(f"Est. API calls: ~{total_api_calls}")
    logger.info(f"{'=' * 50}")

    # Setup
    register_gemini_model()
    override_tier_constraints()

    # Run
    summaries = asyncio.run(
        run_all_sessions(conditions_to_run, num_cycles, num_reps,
                         resume=args.resume)
    )

    # Final report
    logger.info(f"\n{'=' * 70}")
    logger.info("SYSTEM VALIDATION COMPLETE")
    logger.info(f"{'=' * 70}")
    total_cost = sum(s.get("api_cost", 0) for s in summaries)
    total_decisions = sum(s.get("total_decisions", 0) for s in summaries)
    total_anchors = sum(s.get("anchors_created", 0) for s in summaries)
    total_time = sum(s.get("elapsed_seconds", 0) for s in summaries)

    for s in summaries:
        logger.info(
            f"  {s['session_name']}: "
            f"{s['total_decisions']} decisions, "
            f"{s['anchors_created']} anchors, "
            f"{s['total_blocks']} blocks, "
            f"${s.get('api_cost', 0):.4f}"
        )

    logger.info(f"\nTotal: {total_decisions} decisions, "
                f"{total_anchors} anchors, "
                f"${total_cost:.4f} API cost, "
                f"{total_time:.0f}s elapsed")


if __name__ == "__main__":
    main()
