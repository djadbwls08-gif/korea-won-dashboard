#!/usr/bin/env python3
"""
Compare one hand-checked observation per series (verification/checks.json)
against what the pipeline downloaded (data/raw.json). Writes
data/verification.json (shown on the dashboard) and exits non-zero on mismatch.

Hand-checked values were read directly from the original source (ECOS
StatisticSearch pages, URLs listed in checks.json). A check passes when the
downloaded value equals the source value within a rounding tolerance.
"""
import datetime as dt
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    checks = json.load(open(os.path.join(ROOT, "verification", "checks.json"), encoding="utf-8"))
    raw = json.load(open(os.path.join(ROOT, "data", "raw.json"), encoding="utf-8"))
    out, fails = [], 0
    for c in checks:
        obs = dict((p, v) for p, v in raw.get(c["series_id"], {}).get("obs", []))
        got = obs.get(c["period"])
        match = got is not None and abs(got - c["source_value"]) <= c.get("tol", 1e-6)
        fails += not match
        out.append(dict(series=c["label"], series_id=c["series_id"], period=c["period"],
                        source_value=c["source_value"], dashboard_value=got, match=match,
                        where=c["where"], url=c["url"], checked_by_hand=c["checked_on"]))
        print(f"  {'PASS' if match else 'FAIL'}  {c['series_id']:16s} {c['period']:9s} "
              f"source={c['source_value']}  pipeline={got}")
    res = dict(run_utc=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
               passed=len(out) - fails, failed=fails, checks=out)
    json.dump(res, open(os.path.join(ROOT, "data", "verification.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(f"verification: {len(out) - fails}/{len(out)} passed")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
