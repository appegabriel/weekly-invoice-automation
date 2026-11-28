"""Wait until the send time, in slices that fit GitHub-hosted jobs.

GitHub often starts scheduled runs hours late, and a hosted job stops after 6 hours.
So the workflow starts early (or is dispatched ahead of time), runs this module in a
few chained slices of at most --max seconds each, and only then builds and sends.

    python -m invoicer.wait --at "2026-11-30 07:00" --slices 6   # absolute, in --tz
    python -m invoicer.wait --at 07:00 --slices 6                # today, in --tz
    python -m invoicer.wait --at 07:00 --slices 0                # guard: fail if not yet time

No personal data is involved, so it needs no config or secrets.
"""
from __future__ import annotations

import argparse
import sys
import time
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

MAX_SLICE = 20700  # 5 h 45 min, inside the 6 h limit of a GitHub-hosted job
GRACE = 60         # the final guard accepts a send up to a minute early


def target_time(at: str, now: datetime) -> datetime:
    at = at.strip()
    if len(at) == 5:  # "HH:MM" = today, in now's timezone
        t = datetime.strptime(at, "%H:%M")
        return now.replace(hour=t.hour, minute=t.minute, second=0, microsecond=0)
    return datetime.strptime(at, "%Y-%m-%d %H:%M").replace(tzinfo=now.tzinfo)


def seconds_left(at: str, now: datetime) -> int:
    delta = target_time(at, now).astimezone(timezone.utc) - now.astimezone(timezone.utc)
    return max(0, int(delta.total_seconds()))


def main(argv=None, sleep=time.sleep, now: datetime | None = None) -> int:
    ap = argparse.ArgumentParser(prog="invoicer.wait")
    ap.add_argument("--at", default="", help="'YYYY-MM-DD HH:MM' or 'HH:MM' (today); empty = no wait")
    ap.add_argument("--tz", default="Australia/Sydney")
    ap.add_argument("--slices", type=int, default=1, help="wait slices still available (0 = only check)")
    ap.add_argument("--max", type=int, default=MAX_SLICE, help="longest wait of one slice, in seconds")
    args = ap.parse_args(argv)

    if not args.at.strip():
        print("No send time given: no wait.", flush=True)
        return 0
    now = now or datetime.now(ZoneInfo(args.tz))
    left = seconds_left(args.at, now)
    if args.slices == 0:
        if left > GRACE:
            print(f"Too early: {left // 60} min before {args.at} ({args.tz}). Not sending.", file=sys.stderr)
            return 1
        return 0
    if left > args.slices * args.max:
        print(f"{args.at} ({args.tz}) is too far away: at most {args.slices * args.max / 3600:.1f} h "
              "of waiting fits in this run.", file=sys.stderr)
        return 1
    chunk = min(left, args.max)
    print(f"Waiting {chunk // 60} min for {args.at} ({args.tz}); {left // 60} min left in total.", flush=True)
    sleep(chunk)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
