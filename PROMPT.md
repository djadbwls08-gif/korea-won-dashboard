# Prompt used to build the dashboard

**Tool:** Claude (Anthropic), used as an AI coding agent. It researched the data codes, wrote and tested the code, and drafted the documentation.

## Prompt

> Choose one country and an international finance question. Use ChatGPT Codex, Claude Code, or another AI coding agent to build a dashboard that helps answer it.
>
> 1. Choose your indicators. Select 4–6 relevant series and explain your choices. Label each chart with its units, frequency, source, and latest observation date. Use reliable primary sources, such as central banks, national statistical agencies, or international organizations. Specify exchange rate quotation conventions and explain any transformations, such as growth rates or rebasing an index. Choose a sample period that provides enough context to interpret recent developments.
>
> 2. Automate and verify the refresh. Schedule data retrieval and chart updates. Display the last successful refresh separately from the latest observation date, verify one observation per series against its original source, and demonstrate that the refresh works.
>
> 3. Submit the dashboard, code, and setup and refresh instructions.
>
> Follow the format of the course's Colombia example: each panel has a title, a units line, the source at bottom left and the latest value and date at bottom right.

**Follow-up instructions I gave:**

> Country: **South Korea**. Question: **"Is the Korean won undervalued?"** The won was very weak against the dollar last year, partly for political reasons. I want to know whether that left it cheap relative to fundamentals.

## Decisions the agent made (and why)

- **One primary source.** Everything comes from the Bank of Korea ECOS Open API. It also republishes U.S. CPI and the Fed policy rate in its international tables, so one key covers Korea and the U.S., and every chart cites one official database. Each chart still names the original compiler.
- **Codes verified before coding.** Every table and item code was looked up with ECOS `StatisticItemList` and test-queried with `StatisticSearch`.
- **Valuation yardstick.** The bilateral real exchange rate (S × P_US / P_KR), rebased to a 2000–present mean of 100, follows the Colombia example. Starting in 2000 excludes the 1997–98 crisis overshoot.
- **Scheduling.** GitHub Actions cron runs daily at 18:17 KST, after the 15:30 KST FX close. Results are committed to the repo and served by GitHub Pages, so there is no server to maintain.
- **Refresh time is kept apart from observation dates.** `refreshed_utc` is written only when every series downloads; each series carries its own latest period.
- **Automated verification.** `verification/checks.json` holds one hand-checked value per raw series, with its source URL. `verify.py` runs on every refresh and the results appear on the page.
- **Testing.** Before deployment, the full pipeline was tested against a local mock of the ECOS API.
