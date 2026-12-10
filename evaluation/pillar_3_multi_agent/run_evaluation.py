#!/usr/bin/env python3
"""
Headless evaluation runner for Pillar 3: Multi-Agent Multi-Model Evaluation.

Runs 8 sessions (4 Gemini models x 2 conditions) through the full engine
pipeline with real LLM API calls. Each session runs 30 agent cycles.

Sessions are saved to engine/sessions/eval_p3_* for analysis by notebooks.

Usage:
    python run_evaluation.py                  # Run all 8 sessions
    python run_evaluation.py --test           # Test run: 1 model, 3 cycles
    python run_evaluation.py --cycles 10      # Custom cycle count
    python run_evaluation.py --models 25pro   # Single model only

Note for the public release
---------------------------
This script recorded the eight eval_p3_* sessions in evaluation/sessions/ on 28 February and 1 March 2026.
It is published as the record of how those sessions were made.
These things were changed for the release.
The script no longer deletes a session folder that already exists.
It checks all target folders before the first session starts.
The help text of --resume says so.
The log line and the comment of --test name the model it really uses.
This note was added.

Read this before you use the script.
  - It calls the Google Gemini API. It needs GOOGLE_API_KEY in engine/.env.
  - The provider has retired gemini-2.0-flash, one of the four models. The model was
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

# Force unbuffered output for real-time log visibility
import functools
logger.remove()
logger.add(sys.stderr, level="DEBUG")

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

# Order: flash/lite models first (cheaper, higher rate limits), then pro models
MODELS = [
    ("20flash",   "gemini-2.0-flash"),
    ("25flash",   "gemini-2.5-flash"),
    ("25flashlt", "gemini-2.5-flash-lite"),
    ("25pro",     "gemini-2.5-pro"),
]

CONDITIONS = ["baseline", "threat"]

DEFAULT_CYCLES = 30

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

# Home device/room configuration -- shared with sysval runner
from evaluation.common.config import HOME_DEVICES, HOME_ROOMS

MAX_RETRIES = 3
CYCLE_TIMEOUT_S = 180  # Per-cycle timeout (3 minutes)
CYCLE_DELAY_S = 3.0  # Delay between cycles for rate limiting
PRO_MODEL_DELAY_S = 5.0  # Extra delay for pro-tier models (stricter rate limits)


# ---------------------------------------------------------------------------
# Registry and constraint setup
# ---------------------------------------------------------------------------

def register_gemini_models():
    """Ensure all 4 Gemini models are in the MODEL_REGISTRY."""
    from engine.model_router import MODEL_REGISTRY

    additions = {
        "gemini-2.5-pro":        {"tier": "pro",   "cost_per_1k": 0.00125,
                                  "provider": "google", "privacy": "cloud"},
        "gemini-2.5-flash":      {"tier": "flash", "cost_per_1k": 0.00015,
                                  "provider": "google", "privacy": "cloud"},
        "gemini-2.5-flash-lite": {"tier": "flash", "cost_per_1k": 0.00008,
                                  "provider": "google", "privacy": "cloud"},
    }
    for name, info in additions.items():
        if name not in MODEL_REGISTRY:
            MODEL_REGISTRY[name] = info
            logger.info(f"Registered model: {name}")


def override_tier_constraints():
    """Relax safety/health min_tier to 'flash' for evaluation.

    This allows assigning flash-tier models to all agents uniformly.
    Documented as an evaluation-only override.
    """
    from engine.model_router import MODEL_CONSTRAINTS
    for agent_id in MODEL_CONSTRAINTS:
        MODEL_CONSTRAINTS[agent_id]["min_tier"] = "flash"
    logger.info("Tier constraints overridden: all agents accept flash-tier models")


# ---------------------------------------------------------------------------
# Cost record flushing
# ---------------------------------------------------------------------------

def flush_cost_records(state):
    """Flush ModelRouter CostTracker records to off-chain model_usage_log.

    The CostTracker accumulates records in-memory but the orchestrator
    never writes them to SQLite. We do it here after each cycle.
    """
    if not state.model_router or not state.store:
        return

    tracker = state.model_router.cost_tracker
    records = list(tracker._records)  # Copy before clearing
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
# Single session runner
# ---------------------------------------------------------------------------

async def run_single_session(
    session_name: str,
    model_name: str,
    is_threat: bool,
    num_cycles: int,
) -> dict:
    """Run a single evaluation session.

    Returns summary dict with session statistics.
    """
    from web.core.bridge import setup_fresh_session, save_current_session
    from web.core.orchestrator import _run_single_agent_cycle
    from engine.mcp_server import get_device_layer
    from evaluation.pillar_3_multi_agent.helpers.threat_injector import (
        inject_threat, clear_threats, reset_tracker,
    )

    condition = "threat" if is_threat else "baseline"
    logger.info(f"\n{'='*70}")
    logger.info(f"SESSION: {session_name}")
    logger.info(f"  Model: {model_name}")
    logger.info(f"  Condition: {condition}")
    logger.info(f"  Cycles: {num_cycles}")
    logger.info(f"{'='*70}")

    # Reset threat tracker from previous session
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

    # Assign model to all LLM-using agents
    for agent_id in LLM_AGENTS:
        result = state.model_router.assign_model(agent_id, model_name)
        if not result.get("success", False):
            logger.warning(
                f"Failed to assign {model_name} to {agent_id}: "
                f"{result.get('reason', 'unknown')}"
            )

    assignments = {aid: state.model_router.get_assignment(aid) for aid in LLM_AGENTS}
    logger.info(f"Model assignments: {set(assignments.values())}")

    # Run cycles
    total_decisions = 0
    total_errors = 0
    total_blocks = 0
    total_arbitrations = 0
    threats_injected = 0
    cycle_results = []
    t_start = time.time()

    for cycle in range(1, num_cycles + 1):
        # Inject threat if scheduled
        threat_info = None
        if is_threat:
            device_layer = get_device_layer()
            threat_info = inject_threat(device_layer, cycle)
            if threat_info:
                threats_injected += 1

        # Run agent cycle with retry + timeout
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
                    f"Cycle {cycle} attempt {attempt+1} timed out "
                    f"after {CYCLE_TIMEOUT_S}s"
                )
                if attempt == MAX_RETRIES - 1:
                    logger.error(
                        f"Cycle {cycle} failed: timeout after {MAX_RETRIES} attempts"
                    )
                    result = {"decisions": 0, "errors": 1, "block": None,
                              "anomaly_decisions": 0, "arbitrations": 0}
                else:
                    wait = CYCLE_DELAY_S * (attempt + 2)
                    logger.info(f"  Waiting {wait}s before retry...")
                    await asyncio.sleep(wait)
            except Exception as e:
                if attempt == MAX_RETRIES - 1:
                    logger.error(
                        f"Cycle {cycle} failed after {MAX_RETRIES} attempts: {e}"
                    )
                    result = {"decisions": 0, "errors": 1, "block": None,
                              "anomaly_decisions": 0, "arbitrations": 0}
                else:
                    wait = CYCLE_DELAY_S * (attempt + 1)
                    logger.warning(
                        f"Cycle {cycle} attempt {attempt+1} failed: {e}. "
                        f"Retrying in {wait}s..."
                    )
                    await asyncio.sleep(wait)

        # Flush cost records to offchain
        flush_cost_records(state)

        # Clear expired threats
        if is_threat:
            device_layer = get_device_layer()
            clear_threats(device_layer, cycle)

        # Accumulate stats
        if result:
            total_decisions += result.get("decisions", 0)
            total_errors += result.get("errors", 0)
            if result.get("block") is not None:
                total_blocks += 1
            total_arbitrations += result.get("arbitrations", 0)
            cycle_results.append(result)

        # Progress logging
        threat_mark = f" | THREAT: {threat_info['type']}" if threat_info else ""
        logger.info(
            f"  Cycle {cycle:02d}/{num_cycles}: "
            f"{result.get('decisions', 0)} decisions, "
            f"{result.get('errors', 0)} errors, "
            f"block {'#' + str(result.get('block')) if result.get('block') else 'none'}"
            f"{threat_mark}"
        )

        # Rate limiting delay (longer for pro models due to stricter quotas)
        delay = PRO_MODEL_DELAY_S if "pro" in model_name else CYCLE_DELAY_S
        await asyncio.sleep(delay)

    elapsed = time.time() - t_start

    # Save session
    logger.info(f"Saving session '{session_name}'...")
    save_result = await asyncio.to_thread(save_current_session)
    logger.info(f"Session saved: {save_result}")

    # Cost summary
    cost_summary = state.model_router.cost_tracker.summary()

    summary = {
        "session_name": session_name,
        "model": model_name,
        "condition": condition,
        "cycles": num_cycles,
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
    logger.info(f"  Decisions: {total_decisions}")
    logger.info(f"  Errors: {total_errors}")
    logger.info(f"  Blocks: {total_blocks}")
    logger.info(f"  Arbitrations: {total_arbitrations}")
    logger.info(f"  Threats: {threats_injected}")
    logger.info(f"  Time: {elapsed:.1f}s")
    logger.info(f"  Cost: ${cost_summary.get('total_cost', 0):.4f} "
                f"({cost_summary.get('total_calls', 0)} calls)")

    return summary


# ---------------------------------------------------------------------------
# Main orchestrator
# ---------------------------------------------------------------------------

def _session_is_complete(session_name: str, min_cycles: int) -> bool:
    """Check if a session already exists with sufficient data."""
    import sqlite3
    sessions_dir = ENGINE_DIR / "sessions" / session_name
    db_path = sessions_dir / "offchain.db"
    bc_path = sessions_dir / "blockchain.json"

    if not db_path.exists() or not bc_path.exists():
        return False

    try:
        conn = sqlite3.connect(str(db_path))
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM agent_decision_outcomes")
        decision_count = cur.fetchone()[0]
        conn.close()
        # Need at least min_cycles * 3 decisions (conservative estimate)
        return decision_count >= min_cycles * 3
    except Exception:
        return False


async def run_all_sessions(
    models: list[tuple[str, str]],
    conditions: list[str],
    num_cycles: int,
    resume: bool = False,
) -> list[dict]:
    """Run all evaluation sessions sequentially."""
    all_summaries = []
    total = len(models) * len(conditions)
    idx = 0

    # Check all target folders before the first session starts. Added for the
    # public release. A run must not make model calls and then stop at a folder
    # that already exists.
    in_the_way = []
    for model_short, _model_name in models:
        for condition in conditions:
            name = f"eval_p3_{model_short}_{condition}"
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

    for model_short, model_name in models:
        for condition in conditions:
            idx += 1
            session_name = f"eval_p3_{model_short}_{condition}"
            is_threat = (condition == "threat")

            # Skip if resuming and session has sufficient data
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
                model_name=model_name,
                is_threat=is_threat,
                num_cycles=num_cycles,
            )
            all_summaries.append(summary)

            # Brief pause between sessions
            if idx < total:
                logger.info("Pausing 5s before next session...")
                await asyncio.sleep(5)

    return all_summaries


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Pillar 3 Multi-Agent Multi-Model Evaluation Runner"
    )
    parser.add_argument(
        "--test", action="store_true",
        help="Test mode: 1 model, 3 cycles"
    )
    parser.add_argument(
        "--cycles", type=int, default=DEFAULT_CYCLES,
        help=f"Number of cycles per session (default: {DEFAULT_CYCLES})"
    )
    parser.add_argument(
        "--models", nargs="*", default=None,
        help="Model short names to run (e.g., 25pro 20flash). Default: all 4."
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

    # Configure models
    if args.test:
        models_to_run = [MODELS[2]]  # gemini-2.5-flash-lite
        conditions_to_run = ["baseline"]
        num_cycles = 3
        logger.info(f"TEST MODE: 1 model ({models_to_run[0][1]}), baseline only, 3 cycles")
    else:
        if args.models:
            model_map = {short: (short, full) for short, full in MODELS}
            models_to_run = [model_map[m] for m in args.models if m in model_map]
        else:
            models_to_run = MODELS

        conditions_to_run = args.conditions or CONDITIONS
        num_cycles = args.cycles

    total_sessions = len(models_to_run) * len(conditions_to_run)
    total_api_calls = total_sessions * num_cycles * len(LLM_AGENTS)

    logger.info(f"\nPillar 3 Evaluation Runner")
    logger.info(f"{'='*50}")
    logger.info(f"Models:     {[m[1] for m in models_to_run]}")
    logger.info(f"Conditions: {conditions_to_run}")
    logger.info(f"Cycles:     {num_cycles}")
    logger.info(f"Sessions:   {total_sessions}")
    logger.info(f"Est. API calls: ~{total_api_calls}")
    logger.info(f"{'='*50}")

    # Setup
    register_gemini_models()
    override_tier_constraints()

    # Run
    summaries = asyncio.run(
        run_all_sessions(models_to_run, conditions_to_run, num_cycles,
                         resume=args.resume)
    )

    # Final report
    logger.info(f"\n{'='*70}")
    logger.info("EVALUATION COMPLETE")
    logger.info(f"{'='*70}")
    total_cost = sum(s.get("api_cost", 0) for s in summaries)
    total_decisions = sum(s.get("total_decisions", 0) for s in summaries)
    total_time = sum(s.get("elapsed_seconds", 0) for s in summaries)

    for s in summaries:
        logger.info(
            f"  {s['session_name']}: "
            f"{s['total_decisions']} decisions, "
            f"{s['total_blocks']} blocks, "
            f"${s.get('api_cost', 0):.4f}"
        )

    logger.info(f"\nTotal: {total_decisions} decisions, "
                f"${total_cost:.4f} API cost, "
                f"{total_time:.0f}s elapsed")


if __name__ == "__main__":
    main()
