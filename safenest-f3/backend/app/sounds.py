"""Real recordings for alert clips (simulator/sounds, credits in CREDITS.md there).

Each AI label has a recording that matches it, with the exact label of what the listener hears and a credit
line. A label without a recording keeps the synthetic tone from simulator/make_clips.py, labelled as such.
"""
from __future__ import annotations

import json
from pathlib import Path

SOUNDS_DIR = Path(__file__).resolve().parents[2] / "simulator" / "sounds"
SOUNDS: dict[str, dict] = json.loads((SOUNDS_DIR / "sounds.json").read_text()) if (SOUNDS_DIR / "sounds.json").exists() else {}
SYNTHETIC = "Synthetic test tone (no recording for this alert type)"


def clip_info(clip_name: str | None) -> dict:
    """clipLabel and clipCredit for a stored clip name (a recording's .mp3 or a synthetic .wav)."""
    if not clip_name:
        return {"clipLabel": None, "clipCredit": None}
    for s in SOUNDS.values():
        if s["file"] == clip_name:
            credit = "; ".join(f"{x['title']} by {x['author']} ({x['license']})" for x in s["sources"])
            return {"clipLabel": s["label"], "clipCredit": f"Recording: {credit}, via Wikimedia Commons"}
    return {"clipLabel": SYNTHETIC, "clipCredit": None}
