---
name: nse-autonomous-trader
description: >-
  Set up and run an autonomous Indian NSE cash-equity virtual trading desk on a new laptop
  or 24/7 cloud runner with zero pre-loaded personal stocks while preserving all trading,
  risk-management, profit-ratchet, and resilient news-monitoring rules. Use when the user
  asks to set up an NSE autonomous trader, replicate their trading rules on another computer,
  or deploy a clean NSE trading desk from scratch.
---

# Autonomous NSE Trading Desk Setup

Scaffold a clean NSE cash-equity paper/virtual trading desk in any new workspace with **zero pre-existing holdings or trade history**, while keeping all strategy, risk, AI review, and automation rules intact.

## Core Rules (Always Enforce — Saved to `GEMINI.md`)

1. **Maximize Net Profits Above All Else ("No Matter What"):** Keep **only** stocks backed by strong positive catalysts / bullish news and clear upward momentum. Exit or rotate out any holding with bad news, neutral/normal news without a catalyst, or negative 5-day momentum (`ret_5d < 0`).
2. **Smart News Judgment (`trader/ai_advisor.py`):** Use Gemini Flash Lite (`gemini-3.5-flash-lite` / `gemini-3.1-flash-lite`, `500 RPD` tier) to verify keyword-matched headlines (avoiding false-positive panic sells) and audit full headlines during batched reviews (~3 requests/day total: `06:00 AM`, `09:20–09:50 IST`, `13:15–13:50 IST`).
3. **Pure Cash Equities Only (NO Options / F&O):** Strictly NSE cash stocks (`*.NS`). No derivatives, options, shorting, or margin (`allow_options: false`, `allow_margin: false`, `allow_short: false`).
4. **Full Autonomous Execution ("Just Cook"):** Do not ask permission before rotating laggards, cutting stop-losses, or reinvesting freed cash once holdings are funded.
5. **50/50 Dual-Portfolio Split (Default ₹1,00,000):**
   - **Portfolio 1 (`trader/portfolio_penny.json`):** High-Momentum Value & Decoupled Midcaps (50% capital).
   - **Portfolio 2 (`trader/portfolio_high_value.json`):** High-Value Institutional Leaders `> ₹2,000` (50% capital).
6. **Uncorrelated Stock Selection:** Never pre-load another account's stocks. Screen fresh NSE tickers with low/negative Nifty 50 correlation, strong 5-day / 1-month momentum, and company catalysts.
7. **Risk & Multi-Tier Dynamic Profit Ratchet (`trader/market_sentinel.py`):**
   - **Hard Stop-Loss:** `-2.5%` below entry triggers `AUTO_EXIT_STOP_LOSS`.
   - **Verified News Shock Exit:** Gemini-confirmed adverse headlines trigger `AUTO_EXIT_NEWS_SHOCK`.
   - **Dynamic Profit Ratchet:** `+4% -> +1.5%`, `+8% -> +5.0%`, `+15% -> +11.0%`, `+22% -> +17.0%`.
   - **Zero Idle Cash Drag:** Freed capital (`>= ₹8,000`) is immediately redeployed via `try_auto_reinvest()`.
8. **Mandatory 4-Tier News Checks (`trader/news_fetcher.py`):** Google News RSS (`1.0s` pacing + 429 retry) -> Bing News RSS -> Yahoo Finance RSS -> windowless headless Chrome/Edge DOM scrape. Never treat an unverified error as clean.

---

## Setup Procedure on a New Laptop

### 1. Check Prerequisites
- Verify `python3` / `python` (3.10+, standard library only — no `pip` installs needed). On Windows, install `Python.Python.3.13` via `winget --scope user` if missing.
- Verify `git` and `gh` if setting up GitHub Actions cloud execution.

### 2. Scaffold the Clean Desk (Zero Personal Stocks)
Run [init_desk.py](./scripts/init_desk.py) against the target folder:

```bash
python scripts/init_desk.py --target /path/to/workspace --capital 100000 --github-actions
```

- Creates `GEMINI.md`, `README.md`, `.gitignore`, `trader/` scripts (including `ai_advisor.py`), empty portfolios (`holdings: []`, full `cash_reserve`), and optionally `.github/workflows/autonomous-trader.yml`.

### 3. Screen & Populate Fresh NSE Picks (Required Before Live Runs)
Using live Yahoo Finance charts (`https://query1.finance.yahoo.com/v8/finance/chart/<TICKER>.NS`) and `trader/news_fetcher.py`:
- Pick fresh, uncorrelated NSE cash stocks with bullish catalysts and positive 5D/1M momentum for Portfolio 1 and Portfolio 2 (`> ₹2,000`), verifying clean news across all picks.
- Customize `SCREENING_UNIVERSE` in `trader/ai_advisor.py` (and optional `REPLACEMENT_POOLS` / `BACKUP_POOL`s).

### 4. Configure `GEMINI_API_KEY` & Execution Schedule
Pick **one** active runner so local and cloud jobs never race on `portfolio_*.json`:

- **Option A — 24/7 Cloud via GitHub Actions + `cron-job.org` (runs when laptop is off, no credit card):**
  1. Push to GitHub with `gh` authenticated including the `workflow` scope (`gh auth refresh -s workflow`).
  2. Add `GEMINI_API_KEY` (free from Google AI Studio) to GitHub Repository Secrets (`gh secret set GEMINI_API_KEY`).
  3. Because GitHub's native `on: schedule:` can skip crons on free private repos, optionally add 3 free `cron-job.org` HTTP `POST` triggers (`0 6 * * 1-5` `audit`, `*/10 9-15 * * 1-5` `sentinel`, `0 16 * * 1-5` `report` in `Asia/Kolkata`) calling GitHub's `workflow_dispatch` API with a repo-scoped `Actions: Read and write` PAT.
- **Option B — Windows Laptop (Silent Background Tasks, No Console Popups):**
  - Register Windows Scheduled Tasks (`06:00` Mon–Fri `autopilot.py --audit`, `09:00`–`16:00` Mon–Fri 10-min `market_sentinel.py`, `16:00` Mon–Fri `autopilot.py --report`) using **`pythonw.exe`** (never `python.exe`, so no cmd windows pop up on screen).
- **Option C — macOS / Linux Laptop or Cloud VM:**
  - Configure `CRON_TZ=Asia/Kolkata` weekday cron (`0 6 * * 1-5`, `*/10 9-15 * * 1-5`, `0 16 * * 1-5`) or launch `nohup python3 trader/market_sentinel.py --loop --interval 600 >> trader/autopilot.log 2>&1 &`.

### 5. Verify Setup
Run the verification suite after scaffolding (and again after adding fresh holdings):

```bash
python trader/portfolio_tracker.py
python trader/news_monitor.py
python trader/market_sentinel.py
python trader/autopilot.py --audit
```

Confirm:
- `portfolio_tracker.py` prints `₹100,000.00` (or configured capital) with `0` inherited holdings.
- `GEMINI.md` is present at the workspace root.
- `market_sentinel.py` and `autopilot.py` log cleanly in UTF-8 without errors.
