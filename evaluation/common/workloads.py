"""
Canonical workload definition for all blockchain evaluation experiments.

This is the SINGLE source of truth for the 4-phase smart-home workload.
Every runner (our blockchain, Ganache baseline, Fabric baseline) imports
from here to guarantee identical input across platforms.

Workload simulates a realistic 24-hour smart-home cycle:
  Phase 1: IDLE       -- nighttime, minimal activity
  Phase 2: NORMAL     -- daytime routine
  Phase 3: EMERGENCY  -- fire/gas burst (high transaction volume)
  Phase 4: RECOVERY   -- post-emergency cooldown
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Tuple


# ---------------------------------------------------------------------------
# Phase definition
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class WorkloadPhase:
    """One phase of the smart-home workload."""
    name: str
    tx_counts: Tuple[int, ...]  # tx count per block in this phase
    description: str = ""

    @property
    def n_blocks(self) -> int:
        return len(self.tx_counts)

    @property
    def total_tx(self) -> int:
        return sum(self.tx_counts)


# ---------------------------------------------------------------------------
# The 4-phase workload (identical to engine/eval_adaptive_pow.py)
# ---------------------------------------------------------------------------

PHASES = (
    WorkloadPhase(
        name="IDLE",
        tx_counts=(1, 2, 1, 1, 2),
        description="Nighttime, no activity. 1-2 tx per block.",
    ),
    WorkloadPhase(
        name="NORMAL",
        tx_counts=(5, 4, 6, 5, 4),
        description="Daytime routine. 4-6 tx per block.",
    ),
    WorkloadPhase(
        name="EMERGENCY",
        tx_counts=(12, 15, 11, 14, 13),
        description="Fire/gas emergency burst. 10-15 tx per block.",
    ),
    WorkloadPhase(
        name="RECOVERY",
        tx_counts=(3, 2, 2, 3, 2),
        description="Post-emergency cooldown. 2-3 tx per block.",
    ),
)

# Phase names as a flat list (for iteration / display)
PHASE_NAMES = tuple(p.name for p in PHASES)

# Total blocks across all phases
TOTAL_BLOCKS = sum(p.n_blocks for p in PHASES)

# Total transactions across all phases
TOTAL_TX = sum(p.total_tx for p in PHASES)

# Legacy format (list of tuples) compatible with engine/eval_adaptive_pow.py
WORKLOAD_LEGACY = [
    (p.name, list(p.tx_counts)) for p in PHASES
]


# ---------------------------------------------------------------------------
# Blockchain configuration profiles
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class BlockchainConfig:
    """One blockchain configuration for evaluation."""
    label: str              # Short label, e.g. "A"
    name: str               # Full name, e.g. "Static d=2"
    difficulty: int
    adaptive_enabled: bool
    adaptive_min: int = 1
    adaptive_max: int = 4
    adaptive_tx_low: int = 3
    adaptive_tx_high: int = 10
    adaptive_window: int = 3
    platform: str = "ours"  # "ours", "ganache", "fabric"


# Our 5 configs (A-E)
OUR_CONFIGS = (
    BlockchainConfig(
        label="A", name="Static d=2",
        difficulty=2, adaptive_enabled=False,
    ),
    BlockchainConfig(
        label="B", name="Static d=3",
        difficulty=3, adaptive_enabled=False,
    ),
    BlockchainConfig(
        label="C", name="Adaptive (balanced)",
        difficulty=2, adaptive_enabled=True,
        adaptive_min=1, adaptive_max=4,
        adaptive_tx_low=3, adaptive_tx_high=10,
        adaptive_window=3,
    ),
    BlockchainConfig(
        label="D", name="Adaptive (aggressive)",
        difficulty=2, adaptive_enabled=True,
        adaptive_min=1, adaptive_max=5,
        adaptive_tx_low=2, adaptive_tx_high=8,
        adaptive_window=2,
    ),
    BlockchainConfig(
        label="E", name="Adaptive (conservative)",
        difficulty=3, adaptive_enabled=True,
        adaptive_min=2, adaptive_max=4,
        adaptive_tx_low=3, adaptive_tx_high=10,
        adaptive_window=4,
    ),
)

# External baselines (F-G). No runner for them is part of this folder.
BASELINE_CONFIGS = (
    BlockchainConfig(
        label="F", name="Ethereum-Ganache",
        difficulty=0, adaptive_enabled=False,
        platform="ganache",
    ),
    BlockchainConfig(
        label="G", name="Hyperledger Fabric",
        difficulty=0, adaptive_enabled=False,
        platform="fabric",
    ),
)

# All configs (A-G)
ALL_CONFIGS = OUR_CONFIGS + BASELINE_CONFIGS

# Only our configs (A-E), used for nonce/difficulty experiments
ADAPTIVE_CONFIGS = tuple(c for c in OUR_CONFIGS if c.adaptive_enabled)
STATIC_CONFIGS = tuple(c for c in OUR_CONFIGS if not c.adaptive_enabled)


# ---------------------------------------------------------------------------
# Utility
# ---------------------------------------------------------------------------

def flat_block_schedule() -> List[Tuple[str, int, int]]:
    """Return a flat list of (phase_name, block_index_in_phase, tx_count).

    Useful for iterating over all 20 blocks sequentially.
    """
    schedule = []
    for phase in PHASES:
        for i, tx_count in enumerate(phase.tx_counts):
            schedule.append((phase.name, i, tx_count))
    return schedule
