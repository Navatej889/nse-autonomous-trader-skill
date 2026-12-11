"""Gemini AI trading advisor with NSE-wide dynamic discovery, cooldowns, and news context."""

from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
import datetime
import io
import json
import math
import os
import ssl
import urllib.error
import urllib.request

from news_fetcher import fetch_stock_headlines

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE

DEFAULT_MODELS = [
    'gemini-3.5-flash-lite',
    'gemini-3.1-flash-lite',
    'gemini-3.8-flash',
    'gemini-3.6-flash',
    'gemini-3-flash',
    'gemini-2.5-flash-lite',
]

NEGATIVE_TERMS = [
    'crash', 'crashes', 'plunge', 'plunges', 'slumps', 'slump',
    'profit declines', 'profit plunges', 'net loss', 'losses widen',
    'fraud', 'scam', 'raid', 'investigation', 'probe', 'default',
    'downgrade', 'downgrades', 'downgraded', 'fir filed', 'penalty imposed',
    'sebi notice', 'sebi order', 'legal setback', 'delisting', 'bankruptcy',
]

# Broad cross-sector NSE cash-equity universe (supplemented live by NSE Top Gainers & Nifty 200 CSV)
FALLBACK_NSE_UNIVERSE = [
    # Midcaps / PSU / Defence / Railways / Renewables / Infra / Tech / Consumer / Auto / Banking
    {'ticker': 'BANKBARODA.NS', 'name': 'Bank of Baroda'},
    {'ticker': 'POWERGRID.NS', 'name': 'Power Grid Corporation'},
    {'ticker': 'SAIL.NS', 'name': 'Steel Authority of India'},
    {'ticker': 'COCHINSHIP.NS', 'name': 'Cochin Shipyard Ltd'},
    {'ticker': 'SUZLON.NS', 'name': 'Suzlon Energy Ltd'},
    {'ticker': 'IREDA.NS', 'name': 'IREDA'},
    {'ticker': 'RVNL.NS', 'name': 'Rail Vikas Nigam Ltd'},
    {'ticker': 'IRFC.NS', 'name': 'Indian Railway Finance Corp'},
    {'ticker': 'MAZDOCK.NS', 'name': 'Mazagon Dock Shipbuilders'},
    {'ticker': 'PFC.NS', 'name': 'Power Finance Corporation'},
    {'ticker': 'RECLTD.NS', 'name': 'REC Limited'},
    {'ticker': 'TATAPOWER.NS', 'name': 'Tata Power Company Ltd'},
    {'ticker': 'TATAELXSI.NS', 'name': 'Tata Elxsi Limited'},
    {'ticker': 'ASHOKLEY.NS', 'name': 'Ashok Leyland Ltd'},
    {'ticker': 'MOTHERSON.NS', 'name': 'Samvardhana Motherson'},
    {'ticker': 'CANBK.NS', 'name': 'Canara Bank'},
    {'ticker': 'PNB.NS', 'name': 'Punjab National Bank'},
    {'ticker': 'FEDERALBNK.NS', 'name': 'Federal Bank Ltd'},
    {'ticker': 'IDFCFIRSTB.NS', 'name': 'IDFC First Bank Ltd'},
    {'ticker': 'INDHOTEL.NS', 'name': 'Indian Hotels Company'},
    {'ticker': 'JIOFIN.NS', 'name': 'Jio Financial Services'},
    {'ticker': 'NTPC.NS', 'name': 'NTPC Limited'},
    {'ticker': 'ONGC.NS', 'name': 'Oil and Natural Gas Corp'},
    {'ticker': 'COALINDIA.NS', 'name': 'Coal India Limited'},
    {'ticker': 'GAIL.NS', 'name': 'GAIL India Limited'},
    {'ticker': 'VEDL.NS', 'name': 'Vedanta Limited'},
    {'ticker': 'HINDALCO.NS', 'name': 'Hindalco Industries'},
    {'ticker': 'TATASTEEL.NS', 'name': 'Tata Steel Limited'},
    {'ticker': 'JSWENERGY.NS', 'name': 'JSW Energy Limited'},
    {'ticker': 'ADANIPOWER.NS', 'name': 'Adani Power Limited'},
    {'ticker': 'CGPOWER.NS', 'name': 'CG Power and Industrial Solutions'},
    {'ticker': 'CUMMINSIND.NS', 'name': 'Cummins India Limited'},
    {'ticker': 'KALYANKJIL.NS', 'name': 'Kalyan Jewellers India'},
    {'ticker': 'ZOMATO.NS', 'name': 'Zomato'},
    # High-value / institutional leaders (> 2,000) and large caps
    {'ticker': 'AUROPHARMA.NS', 'name': 'Aurobindo Pharma Ltd'},
    {'ticker': 'PERSISTENT.NS', 'name': 'Persistent Systems Ltd'},
    {'ticker': 'TRENT.NS', 'name': 'Trent Ltd'},
    {'ticker': 'APOLLOHOSP.NS', 'name': 'Apollo Hospitals Enterprise'},
    {'ticker': 'LUPIN.NS', 'name': 'Lupin Limited'},
    {'ticker': 'DIXON.NS', 'name': 'Dixon Technologies Ltd'},
    {'ticker': 'MARUTI.NS', 'name': 'Maruti Suzuki India'},
    {'ticker': 'SOLARINDS.NS', 'name': 'Solar Industries India'},
    {'ticker': 'SIEMENS.NS', 'name': 'Siemens Limited'},
    {'ticker': 'ABB.NS', 'name': 'ABB India Limited'},
    {'ticker': 'LT.NS', 'name': 'Larsen & Toubro Ltd'},
    {'ticker': 'TITAN.NS', 'name': 'Titan Company Limited'},
    {'ticker': 'EICHERMOT.NS', 'name': 'Eicher Motors Limited'},
    {'ticker': 'M&M.NS', 'name': 'Mahindra & Mahindra Ltd'},
    {'ticker': 'BAJAJ-AUTO.NS', 'name': 'Bajaj Auto Limited'},
    {'ticker': 'TVSMOTOR.NS', 'name': 'TVS Motor Company Ltd'},
    {'ticker': 'ALKEM.NS', 'name': 'Alkem Laboratories Ltd'},
    {'ticker': 'TORNTPHARM.NS', 'name': 'Torrent Pharmaceuticals'},
    {'ticker': 'POLYCAB.NS', 'name': 'Polycab India Limited'},
    {'ticker': 'SUPREMEIND.NS', 'name': 'Supreme Industries Ltd'},
    {'ticker': 'PIIND.NS', 'name': 'PI Industries Limited'},
    {'ticker': 'OFSS.NS', 'name': 'Oracle Financial Services'},
    {'ticker': 'LTIM.NS', 'name': 'LTIMindtree Limited'},
    {'ticker': 'INDIGO.NS', 'name': 'InterGlobe Aviation'},
]

IST_TZ = datetime.timezone(datetime.timedelta(hours=5, minutes=30))

INTRADAY_WINDOWS = [
    ('morning_open', 9 * 60 + 20, 9 * 60 + 50),
    ('midday_check', 13 * 60 + 15, 13 * 60 + 50),
]


def _ist_now():
    return datetime.datetime.now(IST_TZ)


def _load_ai_state(state_path):
    if not state_path or not os.path.exists(state_path):
        return {}
    try:
        with open(state_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def _save_ai_state(state_path, state):
    if not state_path:
        return
    with open(state_path, 'w', encoding='utf-8') as f:
        json.dump(state, f, indent=2)


def is_window_done(state_path, window_name):
    now = _ist_now()
    today = now.strftime('%Y-%m-%d')
    state = _load_ai_state(state_path)
    return window_name in state.get('completed_windows', {}).get(today, [])


def get_due_intraday_window(state_path):
    now = _ist_now()
    if now.weekday() >= 5:
        return None
    today = now.strftime('%Y-%m-%d')
    hm = now.hour * 60 + now.minute
    state = _load_ai_state(state_path)
    done_today = state.get('completed_windows', {}).get(today, [])
    for name, start_hm, end_hm in INTRADAY_WINDOWS:
        if start_hm <= hm <= end_hm and name not in done_today:
            return name
    return None


def mark_intraday_window_done(state_path, window_name, model_used=None):
    now = _ist_now()
    today = now.strftime('%Y-%m-%d')
    state = _load_ai_state(state_path)
    windows = state.get('completed_windows', {})
    recent_days = sorted(windows.keys())[-6:]
    pruned = {d: windows[d] for d in recent_days if d != today}
    today_list = list(windows.get(today, []))
    if window_name and window_name not in today_list:
        today_list.append(window_name)
    pruned[today] = today_list
    state['completed_windows'] = pruned
    state['last_ai_review'] = now.isoformat()
    if model_used:
        state['last_model'] = model_used
    _save_ai_state(state_path, state)


def record_exited_tickers(state_path, tickers):
    """Record tickers sold/rotated today so they are not immediately bought back same-day."""
    if not state_path or not tickers:
        return
    now = _ist_now()
    today = now.strftime('%Y-%m-%d')
    state = _load_ai_state(state_path)
    exited = state.get('exited_today', {})
    today_list = list(exited.get(today, []))
    for t in tickers:
        if t and t not in today_list:
            today_list.append(t)
    state['exited_today'] = {today: today_list}
    _save_ai_state(state_path, state)


def get_today_exited_tickers(state_path):
    if not state_path:
        return set()
    today = _ist_now().strftime('%Y-%m-%d')
    state = _load_ai_state(state_path)
    return set(state.get('exited_today', {}).get(today, []))


def _discover_live_nse_universe(extra_pool=None, log_fn=None):
    """Merge live NSE Top Gainers + Nifty 200 CSV + cross-sector fallback universe."""
    by_ticker = {}

    def _add(ticker, name):
        if not ticker or not ticker.endswith('.NS'):
            return
        if ticker not in by_ticker:
            by_ticker[ticker] = {'ticker': ticker, 'name': name or ticker.replace('.NS', '')}

    # 1. Live NSE India Top Gainers across NIFTY, NIFTYNEXT50, and SecGtr20 (> ₹20)
    try:
        req = urllib.request.Request(
            'https://www.nseindia.com/api/live-analysis-variations?index=gainers',
            headers={
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36',
                'Accept': 'application/json',
                'Referer': 'https://www.nseindia.com/market-data/top-gainers-losers',
            },
        )
        with urllib.request.urlopen(req, context=ctx, timeout=6) as resp:
            data = json.loads(resp.read().decode('utf-8', errors='replace'))
        gainer_count = 0
        for bucket in ('NIFTY', 'NIFTYNEXT50', 'SecGtr20'):
            for row in data.get(bucket, {}).get('data', [])[:20]:
                sym = str(row.get('symbol', '')).strip()
                if sym and sym.replace('-', '').replace('&', '').isalnum():
                    _add(f'{sym}.NS', sym)
                    gainer_count += 1
        if log_fn and gainer_count:
            log_fn(f'🌐 Discovered {gainer_count} live NSE Top Gainers across market.')
    except Exception:
        pass

    # 2. Official Nifty 200 Constituents CSV (broad market coverage)
    try:
        req = urllib.request.Request(
            'https://archives.nseindia.com/content/indices/ind_nifty200list.csv',
            headers={'User-Agent': 'Mozilla/5.0'},
        )
        with urllib.request.urlopen(req, context=ctx, timeout=6) as resp:
            csv_text = resp.read().decode('utf-8', errors='replace')
        for row in csv.DictReader(io.StringIO(csv_text)):
            sym = (row.get('Symbol') or '').strip()
            comp = (row.get('Company Name') or sym).strip()
            if sym and (row.get('Series') or 'EQ').strip() == 'EQ':
                _add(f'{sym}.NS', comp)
    except Exception:
        pass

    # 3. Built-in cross-sector fallback & caller extra pool
    for item in FALLBACK_NSE_UNIVERSE:
        _add(item['ticker'], item['name'])
    for item in (extra_pool or []):
        _add(item.get('ticker'), item.get('name'))

    return list(by_ticker.values())


def _fetch_chart_metrics(ticker):
    url = f'https://query1.finance.yahoo.com/v8/finance/chart/{ticker}?interval=1d&range=1mo'
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    try:
        with urllib.request.urlopen(req, context=ctx, timeout=6) as resp:
            result = json.loads(resp.read().decode())['chart']['result'][0]
        meta = result['meta']
        closes = [c for c in result['indicators']['quote'][0]['close'] if c is not None]
        price = meta.get('regularMarketPrice') or (closes[-1] if closes else None)
        if not price or len(closes) < 6:
            return None
        ret_5d = ((closes[-1] - closes[-6]) / closes[-6]) * 100
        ret_1m = ((closes[-1] - closes[0]) / closes[0]) * 100
        daily_rets = [(closes[i] - closes[i - 1]) / closes[i - 1] for i in range(1, len(closes)) if closes[i - 1]]
        long_name = meta.get('longName') or meta.get('shortName')
        return {
            'price': round(float(price), 2),
            'ret_5d': round(ret_5d, 2),
            'ret_1m': round(ret_1m, 2),
            'daily_rets': daily_rets,
            'name': long_name,
        }
    except Exception:
        return None


def _pearson_corr(a, b):
    n = min(len(a), len(b))
    if n < 5:
        return 0.0
    xs, ys = a[-n:], b[-n:]
    mx = sum(xs) / n
    my = sum(ys) / n
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    den_x = math.sqrt(sum((x - mx) ** 2 for x in xs))
    den_y = math.sqrt(sum((y - my) ** 2 for y in ys))
    if den_x == 0 or den_y == 0:
        return 0.0
    return round(num / (den_x * den_y), 2)


def _discover_models(api_key):
    env_model = os.environ.get('GEMINI_MODEL', '').strip()
    models = [env_model] if env_model else []
    for m in DEFAULT_MODELS:
        if m not in models:
            models.append(m)
    try:
        url = f'https://generativelanguage.googleapis.com/v1beta/models?key={api_key}'
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, context=ctx, timeout=6) as resp:
            data = json.loads(resp.read().decode())
        for item in data.get('models', []):
            name = item.get('name', '').replace('models/', '')
            methods = item.get('supportedGenerationMethods', [])
            if 'flash' in name and 'generateContent' in methods and name not in models:
                models.append(name)
    except Exception:
        pass
    return models


def _call_gemini(prompt, required_key='ticker', log_fn=None):
    api_key = os.environ.get('GEMINI_API_KEY', '').strip()
    if not api_key:
        return None, 'GEMINI_API_KEY not configured'

    payload = json.dumps({
        'contents': [{'parts': [{'text': prompt}]}],
        'generationConfig': {
            'temperature': 0.2,
            'responseMimeType': 'application/json',
        },
    }).encode('utf-8')

    last_err = 'No Gemini models succeeded'
    for model in _discover_models(api_key):
        url = f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}'
        req = urllib.request.Request(
            url,
            data=payload,
            headers={'Content-Type': 'application/json'},
            method='POST',
        )
        try:
            with urllib.request.urlopen(req, context=ctx, timeout=20) as resp:
                body = json.loads(resp.read().decode('utf-8'))
            text = body['candidates'][0]['content']['parts'][0]['text']
            parsed = json.loads(text)
            if isinstance(parsed, dict) and (not required_key or required_key in parsed):
                parsed['_model'] = model
                return parsed, None
            last_err = f'{model}: unexpected JSON shape'
        except urllib.error.HTTPError as e:
            last_err = f'{model}: HTTP {e.code}'
            if e.code in (400, 401, 403):
                break
        except Exception as e:
            last_err = f'{model}: {e}'
    if log_fn:
        log_fn(f'⚠️ Gemini AI fallback triggered ({last_err}).')
    return None, last_err


def _is_portfolio_2(portfolio_name):
    return 'Portfolio 2' in portfolio_name or '2,000' in portfolio_name


def verify_bad_news_with_gemini(ticker, company_name, headline, log_fn=None):
    """Confirm whether a keyword-matched headline is truly bearish for this specific stock."""
    prompt = (
        f"You are screening news for Indian NSE stock {company_name} ({ticker}).\n"
        f"Headline: {json.dumps(headline)}\n\n"
        "Question: Is this headline genuinely negative/bearish for THIS specific company "
        "(e.g., downgrade of this stock, order cancellation, loss, fraud, SEBI action), OR is it a "
        "false positive (e.g., praising this stock while downgrading a different company/index)?\n"
        'Return strict JSON only: {"is_bearish": true or false, "reason": "<1 short sentence>"}'
    )
    resp, _ = _call_gemini(prompt, required_key='is_bearish', log_fn=log_fn)
    if resp is None:
        return True
    is_bearish = bool(resp.get('is_bearish', True))
    if not is_bearish and log_fn:
        log_fn(f"🛡️ Gemini News Check ({resp.get('_model')}): Cleared false-positive alert on {ticker} — {resp.get('reason', '')}")
    return is_bearish


def _build_candidate_shortlist(
    portfolio_name, current_holdings, budget_limit, nifty_rets,
    extra_pool=None, limit=8, cooldown_tickers=None, universe=None
):
    is_p2 = _is_portfolio_2(portfolio_name)
    base_pool = list(universe) if universe is not None else _discover_live_nse_universe(extra_pool)
    held = {h['ticker'] for h in current_holdings}
    blocked_today = held | set(cooldown_tickers or ())

    # Cap concurrent price/momentum lookups to 100 diverse symbols for speed
    to_check = [item for item in base_pool if item['ticker'] not in blocked_today][:100]
    scored_price = []

    def _check_one(item):
        metrics = _fetch_chart_metrics(item['ticker'])
        if not metrics:
            return None
        price = metrics['price']
        if price <= 20 or price > budget_limit:
            return None
        if is_p2 and price < 2000:
            return None
        if not is_p2 and price >= 2000:
            return None
        corr = _pearson_corr(metrics['daily_rets'], nifty_rets) if nifty_rets else 0.0
        score = round(metrics['ret_5d'] * 0.6 + metrics['ret_1m'] * 0.4 - max(0.0, corr) * 5.0, 2)
        display_name = item['name']
        if display_name == item['ticker'].replace('.NS', '') and metrics.get('name'):
            display_name = metrics['name']
        return {
            'ticker': item['ticker'],
            'name': display_name,
            'price': price,
            'qty': int(budget_limit // price),
            'ret_5d': metrics['ret_5d'],
            'ret_1m': metrics['ret_1m'],
            'nifty_corr': corr,
            'score': score,
        }

    with ThreadPoolExecutor(max_workers=10) as pool_exec:
        futures = [pool_exec.submit(_check_one, item) for item in to_check]
        for fut in as_completed(futures):
            res = fut.result()
            if res:
                scored_price.append(res)

    scored_price.sort(key=lambda x: x['score'], reverse=True)

    # Fetch 3 live headlines for the top momentum/uncorrelated candidates
    eligible = []
    for cand in scored_price[:max(limit + 6, 14)]:
        headlines, _, news_err = fetch_stock_headlines(
            f"{cand['name']} stock India", ticker=cand['ticker'], max_items=3
        )
        if news_err:
            continue
        titles = [h['title'] for h in headlines]
        if any(neg in t.lower() for t in titles for neg in NEGATIVE_TERMS):
            continue
        cand['headlines'] = titles
        eligible.append(cand)
        if len(eligible) >= limit:
            break

    return eligible


def _build_holdings_snapshot(holdings, nifty_rets):
    snapshot = []
    for h in holdings:
        metrics = _fetch_chart_metrics(h['ticker'])
        curr_price = metrics['price'] if metrics else h['cmp']
        pnl_pct = round(((curr_price - h['cmp']) / h['cmp']) * 100, 2) if h['cmp'] else 0.0
        corr = _pearson_corr(metrics['daily_rets'], nifty_rets) if (metrics and nifty_rets) else 0.0
        headlines, _, news_err = fetch_stock_headlines(
            f"{h['name']} stock India", ticker=h['ticker'], max_items=3
        )
        snapshot.append({
            'ticker': h['ticker'],
            'name': h['name'],
            'buy_price': h['cmp'],
            'curr_price': curr_price,
            'pnl_pct': pnl_pct,
            'allocated': h['allocated'],
            'profit_locked': bool(h.get('profit_locked', False)),
            'trailing_stop': h.get('trailing_stop'),
            'ret_5d': metrics['ret_5d'] if metrics else None,
            'ret_1m': metrics['ret_1m'] if metrics else None,
            'nifty_corr': corr,
            'headlines': [x['title'] for x in headlines] if not news_err else ['NEWS_UNVERIFIED'],
        })
    return snapshot


def review_market_and_portfolios(
    p1_data, p2_data, p1_extra=None, p2_extra=None, mode='intraday',
    log_fn=None, state_path=None
):
    """Run ONE batched Gemini call across NSE-wide candidates & active holdings."""
    nifty = _fetch_chart_metrics('^NSEI')
    nifty_rets = nifty['daily_rets'] if nifty else []
    market_summary = {
        'index': 'NIFTY 50 (^NSEI)',
        'price': nifty['price'] if nifty else None,
        'ret_5d_pct': nifty['ret_5d'] if nifty else None,
        'ret_1m_pct': nifty['ret_1m'] if nifty else None,
    }

    cooldown = get_today_exited_tickers(state_path)
    merged_extra = list(p1_extra or []) + list(p2_extra or [])
    universe = _discover_live_nse_universe(merged_extra, log_fn=log_fn)

    p1_holdings = _build_holdings_snapshot(p1_data.get('holdings', []), nifty_rets)
    p2_holdings = _build_holdings_snapshot(p2_data.get('holdings', []), nifty_rets)

    p1_max_alloc = max(
        [p1_data.get('cash_reserve', 0.0)] + [h['allocated'] for h in p1_data.get('holdings', [])]
    )
    p2_max_alloc = max(
        [p2_data.get('cash_reserve', 0.0)] + [h['allocated'] for h in p2_data.get('holdings', [])]
    )

    p1_candidates = _build_candidate_shortlist(
        p1_data['name'], p1_data.get('holdings', []), max(8000.0, p1_max_alloc),
        nifty_rets, p1_extra, limit=8, cooldown_tickers=cooldown, universe=universe
    )
    p2_candidates = _build_candidate_shortlist(
        p2_data['name'], p2_data.get('holdings', []), max(8000.0, p2_max_alloc),
        nifty_rets, p2_extra, limit=8, cooldown_tickers=cooldown, universe=universe
    )

    prompt = (
        "You are the lead portfolio manager of an autonomous Indian NSE pure-cash-equity desk.\n"
        "CORE MANDATE: MAXIMIZE NET PROFITS NO MATTER WHAT (strictly pure cash equities, NO options/F&O).\n"
        f"Review mode: {mode}\n"
        f"Market Benchmark: {json.dumps(market_summary)}\n"
        f"Same-day cooldown tickers (already exited today, do not re-buy): {sorted(cooldown)}\n\n"
        f"Portfolio 1 ({p1_data['name']}, < INR 2,000 stocks): cash_reserve=INR {p1_data.get('cash_reserve', 0.0):.2f}\n"
        f"Portfolio 1 Holdings: {json.dumps(p1_holdings, indent=2)}\n"
        f"Portfolio 1 Eligible Candidates: {json.dumps(p1_candidates, indent=2)}\n\n"
        f"Portfolio 2 ({p2_data['name']}, >= INR 2,000 leaders): cash_reserve=INR {p2_data.get('cash_reserve', 0.0):.2f}\n"
        f"Portfolio 2 Holdings: {json.dumps(p2_holdings, indent=2)}\n"
        f"Portfolio 2 Eligible Candidates: {json.dumps(p2_candidates, indent=2)}\n\n"
        "Strict Maximize-Profits Rules:\n"
        "1. Pure NSE cash equities only (NO options/F&O). Never suggest tickers outside Eligible Candidates.\n"
        "2. KEEP ONLY stocks with clear bullish/positive catalysts AND upward price conviction likely to keep rising.\n"
        "3. EXIT/ROTATE any holding with bad/withdrawn-order news, negative 5D momentum (ret_5d < 0), or flat/normal "
        "(neutral) news with weak momentum ONLY when an Eligible Candidate has clearly stronger positive momentum AND "
        "positive/bullish catalyst headlines (avoid rotating just to churn; up to 2 rotations per portfolio).\n"
        "4. Prefer candidates with explicit bullish news catalysts over generic price-quote pages.\n"
        "5. If cash_reserve >= 8000, deploy into the highest-conviction bullish Eligible Candidate.\n\n"
        "Return strict JSON only:\n"
        "{\n"
        '  "market_view": "<1-sentence Nifty & sector regime read>",\n'
        '  "p1_rotations": [{"sell_ticker": "<TICKER>", "buy_ticker": "<ELIGIBLE_TICKER>", "reason": "<1 sentence>"}],\n'
        '  "p2_rotations": [{"sell_ticker": "<TICKER>", "buy_ticker": "<ELIGIBLE_TICKER>", "reason": "<1 sentence>"}],\n'
        '  "p1_buy": {"ticker": "<ELIGIBLE_TICKER>", "reason": "<1 sentence>"} or null,\n'
        '  "p2_buy": {"ticker": "<ELIGIBLE_TICKER>", "reason": "<1 sentence>"} or null\n'
        "}"
    )

    ai_resp, err = _call_gemini(prompt, required_key='market_view', log_fn=log_fn)
    result = {
        'market_view': ai_resp.get('market_view', '') if ai_resp else f'Fallback mode ({err})',
        'model': f"gemini:{ai_resp['_model']}" if ai_resp else 'fallback',
        'p1_rotations': [],
        'p2_rotations': [],
        'p1_buy': None,
        'p2_buy': None,
    }
    if not ai_resp:
        if p1_data.get('cash_reserve', 0.0) >= 8000 and p1_candidates:
            c = p1_candidates[0]
            result['p1_buy'] = {'ticker': c['ticker'], 'name': c['name'], 'price': c['price'], 'reason': 'Momentum fallback'}
        if p2_data.get('cash_reserve', 0.0) >= 8000 and p2_candidates:
            c = p2_candidates[0]
            result['p2_buy'] = {'ticker': c['ticker'], 'name': c['name'], 'price': c['price'], 'reason': 'Momentum fallback'}
        return result

    def _validate_rotations(raw_list, raw_single, holdings_snap, cand_list):
        items = raw_list if isinstance(raw_list, list) else ([raw_single] if isinstance(raw_single, dict) else [])
        held_map = {h['ticker']: h for h in holdings_snap}
        cand_map = {c['ticker']: c for c in cand_list}
        used_sells = set()
        used_buys = set()
        validated = []
        for rot in items[:2]:
            if not isinstance(rot, dict):
                continue
            sell_t = rot.get('sell_ticker')
            buy_t = rot.get('buy_ticker')
            if sell_t not in held_map or buy_t not in cand_map or sell_t in used_sells or buy_t in used_buys:
                continue
            c = cand_map[buy_t]
            used_sells.add(sell_t)
            used_buys.add(buy_t)
            validated.append({
                'sell_ticker': sell_t,
                'buy_ticker': c['ticker'],
                'buy_name': c['name'],
                'buy_price': c['price'],
                'reason': rot.get('reason', 'Maximize-profits AI rotation'),
            })
        return validated

    def _validate_buy(buy_obj, cash, cand_list, excluded_buys):
        if cash < 8000 or not isinstance(buy_obj, dict):
            return None
        cand_map = {c['ticker']: c for c in cand_list}
        t = buy_obj.get('ticker')
        if t not in cand_map or t in excluded_buys:
            return None
        c = cand_map[t]
        if c['price'] > cash:
            return None
        return {
            'ticker': c['ticker'],
            'name': c['name'],
            'price': c['price'],
            'qty': int(cash // c['price']),
            'reason': buy_obj.get('reason', 'AI cash deployment'),
        }

    result['p1_rotations'] = _validate_rotations(
        ai_resp.get('p1_rotations'), ai_resp.get('p1_rotate'), p1_holdings, p1_candidates
    )
    result['p2_rotations'] = _validate_rotations(
        ai_resp.get('p2_rotations'), ai_resp.get('p2_rotate'), p2_holdings, p2_candidates
    )
    result['p1_buy'] = _validate_buy(
        ai_resp.get('p1_buy'), p1_data.get('cash_reserve', 0.0), p1_candidates,
        {r['buy_ticker'] for r in result['p1_rotations']}
    )
    result['p2_buy'] = _validate_buy(
        ai_resp.get('p2_buy'), p2_data.get('cash_reserve', 0.0), p2_candidates,
        {r['buy_ticker'] for r in result['p2_rotations']}
    )
    return result


def choose_reinvestment_pick(
    portfolio_name, current_holdings, available_cash, extra_pool=None,
    log_fn=None, state_path=None
):
    """Single-portfolio Gemini selector across NSE-wide candidates when cash frees up."""
    nifty = _fetch_chart_metrics('^NSEI')
    nifty_rets = nifty['daily_rets'] if nifty else []
    cooldown = get_today_exited_tickers(state_path)
    shortlist = _build_candidate_shortlist(
        portfolio_name, current_holdings, available_cash, nifty_rets,
        extra_pool, limit=8, cooldown_tickers=cooldown
    )
    if not shortlist and cooldown:
        shortlist = _build_candidate_shortlist(
            portfolio_name, current_holdings, available_cash, nifty_rets,
            extra_pool, limit=8, cooldown_tickers=set()
        )
    if not shortlist:
        return None
    by_ticker = {c['ticker']: c for c in shortlist}

    prompt = (
        "You are managing an autonomous Indian NSE pure-cash-equity virtual trading desk.\n"
        "CORE MANDATE: MAXIMIZE NET PROFITS NO MATTER WHAT.\n"
        f"Portfolio: {portfolio_name}\n"
        f"Available cash to deploy: INR {available_cash:.2f}\n"
        f"Current holdings (do not duplicate): {[h['ticker'] for h in current_holdings]}\n\n"
        "Rules:\n"
        "- Pure cash equities only (NO options/F&O).\n"
        "- Pick ONE candidate from the verified shortlist below with clear positive catalyst & momentum.\n"
        "- Prefer explicit bullish news catalysts over generic price-quote headlines, plus low Nifty correlation.\n\n"
        f"Verified eligible candidates:\n{json.dumps(shortlist, indent=2)}\n\n"
        'Return strict JSON only: {"ticker": "<EXACT_TICKER>", "rationale": "<concise 1-sentence reason>"}'
    )

    ai_choice, _ = _call_gemini(prompt, required_key='ticker', log_fn=log_fn)
    if ai_choice and ai_choice.get('ticker') in by_ticker:
        picked = dict(by_ticker[ai_choice['ticker']])
        picked['source'] = f"gemini:{ai_choice['_model']}"
        picked['rationale'] = ai_choice.get('rationale', 'Selected by Gemini AI advisor')
        return picked

    picked = dict(shortlist[0])
    picked['source'] = 'momentum_fallback'
    picked['rationale'] = (
        f"Top momentum/uncorrelated rank (5D {picked['ret_5d']:+.2f}%, "
        f"1M {picked['ret_1m']:+.2f}%, Nifty corr {picked['nifty_corr']:+.2f})"
    )
    return picked


def _apply_single_portfolio_decisions(portfolio_path, rotations, buy_obj, model_tag, log_fn, record_fn=None, state_path=None):
    with open(portfolio_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    p_name = data['name']
    changed = False
    exited_now = []

    for rot in (rotations or []):
        sell_t = rot['sell_ticker']
        for idx, h in enumerate(data.get('holdings', [])):
            if h['ticker'] == sell_t:
                sell_metrics = _fetch_chart_metrics(sell_t)
                sell_price = sell_metrics['price'] if sell_metrics else h['cmp']
                proceeds = round(h['qty'] * sell_price, 2)
                buy_price = rot['buy_price']
                new_qty = int(proceeds // buy_price) if buy_price > 0 else 0
                if new_qty > 0:
                    new_alloc = round(new_qty * buy_price, 2)
                    leftover = round(proceeds - new_alloc, 2)
                    data['holdings'][idx] = {
                        'ticker': rot['buy_ticker'],
                        'name': rot['buy_name'],
                        'cmp': buy_price,
                        'qty': new_qty,
                        'allocated': new_alloc,
                        'note': f"AI rotated from {sell_t} ({model_tag}): {rot['reason']}",
                    }
                    data['cash_reserve'] = round(data.get('cash_reserve', 0.0) + leftover, 2)
                    changed = True
                    exited_now.append(sell_t)
                    if log_fn:
                        log_fn(
                            f"🤖 AI ROTATION ({model_tag}): Sold {h['qty']} {sell_t} @ ₹{sell_price:.2f} -> "
                            f"Bought {new_qty} {rot['buy_ticker']} @ ₹{buy_price:.2f} | {rot['reason']}"
                        )
                    if record_fn:
                        record_fn(p_name, 'AI_ROTATE_EXIT', sell_t, h['qty'], sell_price, rot['reason'])
                        record_fn(p_name, 'AI_ROTATE_BUY', rot['buy_ticker'], new_qty, buy_price, rot['reason'])
                break

    if buy_obj and data.get('cash_reserve', 0.0) >= 8000:
        cash = data['cash_reserve']
        buy_price = buy_obj['price']
        qty = int(cash // buy_price) if buy_price > 0 else 0
        if qty > 0:
            alloc = round(qty * buy_price, 2)
            data['cash_reserve'] = round(cash - alloc, 2)
            data['holdings'].append({
                'ticker': buy_obj['ticker'],
                'name': buy_obj['name'],
                'cmp': buy_price,
                'qty': qty,
                'allocated': alloc,
                'note': f"AI entry ({model_tag}): {buy_obj['reason']}",
            })
            changed = True
            if log_fn:
                log_fn(
                    f"🤖 AI BUY ({model_tag}): Bought {qty} {buy_obj['ticker']} @ ₹{buy_price:.2f} "
                    f"(Allocated ₹{alloc:.2f}) | {buy_obj['reason']}"
                )
            if record_fn:
                record_fn(p_name, 'AI_BUY', buy_obj['ticker'], qty, buy_price, buy_obj['reason'])

    if changed:
        data['total_invested'] = round(sum(h['allocated'] for h in data['holdings']), 2)
        with open(portfolio_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2)
    if exited_now and state_path:
        record_exited_tickers(state_path, exited_now)
    return changed


def apply_ai_portfolio_decisions(p1_path, p2_path, review, log_fn=None, record_fn=None, state_path=None):
    """Apply validated Gemini market review rotations/buys across both portfolios."""
    model_tag = review.get('model', 'ai')
    if log_fn:
        log_fn(f"🧠 AI Market Review ({model_tag}): {review.get('market_view', '')}")
    p1_rots = review.get('p1_rotations') or ([review['p1_rotate']] if review.get('p1_rotate') else [])
    p2_rots = review.get('p2_rotations') or ([review['p2_rotate']] if review.get('p2_rotate') else [])
    c1 = _apply_single_portfolio_decisions(
        p1_path, p1_rots, review.get('p1_buy'), model_tag, log_fn, record_fn, state_path=state_path
    )
    c2 = _apply_single_portfolio_decisions(
        p2_path, p2_rots, review.get('p2_buy'), model_tag, log_fn, record_fn, state_path=state_path
    )
    return c1 or c2
