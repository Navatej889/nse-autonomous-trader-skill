import urllib.request
import ssl
import json
import datetime
import os
import sys

from news_fetcher import fetch_stock_headlines
from ai_advisor import (
    apply_ai_portfolio_decisions,
    choose_reinvestment_pick,
    mark_intraday_window_done,
    review_market_and_portfolios,
)

if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE

NEGATIVE_KEYWORDS = [
    'crash', 'crashes', 'fraud', 'scam', 'raid', 'investigation', 'probe', 'default',
    'downgrade', 'downgrades', 'downgraded', 'fir filed', 'sebi notice', 'sebi order',
    'legal setback', 'delisting', 'bankruptcy', 'insolvency', 'arrest'
]

POSITIVE_KEYWORDS = [
    'surge', 'surges', 'jump', 'jumps', 'rally', 'rallies', 'growth', 'gains',
    'profit jumps', 'beats', 'beat', 'bullish', 'record high', '52-week high',
    'target raised', 'upgrade', 'upgrades', 'strong q2', 'strong q3', 'deal',
    'order win', 'multibagger', 'expansion'
]

# Optional backup candidates per portfolio
PENNY_BACKUP_POOL = []
LEADER_BACKUP_POOL = []


def log(msg):
    ts = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    line = f"[{ts}] {msg}"
    print(line)
    with open(os.path.join(BASE_DIR, 'autopilot.log'), 'a', encoding='utf-8') as f:
        f.write(line + '\n')


def fetch_price(ticker):
    url = f'https://query1.finance.yahoo.com/v8/finance/chart/{ticker}?interval=1d&range=5d'
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    try:
        with urllib.request.urlopen(req, context=ctx, timeout=5) as resp:
            data = json.loads(resp.read().decode())['chart']['result'][0]
            return data['meta'].get('regularMarketPrice')
    except Exception as e:
        log(f"Warning: Failed to fetch price for {ticker}: {e}")
        return None


def fetch_news(query, max_items=2, ticker=None):
    items, source, err = fetch_stock_headlines(query, ticker=ticker, max_items=max_items, log_fn=log)
    if err:
        return [], err
    results = []
    for item in items:
        title = item['title']
        t_lower = title.lower()
        neg_score = sum(1 for w in NEGATIVE_KEYWORDS if w in t_lower)
        pos_score = sum(1 for w in POSITIVE_KEYWORDS if w in t_lower)
        sentiment = 'NEGATIVE' if neg_score > pos_score else ('POSITIVE' if pos_score > neg_score else 'NEUTRAL')
        results.append({'title': title, 'sentiment': sentiment, 'source': source})
    return results, None


def _audit_portfolio_file(filename, label, backup_pool):
    path = os.path.join(BASE_DIR, filename)
    with open(path, 'r', encoding='utf-8') as f:
        p = json.load(f)

    swaps = 0
    for idx, h in enumerate(p['holdings']):
        news, news_err = fetch_news(f"{h['name']} stock India", 2, ticker=h['ticker'])
        has_bad_news = any(n['sentiment'] == 'NEGATIVE' for n in news)
        if has_bad_news:
            bad_title = [n['title'] for n in news if n['sentiment'] == 'NEGATIVE'][0]
            log(f"🔴 ALERT: Bad news on [{label}] {h['name']} ({h['ticker']}): {bad_title}")
            allocated = h['allocated']
            pick = choose_reinvestment_pick(
                p['name'], p['holdings'], allocated, extra_pool=backup_pool, log_fn=log
            )
            if pick and pick['qty'] > 0:
                p['holdings'][idx] = {
                    'ticker': pick['ticker'],
                    'name': pick['name'],
                    'cmp': pick['price'],
                    'qty': pick['qty'],
                    'allocated': round(pick['qty'] * pick['price'], 2),
                    'note': f"Auto-swapped at 6AM from {h['ticker']} ({pick['source']}: {pick['rationale']})"
                }
                log(f"🔄 AUTO-SWAPPED: Replaced {h['ticker']} with {pick['ticker']} ({pick['qty']} shares)")
                swaps += 1
                continue
            if backup_pool:
                replacement = backup_pool[swaps % len(backup_pool)]
                new_cmp = fetch_price(replacement['ticker']) or replacement.get('cmp', 0)
                new_qty = max(1, int(allocated // new_cmp)) if new_cmp > 0 else 0
                if new_qty > 0:
                    p['holdings'][idx] = {
                        'ticker': replacement['ticker'],
                        'name': replacement['name'],
                        'cmp': new_cmp,
                        'qty': new_qty,
                        'allocated': round(new_qty * new_cmp, 2),
                        'note': f"Auto-swapped at 6AM from {h['ticker']} due to bad news"
                    }
                    log(f"🔄 AUTO-SWAPPED: Replaced {h['ticker']} with {replacement['ticker']} ({new_qty} shares)")
                    swaps += 1
                    continue
            log(f"⚠️ No replacement candidate available in {label}; manual swap or cash exit recommended.")
        elif news_err:
            log(f"⚠️ UNVERIFIED: {h['name']} ({h['ticker']}) - News check failed across all sources.")
        else:
            src = news[0]['source'] if news else 'none'
            log(f"✅ CLEAN: {h['name']} ({h['ticker']}) - No negative news ({src}).")

    if swaps > 0:
        p['total_invested'] = round(sum(h['allocated'] for h in p['holdings']), 2)
        p['cash_reserve'] = round(p['capital_allocated'] - p['total_invested'], 2)
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(p, f, indent=2)
    return swaps


def run_6am_audit():
    log("=================================================================")
    log("  AUTOPILOT: 06:00 AM PRE-MARKET NEWS & HEALTH AUDIT STARTED")
    log("=================================================================")
    p1_swaps = _audit_portfolio_file('portfolio_penny.json', 'Portfolio 1', PENNY_BACKUP_POOL)
    p2_swaps = _audit_portfolio_file('portfolio_high_value.json', 'Portfolio 2', LEADER_BACKUP_POOL)

    p1_path = os.path.join(BASE_DIR, 'portfolio_penny.json')
    p2_path = os.path.join(BASE_DIR, 'portfolio_high_value.json')
    with open(p1_path, 'r', encoding='utf-8') as f:
        p1 = json.load(f)
    with open(p2_path, 'r', encoding='utf-8') as f:
        p2 = json.load(f)

    log("▶ Running batched Gemini AI Pre-Market Portfolio Review (1 request)...")
    review = review_market_and_portfolios(
        p1,
        p2,
        p1_extra=PENNY_BACKUP_POOL,
        p2_extra=LEADER_BACKUP_POOL,
        mode='pre_market_6am',
        log_fn=log,
    )
    ai_changed = apply_ai_portfolio_decisions(p1_path, p2_path, review, log_fn=log)
    mark_intraday_window_done(os.path.join(BASE_DIR, 'ai_state.json'), 'pre_market_6am', model_used=review.get('model'))
    log(
        f"06:00 AM Audit Complete. Keyword Swaps: P1={p1_swaps}, P2={p2_swaps} | "
        f"AI Market Review Applied={ai_changed}\n"
    )


def generate_4pm_report():
    log("=================================================================")
    log("  AUTOPILOT: 04:00 PM COMPREHENSIVE CLOSING REPORT GENERATION")
    log("=================================================================")

    with open(os.path.join(BASE_DIR, 'portfolio_penny.json'), 'r', encoding='utf-8') as f:
        p1 = json.load(f)
    with open(os.path.join(BASE_DIR, 'portfolio_high_value.json'), 'r', encoding='utf-8') as f:
        p2 = json.load(f)

    def evaluate(p):
        tot_val = 0.0
        rows = []
        for h in p['holdings']:
            curr = fetch_price(h['ticker']) or h['cmp']
            invested = h['allocated']
            curr_val = curr * h['qty']
            pnl = curr_val - invested
            pnl_pct = (pnl / invested) * 100 if invested > 0 else 0.0
            tot_val += curr_val
            rows.append({
                'ticker': h['ticker'].replace('.NS', ''),
                'name': h['name'],
                'qty': h['qty'],
                'buy': h['cmp'],
                'close': curr,
                'invested': invested,
                'val': curr_val,
                'pnl': pnl,
                'pnl_pct': pnl_pct
            })
        tot_inv = p.get('total_invested', 0.0)
        tot_pnl = tot_val - tot_inv
        tot_pct = (tot_pnl / tot_inv) * 100 if tot_inv > 0 else 0.0
        return rows, tot_inv, tot_val, tot_pnl, tot_pct

    rows1, inv1, val1, pnl1, pct1 = evaluate(p1)
    rows2, inv2, val2, pnl2, pct2 = evaluate(p2)

    winner = "Portfolio 2 (High-Value Leaders)" if pnl2 > pnl1 else ("Portfolio 1 (Decoupled Midcaps)" if pnl1 > pnl2 else "Tie")

    today_str = datetime.datetime.now().strftime('%A, %d %B %Y')
    report_md = f"""# Daily Market Closing Report: {today_str}
*Generated automatically by Autonomous NSE Trading Desk at 04:00 PM IST*

---

## 🏆 Head-to-Head Performance Summary

| Metric | 📦 {p1['name']} | 🏛️ {p2['name']} |
| :--- | :--- | :--- |
| **Starting Capital** | ₹{p1.get('capital_allocated', 50000.0):,.2f} | ₹{p2.get('capital_allocated', 50000.0):,.2f} |
| **Total Invested** | ₹{inv1:.2f} | ₹{inv2:.2f} |
| **Closing Holdings Value** | ₹{val1:.2f} | ₹{val2:.2f} |
| **Day P&L (₹)** | **{pnl1:+.2f}** | **{pnl2:+.2f}** |
| **Day P&L (%)** | **{pct1:+.2f}%** | **{pct2:+.2f}%** |
| **Outcome** | {'Winner 🥇' if winner.startswith('Portfolio 1') else ('Tie' if winner == 'Tie' else 'Underperformed 📉')} | {'Winner 🥇' if winner.startswith('Portfolio 2') else ('Tie' if winner == 'Tie' else 'Underperformed 📉')} |

---

## 📦 Portfolio 1 Performance
| Stock | Qty | Buy Price (₹) | Close Price (₹) | Invested (₹) | Day P&L (₹) | Day P&L (%) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
"""
    for r in rows1:
        report_md += f"| **{r['ticker']}** ({r['name']}) | {r['qty']} | ₹{r['buy']:.2f} | ₹{r['close']:.2f} | ₹{r['invested']:.2f} | {r['pnl']:+.2f} | {r['pnl_pct']:+.2f}% |\n"

    report_md += f"\n**Total Portfolio 1 Return:** ₹{pnl1:+.2f} ({pct1:+.2f}%)\n\n---\n\n## 🏛️ Portfolio 2 Performance\n| Stock | Qty | Buy Price (₹) | Close Price (₹) | Invested (₹) | Day P&L (₹) | Day P&L (%) |\n| :--- | :--- | :--- | :--- | :--- | :--- | :--- |\n"

    for r in rows2:
        report_md += f"| **{r['ticker']}** ({r['name']}) | {r['qty']} | ₹{r['buy']:.2f} | ₹{r['close']:.2f} | ₹{r['invested']:.2f} | {r['pnl']:+.2f} | {r['pnl_pct']:+.2f}% |\n"

    report_md += f"\n**Total Portfolio 2 Return:** ₹{pnl2:+.2f} ({pct2:+.2f}%)\n\n---\n\n## 🔍 Key Automated Audits Executed\n1. **06:00 AM Bad News & AI Conviction Audit:** Screened all holdings through multi-tier live news feeds and Gemini Maximize-Profits review.\n2. **Intraday Risk & Profit Ratchet:** Hard stop-loss (`-2.5%`), Gemini-verified news-shock exits, and dynamic trailing stops enforced.\n3. **Pure Cash Equities Only:** Zero options, F&O, or margin leverage.\n"

    with open(os.path.join(BASE_DIR, 'daily_report.md'), 'w', encoding='utf-8') as f:
        f.write(report_md)

    mark_intraday_window_done(os.path.join(BASE_DIR, 'ai_state.json'), 'closing_report_4pm')
    log(f"Report generated at {os.path.join(BASE_DIR, 'daily_report.md')}")


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == '--report':
        generate_4pm_report()
    elif len(sys.argv) > 1 and sys.argv[1] == '--audit':
        run_6am_audit()
    else:
        run_6am_audit()
        generate_4pm_report()
