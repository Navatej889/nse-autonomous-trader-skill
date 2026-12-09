import urllib.request
import json
import ssl
import sys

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


def swap_in_portfolio(portfolio_path, old_ticker, new_ticker, new_name):
    with open(portfolio_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    found_idx = -1
    for idx, h in enumerate(data.get('holdings', [])):
        if h['ticker'].replace('.NS', '').upper() == old_ticker.replace('.NS', '').upper():
            found_idx = idx
            break

    if found_idx == -1:
        print(f"Error: {old_ticker} not found in {portfolio_path}")
        return False

    old_item = data['holdings'][found_idx]
    allocated_cash = old_item['allocated']

    new_cmp = fetch_price(new_ticker)
    if not new_cmp:
        print(f"Error: Could not fetch price for {new_ticker}")
        return False

    new_qty = max(1, int(allocated_cash // new_cmp))
    actual_allocated = round(new_qty * new_cmp, 2)

    old_ticker_name = old_item['ticker']
    data['holdings'][found_idx] = {
        'ticker': new_ticker,
        'name': new_name,
        'cmp': new_cmp,
        'qty': new_qty,
        'allocated': actual_allocated,
        'note': f'Swapped from {old_ticker_name}'
    }

    total_invested = sum(h['allocated'] for h in data['holdings'])
    data['total_invested'] = round(total_invested, 2)
    data['cash_reserve'] = round(data['capital_allocated'] - total_invested, 2)

    with open(portfolio_path, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2)

    print(f"✅ Swapped [{old_ticker}] -> [{new_ticker}] ({new_name})")
    print(f"   New Quantity: {new_qty} shares @ ₹{new_cmp:.2f} (Total: ₹{actual_allocated:.2f})")
    print(f"   Invested: ₹{data['total_invested']:.2f} (Cash reserve: ₹{data['cash_reserve']:.2f})\n")
    return True


if __name__ == '__main__':
    if len(sys.argv) < 5:
        print("Usage: python swap_stock.py <portfolio_file> <OLD_TICKER> <NEW_TICKER> <NEW_NAME>")
        print("Example: python swap_stock.py trader/portfolio_penny.json OLD.NS NEW.NS 'New Company Ltd'")
    else:
        swap_in_portfolio(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4])
