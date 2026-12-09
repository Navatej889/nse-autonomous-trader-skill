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

Scaffold a clean NSE cash-equity paper/virtual trading desk in any new workspace with **zero pre-existing holdings or trade history**, while keeping all strategy, risk, and automation rules intact.

## Core Rules (Always Enforce)

1. **Pure Cash Equities Only (NO Options / F&O):** Strictly NSE cash stocks (`*.NS`). No derivatives, options, shorting, or margin (`allow_options: false`, `allow_margin: false`, `allow_short: false`).
2. **Full Autonomous Execution ("Just Cook"):** Do not ask permission before rotating laggards, cutting stop-losses, or reinvesting freed cash once holdings are funded.
3. **50/50 Dual-Portfolio Split (Default ₹1,00,000):**
   - **Portfolio 1 (`trader/portfolio_penny.json`):** High-Momentum Value & Decoupled Midcaps (50% capital).
   - **Portfolio 2 (`trader/portfolio_high_value.json`):** High-Value Institutional Leaders `> ₹2,000` (50% capital).
4. **Uncorrelated Stock Selection:** Never pre-load another account's stocks. Screen fresh NSE tickers with low/negative Nifty 50 correlation, strong 5-day / 1-month momentum, and company catalysts (earnings jumps, order wins, sector breakouts).
5. **Risk & Multi-Tier Dynamic Profit Ratchet (`trader/market_sentinel.py`):**
   - **Hard Stop-Loss:** `-2.5%` below entry triggers `AUTO_EXIT_STOP_LOSS`.
   - **News Shock Exit:** Breaking adverse headlines trigger `AUTO_EXIT_NEWS_SHOCK`.
   - **Dynamic Profit Ratchet:** `+4% -> +1.5%`, `+8% -> +5.0%`, `+15% -> +11.0%`, `+22% -> +17.0%`.
   - **Zero Idle Cash Drag:** Freed capital is immediately redeployed via `try_auto_reinvest()` from `REPLACEMENT_POOLS`.
6. **Mandatory Resilient News Checks (`trader/news_fetcher.py`):** 4-tier fallback (Google News RSS with `1.0s` pacing & 429 retry -> Bing News RSS -> Yahoo Finance RSS -> windowless headless Chrome/Edge DOM scrape). Never treat an unverified error as clean.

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

- Omit `--github-actions` if running purely locally.
- Both `trader/portfolio_penny.json` and `trader/portfolio_high_value.json` start empty (`holdings: []`, full `cash_reserve`).

### 3. Screen & Populate Fresh NSE Picks (Optional at Setup, Required Before Live Market Runs)
Using live Yahoo Finance charts (`https://query1.finance.yahoo.com/v8/finance/chart/<TICKER>.NS`) and `trader/news_fetcher.py`:
- Pick fresh, uncorrelated NSE cash stocks for Portfolio 1 and Portfolio 2 (`> ₹2,000`), verifying clean news across all picks.
- Populate `REPLACEMENT_POOLS` in `trader/market_sentinel.py` and `PENNY_BACKUP_POOL` / `LEADER_BACKUP_POOL` in `trader/autopilot.py` with fresh backup candidates.

### 4. Choose & Configure Execution Schedule

Pick **one** active runner so local and cloud jobs never race on `portfolio_*.json`:

- **Option A — 24/7 Cloud via GitHub Actions (runs when laptop is off):**
  1. Ensure `.github/workflows/autonomous-trader.yml` was generated (`--github-actions`).
  2. Push to a GitHub repo with `gh` authenticated including the `workflow` scope (`gh auth refresh -s workflow`).
  3. Trigger a test run (`gh workflow run autonomous-trader.yml -f mode=sentinel`) and verify `Asia/Kolkata` timestamps commit back to the repo.
- **Option B — Windows Laptop (Silent Background Tasks, No Console Popups):**
  - Register Windows Scheduled Tasks (`06:00` Mon–Fri `autopilot.py --audit`, `09:00`–`16:00` Mon–Fri 10-min or 15-min `market_sentinel.py`, `16:00` Mon–Fri `autopilot.py --report`) using **`pythonw.exe`** (never `python.exe`, so no cmd windows pop up on screen).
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
- `market_sentinel.py` and `autopilot.py` log cleanly in UTF-8 to `trader/autonomous_actions.log` and `trader/autopilot.log` without errors.
