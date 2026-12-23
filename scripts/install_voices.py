"""Install or verify the pinned local Piper voices (CL-R8-01).

Usage:
  python scripts/install_voices.py [--cache DIR ...] [--download] [--check] [--json]

--check     verify only; exit 0 when the package and every model are verified.
--cache     offline cache folder(s) holding the model files (and wheels/).
            Defaults: %PROFESSORIA_VOICE_CACHE% then the nearest `voice-cache` folder.
--download  allow fetching missing models from the pinned upstream revision.
Exit codes: 0 ok, 2 refused (SHA256 mismatch), 3 unavailable, 4 package problem.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import voice_assets  # noqa: E402


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache", action="append", default=None)
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    caches = [Path(item) for item in args.cache] if args.cache else None
    report = {}
    if not args.check:
        report = voice_assets.install_models(cache_dirs=caches, allow_download=args.download,
                                             log=(lambda *_: None) if args.json else print)
    status = voice_assets.provisioning_status(refresh=True)
    if args.json:
        print(json.dumps({"install": report, "status": status}, ensure_ascii=False, indent=1))
    else:
        for row in status["models"]:
            print(f"{row['state']:>13}  {row['file']}")
        pkg = status["package"]
        print(f"package piper-tts wanted {pkg['wanted']} installed {pkg['installed'] or '-'}: "
              f"{'ok' if pkg['ok'] else pkg['reason']}")
        print("VOICES READY" if status["ok"] else f"VOICES NOT READY: {status['reason']}")
    if report.get("refused"):
        return 2
    if report.get("unavailable"):
        return 3
    if not status["package"]["ok"]:
        return 4
    return 0 if status["ok"] else 3


if __name__ == "__main__":
    sys.exit(main())
