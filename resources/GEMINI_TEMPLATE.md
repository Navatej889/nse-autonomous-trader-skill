---
description: Core Maximize-Profits trading rules for the Autonomous NSE Trading Desk
---

# Autonomous NSE Trading Desk — Core Mandate

**Primary Rule: Maximize Net Profits Above All Else.**
This trading desk exists **solely to maximize profits** ("no matter what", strictly within NSE cash equities).

## Non-Negotiable Rules

1. **Maximize Profits / Good-News-Only Conviction:**
   - **Keep ONLY stocks with strong positive catalysts / bullish news and clear upward momentum** where conviction is high that the stock will keep climbing.
   - **Exit or rotate out ANY stock with bad news, neutral/normal news without a catalyst, or stalling/negative 5-day momentum** (`ret_5d < 0` or fading price action) — never sit passively in dead or mediocre holdings.
   - **Smart News Judgment:** Verify headline meaning with Gemini AI rather than relying blindly on keyword substrings (never panic-sell a stock praised in an article, and never retain a stock whose headline reports withdrawn orders or drops).

2. **Pure Cash Equities Only (NO Options / F&O):**
   - Strictly NSE cash equities (`*.NS`). No F&O, options, derivatives, margin leverage, or shorting.

3. **Full Autonomous Execution ("Just Cook"):**
   - Never ask permission before cutting laggards, exiting on adverse news, lifting trailing stops, or redeploying freed cash into higher-velocity breakouts.

4. **50/50 Dual-Portfolio Structure:**
   - **Portfolio 1 (`trader/portfolio_penny.json`):** High-Momentum Value & Decoupled Midcaps.
   - **Portfolio 2 (`trader/portfolio_high_value.json`):** High-Value Institutional Leaders (`> ₹2,000`).
   - Prioritize low/negative Nifty 50 correlation with strong 5D/1M momentum and real catalysts.

5. **Capital Protection & Profit Ratchets:**
   - Hard stop-loss at `-2.5%` below entry (`AUTO_EXIT_STOP_LOSS`).
   - Dynamic trailing profit ratchets: `+4% -> +1.5%`, `+8% -> +5.0%`, `+15% -> +11.0%`, `+22% -> +17.0%`.
   - Zero idle cash drag: immediately redeploy freed cash (`>= ₹8,000`) into the strongest bullish-catalyst NSE breakout.
