"""
Blockchain evaluation runner for configs A-E (our adaptive PoW).

Runs the canonical 4-phase workload against a given BlockchainConfig
for N independent runs, collecting per-block metrics:
  - mining time (ms)
  - nonce count
  - difficulty used
  - transaction count
  - phase label

Returns structured results for downstream analysis in notebooks.
"""

from __future__ import annotations

import sys
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional

import numpy as np

# Ensure engine is importable
from evaluation.common.config import ensure_engine_path
ensure_engine_path()

from blockchain import Blockchain, Transaction, generate_keypair, sign_data
from evaluation.common.workloads import (
    BlockchainConfig, PHASES, TOTAL_BLOCKS, flat_block_schedule,
)


# ---------------------------------------------------------------------------
# Result data structures
# ---------------------------------------------------------------------------

@dataclass
class BlockResult:
    """Metrics for a single mined block."""
    global_index: int       # 0-based across all 20 blocks
    phase: str              # IDLE, NORMAL, EMERGENCY, RECOVERY
    phase_block_index: int  # 0-based within the phase
    tx_count: int
    difficulty: int
    nonce: int
    mining_time_ms: float


@dataclass
class RunResult:
    """Metrics for a single complete run (20 blocks)."""
    run_index: int
    config_label: str
    blocks: List[BlockResult] = field(default_factory=list)

    @property
    def total_time_ms(self) -> float:
        return sum(b.mining_time_ms for b in self.blocks)

    @property
    def total_nonce(self) -> int:
        return sum(b.nonce for b in self.blocks)

    def phase_blocks(self, phase_name: str) -> List[BlockResult]:
        return [b for b in self.blocks if b.phase == phase_name]

    def phase_times(self, phase_name: str) -> List[float]:
        return [b.mining_time_ms for b in self.blocks if b.phase == phase_name]

    def phase_nonces(self, phase_name: str) -> List[int]:
        return [b.nonce for b in self.blocks if b.phase == phase_name]

    def phase_difficulties(self, phase_name: str) -> List[int]:
        return [b.difficulty for b in self.blocks if b.phase == phase_name]


@dataclass
class ConfigResult:
    """Aggregated results for one config across N runs."""
    config: BlockchainConfig
    runs: List[RunResult] = field(default_factory=list)

    @property
    def n_runs(self) -> int:
        return len(self.runs)

    def all_times(self) -> List[float]:
        """All mining times across all runs (flattened)."""
        return [b.mining_time_ms for r in self.runs for b in r.blocks]

    def all_nonces(self) -> List[int]:
        """All nonces across all runs (flattened)."""
        return [b.nonce for r in self.runs for b in r.blocks]

    def per_run_total_times(self) -> List[float]:
        """Total mining time per run."""
        return [r.total_time_ms for r in self.runs]

    def per_run_total_nonces(self) -> List[int]:
        """Total nonce count per run."""
        return [r.total_nonce for r in self.runs]

    def phase_times(self, phase_name: str) -> List[float]:
        """All mining times for a given phase across all runs."""
        return [t for r in self.runs for t in r.phase_times(phase_name)]

    def phase_nonces(self, phase_name: str) -> List[int]:
        """All nonces for a given phase across all runs."""
        return [n for r in self.runs for n in r.phase_nonces(phase_name)]

    def difficulty_traces(self) -> List[List[int]]:
        """Difficulty used per block for each run. Shape: [n_runs][20]."""
        return [[b.difficulty for b in r.blocks] for r in self.runs]

    def throughput_per_run(self) -> List[float]:
        """Transactions per second per run."""
        results = []
        for r in self.runs:
            total_tx = sum(b.tx_count for b in r.blocks)
            total_sec = r.total_time_ms / 1000.0
            results.append(total_tx / total_sec if total_sec > 0 else 0.0)
        return results


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------

def run_single(
    config: BlockchainConfig,
    run_index: int = 0,
) -> RunResult:
    """Execute one complete run of the workload against a blockchain config.

    Creates a fresh Blockchain instance, registers a test agent, and
    processes all 20 blocks across 4 phases.

    Parameters
    ----------
    config : BlockchainConfig
        Configuration to evaluate (must have platform='ours').
    run_index : int
        Index of this run (for tracking).

    Returns
    -------
    RunResult with 20 BlockResult entries.
    """
    assert config.platform == "ours", (
        f"blockchain_runner only handles platform='ours', got '{config.platform}'"
    )

    # Fresh blockchain
    chain = Blockchain(
        difficulty=config.difficulty,
        adaptive_enabled=config.adaptive_enabled,
        adaptive_min=config.adaptive_min,
        adaptive_max=config.adaptive_max,
        adaptive_tx_low=config.adaptive_tx_low,
        adaptive_tx_high=config.adaptive_tx_high,
        adaptive_window=config.adaptive_window,
    )

    # Register a test agent
    privkey, pubkey = generate_keypair()
    chain.registry.register("eval-agent", pubkey)
    chain.permissions.grant_all("eval-agent")
    chain.priorities.set_priority("eval-agent", 0.5)

    result = RunResult(run_index=run_index, config_label=config.label)
    schedule = flat_block_schedule()
    global_idx = 0

    for phase_name, phase_block_idx, tx_count in schedule:
        # Create transactions
        for i in range(tx_count):
            tx = Transaction(
                agent_id="eval-agent",
                action="turn_on",
                target_device=f"dev-{i}",
                params={},
                confidence=0.9,
                reasoning_hash=f"h-{phase_name}-{i}-{run_index}-{global_idx}",
            )
            tx.signature = sign_data(privkey, tx.payload_bytes())
            chain.validate_and_add(tx)

        # Mine
        t0 = time.perf_counter()
        block = chain.mine_pending()
        elapsed_ms = (time.perf_counter() - t0) * 1000

        if block is not None:
            result.blocks.append(BlockResult(
                global_index=global_idx,
                phase=phase_name,
                phase_block_index=phase_block_idx,
                tx_count=tx_count,
                difficulty=getattr(block, "difficulty_used", config.difficulty),
                nonce=block.nonce,
                mining_time_ms=elapsed_ms,
            ))

        global_idx += 1

    return result


def run_config(
    config: BlockchainConfig,
    n_runs: int = 10,
    progress_callback=None,
) -> ConfigResult:
    """Run the workload N times for a given config.

    Parameters
    ----------
    config : BlockchainConfig
        Configuration to evaluate.
    n_runs : int
        Number of independent runs.
    progress_callback : callable, optional
        Called with (run_index, n_runs) after each run.

    Returns
    -------
    ConfigResult with n_runs RunResult entries.
    """
    cr = ConfigResult(config=config)

    for i in range(n_runs):
        run_result = run_single(config, run_index=i)
        cr.runs.append(run_result)

        if progress_callback:
            progress_callback(i, n_runs)

    return cr


def run_all_our_configs(
    configs: Optional[tuple] = None,
    n_runs: int = 10,
    verbose: bool = True,
) -> Dict[str, ConfigResult]:
    """Run the workload for all our configs (A-E).

    Parameters
    ----------
    configs : tuple of BlockchainConfig, optional
        Defaults to OUR_CONFIGS from workloads.py.
    n_runs : int
        Number of independent runs per config.
    verbose : bool
        Print progress.

    Returns
    -------
    dict mapping config label -> ConfigResult
    """
    from evaluation.common.workloads import OUR_CONFIGS

    if configs is None:
        configs = OUR_CONFIGS

    results = {}
    for cfg in configs:
        if verbose:
            print(f"  Running config {cfg.label} ({cfg.name}) ...",
                  end="", flush=True)

        def _progress(i, n):
            if verbose and (i + 1) % 10 == 0:
                print(f" {i+1}", end="", flush=True)

        cr = run_config(cfg, n_runs=n_runs, progress_callback=_progress)
        results[cfg.label] = cr

        if verbose:
            mean_time = np.mean(cr.per_run_total_times())
            print(f" done (mean total: {mean_time:.1f}ms)"
                  .encode("ascii", "replace").decode())

    return results
