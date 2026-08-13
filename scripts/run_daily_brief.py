import argparse
import json
import os
import subprocess
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path


SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent


def parse_date(value):
    if value:
        return datetime.strptime(value, "%Y-%m-%d").date()
    return date.today()


def date_window_for(brief_date, allow_weekend=False):
    weekday = brief_date.weekday()
    if weekday == 0:
        return [brief_date - timedelta(days=2), brief_date - timedelta(days=1), brief_date]
    if 1 <= weekday <= 4:
        return [brief_date - timedelta(days=1), brief_date]
    if not allow_weekend:
        raise SystemExit("Weekend brief date requires --allow-weekend; confirm the intended date window first.")
    return [brief_date - timedelta(days=1), brief_date]


def chinese_date_terms(window):
    parts = [f"{day.year}年{day.month}月{day.day}日" for day in reversed(window)]
    return " OR ".join(parts)


def run_step(label, command, dry_run=False, timeout=None):
    print(f"== {label} ==")
    print(" ".join(str(part) for part in command))
    started = time.time()
    if dry_run:
        return {"label": label, "seconds": 0, "returncode": 0, "dry_run": True}
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    try:
        result = subprocess.run(
            [str(part) for part in command],
            text=True,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        elapsed = round(time.time() - started, 2)
        if exc.stdout:
            print(str(exc.stdout).rstrip())
        if exc.stderr:
            print(str(exc.stderr).rstrip(), file=sys.stderr)
        raise SystemExit(f"{label} timed out after {elapsed}s")
    elapsed = round(time.time() - started, 2)
    if result.stdout:
        print(result.stdout.rstrip())
    if result.stderr:
        print(result.stderr.rstrip(), file=sys.stderr)
    if result.returncode:
        raise SystemExit(f"{label} failed with exit code {result.returncode}")
    return {"label": label, "seconds": elapsed, "returncode": result.returncode}


def run_optional_step(label, command, dry_run=False, timeout=None):
    try:
        return run_step(label, command, dry_run=dry_run, timeout=timeout)
    except SystemExit as exc:
        print(f"WARNING: optional step failed: {exc}", file=sys.stderr)
        return {"label": label, "seconds": None, "returncode": 1, "optional_failed": True}


def default_path(path, fallback):
    return Path(path).resolve() if path else fallback.resolve()


def write_empty_rsshub_health(path, routes_path, reason):
    output = {
        "notes": "RSSHub health check skipped or failed; non-blocking for daily brief discovery.",
        "routes_source": str(routes_path),
        "routes": [],
        "error": reason,
    }
    Path(path).write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")


def write_empty_feed_sources(path, health_path, reason):
    output = {
        "notes": "Empty RSSHub feed list generated after non-blocking RSSHub failure.",
        "health_source": str(health_path),
        "feeds": [],
        "error": reason,
    }
    Path(path).write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")


def write_empty_candidates(path, brief_date, window, reason):
    output = {
        "brief_date": brief_date,
        "date_window": window,
        "raw_candidates": [],
        "fetch_errors": [{"feed": "rsshub_live", "url": "", "error": reason}],
        "dropped": {},
    }
    Path(path).write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description="Run the fast daily news-brief discovery workflow.")
    parser.add_argument("--date", help="Brief date in YYYY-MM-DD. Defaults to today.")
    parser.add_argument("--out-dir", default=".")
    parser.add_argument("--allow-weekend", action="store_true")
    parser.add_argument("--feeds-json", help="RSS feed config. Defaults to references/default_rss_feeds.json.")
    parser.add_argument("--rsshub-routes", help="RSSHub route config. Defaults to references/rsshub_routes.json.")
    parser.add_argument("--ai-targets", help="AI target source config. Defaults to references/ai_target_sources_expanded.json.")
    parser.add_argument("--wechat-sources", help="WeChat account config. Defaults to references/wechat_public_accounts.json.")
    parser.add_argument("--wechat-routes", help="WeChat resolution routes. Defaults to references/wechat_source_routes.json.")
    parser.add_argument("--rss-timeout", type=float, default=10.0)
    parser.add_argument("--rsshub-timeout", type=float, default=5.0)
    parser.add_argument("--rsshub-step-timeout", type=float, default=90.0, help="Wall-clock timeout for each optional RSSHub step.")
    parser.add_argument("--max-per-source", type=int, default=25)
    parser.add_argument("--low-weight-max-per-source", type=int, default=12)
    parser.add_argument("--max-extract", type=int, default=80)
    parser.add_argument("--extract-text", action="store_true")
    parser.add_argument("--score-top", type=int, default=80)
    parser.add_argument("--max-score-per-source", type=int, help="Cap each source in scored top candidates.")
    parser.add_argument("--rsshub-cache", help="RSSHub health cache path. Defaults to OUT_DIR/rsshub_health_cache.json.")
    parser.add_argument("--cache-ttl-hours", type=float, default=24.0)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    brief_date = parse_date(args.date)
    window_dates = date_window_for(brief_date, allow_weekend=args.allow_weekend)
    window = [day.isoformat() for day in window_dates]
    date_terms = chinese_date_terms(window_dates)
    date_slug = brief_date.isoformat()
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    feeds_json = default_path(args.feeds_json, SKILL_ROOT / "references" / "default_rss_feeds.json")
    rsshub_routes = default_path(args.rsshub_routes, SKILL_ROOT / "references" / "rsshub_routes.json")
    ai_targets = default_path(args.ai_targets, SKILL_ROOT / "references" / "ai_target_sources_expanded.json")
    wechat_sources = default_path(args.wechat_sources, SKILL_ROOT / "references" / "wechat_public_accounts.json")
    wechat_routes = default_path(args.wechat_routes, SKILL_ROOT / "references" / "wechat_source_routes.json")
    rsshub_cache = default_path(args.rsshub_cache, out_dir / "rsshub_health_cache.json")

    artifacts = {
        "rss_raw": out_dir / f"rss_raw_candidates_{date_slug}.json",
        "rsshub_core_feeds": out_dir / f"rsshub_core_feeds_{date_slug}.json",
        "rsshub_health": out_dir / f"rsshub_health_{date_slug}_core.json",
        "rsshub_live_feeds": out_dir / f"rsshub_live_feeds_{date_slug}.json",
        "rsshub_live_candidates": out_dir / f"rsshub_live_candidates_{date_slug}.json",
        "ai_tasks": out_dir / f"ai_search_tasks_{date_slug}.json",
        "wechat_tasks": out_dir / f"wechat_search_tasks_{date_slug}.json",
        "scored": out_dir / f"scored_candidates_{date_slug}.json",
        "followup_tasks": out_dir / f"followup_search_tasks_{date_slug}.json",
        "manifest": out_dir / f"daily_run_manifest_{date_slug}.json",
    }

    steps = []
    py = sys.executable

    steps.append(run_step("generate_ai_tasks", [py, SCRIPT_DIR / "generate_ai_search_tasks.py", ai_targets, "--date-terms", date_terms, "--out", artifacts["ai_tasks"]], args.dry_run))
    steps.append(run_step("generate_wechat_tasks", [py, SCRIPT_DIR / "generate_wechat_search_tasks.py", wechat_sources, "--routes-json", wechat_routes, "--date-terms", date_terms, "--levels", "A,B", "--out", artifacts["wechat_tasks"]], args.dry_run))
    steps.append(run_step("generate_rsshub_core_feeds", [py, SCRIPT_DIR / "generate_rsshub_feeds.py", rsshub_routes, "--tier", "core_daily", "--out", artifacts["rsshub_core_feeds"]], args.dry_run))

    collect_cmd = [py, SCRIPT_DIR / "collect_rss_candidates.py", feeds_json, "--brief-date", date_slug, "--window", *window, "--out", artifacts["rss_raw"], "--timeout", str(args.rss_timeout), "--max-per-source", str(args.max_per_source), "--low-weight-max-per-source", str(args.low_weight_max_per_source)]
    if args.extract_text:
        collect_cmd.extend(["--extract-text", "--max-extract", str(args.max_extract)])
    steps.append(run_step("collect_default_rss", collect_cmd, args.dry_run))

    rsshub_health_step = run_optional_step("check_rsshub_routes", [py, SCRIPT_DIR / "check_rsshub_routes.py", rsshub_routes, "--tier", "core_daily", "--timeout", str(args.rsshub_timeout), "--cache", rsshub_cache, "--cache-ttl-hours", str(args.cache_ttl_hours), "--out", artifacts["rsshub_health"]], args.dry_run, timeout=args.rsshub_step_timeout)
    steps.append(rsshub_health_step)
    if rsshub_health_step.get("optional_failed") and not args.dry_run:
        write_empty_rsshub_health(artifacts["rsshub_health"], rsshub_routes, "check_rsshub_routes failed")

    live_feeds_step = run_optional_step("generate_live_rsshub_feeds", [py, SCRIPT_DIR / "generate_live_rsshub_feeds.py", artifacts["rsshub_health"], "--out", artifacts["rsshub_live_feeds"]], args.dry_run, timeout=args.rsshub_step_timeout)
    steps.append(live_feeds_step)
    if live_feeds_step.get("optional_failed") and not args.dry_run:
        write_empty_feed_sources(artifacts["rsshub_live_feeds"], artifacts["rsshub_health"], "generate_live_rsshub_feeds failed")

    rsshub_collect_cmd = [py, SCRIPT_DIR / "collect_rss_candidates.py", artifacts["rsshub_live_feeds"], "--brief-date", date_slug, "--window", *window, "--out", artifacts["rsshub_live_candidates"], "--timeout", str(args.rss_timeout), "--max-per-source", str(args.max_per_source), "--low-weight-max-per-source", str(args.low_weight_max_per_source)]
    if args.extract_text:
        rsshub_collect_cmd.extend(["--extract-text", "--max-extract", str(args.max_extract)])
    rsshub_collect_step = run_optional_step("collect_live_rsshub", rsshub_collect_cmd, args.dry_run, timeout=args.rsshub_step_timeout)
    steps.append(rsshub_collect_step)
    if rsshub_collect_step.get("optional_failed") and not args.dry_run:
        write_empty_candidates(artifacts["rsshub_live_candidates"], date_slug, window, "collect_live_rsshub failed")

    steps.append(run_step("summarize_candidates", [py, SCRIPT_DIR / "summarize_candidates.py", artifacts["rss_raw"], artifacts["rsshub_live_candidates"], "--window", *window], args.dry_run))
    score_cmd = [py, SCRIPT_DIR / "score_candidates.py", artifacts["rss_raw"], artifacts["rsshub_live_candidates"], "--brief-date", date_slug, "--window", *window, "--top", str(args.score_top), "--out", artifacts["scored"]]
    if args.max_score_per_source:
        score_cmd.extend(["--max-top-per-source", str(args.max_score_per_source)])
    steps.append(run_step("score_candidates", score_cmd, args.dry_run))
    steps.append(run_step("generate_followup_search_tasks", [py, SCRIPT_DIR / "generate_followup_search_tasks.py", artifacts["scored"], "--out", artifacts["followup_tasks"]], args.dry_run))

    manifest = {
        "brief_date": date_slug,
        "date_window": window,
        "date_terms": date_terms,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "dry_run": args.dry_run,
        "artifacts": {key: str(value) for key, value in artifacts.items()},
        "rsshub_cache": str(rsshub_cache),
        "steps": steps,
    }
    if not args.dry_run:
        artifacts["manifest"].write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    print("== daily_run_summary ==")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
