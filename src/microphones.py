"""The microphones to choose from, under the names people know them by."""

import json
import subprocess

import sounddevice as sd

from windows import WINDOWS

# PortAudio's name, through PulseAudio or PipeWire, for whatever the system uses.
SYSTEM_SOURCE = 'Default Source'


def _descriptions():
    """PipeWire's device name -> its description, empty without PipeWire."""
    try:
        dump = subprocess.run(['pw-dump'], capture_output=True, text=True, timeout=2, check=True)
        nodes = json.loads(dump.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return {}
    properties = [(node.get('info') or {}).get('props') or {} for node in nodes]
    return {p['node.name']: p['node.description'] for p in properties
            if p.get('media.class') == 'Audio/Source' and p.get('node.description')}


def list_microphones():
    """``[(name for the settings, name to show)]``, the system's choice left out."""
    if WINDOWS:
        return _windows_microphones()
    names = [device['name'] for device in sd.query_devices() if device['max_input_channels']]
    described = _descriptions()
    known = [(name, described[name]) for name in names if name in described]
    return known or [(name, name) for name in names if name != SYSTEM_SOURCE]


def _windows_microphones():
    """Windows lists each one several times, once per sound system: keep one."""
    system = sd.query_hostapis(sd.default.hostapi)
    devices = [sd.query_devices(index) for index in system['devices']]
    return [(f'{device["name"]}, {system["name"]}', device['name'])
            for device in devices if device['max_input_channels']]


def system_microphone():
    """The setting that follows the system's choice."""
    names = [device['name'] for device in sd.query_devices()]
    return SYSTEM_SOURCE if SYSTEM_SOURCE in names else None
