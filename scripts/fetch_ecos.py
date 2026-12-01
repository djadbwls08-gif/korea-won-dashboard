#!/usr/bin/env python3
"""
Korea Won Valuation Monitor - data refresh.

Pulls every series from the Bank of Korea ECOS Open API (primary source),
applies documented transformations, and writes:
  data/series.json         - all series + metadata used by the dashboard
  logs/refresh_log.csv     - one appended line per run (success or failure)
  logs/last_refresh.json   - details of the latest run

Standard library only (no pip install needed).

API key: set ECOS_API_KEY (free, issued instantly at https://ecos.bok.or.kr/api).
If unset, falls back to BOK's public "sample" key, which returns at most
10 rows per call; the script then pages through results 10 rows at a time.
"""
import csv
import datetime as dt
import http.client
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, "data")
LOG_DIR = os.path.join(ROOT, "logs")
BASE = os.environ.get("ECOS_BASE_URL", "https://ecos.bok.or.kr/api")
KEY = os.environ.get("ECOS_API_KEY", "").strip() or "sample"
PAGE = 10 if KEY == "sample" else 100000
KST = dt.timezone(dt.timedelta(hours=9))

START_YEAR = 2000          # monthly sample: after the 1997-98 crisis, under a free float
FETCH_FROM_YEAR = 1999     # one extra year so y/y can be computed from Jan 2000
FX_FROM = "20100104"       # daily FX chart from 2010

# --------------------------------------------------------------------------
# Raw series pulled from ECOS. Codes verified against ECOS StatisticItemList
# and StatisticSearch on 2026-11-30.
# --------------------------------------------------------------------------
RAW = {
    "usdkrw_d":  dict(stat="731Y003", cycle="D", items=["0000003"],
                      name="KRW per USD, Seoul close 15:30 KST", unit="KRW per 1 USD",
                      table="3.1.1.3 원화의 대미달러 환율",
                      compiler="Bank of Korea (Seoul FX market closing rate)"),
    "usdkrw_m":  dict(stat="731Y004", cycle="M", items=["0000001", "0000100"],
                      name="KRW per USD, monthly average (매매기준율)", unit="KRW per 1 USD",
                      table="3.1.2.1 주요국 통화의 대원화환율",
                      compiler="Bank of Korea"),
    "cpi_kr":    dict(stat="902Y008", cycle="M", items=["KR"],
                      name="Consumer price index, Korea", unit="index",
                      table="9.1.2.2 국제 주요국 소비자물가지수",
                      compiler="Statistics Korea, compiled by Bank of Korea"),
    "cpi_us":    dict(stat="902Y008", cycle="M", items=["US"],
                      name="Consumer price index, United States", unit="index",
                      table="9.1.2.2 국제 주요국 소비자물가지수",
                      compiler="U.S. Bureau of Labor Statistics, compiled by Bank of Korea"),
    "rate_kr":   dict(stat="902Y006", cycle="M", items=["KR"],
                      name="Bank of Korea base rate", unit="% p.a.",
                      table="9.1.1.3 국제 주요국 중앙은행 정책금리",
                      compiler="Bank of Korea"),
    "rate_us":   dict(stat="902Y006", cycle="M", items=["US"],
                      name="U.S. federal funds target (as reported by BOK)", unit="% p.a.",
                      table="9.1.1.3 국제 주요국 중앙은행 정책금리",
                      compiler="Federal Reserve, compiled by Bank of Korea"),
    "ca":        dict(stat="301Y013", cycle="M", items=["000000"],
                      name="Current account balance (BPM6)", unit="million USD",
                      table="2.5.1.1 국제수지",
                      compiler="Bank of Korea (Balance of Payments)"),
}


def period_bounds(cycle):
    today = dt.datetime.now(KST).date()
    if cycle == "Q":
        q = (today.month - 1) // 3 + 1
        return f"{FETCH_FROM_YEAR}Q1", f"{today.year}Q{q}"
    if cycle == "M":
        return f"{FETCH_FROM_YEAR}01", today.strftime("%Y%m")
    return FX_FROM, today.strftime("%Y%m%d")


def http_json(url, tries=4):
    last = None
    for i in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                return json.loads(r.read().decode("utf-8"))
        except (urllib.error.URLError, OSError, http.client.HTTPException, json.JSONDecodeError) as e:
            # OSError covers ConnectionResetError and timeouts; retry with backoff
            last = e
            time.sleep(2 * (i + 1))
    raise RuntimeError(f"request failed after {tries} tries: {last}")


def ecos(stat, cycle, start, end, items):
    """Return list of (period, value) from ECOS StatisticSearch, paging as needed."""
    rows, first, total = [], 1, None
    item_path = "/".join(urllib.parse.quote(i) for i in items)
    while True:
        last = first + PAGE - 1
        url = (f"{BASE}/StatisticSearch/{KEY}/json/kr/{first}/{last}/"
               f"{stat}/{cycle}/{start}/{end}/{item_path}")
        js = http_json(url)
        if "RESULT" in js:  # ECOS reports errors / no-data this way
            code = js["RESULT"].get("CODE")
            if code == "INFO-200" and rows:
                break
            raise RuntimeError(f"{stat}/{items}: {code} {js['RESULT'].get('MESSAGE')}")
        block = js["StatisticSearch"]
        total = int(block["list_total_count"])
        rows.extend(block["row"])
        if len(rows) >= total:
            break
        first = last + 1
        if KEY == "sample":
            time.sleep(0.25)
    out = []
    for r in rows:
        v = r.get("DATA_VALUE")
        if v in (None, "", "-"):
            continue
        out.append((r["TIME"], float(v.replace(",", ""))))
    out.sort()
    return out


def to_iso(period, cycle):
    """ECOS period code -> ISO date string used on the x-axis."""
    if cycle == "D":
        return f"{period[:4]}-{period[4:6]}-{period[6:8]}"
    if cycle == "M":
        return f"{period[:4]}-{period[4:6]}-01"
    y, q = period.split("Q")           # quarter -> first month of quarter
    return f"{y}-{(int(q) - 1) * 3 + 1:02d}-01"


def label(period, cycle):
    if cycle == "D":
        return to_iso(period, cycle)
    if cycle == "M":
        return f"{period[:4]}-{period[4:6]}"
    return period.replace("Q", " Q")


def yoy(obs, lag=12):
    """Percent change on the same period one year earlier: 100*(x_t/x_{t-12}-1)."""
    d = dict(obs)
    out = []
    for p, v in obs:
        y, m = int(p[:4]), p[4:6]
        prev = f"{y - 1}{m}"
        if prev in d and d[prev]:
            out.append((p, round(100 * (v / d[prev] - 1), 2)))
    return out


def trim(obs, cycle):
    if cycle == "D":
        return obs
    return [(p, v) for p, v in obs if int(p[:4]) >= START_YEAR]


def main():
    started = dt.datetime.now(dt.timezone.utc)
    raw, errors = {}, []
    for sid, cfg in RAW.items():
        start, end = period_bounds(cfg["cycle"])
        try:
            raw[sid] = ecos(cfg["stat"], cfg["cycle"], start, end, cfg["items"])
            print(f"  ok  {sid:16s} {len(raw[sid]):5d} obs  latest {raw[sid][-1][0]} = {raw[sid][-1][1]}")
        except Exception as e:  # keep going; record failure
            errors.append(f"{sid}: {e}")
            print(f"  ERR {sid}: {e}", file=sys.stderr)

    # ---------------- derived (plotted) series ----------------
    def src(*ids):
        return [dict(code=f"{RAW[i]['stat']} / {' / '.join(RAW[i]['items'])}",
                     table=RAW[i]["table"], compiler=RAW[i]["compiler"]) for i in ids]

    charts = []

    def add(cid, title, unit, freq, cycle, series, transform, sources, note="", ref=None):
        ser = []
        for s in series:
            obs = trim(s["obs"], cycle)
            ser.append(dict(name=s["name"],
                            x=[to_iso(p, cycle) for p, _ in obs],
                            lab=[label(p, cycle) for p, _ in obs],
                            y=[v for _, v in obs],
                            latest=label(obs[-1][0], cycle) if obs else None))
        charts.append(dict(id=cid, title=title, unit=unit, freq=freq, transform=transform,
                           sources=sources, note=note, ref=ref, series=ser,
                           latest=max((s["latest"] for s in ser if s["latest"]), default=None)))

    # 1. Nominal exchange rate (daily)
    if "usdkrw_d" in raw:
        add("fx", "Nominal exchange rate", "Korean won per U.S. dollar · a rise = weaker won",
            "Daily (business days)", "D", [dict(name="KRW per USD", obs=raw["usdkrw_d"])],
            "None. Quotation: KRW per 1 USD (the price of a dollar in won). Up = won depreciation.",
            src("usdkrw_d"))

    # 2. Real exchange rate vs USD, rebased so the full-sample mean = 100
    if all(k in raw for k in ("usdkrw_m", "cpi_kr", "cpi_us")):
        ck, cu = dict(raw["cpi_kr"]), dict(raw["cpi_us"])
        q = [(p, s * cu[p] / ck[p]) for p, s in raw["usdkrw_m"]
             if p in ck and p in cu and int(p[:4]) >= START_YEAR]
        mean = sum(v for _, v in q) / len(q)
        rer = [(p, round(100 * v / mean, 2)) for p, v in q]
        add("rer", "Real exchange rate vs. the U.S. dollar",
            f"Bilateral real index · mean {rer[0][0][:4]}–{rer[-1][0][:4]} = 100 · a rise = weaker won in real terms",
            "Monthly", "M", [dict(name="Real KRW/USD index", obs=rer)],
            "RER_t = S_t × CPI_US,t / CPI_KR,t, with S = monthly-average KRW per USD; then rebased so the "
            "average over the whole sample equals 100. Above 100 = won cheaper than its historical average "
            "in real terms (undervalued by this yardstick).",
            src("usdkrw_m", "cpi_kr", "cpi_us"), ref=100)

    # 3. Policy-rate differential
    if "rate_kr" in raw and "rate_us" in raw:
        us = dict(raw["rate_us"])
        gap = [(p, round(v - us[p], 3)) for p, v in raw["rate_kr"] if p in us]
        add("gap", "Policy-rate gap: Korea minus U.S.",
            "Percentage points · BOK base rate minus U.S. federal funds target · negative = dollar pays more",
            "Monthly", "M", [dict(name="BOK minus Fed", obs=gap)],
            "gap_t = BOK base rate_t − U.S. policy rate_t (both month-end, % p.a.). Uncovered interest parity "
            "links a negative gap to an expected won appreciation, but in practice a negative gap tends to "
            "coincide with capital outflows and a weaker won.",
            src("rate_kr", "rate_us"), ref=0)

    # 4. Inflation in Korea vs the U.S.
    if "cpi_kr" in raw and "cpi_us" in raw:
        add("infl", "Consumer price inflation: Korea vs. U.S.", "Year over year, %",
            "Monthly", "M", [dict(name="Korea", obs=yoy(raw["cpi_kr"])),
                             dict(name="United States", obs=yoy(raw["cpi_us"]))],
            "y/y % = 100 × (CPI_t / CPI_t−12 − 1). Lower inflation in Korea than in the U.S. pushes the real "
            "exchange rate up (weaker real won) unless the nominal rate appreciates to offset it. "
            "Gaps: U.S. CPI for October 2025 was not published (federal government shutdown), so U.S. "
            "y/y inflation is missing for Oct 2025 and Oct 2026.",
            src("cpi_kr", "cpi_us"))

    # 5. Current account
    if "ca" in raw:
        add("ca", "Current account balance", "U.S. dollars, billions per month · positive = surplus",
            "Monthly", "M", [dict(name="Current account", obs=[(p, round(v / 1000, 2)) for p, v in raw["ca"]])],
            "Converted from million USD to billion USD (÷1,000). No seasonal adjustment.",
            src("ca"), ref=0)

    finished = dt.datetime.now(dt.timezone.utc)
    ok = not errors and len(charts) == 5
    os.makedirs(DATA_DIR, exist_ok=True)
    os.makedirs(LOG_DIR, exist_ok=True)

    latest_raw = {sid: dict(period=o[-1][0], value=o[-1][1]) for sid, o in raw.items() if o}

    if charts:  # only overwrite data when something came back
        prev = {}
        p = os.path.join(DATA_DIR, "series.json")
        if os.path.exists(p) and not ok:
            prev = json.load(open(p, encoding="utf-8"))
        payload = dict(
            refreshed_utc=finished.strftime("%Y-%m-%dT%H:%M:%SZ") if ok else prev.get("refreshed_utc"),
            attempted_utc=finished.strftime("%Y-%m-%dT%H:%M:%SZ"),
            status="ok" if ok else "partial",
            errors=errors,
            source="Bank of Korea, Economic Statistics System (ECOS) Open API",
            source_url="https://ecos.bok.or.kr",
            api_key_type="personal" if KEY != "sample" else "sample",
            latest_raw=latest_raw,
            charts=charts if ok or not prev else prev.get("charts", charts),
        )
        with open(p, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
        if ok:  # untransformed values, used by verify.py for source checks
            with open(os.path.join(DATA_DIR, "raw.json"), "w", encoding="utf-8") as f:
                json.dump({sid: dict(meta={k: v for k, v in RAW[sid].items()}, obs=o)
                           for sid, o in raw.items()}, f, ensure_ascii=False, separators=(",", ":"))

    # ---------------- log ----------------
    log_path = os.path.join(LOG_DIR, "refresh_log.csv")
    new = not os.path.exists(log_path)
    with open(log_path, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["run_started_utc", "run_finished_utc", "status", "series_ok",
                        "series_failed", "latest_observations", "trigger"])
        w.writerow([started.strftime("%Y-%m-%dT%H:%M:%SZ"), finished.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "success" if ok else "failed", len(raw), len(errors),
                    "; ".join(f"{k}={v['period']}" for k, v in latest_raw.items()),
                    os.environ.get("GITHUB_EVENT_NAME", "manual")])
    with open(os.path.join(LOG_DIR, "last_refresh.json"), "w", encoding="utf-8") as f:
        json.dump(dict(started_utc=started.isoformat(), finished_utc=finished.isoformat(),
                       status="success" if ok else "failed", errors=errors,
                       latest_raw=latest_raw), f, ensure_ascii=False, indent=2)

    print(f"refresh {'SUCCESS' if ok else 'FAILED'} at {finished:%Y-%m-%d %H:%M:%S} UTC "
          f"({len(raw)}/{len(RAW)} series)")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
