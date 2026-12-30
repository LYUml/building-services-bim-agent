"""Pinned unit, high and low fan, and diffuser data. Values retain their source keys."""

import json
from pathlib import Path

DATA = json.loads(Path(__file__).with_name("catalogue.json").read_bytes())
LOW = json.loads(Path(__file__).with_name("low_fan.json").read_bytes())
