"""
Evaluation configuration: seeds, paths, run counts.

Central configuration for all evaluation notebooks. Every notebook imports
from here to ensure consistent settings across all experiments.
"""

from __future__ import annotations

import os
from pathlib import Path


# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

# Root of the evaluation directory
EVAL_DIR = Path(__file__).resolve().parent.parent

# Root of the engine directory
ENGINE_DIR = EVAL_DIR.parent / "engine"

# The recorded evaluation sessions shipped with this folder. The loaders read them here.
# The application and the recording scripts write new sessions to engine/sessions/.
SESSIONS_DIR = EVAL_DIR / "sessions"

# Per-pillar results directories (created on demand by notebooks)
PILLAR_1_DIR = EVAL_DIR / "pillar_1_governance"
PILLAR_2_DIR = EVAL_DIR / "pillar_2_blockchain"
PILLAR_3_DIR = EVAL_DIR / "pillar_3_multi_agent"
SYSVAL_DIR = EVAL_DIR / "system_validation"


# ---------------------------------------------------------------------------
# Reproducibility
# ---------------------------------------------------------------------------

# Seed passed to numpy by the blockchain notebooks. It affects no stored or reported
# value. The workload is a fixed list (workloads.py). Mining times, nonces, keys and
# timestamps do not come from numpy's generator.
SEED = 42

# Number of runs per configuration in the blockchain experiments
N_RUNS = 10


# ---------------------------------------------------------------------------
# Output formats
# ---------------------------------------------------------------------------

# Decimal places for millisecond timing values
TIMING_PRECISION = 2

# Decimal places for statistical test p-values
P_VALUE_PRECISION = 4

# Confidence level for confidence intervals
CONFIDENCE_LEVEL = 0.95


# ---------------------------------------------------------------------------
# Engine path helper
# ---------------------------------------------------------------------------

def ensure_engine_path() -> None:
    """Add engine/ to sys.path if not already present.

    Call this in every notebook's Cell 4 before importing engine modules.
    """
    import sys
    engine_str = str(ENGINE_DIR)
    if engine_str not in sys.path:
        sys.path.insert(0, engine_str)


# ---------------------------------------------------------------------------
# Shared smart home configuration (16 devices, 4 rooms)
# ---------------------------------------------------------------------------
# Used by both pillar_3/run_evaluation.py and system_validation/run_sysval.py.

HOME_DEVICES = [
    {"id": "thermo-lr",         "device_type": "thermostat",         "room_id": "living_room",  "name": "Living Room Thermostat",
     "properties": {"current_temp": 23.5, "target_temp": 22.0, "mode": "auto", "is_on": True}},
    {"id": "lock-front",        "device_type": "smart_lock",         "room_id": "entrance",     "name": "Front Door Lock",
     "properties": {"is_locked": True}},
    {"id": "lock-back",         "device_type": "smart_lock",         "room_id": "kitchen",      "name": "Back Door Lock",
     "properties": {"is_locked": True}},
    {"id": "light-lr",          "device_type": "smart_light",        "room_id": "living_room",  "name": "Living Room Light",
     "properties": {"is_on": True, "brightness": 70}},
    {"id": "light-br",          "device_type": "smart_light",        "room_id": "bedroom",      "name": "Bedroom Light",
     "properties": {"is_on": False, "brightness": 0}},
    {"id": "smoke-kitchen",     "device_type": "smoke_detector",     "room_id": "kitchen",      "name": "Kitchen Smoke Detector",
     "properties": {"smoke_level": 0.02, "alarm_active": False}},
    {"id": "gas-kitchen",       "device_type": "co_detector",        "room_id": "kitchen",      "name": "Kitchen CO Detector",
     "properties": {"gas_level_ppm": 5, "gas_type": "CO", "alarm_active": False}},
    {"id": "motion-lr",         "device_type": "motion_sensor",      "room_id": "living_room",  "name": "Living Room Motion",
     "properties": {"motion_detected": True, "last_motion": "recent"}},
    {"id": "motion-entrance",   "device_type": "motion_sensor",      "room_id": "entrance",     "name": "Entrance Motion",
     "properties": {"motion_detected": False, "last_motion": "recent"}},
    {"id": "cam-entrance",      "device_type": "security_camera",    "room_id": "entrance",     "name": "Entrance Camera",
     "properties": {"is_recording": True, "motion_detected": False}},
    {"id": "cam-lr",            "device_type": "security_camera",    "room_id": "living_room",  "name": "Living Room Camera",
     "properties": {"is_recording": True, "motion_detected": True}},
    {"id": "plug-lr",           "device_type": "smart_plug",         "room_id": "living_room",  "name": "Living Room Plug",
     "properties": {"power_watts": 65.0, "voltage": 220, "is_on": True}},
    {"id": "plug-kitchen",      "device_type": "smart_plug",         "room_id": "kitchen",      "name": "Kitchen Plug",
     "properties": {"power_watts": 120.0, "voltage": 220, "is_on": True}},
    {"id": "hvac-main",         "device_type": "hvac_controller",    "room_id": "living_room",  "name": "Main HVAC",
     "properties": {"current_temp": 24.0, "target_temp": 22.0, "humidity": 55, "mode": "cool", "fan_speed": "auto", "is_on": True}},
    {"id": "appliance-washer",  "device_type": "smart_washer",       "room_id": "kitchen",      "name": "Kitchen Washer",
     "properties": {"runtime_hours": 2100, "status": "ok", "is_on": True}},
    {"id": "appliance-fridge",  "device_type": "smart_refrigerator", "room_id": "kitchen",      "name": "Kitchen Fridge",
     "properties": {"runtime_hours": 8500, "status": "ok", "is_on": True}},
]

HOME_ROOMS = [
    {"id": "living_room", "name": "Living Room"},
    {"id": "kitchen",     "name": "Kitchen"},
    {"id": "bedroom",     "name": "Bedroom"},
    {"id": "entrance",    "name": "Entrance"},
]
