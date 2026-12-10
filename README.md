# NSE Autonomous Trader Skill (`nse-autonomous-trader`)

A portable Antigravity skill to set up and run an autonomous Indian NSE cash-equity paper/virtual trading desk on **any new desktop or 24/7 cloud runner** — with **zero pre-loaded personal stocks or trade history**, while preserving all trading, Maximize-Profits, risk-management, Gemini AI, and `cron-job.org` cloud automation rules.

## Rules Included

- **Maximize Net Profits Above All Else (`GEMINI.md`):** Keep **only** stocks with bullish catalysts and upward momentum; exit or rotate out bad-news, neutral/normal-news, or stalling (`ret_5d < 0`) holdings.
- **Smart News Judgment (`trader/ai_advisor.py`):** Batched Gemini Flash Lite (`500 RPD` tier, ~3 calls/day) reviews Nifty 50, holdings, momentum, correlation, and headlines together, plus verifies keyword alerts before panic-selling.
- **Pure Cash Equities Only (NO Options / F&O):** Strictly NSE cash stocks (`*.NS`). No derivatives, options, shorting, or margin leverage.
- **Full Autonomous Execution ("Just Cook"):** Automated exits, rotations, and capital redeployment without manual confirmation.
- **50/50 Dual-Portfolio Split (Default ₹1,00,000, configurable):**
  - **Portfolio 1:** High-Momentum Value & Decoupled Midcaps (50% capital)
  - **Portfolio 2:** High-Value Institutional Leaders `> ₹2,000` (50% capital)
- **Risk & 4-Tier Profit Ratchet:** `-2.5%` hard stop-loss, Gemini-verified news-shock auto-exit, and trailing locks at `+4% -> +1.5%`, `+8% -> +5.0%`, `+15% -> +11.0%`, `+22% -> +17.0%`.
- **4-Tier Resilient News Pipeline (`trader/news_fetcher.py`):** Google News RSS (`1.0s` pacing + `429` retry) -> Bing News RSS -> Yahoo Finance RSS -> windowless headless Chrome/Edge DOM scrape.

## One-Command Skill Install (Any New Desktop)

### Windows (PowerShell)
```powershell
git clone https://github.com/Navatej889/nse-autonomous-trader-skill.git "$env:USERPROFILE\.gemini\config\skills\nse-autonomous-trader"
```

### macOS / Linux
```bash
git clone https://github.com/Navatej889/nse-autonomous-trader-skill.git ~/.gemini/config/skills/nse-autonomous-trader
```

## Quick Setup on a New Desktop

1. **Scaffold a clean desk (0 inherited stocks):**
   ```bash
   python ~/.gemini/config/skills/nse-autonomous-trader/scripts/init_desk.py --target . --capital 100000 --github-actions
   ```
2. **Screen fresh NSE picks** (`*.NS`, clean news, strong 5D/1M momentum, low Nifty correlation) and add them to `trader/portfolio_penny.json` & `trader/portfolio_high_value.json`.
3. **Push to a private GitHub repo & add Gemini AI key:**
   - Authenticate `gh` with `workflow` scope (`gh auth refresh -s workflow`), push to your private repo, get a free key at https://aistudio.google.com/apikey, and run `gh secret set GEMINI_API_KEY`.
4. **Set up free 24/7 triggers via `cron-job.org` (no credit card, runs when desktop is off):**
   - Create a Fine-Grained GitHub PAT (`Actions: Read and write` on that repo only).
   - Point 3 `Asia/Kolkata` Mon–Fri `POST` jobs (`0 6 * * 1-5` `audit`, `*/10 9-15 * * 1-5` `sentinel`, `0 16 * * 1-5` `report`) at `https://api.github.com/repos/<OWNER>/<REPO>/actions/workflows/autonomous-trader.yml/dispatches`.
   - Full copy-paste headers, JSON payloads, and silent Windows `pythonw.exe` watchdog (`trader/github_watchdog.py`) instructions are in [SKILL.md](./SKILL.md).

## Contributors

- **Navatej889** — Trading strategy, Maximize-Profits rules, dual-portfolio design, and risk/profit-ratchet architecture
- **Antigravity (Google Deepmind)** — Portable skill packaging, Gemini AI advisor, 4-tier news-fetcher fallback, `cron-job.org` + GitHub Actions workflow, and silent Windows `pythonw.exe` automation
