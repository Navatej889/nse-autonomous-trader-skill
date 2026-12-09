# NSE Autonomous Trader Skill (`nse-autonomous-trader`)

A portable Antigravity skill to scaffold and run an autonomous Indian NSE cash-equity paper/virtual trading desk on any laptop or 24/7 GitHub Actions runner — **with zero pre-loaded personal stocks or trade history** while preserving all trading, risk-management, profit-ratchet, and resilient news-monitoring rules.

## Rules Included

- **Pure Cash Equities Only (NO Options / F&O):** Strictly NSE cash stocks (`*.NS`). No derivatives, options, shorting, or margin leverage.
- **Full Autonomous Execution ("Just Cook"):** Automated exits, rotations, and capital redeployment without manual confirmation.
- **50/50 Dual-Portfolio Split (Default ₹1,00,000, configurable):**
  - **Portfolio 1:** High-Momentum Value & Decoupled Midcaps (50% capital)
  - **Portfolio 2:** High-Value Institutional Leaders `> ₹2,000` (50% capital)
- **Uncorrelated Stock Selection:** Starts empty (`0` holdings) so each setup screens fresh, low-Nifty-correlation NSE momentum picks.
- **Risk & 4-Tier Profit Ratchet:** `-2.5%` hard stop-loss, breaking news-shock auto-exit, and trailing profit locks at `+4% -> +1.5%`, `+8% -> +5.0%`, `+15% -> +11.0%`, `+22% -> +17.0%`.
- **4-Tier Resilient News Pipeline:** Google News RSS (`1.0s` pacing + `429` backoff retry) -> Bing News RSS -> Yahoo Finance RSS -> windowless headless Chrome/Edge DOM scrape.

## One-Command Skill Install

### Windows (PowerShell)
```powershell
git clone https://github.com/Navatej889/nse-autonomous-trader-skill.git "$env:USERPROFILE\.gemini\config\skills\nse-autonomous-trader"
```

### macOS / Linux
```bash
git clone https://github.com/Navatej889/nse-autonomous-trader-skill.git ~/.gemini/config/skills/nse-autonomous-trader
```

Then open your target project folder in Antigravity and ask it to set up the `nse-autonomous-trader` skill (or run `python scripts/init_desk.py --target . --capital 100000 --github-actions`).

## Contributors

- **Navatej889** — Trading strategy, dual-portfolio design, and risk/profit-ratchet rules
- **Antigravity (Google Deepmind)** — Portable skill packaging, cross-platform Windows/GitHub Actions automation, and 4-tier news-fetcher fallback
