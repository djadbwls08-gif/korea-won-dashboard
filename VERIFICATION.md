# Evidence of verification

## 1. One observation per series, checked against the original source

Each value below was read from the Bank of Korea ECOS API (the official source) on **2026-11-30**, independently of the pipeline. `scripts/verify.py` compares these values with what the pipeline downloads on every refresh and saves the result to `data/verification.json`. The dashboard shows it under **Refresh and verification → Spot checks**.

| Series | Period | Source value | Unit | ECOS table / item | Source query |
|---|---|---|---|---|---|
| KRW per USD, 15:30 close | 27 Nov 2026 | 1,337.9 | KRW per USD | 731Y003 / 0000003 | [link](https://ecos.bok.or.kr/api/StatisticSearch/sample/json/kr/1/10/731Y003/D/20261116/20261130/0000003) |
| KRW per USD, monthly average | Oct 2026 | 1,337.66 | KRW per USD | 731Y004 / 0000001 / 0000100 | [link](https://ecos.bok.or.kr/api/StatisticSearch/sample/json/kr/1/10/731Y004/M/202606/202610/0000001/0000100) |
| CPI, Korea | Oct 2026 | 120.73 | index | 902Y008 / KR | [link](https://ecos.bok.or.kr/api/StatisticSearch/sample/json/kr/1/10/902Y008/M/202601/202610/KR) |
| CPI, United States | Oct 2026 | 154.78 | index | 902Y008 / US | [link](https://ecos.bok.or.kr/api/StatisticSearch/sample/json/kr/1/10/902Y008/M/202601/202610/US) |
| BOK base rate | Oct 2026 | 3.00 | % | 902Y006 / KR | [link](https://ecos.bok.or.kr/api/StatisticSearch/sample/json/kr/1/10/902Y006/M/202601/202610/KR) |
| U.S. policy rate | Oct 2026 | 3.875 | % | 902Y006 / US | [link](https://ecos.bok.or.kr/api/StatisticSearch/sample/json/kr/1/10/902Y006/M/202601/202610/US) |
| Current account | Sep 2026 | 61,457.5 | million USD | 301Y013 / 000000 | [link](https://ecos.bok.or.kr/api/StatisticSearch/sample/json/kr/1/10/301Y013/M/202601/202609/000000) |

**Transformation checks** (recompute by hand from the values above):
- Policy-rate gap, Oct 2026 = 3.00 − 3.875 = **−0.875 pp**. The rate-gap chart should show −0.88 for Dec/Oct 2026.
- Real exchange rate, Oct 2026 (before rebasing) = 1,337.66 × 154.78 / 120.73 = **1,714.9**. The dashboard index equals this value ÷ the 2000–present average × 100.

**Before submitting:**
- Open each link and screenshot it next to the dashboard tooltip for the same period. The source values were collected with a web tool that summarizes pages, so confirming them with your own eyes is what makes this check real.
- The September 2026 current-account value (61.5 bn USD in a single month) is very large by historical standards. Confirm it on the ECOS website (통계검색 → 2.5.1.1 국제수지 → 경상수지) or in BOK's monthly *Balance of Payments* press release. If ECOS shows a different figure, update `verification/checks.json`.

## 2. Successful refresh (demonstrated on live data, 1 Dec 2026)

The pipeline was run three times against the live ECOS API. Evidence files are in `logs/`:

| Run | Started (UTC) | Finished (UTC) | Result | Notes |
|---|---|---|---|---|
| 1 | 2026-12-01 02:18:23 | 02:28:42 | **success**, 7/7 series | First full download |
| 2 | 2026-12-01 02:29:07 | 02:33:25 | **failed**, 6/7 | The connection reset on the daily FX series. Data were kept, the run was logged as failed, and "last successful refresh" did not advance. This shows failure handling. |
| 3 | 2026-12-01 02:33:40 | 02:44:15 | **success**, 7/7 series, 7/7 checks passed | After adding retries on connection resets |
| 4 | 2026-12-01 03:28:43 | 03:37:37 | **success**, 7/7 series, 7/7 checks passed | **On GitHub Actions** (trigger `workflow_dispatch`); the bot committed "Data refresh 2026-12-01 03:37 UTC". Run log: https://github.com/djadbwls08-gif/korea-won-dashboard/actions/runs/46568783669 |

- `logs/refresh_log.csv`: machine-written log, one row per run (time, status, series count, latest observation per series, trigger).
- `logs/console_2026-12-01.txt`: full console output of all three runs.
- `logs/refresh_evidence_2026-12-01.png`: screenshot of the dashboard's *Refresh and verification* section.
- `logs/dashboard_full_2026-12-01.png`: full-page screenshot.

**Latest observations at run 3:**
- KRW/USD 1,324.8 (30 Nov 2026)
- Real exchange rate 122.0 (Oct 2026)
- Rate gap −0.875 pp (Oct 2026)
- CPI inflation: Korea 2.82% (Oct 2026), U.S. 3.74% (Sep 2026)
- Current account $61.5bn (Sep 2026)

Last successful refresh: 2026-12-01 02:44 UTC. Refresh time and observation dates are shown separately on the page.

**Scheduled refresh:** after the repo is pushed to GitHub (README steps), `.github/workflows/refresh.yml` runs the same three scripts every day at 09:17 UTC. Each scheduled run appends a row with trigger `schedule` to `logs/refresh_log.csv`. A screenshot of a green scheduled run in the Actions tab is further evidence.

A refresh is successful even when no values change (e.g. before a new data release): the refresh timestamp advances while the observation dates stay the same.

## 3. Pipeline test before deployment

The full pipeline (fetch → verify → build) was run against a local mock of the ECOS API to test paging, error handling, transformations and the page build. All 7 raw series loaded and 7/7 checks passed. The mock values were synthetic and are **not** used in the dashboard.
