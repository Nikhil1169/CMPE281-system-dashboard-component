#!/usr/bin/env python3
"""Play every alert sound clip in the terminal, printing the label the dashboard shows above each one.

usage:
  python3 scripts/play_sounds.py              play all 13 clips in order
  python3 scripts/play_sounds.py fall cough   play only these alert types
  python3 scripts/play_sounds.py --list       print types and labels without playing
  python3 scripts/play_sounds.py --pause 2    wait 2 s between clips (default 1)

Ctrl+C skips the current clip; press it twice quickly to stop.
Uses afplay (macOS), else ffplay, paplay or aplay, whichever is installed.
"""
import argparse
import json
import pathlib
import shutil
import subprocess
import sys
import time

SOUNDS = pathlib.Path(__file__).resolve().parent.parent / "backend" / "stubs" / "sounds"


def player() -> list[str]:
    for cmd in (["afplay"], ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet"], ["paplay"], ["aplay", "-q"]):
        if shutil.which(cmd[0]):
            return cmd
    sys.exit("No audio player found: install ffmpeg (ffplay) or use macOS afplay.")


def main():
    ap = argparse.ArgumentParser(description="Listen to the alert sound clips with their labels.")
    ap.add_argument("types", nargs="*", help="alert types to play (default: all)")
    ap.add_argument("--list", action="store_true", help="only print types and labels")
    ap.add_argument("--pause", type=float, default=1.0, help="seconds of quiet between clips")
    args = ap.parse_args()

    sounds = json.loads((SOUNDS / "sounds.json").read_text())
    unknown = [t for t in args.types if t not in sounds]
    if unknown:
        sys.exit(f"Unknown alert type(s): {', '.join(unknown)}\nKnown: {', '.join(sounds)}")
    chosen = args.types or list(sounds)

    if args.list:
        for t in chosen:
            print(f"{t:14s} {sounds[t]['seconds']:5.1f}s  {sounds[t]['label']}")
        return

    cmd = player()
    for i, t in enumerate(chosen, 1):
        s = sounds[t]
        print(f"\n[{i}/{len(chosen)}] {t}  ({s['seconds']}s)\n  ▶ {s['label']}")
        print("  source: " + "; ".join(f"{x['title']} by {x['author']} ({x['license']})" for x in s["sources"]))
        try:
            subprocess.run(cmd + [str(SOUNDS / s["file"])], check=False)
            if i < len(chosen):
                time.sleep(args.pause)
        except KeyboardInterrupt:
            print("  skipped (Ctrl+C again within 1 s to stop)")
            try:
                time.sleep(1)
            except KeyboardInterrupt:
                print("\nstopped")
                return
    print("\ndone")


if __name__ == "__main__":
    main()
