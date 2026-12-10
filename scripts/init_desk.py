"""Initialize a clean Autonomous NSE Trading Desk with zero personal stocks."""

import argparse
import json
import os
import shutil

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
RESOURCES_DIR = os.path.abspath(os.path.join(SCRIPT_DIR, '..', 'resources'))

TRADER_PY_FILES = [
    'news_fetcher.py',
    'ai_advisor.py',
    'market_sentinel.py',
    'autopilot.py',
    'portfolio_tracker.py',
    'news_monitor.py',
    'dashboard.py',
    'swap_stock.py',
    'github_watchdog.py',
]


def _write_json(path, obj, force=False):
    if os.path.exists(path) and not force:
        print(f"Skipping existing file: {path}")
        return
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(obj, f, indent=2)
        f.write('\n')


def _copy_if_needed(src, dst, force=False):
    if os.path.exists(dst) and not force:
        print(f"Skipping existing file: {dst}")
        return
    shutil.copyfile(src, dst)


def init_desk(target_dir, capital=100000.0, github_actions=False, force=False):
    target_dir = os.path.abspath(target_dir)
    trader_dir = os.path.join(target_dir, 'trader')
    os.makedirs(trader_dir, exist_ok=True)

    for filename in TRADER_PY_FILES:
        shutil.copyfile(
            os.path.join(RESOURCES_DIR, filename),
            os.path.join(trader_dir, filename),
        )

    half_cap = round(capital / 2.0, 2)

    with open(os.path.join(RESOURCES_DIR, 'config.json'), 'r', encoding='utf-8') as f:
        cfg = json.load(f)
    cfg['budget'] = capital
    _write_json(os.path.join(trader_dir, 'config.json'), cfg, force=force)

    for fname in ('portfolio_penny.json', 'portfolio_high_value.json'):
        with open(os.path.join(RESOURCES_DIR, fname), 'r', encoding='utf-8') as f:
            pdata = json.load(f)
        pdata['capital_allocated'] = half_cap
        pdata['holdings'] = []
        pdata['total_invested'] = 0.0
        pdata['cash_reserve'] = half_cap
        _write_json(os.path.join(trader_dir, fname), pdata, force=force)

    _write_json(os.path.join(trader_dir, 'session_trades.json'), [], force=force)
    for log_name in ('autonomous_actions.log', 'autopilot.log'):
        log_path = os.path.join(trader_dir, log_name)
        if not os.path.exists(log_path) or force:
            with open(log_path, 'w', encoding='utf-8') as f:
                f.write('')

    _copy_if_needed(
        os.path.join(RESOURCES_DIR, 'README_TEMPLATE.md'),
        os.path.join(target_dir, 'README.md'),
        force=force,
    )
    _copy_if_needed(
        os.path.join(RESOURCES_DIR, 'GEMINI_TEMPLATE.md'),
        os.path.join(target_dir, 'GEMINI.md'),
        force=force,
    )

    gitignore_path = os.path.join(target_dir, '.gitignore')
    if not os.path.exists(gitignore_path) or force:
        with open(gitignore_path, 'w', encoding='utf-8') as f:
            f.write('__pycache__/\n*.pyc\n.DS_Store\ntrader/watchdog.log\n')

    if github_actions:
        wf_dir = os.path.join(target_dir, '.github', 'workflows')
        os.makedirs(wf_dir, exist_ok=True)
        _copy_if_needed(
            os.path.join(RESOURCES_DIR, 'workflow_template.yml'),
            os.path.join(wf_dir, 'autonomous-trader.yml'),
            force=force,
        )

    print(f"✅ Clean NSE Autonomous Trading Desk initialized in: {target_dir}")
    print(f"   Starting capital: ₹{capital:,.2f} (₹{half_cap:,.2f} per portfolio, 0 holdings)")


def main():
    parser = argparse.ArgumentParser(description='Initialize a clean NSE Autonomous Trading Desk.')
    parser.add_argument('--target', default='.', help='Target workspace directory (default: current directory)')
    parser.add_argument('--capital', type=float, default=100000.0, help='Total virtual capital in INR (default: 100000)')
    parser.add_argument('--github-actions', action='store_true', help='Also create .github/workflows/autonomous-trader.yml')
    parser.add_argument('--force', action='store_true', help='Overwrite existing portfolio/config files')
    args = parser.parse_args()
    init_desk(args.target, capital=args.capital, github_actions=args.github_actions, force=args.force)


if __name__ == '__main__':
    main()
