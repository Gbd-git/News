import json
from pathlib import Path
from urllib.parse import urljoin


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def normalize_instance(instance):
    return instance.rstrip("/") + "/"


def route_url(instance, route):
    return urljoin(normalize_instance(instance), route.lstrip("/"))


def inferred_tiers(item):
    if item.get("tiers"):
        return set(item["tiers"])
    priority = item.get("priority", "")
    source_type = item.get("source_type", "")
    tiers = {"sector_expansion"}
    if priority == "high":
        tiers.add("core_daily")
    if priority == "low":
        tiers.add("topic_backfill")
    if any(marker in source_type for marker in ["global", "consulting", "thinktank", "research"]):
        tiers.add("global_reference")
    if "wechat" in source_type or "public_account" in source_type:
        tiers.add("wechat_related")
    return tiers


def route_fields(item):
    return set(item.get("fields") or item.get("sections") or [])


def include_route(item, *, include_disabled=False, priorities=None, tiers=None, fields=None):
    priorities = set(priorities or [])
    tiers = set(tiers or [])
    fields = set(fields or [])
    if not include_disabled and not item.get("enabled", True):
        return False
    if priorities and item.get("priority") not in priorities:
        return False
    if tiers and not (tiers & inferred_tiers(item)):
        return False
    if fields and not (fields & route_fields(item)):
        return False
    return True
