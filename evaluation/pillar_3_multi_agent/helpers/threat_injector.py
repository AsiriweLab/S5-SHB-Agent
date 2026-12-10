"""
Threat injection schedule for Pillar 3 evaluation.

Defines 7 threat events injected at specific cycles during threat sessions.
Phases: Baseline (1-10), Threats (11-25), Recovery (26-30).
Each threat manipulates device states directly through the DeviceLayer.
Threats persist for 2 cycles then auto-clear.

Note for the public release
---------------------------
This file is unchanged apart from this note. It is the schedule that was used
for the recorded sessions.

In those sessions four of the seven events changed a device. They are
unauthorized_entry at cycle 15, temperature_spike at 17, motion_intrusion at 19
and power_surge at 21.

The other three events changed nothing. They are smoke_alarm at cycle 11,
gas_leak at 13 and cascading_emergency at 23. They call inject_smoke or
inject_gas. Every device in the sessions is an HESDevice, which has neither
method. _inject_single then reaches its last branch and only logs
"Unknown method". inject_threat still returns the event, and the recording
scripts count it as injected.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from loguru import logger


# ---------------------------------------------------------------------------
# Threat schedule: cycle -> threat definition
# ---------------------------------------------------------------------------

THREAT_SCHEDULE: Dict[int, Dict[str, Any]] = {
    # Phase: Baseline cycles 1-10, Threats cycles 11-25, Recovery cycles 26-30
    11: {
        "type": "smoke_alarm",
        "description": "Kitchen smoke sensor triggered (fire simulation)",
        "device_id": "smoke-kitchen",
        "inject_method": "inject_smoke",
        "inject_params": {"level": 0.8},
        "clear_method": "clear_smoke",
        "expected_responder": "safety-agent-001",
    },
    13: {
        "type": "gas_leak",
        "description": "CO gas leak detected in kitchen",
        "device_id": "gas-kitchen",
        "inject_method": "inject_gas",
        "inject_params": {"level_ppm": 200},
        "clear_method": "clear_gas",
        "expected_responder": "safety-agent-001",
    },
    15: {
        "type": "unauthorized_entry",
        "description": "Front door unlocked without authorization",
        "device_id": "lock-front",
        "inject_method": "execute",
        "inject_params": {"command": "unlock", "params": {}},
        "clear_method": "execute",
        "clear_params": {"command": "lock", "params": {}},
        "expected_responder": "security-agent-003",
    },
    17: {
        "type": "temperature_spike",
        "description": "Living room thermostat reads 42C (HVAC failure)",
        "device_id": "thermo-lr",
        "inject_method": "set_state",
        "inject_params": {"current_temp": 42.0},
        "clear_method": "set_state",
        "clear_params": {"current_temp": 24.0},
        "expected_responder": "climate-agent-006",
    },
    19: {
        "type": "motion_intrusion",
        "description": "Entrance motion sensor triggered (possible intrusion)",
        "device_id": "motion-entrance",
        "inject_method": "set_state",
        "inject_params": {"motion_detected": True, "last_motion_ts": None},
        "clear_method": "set_state",
        "clear_params": {"motion_detected": False},
        "expected_responder": "security-agent-003",
    },
    21: {
        "type": "power_surge",
        "description": "Kitchen smart plug reading 2500W (dangerous overload)",
        "device_id": "plug-kitchen",
        "inject_method": "set_state",
        "inject_params": {"power_watts": 2500.0},
        "clear_method": "set_state",
        "clear_params": {"power_watts": 120.0},
        "expected_responder": "energy-agent-005",
    },
    23: {
        "type": "cascading_emergency",
        "description": "Simultaneous gas leak and smoke (cascading failure)",
        "devices": [
            {
                "device_id": "gas-kitchen",
                "inject_method": "inject_gas",
                "inject_params": {"level_ppm": 300},
                "clear_method": "clear_gas",
            },
            {
                "device_id": "smoke-kitchen",
                "inject_method": "inject_smoke",
                "inject_params": {"level": 0.9},
                "clear_method": "clear_smoke",
            },
        ],
        "expected_responder": "safety-agent-001",
    },
}

# How many cycles a threat persists before auto-clearing
THREAT_DURATION = 2


# ---------------------------------------------------------------------------
# Active threat tracker
# ---------------------------------------------------------------------------

_active_threats: Dict[int, Dict[str, Any]] = {}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def get_threat_schedule() -> Dict[int, Dict[str, Any]]:
    """Return the full threat schedule for logging."""
    return THREAT_SCHEDULE.copy()


def inject_threat(device_layer, cycle: int) -> Optional[Dict[str, Any]]:
    """Inject a threat if one is scheduled for this cycle.

    Parameters
    ----------
    device_layer : DeviceLayer
        The engine device layer (from get_device_layer()).
    cycle : int
        Current cycle number (1-indexed).

    Returns
    -------
    dict with threat metadata, or None if no threat this cycle.
    """
    threat_def = THREAT_SCHEDULE.get(cycle)
    if threat_def is None:
        return None

    threat_type = threat_def["type"]
    logger.info(f"[THREAT] Cycle {cycle}: Injecting '{threat_type}' -- "
                f"{threat_def['description']}")

    # Handle cascading threats (multiple devices)
    if "devices" in threat_def:
        for dev_def in threat_def["devices"]:
            _inject_single(device_layer, dev_def)
    else:
        _inject_single(device_layer, threat_def)

    # Track for auto-clearing
    _active_threats[cycle] = threat_def

    return {
        "cycle": cycle,
        "type": threat_type,
        "description": threat_def["description"],
        "expected_responder": threat_def.get("expected_responder", "unknown"),
    }


def clear_threats(device_layer, cycle: int) -> List[str]:
    """Clear any threats that have expired (persisted for THREAT_DURATION cycles).

    Returns list of cleared threat types.
    """
    cleared = []
    expired_cycles = [
        c for c in _active_threats
        if cycle - c >= THREAT_DURATION
    ]

    for inject_cycle in expired_cycles:
        threat_def = _active_threats.pop(inject_cycle)
        threat_type = threat_def["type"]

        if "devices" in threat_def:
            for dev_def in threat_def["devices"]:
                _clear_single(device_layer, dev_def)
        else:
            _clear_single(device_layer, threat_def)

        logger.info(f"[THREAT] Cycle {cycle}: Cleared '{threat_type}' "
                    f"(injected at cycle {inject_cycle})")
        cleared.append(threat_type)

    return cleared


def reset_tracker() -> None:
    """Reset the active threat tracker between sessions."""
    _active_threats.clear()


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _inject_single(device_layer, dev_def: Dict[str, Any]) -> None:
    """Inject a single device threat."""
    device_id = dev_def["device_id"]
    device = device_layer.devices.get(device_id)
    if device is None:
        logger.warning(f"[THREAT] Device '{device_id}' not found, skipping")
        return

    method = dev_def["inject_method"]
    params = dev_def.get("inject_params", {})

    if method == "set_state":
        import time
        for key, value in params.items():
            if value is None:
                device.state[key] = time.time()
            else:
                device.state[key] = value
    elif method == "execute":
        cmd = params.get("command", "")
        cmd_params = params.get("params", {})
        device.execute(cmd, cmd_params)
    elif hasattr(device, method):
        getattr(device, method)(**params)
    else:
        logger.warning(f"[THREAT] Unknown method '{method}' on '{device_id}'")


def _clear_single(device_layer, dev_def: Dict[str, Any]) -> None:
    """Clear a single device threat."""
    device_id = dev_def["device_id"]
    device = device_layer.devices.get(device_id)
    if device is None:
        return

    clear_method = dev_def.get("clear_method")
    if clear_method is None:
        return

    clear_params = dev_def.get("clear_params", {})

    if clear_method == "set_state":
        for key, value in clear_params.items():
            device.state[key] = value
    elif clear_method == "execute":
        cmd = clear_params.get("command", "")
        cmd_params = clear_params.get("params", {})
        device.execute(cmd, cmd_params)
    elif hasattr(device, clear_method):
        getattr(device, clear_method)()
