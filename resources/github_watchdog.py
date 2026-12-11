"""Silent Windows/local watchdog for GitHub Actions NSE Autonomous Trader.

Checks recent runs of autonomous-trader.yml via GitHub CLI (`gh`) using
CREATE_NO_WINDOW so no console windows appear. If GitHub's native cron
skipped a scheduled window, triggers workflow_dispatch automatically.
"""

import datetime
import json
import os
import subprocess
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_DIR = os.path.abspath(os.path.join(BASE_DIR, '..'))
LOG_FILE = os.path.join(BASE_DIR, 'watchdog.log')

IST_TZ = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
CREATE_NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)

WORKFLOW_FILE = 'autonomous-trader.yml'


def _find_exe(name, extra_paths=()):
    import shutil
    found = shutil.which(name)
    if found:
        return found
    for path in extra_paths:
        if os.path.exists(path):
            return path
    return name


GH_EXE = _find_exe('gh', (
    r'C:\Program Files\GitHub CLI\gh.exe',
    r'C:\Program Files (x86)\GitHub CLI\gh.exe',
))
GIT_EXE = _find_exe('git', (
    r'C:\Program Files\Git\cmd\git.exe',
    os.path.expandvars(r'%LOCALAPPDATA%\Microsoft\WinGet\Packages\Git.MinGit_Microsoft.Winget.Source_8wekyb3d8bbwe\cmd\git.exe'),
))


def log(msg):
    ts = datetime.datetime.now(IST_TZ).strftime('%Y-%m-%d %H:%M:%S IST')
    line = f'[{ts}] {msg}'
    if sys.stdout:
        try:
            print(line)
        except Exception:
            pass
    with open(LOG_FILE, 'a', encoding='utf-8') as f:
        f.write(line + '\n')


def _run_silent(args, timeout=30):
    env = os.environ.copy()
    git_dir = os.path.dirname(GIT_EXE)
    if os.path.isdir(git_dir):
        env['PATH'] = git_dir + os.pathsep + env.get('PATH', '')
    return subprocess.run(
        args,
        cwd=REPO_DIR,
        capture_output=True,
        text=True,
        encoding='utf-8',
        errors='replace',
        timeout=timeout,
        env=env,
        creationflags=CREATE_NO_WINDOW,
    )


def _detect_repo_and_branch():
    import re
    repo_slug = os.environ.get('NSE_GITHUB_REPO', '').strip()
    if not repo_slug:
        proc = _run_silent([GIT_EXE, 'remote', 'get-url', 'origin'], timeout=10)
        url = (proc.stdout or '').strip()
        m = re.search(r'github\.com[:/]([^/]+/[^/.]+?)(?:\.git)?$', url)
        if m:
            repo_slug = m.group(1)
    branch_proc = _run_silent([GIT_EXE, 'rev-parse', '--abbrev-ref', 'HEAD'], timeout=10)
    branch = (branch_proc.stdout or '').strip() or 'main'
    if branch == 'HEAD':
        branch = 'main'
    return repo_slug, branch


def _get_recent_runs(repo_slug):
    proc = _run_silent([
        GH_EXE, 'run', 'list',
        '--repo', repo_slug,
        '--workflow', WORKFLOW_FILE,
        '--limit', '25',
        '--json', 'databaseId,status,conclusion,event,createdAt',
    ])
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or proc.stdout.strip() or f'gh exit {proc.returncode}')
    return json.loads(proc.stdout or '[]')


def _parse_iso_utc(ts_str):
    return datetime.datetime.fromisoformat(ts_str.replace('Z', '+00:00')).astimezone(IST_TZ)


def _trigger_mode(repo_slug, branch, mode, reason):
    proc = _run_silent([
        GH_EXE, 'workflow', 'run', WORKFLOW_FILE,
        '--repo', repo_slug,
        '--ref', branch,
        '-f', f'mode={mode}',
    ])
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or proc.stdout.strip() or f'dispatch exit {proc.returncode}')
    log(f'TRIGGERED mode={mode} ({reason}) -> {proc.stdout.strip() or "ok"}')


def _sync_local_repo(branch):
    proc = _run_silent([GIT_EXE, 'pull', '--ff-only', 'origin', branch], timeout=30)
    if proc.returncode == 0 and proc.stdout.strip() and 'Already up to date.' not in proc.stdout:
        log(f'SYNCED local repo: {proc.stdout.strip().splitlines()[-1]}')


def main():
    mode_arg = sys.argv[1] if len(sys.argv) > 1 else 'auto'
    force = '--force' in sys.argv
    now = datetime.datetime.now(IST_TZ)

    repo_slug, branch = _detect_repo_and_branch()
    if not repo_slug:
        log('ERROR: Could not detect GitHub repo from git origin (set NSE_GITHUB_REPO=owner/repo).')
        sys.exit(1)

    try:
        runs = _get_recent_runs(repo_slug)
    except Exception as e:
        log(f'ERROR querying GitHub Actions ({repo_slug}): {e}')
        sys.exit(1)

    latest = runs[0] if runs else None
    latest_age_min = None
    latest_dt = None
    if latest and latest.get('createdAt'):
        latest_dt = _parse_iso_utc(latest['createdAt'])
        latest_age_min = (now - latest_dt).total_seconds() / 60.0

    # Sync local repo whenever a recent completed cloud run exists
    if latest and latest.get('status') == 'completed':
        _sync_local_repo(branch)

    if mode_arg == 'check':
        if latest:
            log(
                f"CHECK OK: latest run {latest['databaseId']} ({latest['event']}, "
                f"{latest['status']}/{latest.get('conclusion')}) at {latest_dt.strftime('%Y-%m-%d %H:%M IST')} "
                f"({latest_age_min:.1f} min ago)"
            )
        else:
            log('CHECK OK: no workflow runs found yet.')
        return

    if now.weekday() >= 5:
        log('SKIP: weekend (NSE closed).')
        return

    hm = now.hour * 60 + now.minute
    today = now.date()
    ran_today_in_window = False

    if mode_arg == 'audit' or (mode_arg == 'auto' and 350 <= hm <= 540):  # 05:50 - 09:00 IST
        for r in runs:
            dt = _parse_iso_utc(r['createdAt'])
            if dt.date() == today and dt.hour < 9:
                ran_today_in_window = True
                break
        if not force and ran_today_in_window:
            log(f"OK: pre-market run already occurred today ({latest['databaseId']}).")
        else:
            _trigger_mode(repo_slug, branch, 'audit', 'manual demo run' if force else 'no pre-market GitHub run seen today')
        return

    if mode_arg == 'report' or (mode_arg == 'auto' and 960 <= hm <= 1005):  # 16:00 - 16:45 IST
        for r in runs:
            dt = _parse_iso_utc(r['createdAt'])
            if dt.date() == today and (dt.hour * 60 + dt.minute) >= 955:
                ran_today_in_window = True
                break
        if not force and ran_today_in_window:
            log(f"OK: closing report run already occurred today ({latest['databaseId']}).")
        else:
            _trigger_mode(repo_slug, branch, 'report', 'manual demo run' if force else 'no post-close GitHub run seen today')
        return

    if mode_arg == 'sentinel' or (mode_arg == 'auto' and 545 <= hm <= 940):  # 09:05 - 15:40 IST
        if not force and latest and (latest.get('status') in ('queued', 'in_progress') or (latest_age_min is not None and latest_age_min < 12.0)):
            log(
                f"OK: GitHub run {latest['databaseId']} active/recent "
                f"({latest['status']}, {latest_age_min:.1f} min ago)."
            )
        else:
            age_desc = f'{latest_age_min:.1f}m ago' if latest_age_min is not None else 'never'
            reason = 'manual demo run' if force else f'no GitHub run in last 12m (last: {age_desc})'
            _trigger_mode(repo_slug, branch, 'sentinel', reason)
        return

    log(f'IDLE: outside NSE check windows ({now.strftime("%H:%M IST")}).')


if __name__ == '__main__':
    main()
