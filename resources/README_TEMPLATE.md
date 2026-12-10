# Autonomous NSE Trading Desk

Pure cash-equity NSE paper/virtual trading desk built on **₹1,00,000 starting capital** (split 50/50 across two portfolios), featuring automated pre-market news screening, 10-minute intraday risk & news-shock exits, multi-tier dynamic profit ratcheting, Gemini AI conviction rotations, and instant capital redeployment into uncorrelated high-velocity stocks.

---

## Trading Rules & Strategy ("Maximize Profits Mode")

* **Sole Objective — Maximize Profits Above All Else:** This desk exists strictly to **maximize net profits** ("no matter what", within NSE cash equities). Keep **only** stocks backed by strong positive catalysts/bullish news and upward momentum; immediately exit or rotate out bad-news, neutral/normal-news, or stalling (`ret_5d < 0`) holdings.
* **Smart News Judgment:** Gemini AI verifies keyword-matched shock headlines (preventing false-positive panic sells) and audits full headlines during scheduled reviews to catch subtle negatives (e.g., withdrawn orders) even when keywords miss them.
* **Pure Cash Equities Only (NO Options / F&O):** Strictly NSE cash stocks (`*.NS`). No derivatives, options, shorting, or margin leverage.
* **Full Autonomous Execution:** Do not ask permission before rotating laggards, cutting stop-losses, or reinvesting freed cash.
* **Portfolio Split (50/50 Starting Capital):**
  * **Portfolio 1 (`trader/portfolio_penny.json`):** High-Momentum Value & Decoupled Midcaps (50% capital).
  * **Portfolio 2 (`trader/portfolio_high_value.json`):** High-Value Institutional Leaders > ₹2,000 (50% capital).
* **Uncorrelated Stock Selection:** Avoid holding stocks that merely track Nifty/Bank Nifty beta. Prioritize low/negative Nifty-correlation breakouts with strong 5-day/1-month momentum and company catalysts (earnings jumps, order wins, sector breakouts).
* **Risk & Multi-Tier Dynamic Profit Ratchet (`trader/market_sentinel.py`):**
  * **Hard Stop-Loss:** `-2.5%` below entry triggers immediate auto-exit.
  * **News Shock Exit:** Verified adverse headlines trigger immediate `AUTO_EXIT_NEWS_SHOCK`.
  * **Dynamic Profit Ratchet:**
    * `+4%` gain -> locks trailing stop at `+1.5%`
    * `+8%` gain -> ratchets trailing stop to `+5.0%`
    * `+15%` gain -> ratchets trailing stop to `+11.0%`
    * `+22%` gain -> ratchets trailing stop to `+17.0%`
  * **Zero Idle Cash Drag:** Whenever a position exits, `try_auto_reinvest()` immediately rolls the freed cash into the highest-conviction bullish candidate via Gemini AI (`trader/ai_advisor.py`).

---

## Repository Map

* `GEMINI.md` — Always-on workspace rule enforcing Maximize Profits & Good-News-Only Conviction
* `trader/portfolio_penny.json` — Active holdings & trailing stops for Portfolio 1
* `trader/portfolio_high_value.json` — Active holdings & trailing stops for Portfolio 2
* `trader/ai_advisor.py` — Low-request batched Gemini Flash Lite advisor (`~3` calls/day) + momentum/correlation fallback
* `trader/market_sentinel.py` — Intraday monitor, verified news-shock exit, profit ratchet, and auto-reinvestor
* `trader/autopilot.py` — `06:00` pre-market audit (`--audit`) and `16:00` closing report (`--report`)
* `trader/news_fetcher.py` — 4-tier news pipeline (Google RSS, Bing RSS, Yahoo RSS, headless browser fallback)
* `trader/portfolio_tracker.py` — Live NSE quote evaluator & combined P&L summary
* `trader/news_monitor.py` — Live news & sentiment scanner
* `trader/dashboard.py` — Combined morning news + portfolio check
* `trader/session_trades.json` — Complete JSON ledger of all executed trades
* `trader/daily_report.md` — Latest end-of-day closing report
