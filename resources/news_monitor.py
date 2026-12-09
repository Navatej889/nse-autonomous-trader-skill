import os
import json
import sys

if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

from news_fetcher import fetch_stock_headlines

NEGATIVE_KEYWORDS = [
    'crash', 'crashes', 'slump', 'slumps', 'plunge', 'plunges', 'declines',
    'net loss', 'losses widen', 'disappoint', 'disappoints', 'disappointing',
    'slash', 'slashes', 'reject', 'rejects', 'rejection', 'penalty', 'fraud',
    'probe', 'raid', 'investigation', 'scam', 'default', 'downgrade', 'downgrades',
    'selloff', 'down to', '52-week low', 'fir'
]

POSITIVE_KEYWORDS = [
    'surge', 'surges', 'jump', 'jumps', 'rally', 'rallies', 'growth', 'gains',
    'profit jumps', 'beats', 'beat', 'bullish', 'record high', '52-week high',
    'target raised', 'upgrade', 'upgrades', 'strong q2', 'strong q3', 'deal',
    'order win', 'multibagger', 'expansion'
]


def analyze_sentiment(title):
    t_lower = title.lower()
    neg_score = sum(1 for w in NEGATIVE_KEYWORDS if w in t_lower)
    pos_score = sum(1 for w in POSITIVE_KEYWORDS if w in t_lower)

    if neg_score > pos_score:
        return 'NEGATIVE', neg_score
    elif pos_score > neg_score:
        return 'POSITIVE', pos_score
    return 'NEUTRAL', 0


def fetch_stock_news(query, max_items=3, ticker=None):
    items, _, err = fetch_stock_headlines(query, ticker=ticker, max_items=max_items)
    if err:
        return [{'title': f'Error fetching news: {err}', 'pubDate': '', 'sentiment': 'NEUTRAL', 'score': 0}]
    news_list = []
    for item in items:
        sentiment, score = analyze_sentiment(item['title'])
        news_list.append({
            'title': item['title'],
            'pubDate': item['pubDate'],
            'sentiment': sentiment,
            'score': score
        })
    return news_list


def check_portfolio_news(portfolio_file):
    with open(portfolio_file, 'r', encoding='utf-8') as f:
        data = json.load(f)

    print(f"\n{'='*75}")
    print(f"  NEWS & SENTIMENT MONITOR: {data['name']}")
    print(f"{'='*75}")

    alerts = []
    if not data.get('holdings'):
        print("\n  (No active holdings configured yet)")
        return alerts

    for h in data['holdings']:
        ticker = h['ticker'].replace('.NS', '')
        query = f"{h['name']} stock India"
        news = fetch_stock_news(query, max_items=2, ticker=h['ticker'])

        neg_count = sum(1 for n in news if n['sentiment'] == 'NEGATIVE')
        pos_count = sum(1 for n in news if n['sentiment'] == 'POSITIVE')

        status_tag = "NEUTRAL"
        if neg_count > 0:
            status_tag = "⚠️ BAD NEWS / ALERT"
            alerts.append({'ticker': ticker, 'name': h['name'], 'reason': news[0]['title']})
        elif pos_count > 0:
            status_tag = "✅ POSITIVE"

        print(f"\n▶ [{ticker}] {h['name']} | Status: {status_tag}")
        for n in news:
            badge = "[-]" if n['sentiment'] == 'NEGATIVE' else ("[+]" if n['sentiment'] == 'POSITIVE' else "[ ]")
            print(f"   {badge} {n['title']}")

    return alerts


def main():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    print("Fetching pre-market news and sentiment for your active portfolios...")
    alerts_p1 = check_portfolio_news(os.path.join(base_dir, 'portfolio_penny.json'))
    alerts_p2 = check_portfolio_news(os.path.join(base_dir, 'portfolio_high_value.json'))

    print("\n" + "=" * 75)
    print("                    DAILY ACTIONABLE BRIEFING")
    print("=" * 75)
    if alerts_p1 or alerts_p2:
        print("⚠️ ACTION REQUIRED: Negative news detected in the following counters:")
        for a in alerts_p1:
            print(f"  - [Portfolio 1] {a['name']} ({a['ticker']}): {a['reason']}")
        for a in alerts_p2:
            print(f"  - [Portfolio 2] {a['name']} ({a['ticker']}): {a['reason']}")
    else:
        print("✅ No critical negative news detected across watched holdings.")
    print("=" * 75 + "\n")


if __name__ == '__main__':
    main()
