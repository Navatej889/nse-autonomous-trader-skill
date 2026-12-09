"""Resilient multi-tier stock news fetcher with browser fallback.

Tries Google News RSS with pacing and retry first, then falls back through
Bing News RSS, Yahoo Finance RSS (when a ticker is supplied), and finally a
windowless headless Chromium/Edge browser scrape so rate limits (HTTP 429)
never cause a ticker's news check to be silently skipped.
"""

import html
import os
import re
import ssl
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE

BROWSER_HEADERS = {
    'User-Agent': (
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
        'AppleWebKit/537.36 (KHTML, like Gecko) '
        'Chrome/131.0.0.0 Safari/537.36'
    ),
    'Accept': 'application/rss+xml, application/xml, text/xml;q=0.9, text/html;q=0.8, */*;q=0.7',
    'Accept-Language': 'en-IN,en;q=0.9',
}

CREATE_NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
MIN_GOOGLE_RSS_INTERVAL = 1.0
_last_google_rss_call = 0.0

BROWSER_CANDIDATES = [
    r'C:\Program Files\Google\Chrome\Application\chrome.exe',
    r'C:\Program Files (x86)\Google\Chrome\Application\chrome.exe',
    r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',
    r'C:\Program Files\Microsoft\Edge\Application\msedge.exe',
    'google-chrome',
    'chromium',
    'msedge',
]


def _pace_google_rss():
    global _last_google_rss_call
    elapsed = time.monotonic() - _last_google_rss_call
    if elapsed < MIN_GOOGLE_RSS_INTERVAL:
        time.sleep(MIN_GOOGLE_RSS_INTERVAL - elapsed)
    _last_google_rss_call = time.monotonic()


def _parse_rss_items(xml_text, max_items, source):
    root = ET.fromstring(xml_text)
    results = []
    for item in root.findall('.//item')[:max_items]:
        title_el = item.find('title')
        pub_el = item.find('pubDate')
        title = title_el.text.strip() if title_el is not None and title_el.text else ''
        pub = pub_el.text.strip() if pub_el is not None and pub_el.text else ''
        if title:
            results.append({'title': title, 'pubDate': pub, 'source': source})
    return results


def _fetch_rss(url, max_items, source, timeout=8, pace=False, retries=1):
    last_err = None
    for attempt in range(retries + 1):
        if pace:
            _pace_google_rss()
        try:
            req = urllib.request.Request(url, headers=BROWSER_HEADERS)
            with urllib.request.urlopen(req, context=ctx, timeout=timeout) as resp:
                body = resp.read().decode('utf-8', errors='replace')
            items = _parse_rss_items(body, max_items, source)
            if items:
                return items, None
            last_err = f'{source} returned 0 items'
        except urllib.error.HTTPError as e:
            last_err = f'{source}: HTTP {e.code}'
            if e.code in (429, 503) and attempt < retries:
                time.sleep(2.0 * (attempt + 1))
                continue
            break
        except Exception as e:
            last_err = f'{source}: {e}'
            break
    return [], last_err


def _find_browser_executable():
    for candidate in BROWSER_CANDIDATES:
        if os.path.isabs(candidate):
            if os.path.exists(candidate):
                return candidate
        else:
            for path_dir in os.environ.get('PATH', '').split(os.pathsep):
                full = os.path.join(path_dir, candidate)
                if os.path.exists(full):
                    return full
    return None


def _clean_titles(raw_matches, max_items, source):
    seen = set()
    items = []
    for raw in raw_matches:
        title = html.unescape(re.sub(r'<[^>]+>', '', raw)).strip()
        if title and title not in seen:
            seen.add(title)
            items.append({'title': title, 'pubDate': '', 'source': source})
        if len(items) >= max_items:
            break
    return items


def _extract_bing_titles(dom, max_items):
    matches = re.findall(r'<a[^>]*class="title"[^>]*>(.*?)</a>', dom, flags=re.S | re.I)
    if not matches:
        matches = re.findall(r'class="news-card[^"]*"[^>]*>.*?<a[^>]*>(.*?)</a>', dom, flags=re.S | re.I)
    return _clean_titles(matches, max_items, 'bing_browser')


def _extract_google_titles(dom, max_items):
    matches = re.findall(r'<a[^>]*class="JtKRv"[^>]*>(.*?)</a>', dom, flags=re.S | re.I)
    if not matches:
        matches = re.findall(r'<article[^>]*>.*?<a[^>]*>([^<]{20,})</a>', dom, flags=re.S | re.I)
    return _clean_titles(matches, max_items, 'google_browser')


def _fetch_via_browser(query, max_items):
    exe = _find_browser_executable()
    if not exe:
        return [], 'headless_browser: no Chrome/Edge executable found'

    targets = [
        (
            f'https://www.bing.com/news/search?q={urllib.parse.quote(query)}&cc=IN&setlang=en-IN',
            _extract_bing_titles,
        ),
        (
            f'https://news.google.com/search?q={urllib.parse.quote(query)}&hl=en-IN&gl=IN&ceid=IN:en',
            _extract_google_titles,
        ),
    ]
    errors = []
    for url, parser in targets:
        try:
            proc = subprocess.run(
                [exe, '--headless=new', '--disable-gpu', '--log-level=3', '--dump-dom', url],
                capture_output=True,
                text=True,
                encoding='utf-8',
                errors='replace',
                timeout=20,
                creationflags=CREATE_NO_WINDOW,
            )
            if proc.returncode == 0 and proc.stdout:
                items = parser(proc.stdout, max_items)
                if items:
                    return items, None
                errors.append(f'{os.path.basename(exe)} parsed 0 titles from {url}')
            else:
                errors.append(f'{os.path.basename(exe)} exited {proc.returncode}')
        except Exception as e:
            errors.append(f'{os.path.basename(exe)}: {e}')
    return [], '; '.join(errors)


def fetch_stock_headlines(query, ticker=None, max_items=3, log_fn=None):
    """Fetch news headlines using RSS tiers followed by a headless browser fallback.

    Returns (items, source, error_summary).
    """
    errors = []

    google_url = (
        f'https://news.google.com/rss/search?q={urllib.parse.quote(query)}'
        '&hl=en-IN&gl=IN&ceid=IN:en'
    )
    items, err = _fetch_rss(google_url, max_items, 'google_rss', pace=True, retries=1)
    if items:
        return items, 'google_rss', None
    errors.append(err)

    bing_url = (
        f'https://www.bing.com/news/search?q={urllib.parse.quote(query)}'
        '&format=rss&cc=IN&setlang=en-IN'
    )
    items, err = _fetch_rss(bing_url, max_items, 'bing_rss', pace=False, retries=0)
    if items:
        if log_fn:
            log_fn(f'Notice: Google News RSS failed for "{query}" ({errors[-1]}); used Bing News RSS fallback.')
        return items, 'bing_rss', None
    errors.append(err)

    if ticker:
        yahoo_url = (
            f'https://feeds.finance.yahoo.com/rss/2.0/headline?s={urllib.parse.quote(ticker)}'
            '&region=IN&lang=en-IN'
        )
        items, err = _fetch_rss(yahoo_url, max_items, 'yahoo_rss', pace=False, retries=0)
        if items:
            if log_fn:
                log_fn(f'Notice: Used Yahoo Finance RSS fallback for {ticker} ({"; ".join(errors)}).')
            return items, 'yahoo_rss', None
        errors.append(err)

    items, err = _fetch_via_browser(query, max_items)
    if items:
        if log_fn:
            log_fn(f'Notice: RSS feeds failed for "{query}"; used headless browser fallback.')
        return items, items[0]['source'], None
    errors.append(err)

    summary = ' | '.join(e for e in errors if e)
    if log_fn:
        log_fn(f'Warning: All news sources failed for "{query}": {summary}')
    return [], None, summary
