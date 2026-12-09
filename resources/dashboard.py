import os
import sys
import datetime

if sys.stdout and hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')


def main():
    now = datetime.datetime.now()
    print("=" * 75)
    print("             INDIAN MARKET TRADING DESK (AI AUTOMATION)")
    print(f"                     {now.strftime('%A, %d %B %Y - %I:%M %p')}")
    print("=" * 75)

    base_dir = os.path.dirname(os.path.abspath(__file__))
    print("\n[STEP 1/2] RUNNING MORNING NEWS & SENTIMENT AUDIT...")
    os.system(f'"{sys.executable}" "{os.path.join(base_dir, "news_monitor.py")}"')

    print("\n[STEP 2/2] EVALUATING PORTFOLIO PERFORMANCE & POSITIONS...")
    os.system(f'"{sys.executable}" "{os.path.join(base_dir, "portfolio_tracker.py")}"')


if __name__ == '__main__':
    main()
