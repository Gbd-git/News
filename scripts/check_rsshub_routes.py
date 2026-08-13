import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.dont_write_bytecode = True

from rsshub_utils import include_route, load_json, normalize_instance, route_fields, route_url, inferred_tiers

UA = "Mozilla/5.0 (compatible; CodexNewsBrief RSSHubHealth/1.0)"


def should_include(item, args):
    return include_route(
        item,
        include_disabled=args.include_disabled,
        priorities=args.priority,
        tiers=args.tier,
        fields=args.field,
    )


def classify_error(exc):
    if isinstance(exc, urllib.error.HTTPError):
        return f"http_{exc.code}"
    if isinstance(exc, urllib.error.URLError):
        return "url_error"
    if isinstance(exc, TimeoutError):
        return "timeout"
    return exc.__class__.__name__


def probe(url, timeout):
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": UA,
            "Accept": "application/rss+xml, application/xml, text/xml, */*",
        },
    )
    started = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read(512)
            elapsed_ms = int((time.time() - started) * 1000)
            body_lower = body.lower()
            looks_like_feed = b"<rss" in body_lower or b"<feed" in body_lower or b"<rdf" in body_lower
            return {
                "status": "ok" if looks_like_feed else "non_feed",
                "http_status": getattr(resp, "status", ""),
                "elapsed_ms": elapsed_ms,
                "sample": body[:120].decode("utf-8", errors="replace"),
            }
    except Exception as exc:
        elapsed_ms = int((time.time() - started) * 1000)
        return {
            "status": classify_error(exc),
            "elapsed_ms": elapsed_ms,
            "error": repr(exc),
        }


def build_instances(config, args):
    instances = []
    if args.instance:
        instances.extend(args.instance)
    else:
        if config.get("default_instance"):
            instances.append(config["default_instance"])
        instances.extend(config.get("fallback_instances", []))
    seen = set()
    out = []
    for instance in instances:
        clean = instance.rstrip("/")
        if clean not in seen:
            seen.add(clean)
            out.append(clean)
    return out


def load_cache(path):
    if not path:
        return {"entries": {}}
    cache_path = Path(path)
    if not cache_path.exists():
        return {"entries": {}}
    try:
        data = json.loads(cache_path.read_text(encoding="utf-8"))
    except Exception:
        return {"entries": {}}
    if not isinstance(data, dict):
        return {"entries": {}}
    data.setdefault("entries", {})
    return data


def save_cache(path, cache):
    if not path:
        return
    cache_path = Path(path)
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")


def cache_key(instance, route):
    return instance.rstrip("/") + "|" + route


def get_cached_probe(cache, key, ttl_seconds):
    entry = cache.get("entries", {}).get(key)
    if not entry:
        return None
    checked_at = entry.get("checked_at_epoch", 0)
    if time.time() - checked_at > ttl_seconds:
        return None
    result = dict(entry.get("result", {}))
    result["cached"] = True
    return result


def put_cached_probe(cache, key, result):
    cache.setdefault("entries", {})[key] = {
        "checked_at_epoch": time.time(),
        "result": result,
    }


def main():
    parser = argparse.ArgumentParser(description="Probe RSSHub routes across public/self-hosted instances.")
    parser.add_argument("routes_json")
    parser.add_argument("--instance", action="append", help="RSSHub instance base URL. Can be repeated.")
    parser.add_argument("--include-disabled", action="store_true")
    parser.add_argument("--priority", action="append")
    parser.add_argument("--tier", action="append")
    parser.add_argument("--field", action="append")
    parser.add_argument("--max-routes", type=int)
    parser.add_argument("--timeout", type=float, default=12.0)
    parser.add_argument("--cache", help="Optional RSSHub health cache JSON. Reuses route/instance results within TTL.")
    parser.add_argument("--cache-ttl-hours", type=float, default=12.0)
    parser.add_argument("--no-cache", action="store_true")
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    config = load_json(args.routes_json)
    instances = build_instances(config, args)
    routes = [item for item in config.get("routes", []) if should_include(item, args)]
    if args.max_routes:
        routes = routes[: args.max_routes]

    cache = load_cache(args.cache) if args.cache and not args.no_cache else {"entries": {}}
    ttl_seconds = args.cache_ttl_hours * 3600
    results = []
    for item in routes:
        attempts = []
        best_url = ""
        best_instance = ""
        best_status = "failed"
        for instance in instances:
            url = route_url(instance, item["route"])
            key = cache_key(instance, item["route"])
            result = get_cached_probe(cache, key, ttl_seconds) if not args.no_cache else None
            if result is None:
                result = probe(url, args.timeout)
                put_cached_probe(cache, key, result)
            result["instance"] = instance
            result["url"] = url
            attempts.append(result)
            if result["status"] == "ok":
                best_url = url
                best_instance = instance
                best_status = "ok"
                break
            if result["status"] == "non_feed" and best_status == "failed":
                best_status = "non_feed"
                best_url = url
                best_instance = instance
        results.append(
            {
                "name": item["name"],
                "route": item["route"],
                "sections": item.get("sections", []),
                "fields": sorted(route_fields(item)),
                "tiers": sorted(inferred_tiers(item)),
                "priority": item.get("priority", ""),
                "source_type": item.get("source_type", ""),
                "status": best_status,
                "best_instance": best_instance,
                "best_url": best_url,
                "attempts": attempts,
            }
        )

    output = {
        "notes": "RSSHub route health check. Use ok routes as candidate discovery feeds only.",
        "instances": instances,
        "cache": "" if args.no_cache else (args.cache or ""),
        "cache_ttl_hours": args.cache_ttl_hours,
        "route_count": len(results),
        "ok_count": sum(1 for item in results if item["status"] == "ok"),
        "routes": results,
    }
    Path(args.out).write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    save_cache(args.cache, cache)
    print(f"routes={len(results)}")
    print(f"ok={output['ok_count']}")
    print(args.out)


if __name__ == "__main__":
    main()
