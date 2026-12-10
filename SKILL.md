---
name: nse-autonomous-trader
description: >-
  Set up and run an autonomous Indian NSE cash-equity virtual trading desk on a new laptop
  or 24/7 cloud runner with zero pre-loaded personal stocks while preserving all trading,
  risk-management, profit-ratchet, Gemini AI, and cron-job.org cloud automation rules. Use
  when the user asks to set up an NSE autonomous trader, replicate their trading rules on
  another desktop/laptop, or deploy a clean NSE trading desk from scratch.
---

# Autonomous NSE Trading Desk Setup

Scaffold a clean NSE cash-equity paper/virtual trading desk in any new workspace with **zero pre-existing holdings or trade history**, while keeping all strategy, risk, Gemini AI review, and 24/7 cloud automation intact.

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

## Turnkey New-Desktop Setup Guide

### 1. Prerequisites
- **Python 3.10+** (standard library only — zero `pip install` needed). On Windows, install via `winget install --id Python.Python.3.13 -e --scope user`.
- **Git & GitHub CLI (`gh`)** if running 24/7 via GitHub Actions. On Windows, install `Git.MinGit` and `GitHub.cli` via `winget`.

### 2. Scaffold the Clean Desk (Zero Personal Stocks)
Run [init_desk.py](./scripts/init_desk.py) in the target folder:

```bash
python scripts/init_desk.py --target /path/to/workspace --capital 100000 --github-actions
```

Creates `GEMINI.md`, `README.md`, `.gitignore`, `trader/` scripts (`ai_advisor.py`, `market_sentinel.py`, `autopilot.py`, `news_fetcher.py`, `github_watchdog.py`, etc.), empty portfolios (`holdings: []`, full `cash_reserve`), and `.github/workflows/autonomous-trader.yml`.

### 3. Screen & Populate Fresh NSE Picks (Required Before Live Market Runs)
Using live Yahoo Finance charts (`https://query1.finance.yahoo.com/v8/finance/chart/<TICKER>.NS`) and `trader/news_fetcher.py`:
- Pick fresh, uncorrelated NSE cash stocks with bullish catalysts and positive 5D/1M momentum for Portfolio 1 and Portfolio 2 (`> ₹2,000`), verifying clean news across all picks.
- Customize `SCREENING_UNIVERSE` in `trader/ai_advisor.py` (and optional `REPLACEMENT_POOLS` / `BACKUP_POOL`s).

### 4. Push to a Private GitHub Repo & Add `GEMINI_API_KEY`
1. Authenticate `gh` with `workflow` scope so `.github/workflows/autonomous-trader.yml` can be pushed:
   ```bash
   gh auth login -p https -w
   gh auth refresh -s workflow
   ```
2. Create a **private** repo (so personal portfolios/logs stay private) and push:
   ```bash
   git init -b main
   git add .
   git commit -m "Initial NSE autonomous trading desk"
   gh repo create <YOUR_USERNAME>/<REPO_NAME> --private --source . --remote origin --push
   ```
3. Get a free Gemini API key at https://aistudio.google.com/apikey and save it as a repository secret:
   ```bash
   gh secret set GEMINI_API_KEY
   ```

### 5. Set Up Guaranteed 24/7 Cloud Triggers (Zero Credit Card, Works When Desktop Is Off)
GitHub Actions' built-in `on: schedule:` often delays or skips runs on free private repos, whereas `workflow_dispatch` fires immediately (`~968 min/month` out of `2,000` free GitHub Actions minutes). Use free **cron-job.org** (email only, no card):

1. Create a **Fine-Grained GitHub PAT** (`https://github.com/settings/personal-access-tokens/new`) scoped **only** to `<YOUR_USERNAME>/<REPO_NAME>` with **Actions: Read and write**.
2. Sign up/in at `https://console.cron-job.org/` and create **Job 1 (`NSE 10-Min Intraday Sentinel`)**:
   - **URL:** `https://api.github.com/repos/<OWNER>/<REPO>/actions/workflows/autonomous-trader.yml/dispatches`
   - **Timezone:** `Asia/Kolkata`
   - **Schedule (Custom):** `*/10 9-15 * * 1-5` (Mon–Fri, hours `9–15`, minutes `0, 10, 20, 30, 40, 50`)
   - **Advanced → Request method:** `POST`
   - **Advanced → Headers:**
     - `Accept`: `application/vnd.github+json`
     - `X-GitHub-Api-Version`: `2022-11-28`
     - `Content-Type`: `application/json`
     - `User-Agent`: `cron-job-org`
     - `Authorization`: `Bearer <YOUR_FINE_GRAINED_PAT>`
   - **Advanced → Request body:** `{"ref":"main","inputs":{"mode":"sentinel"}}` *(use `"master"` if your default branch is `master`)*
   - Click **TEST RUN** and confirm `204 No Content`, then **CREATE**.
3. Open that job → **ACTIONS → Clone** twice (preserves the token header) to create:
   - **Job 2 (`NSE 06:00 AM Audit`):** Schedule `0 6 * * 1-5` (`Asia/Kolkata`), Body `{"ref":"main","inputs":{"mode":"audit"}}`
   - **Job 3 (`NSE 04:00 PM Report`):** Schedule `0 16 * * 1-5` (`Asia/Kolkata`), Body `{"ref":"main","inputs":{"mode":"report"}}`

### 6. Optional Local Backup / Standalone Laptop Modes
- **Windows Silent Watchdog (when desktop is on, zero cmd popups):** Schedule `trader/github_watchdog.py` via Windows Task Scheduler using **`pythonw.exe`** (never `python.exe`, so no cmd windows pop up). It auto-pulls cloud commits (`git pull --ff-only`) and only triggers `workflow_dispatch` if GitHub had no run in the last 12 minutes (`06:05` `audit`, `09:07` every 10m `auto`, `16:08` `report`).
- **Local-Only Windows (no GitHub):** Schedule `autopilot.py --audit` (`06:00`), `market_sentinel.py` (`09:00–16:00` every 10m), and `autopilot.py --report` (`16:00`) using **`pythonw.exe`**.
- **macOS / Linux / Cloud VM:** Configure `CRON_TZ=Asia/Kolkata` weekday cron or `nohup python3 trader/market_sentinel.py --loop --interval 600 >> trader/autopilot.log 2>&1 &`.

### 7. Verify Setup
Run locally and via GitHub Actions:
```bash
python trader/portfolio_tracker.py
python trader/news_monitor.py
gh workflow run autonomous-trader.yml -f mode=ai-check
```
Confirm `portfolio_tracker.py` starts at configured cash (`0` inherited holdings), `GEMINI.md` exists at repo root, and `ai-check` returns a live `gemini:` model response on GitHub Actions.
