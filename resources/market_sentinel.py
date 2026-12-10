import urllib.request
import ssl
import json
import datetime
import time
import sys
import os

from news_fetcher import fetch_stock_headlines
from ai_advisor import (
    apply_ai_portfolio_decisions,
    choose_reinvestment_pick,
    get_due_intraday_window,
    mark_intraday_window_done,
    review_market_and_portfolios,
    verify_bad_news_with_gemini,
)

if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE

NEGATIVE_KEYWORDS = [
    'crash', 'crashes', 'plunge', 'plunges', 'slumps', 'slump',
    'profit declines', 'profit plunges', 'net loss', 'losses widen',
    'fraud', 'scam', 'raid', 'investigation', 'probe', 'default',
    'downgrade', 'downgrades', 'downgraded', 'fir filed', 'penalty imposed',
    'sebi notice', 'sebi order', 'legal setback'
]

LOG_FILE = os.path.join(BASE_DIR, 'autonomous_actions.log')
ACTIONS_JSON = os.path.join(BASE_DIR, 'session_trades.json')
AI_STATE_JSON = os.path.join(BASE_DIR, 'ai_state.json')

# Optional extra replacement candidates per portfolio, e.g.:
# {'ticker': 'SYMBOL.NS', 'name': 'Company Name'}
REPLACEMENT_POOLS = {
    'Portfolio 1: High-Momentum Value & Decoupled Midcaps': [],
    'Portfolio 2: High-Value Institutional Leaders (> ₹2,000)': [],
}


def log(msg):
    ts = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    line = f"[{ts}] {msg}"
    print(line)
    with open(LOG_FILE, 'a', encoding='utf-8') as f:
        f.write(line + '\n')


def record_trade_action(portfolio_name, action_type, ticker, qty, price, reason):
    action = {
        'timestamp': datetime.datetime.now().isoformat(),
        'portfolio': portfolio_name,
        'action': action_type,
        'ticker': ticker,
        'qty': qty,
        'price': price,
        'value': round(qty * price, 2),
        'reason': reason
    }
    actions = []
    if os.path.exists(ACTIONS_JSON):
        try:
            with open(ACTIONS_JSON, 'r', encoding='utf-8') as f:
                actions = json.load(f)
        except Exception:
            actions = []
    actions.append(action)
    with open(ACTIONS_JSON, 'w', encoding='utf-8') as f:
        json.dump(actions, f, indent=2)


def fetch_price(ticker):
    url = f'https://query1.finance.yahoo.com/v8/finance/chart/{ticker}?interval=1d&range=5d'
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    try:
        with urllib.request.urlopen(req, context=ctx, timeout=5) as resp:
            data = json.loads(resp.read().decode())['chart']['result'][0]
            return data['meta'].get('regularMarketPrice')
    except Exception:
        return None


def fetch_breaking_news(query, ticker=None):
    items, _, err = fetch_stock_headlines(query, ticker=ticker, max_items=2, log_fn=log)
    if err:
        return False, "", err
    for item in items:
        t_lower = item['title'].lower()
        for neg in NEGATIVE_KEYWORDS:
            if neg in t_lower:
                return True, item['title'], None
    return False, "", None


def try_auto_reinvest(p_name, data):
    pool = REPLACEMENT_POOLS.get(p_name, [])
    cash = data.get('cash_reserve', 0.0)
    if cash < 8000:
        return
    pick = choose_reinvestment_pick(
        p_name, data['holdings'], cash, extra_pool=pool, log_fn=log
    )
    if not pick or pick['qty'] <= 0:
        return
    allocated = round(pick['qty'] * pick['price'], 2)
    data['cash_reserve'] = round(cash - allocated, 2)
    new_h = {
        'ticker': pick['ticker'],
        'name': pick['name'],
        'cmp': pick['price'],
        'qty': pick['qty'],
        'allocated': allocated,
        'note': f"Auto-reinvested ({pick['source']}): {pick['rationale']}"
    }
    data['holdings'].append(new_h)
    log(
        f"🔄 AUTO-REINVESTMENT ({pick['source']}): Bought {pick['qty']} shares of "
        f"{pick['ticker']} ({pick['name']}) @ ₹{pick['price']:.2f} (Allocated ₹{allocated:.2f}) — {pick['rationale']}"
    )
    record_trade_action(
        p_name, 'BUY_AUTO_REINVEST', pick['ticker'], pick['qty'], pick['price'],
        f"{pick['source']}: {pick['rationale']}"
    )


def audit_and_manage_portfolio(portfolio_path):
    with open(portfolio_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    p_name = data['name']
    if not data.get('holdings'):
        log(f"  ℹ️ [{p_name}] No active holdings configured yet (Cash reserve: ₹{data.get('cash_reserve', 0.0):.2f}).")
        return data

    updated_holdings = []
    cash_delta = 0.0
    swaps_or_sales = 0
    state_changed = False

    for h in data['holdings']:
        ticker = h['ticker']
        curr_price = fetch_price(ticker)
        if curr_price is None or curr_price <= 0:
            log(f"⚠️ Network Warning: Could not fetch price for {ticker}. Skipping risk check this cycle.")
            updated_holdings.append(h)
            continue
        buy_price = h['cmp']
        pnl_pct = ((curr_price - buy_price) / buy_price) * 100
        qty = h['qty']

        # Rule 1: Intraday News Shock Check (verified by Gemini to avoid false positives)
        has_bad_news, bad_headline, news_err = fetch_breaking_news(f"{h['name']} stock India", ticker=ticker)
        if has_bad_news and verify_bad_news_with_gemini(ticker, h['name'], bad_headline, log_fn=log):
            sale_val = round(qty * curr_price, 2)
            cash_delta += sale_val
            swaps_or_sales += 1
            state_changed = True
            log(f"🚨 AUTO-EXIT TRIGGERED on {ticker} ({h['name']}): Bad news detected -> '{bad_headline}'")
            log(f"   Sold {qty} shares @ ₹{curr_price:.2f} (Recovered ₹{sale_val:.2f}) to prevent severe loss.")
            record_trade_action(p_name, 'AUTO_EXIT_NEWS_SHOCK', ticker, qty, curr_price, bad_headline)
            continue

        # Rule 2: Hard Stop-Loss Check (-2.5% max loss threshold)
        if pnl_pct <= -2.5:
            sale_val = round(qty * curr_price, 2)
            cash_delta += sale_val
            swaps_or_sales += 1
            state_changed = True
            log(f"🛑 STOP-LOSS HIT on {ticker}: Down {pnl_pct:.2f}% (Below -2.5% risk limit).")
            log(f"   Auto-sold {qty} shares @ ₹{curr_price:.2f} (Recovered ₹{sale_val:.2f}) to protect capital.")
            record_trade_action(p_name, 'AUTO_EXIT_STOP_LOSS', ticker, qty, curr_price, f'Loss exceeded threshold ({pnl_pct:.2f}%)')
            continue

        # Rule 2b: Trailing Stop Check (if profit protection active)
        if h.get('profit_locked') and curr_price <= h.get('trailing_stop', buy_price):
            sale_val = round(qty * curr_price, 2)
            cash_delta += sale_val
            swaps_or_sales += 1
            state_changed = True
            log(f"🛡️ TRAILING STOP TRIGGERED on {ticker} ({h['name']}): Price dropped to ₹{curr_price:.2f} <= ₹{h['trailing_stop']:.2f}.")
            log(f"   Auto-sold {qty} shares @ ₹{curr_price:.2f} (Recovered ₹{sale_val:.2f}) locking in profit.")
            record_trade_action(p_name, 'AUTO_EXIT_TRAILING_STOP', ticker, qty, curr_price, f'Price fell to trailing stop (₹{h["trailing_stop"]:.2f})')
            continue

        # Rule 3: Multi-Tier Dynamic Profit Ratcheting
        target_stop = None
        if pnl_pct >= 22.0:
            target_stop = round(buy_price * 1.17, 2)
        elif pnl_pct >= 15.0:
            target_stop = round(buy_price * 1.11, 2)
        elif pnl_pct >= 8.0:
            target_stop = round(buy_price * 1.05, 2)
        elif pnl_pct >= 4.0:
            target_stop = round(buy_price * 1.015, 2)

        if target_stop and target_stop > h.get('trailing_stop', 0):
            log(f"🎯 PROFIT RATCHET LIFTED on {ticker}: Up {pnl_pct:+.2f}%. Trailing stop raised to ₹{target_stop:.2f}.")
            h['profit_locked'] = True
            h['trailing_stop'] = target_stop
            state_changed = True
            record_trade_action(p_name, 'TRAIL_STOP_LOCK', ticker, qty, curr_price, f'Gains reached {pnl_pct:.2f}%, stop raised to ₹{target_stop:.2f}')

        status_flags = []
        if h.get('profit_locked'):
            status_flags.append(f"🔒 Profit Protected (Trailing Stop: ₹{h.get('trailing_stop', buy_price):.2f})")
        else:
            status_flags.append(f"Stop-Loss: Safe ({pnl_pct:+.2f}% vs -2.5% threshold)")
        status_flags.append("News: Unverified" if news_err else "News: Clear")
        log(f"  ✓ [{ticker}] {h['name']}: CMP ₹{curr_price:.2f} ({pnl_pct:+.2f}%) | {' | '.join(status_flags)}")

        updated_holdings.append(h)

    if state_changed:
        data['holdings'] = updated_holdings
        if swaps_or_sales > 0:
            data['cash_reserve'] = round(data.get('cash_reserve', 0.0) + cash_delta, 2)
            try_auto_reinvest(p_name, data)
            data['total_invested'] = round(sum(h['allocated'] for h in data['holdings']), 2)
        with open(portfolio_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2)
        if swaps_or_sales > 0:
            log(f"Portfolio {p_name} updated: Cash reserve now ₹{data['cash_reserve']:.2f}")
        else:
            log(f"Portfolio {p_name} updated: Profit protection active on holdings.")

    return data


def run_sentinel_cycle():
    log("=================================================================")
    log("  AUTONOMOUS SENTINEL: RUNNING INTRADAY SCAN & RISK AUDIT")
    log("=================================================================")
    p1_path = os.path.join(BASE_DIR, 'portfolio_penny.json')
    p2_path = os.path.join(BASE_DIR, 'portfolio_high_value.json')
    log("▶ Auditing Portfolio 1...")
    p1 = audit_and_manage_portfolio(p1_path)
    log("\n▶ Auditing Portfolio 2...")
    p2 = audit_and_manage_portfolio(p2_path)

    due_window = get_due_intraday_window(AI_STATE_JSON)
    if due_window:
        log(f"\n▶ Running scheduled Gemini AI Market Review ({due_window})...")
        review = review_market_and_portfolios(
            p1,
            p2,
            p1_extra=REPLACEMENT_POOLS.get(p1['name']),
            p2_extra=REPLACEMENT_POOLS.get(p2['name']),
            mode=due_window,
            log_fn=log,
        )
        apply_ai_portfolio_decisions(p1_path, p2_path, review, log_fn=log, record_fn=record_trade_action)
        mark_intraday_window_done(AI_STATE_JSON, due_window, model_used=review.get('model'))

    log("-----------------------------------------------------------------")
    log("Audit completed successfully. All active positions monitored.\n")


def is_nse_market_hours():
    ist_now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5, minutes=30)))
    if ist_now.weekday() >= 5:
        return False
    hm = ist_now.hour * 60 + ist_now.minute
    return 545 <= hm <= 935  # 09:05 AM to 15:35 PM IST


if __name__ == '__main__':
    if '--loop' in sys.argv:
        interval = 600  # Default: check every 10 minutes
        if '--interval' in sys.argv:
            idx = sys.argv.index('--interval')
            if idx + 1 < len(sys.argv):
                interval = max(15, int(sys.argv[idx + 1]))
        log(f"Market Sentinel Daemon started (Loop Mode, interval={interval}s).")
        while True:
            if is_nse_market_hours() or '--force' in sys.argv:
                try:
                    run_sentinel_cycle()
                except Exception as e:
                    log(f"⚠️ Sentinel cycle error: {e}")
                time.sleep(interval)
            else:
                time.sleep(60)
    else:
        run_sentinel_cycle()
