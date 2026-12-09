import urllib.request
import json
import ssl
import sys
import os

if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE


def fetch_price(ticker):
    url = f'https://query1.finance.yahoo.com/v8/finance/chart/{ticker}?interval=1d&range=5d'
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    try:
        with urllib.request.urlopen(req, context=ctx, timeout=5) as resp:
            data = json.loads(resp.read().decode())['chart']['result'][0]
            return data['meta'].get('regularMarketPrice')
    except Exception:
        return None


def evaluate_portfolio(file_path):
    if not os.path.exists(file_path):
        return None
    with open(file_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    total_curr_val = 0.0
    evaluated_holdings = []

    for h in data.get('holdings', []):
        curr_price = fetch_price(h['ticker']) or h['cmp']
        invested = h['allocated']
        curr_val = curr_price * h['qty']
        pnl = curr_val - invested
        pnl_pct = (pnl / invested) * 100 if invested > 0 else 0.0

        evaluated_holdings.append({
            'ticker': h['ticker'].replace('.NS', ''),
            'name': h['name'],
            'buy_price': h['cmp'],
            'curr_price': curr_price,
            'qty': h['qty'],
            'invested': invested,
            'curr_val': curr_val,
            'pnl': pnl,
            'pnl_pct': pnl_pct
        })
        total_curr_val += curr_val

    cap = data.get('capital_allocated', 50000.0)
    total_invested = data.get('total_invested', 0.0)
    cash_reserve = data.get('cash_reserve', cap)
    total_wealth = total_curr_val + cash_reserve
    total_pnl = total_wealth - cap
    total_pnl_pct = (total_pnl / cap) * 100 if cap > 0 else 0.0

    return {
        'name': data['name'],
        'capital_allocated': cap,
        'holdings': evaluated_holdings,
        'invested': total_invested,
        'current_val': total_curr_val,
        'cash_reserve': cash_reserve,
        'total_wealth': total_wealth,
        'pnl': total_pnl,
        'pnl_pct': total_pnl_pct
    }


def print_portfolio(p):
    if not p:
        return
    print("\n==========================================================================")
    print(f"  {p['name']}")
    print("==========================================================================")
    print(f"{'Stock':<14} {'Qty':<6} {'Buy Price':<11} {'Current':<11} {'Invested':<11} {'P&L (₹)':<11} {'P&L (%)':<8}")
    print("-" * 74)
    if not p['holdings']:
        print("  (No active holdings yet)")
    for h in p['holdings']:
        pnl_str = f"{h['pnl']:+.2f}"
        pnl_pct_str = f"{h['pnl_pct']:+.2f}%"
        print(f"{h['ticker']:<14} {h['qty']:<6} {h['buy_price']:<11.2f} {h['curr_price']:<11.2f} {h['invested']:<11.2f} {pnl_str:<11} {pnl_pct_str:<8}")
    print("-" * 74)
    print(f"Holdings: ₹{p['current_val']:.2f} | Cash: ₹{p['cash_reserve']:.2f} | Net Profit: {p['pnl']:+.2f} ({p['pnl_pct']:+.2f}%) | Total: ₹{p['total_wealth']:.2f}")


def main():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    p1 = evaluate_portfolio(os.path.join(base_dir, 'portfolio_penny.json'))
    p2 = evaluate_portfolio(os.path.join(base_dir, 'portfolio_high_value.json'))

    print_portfolio(p1)
    print_portfolio(p2)

    initial_cap = (p1['capital_allocated'] if p1 else 0) + (p2['capital_allocated'] if p2 else 0)
    grand_total = (p1['total_wealth'] if p1 else 0) + (p2['total_wealth'] if p2 else 0)
    grand_profit = grand_total - initial_cap
    grand_pct = (grand_profit / initial_cap) * 100 if initial_cap > 0 else 0.0

    print("\n" + "=" * 74)
    print("                    PURE CASH STOCK SUMMARY (NO OPTIONS)")
    print("=" * 74)
    if p1:
        print(f"1. {p1['name']:<46} Total: ₹{p1['total_wealth']:,.2f} ({p1['pnl']:+,.2f} / {p1['pnl_pct']:+.2f}%)")
    if p2:
        print(f"2. {p2['name']:<46} Total: ₹{p2['total_wealth']:,.2f} ({p2['pnl']:+,.2f} / {p2['pnl_pct']:+.2f}%)")
    print("-" * 74)
    print(f"💰 INITIAL CAPITAL:                         ₹{initial_cap:,.2f}")
    print(f"📈 CURRENT ACCOUNT VALUE:                   ₹{grand_total:,.2f}")
    print(f"🎉 TOTAL PURE STOCK PROFIT:                 {grand_profit:+,.2f} ({grand_pct:+.2f}%)")
    print("=" * 74 + "\n")


if __name__ == '__main__':
    main()
