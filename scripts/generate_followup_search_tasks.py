import argparse
import json
from pathlib import Path


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def clean(value):
    return " ".join(str(value or "").split())


def task_from_gap(gap):
    section = clean(gap.get("section", ""))
    if gap.get("type") == "section_gap":
        return {
            "type": "section_gap",
            "section": section,
            "priority": "high",
            "query": gap.get("suggested_query", ""),
            "goal": "Find fresh, in-window, non-RSS-heavy candidates with data, problems, or named viewpoints.",
        }
    if gap.get("type") == "viewpoint_gap":
        titles = gap.get("sample_titles", [])
        return {
            "type": "viewpoint_gap",
            "priority": "high",
            "query": " OR ".join(f'"{clean(title)}"' for title in titles[:3]),
            "goal": "Find named experts, institutions, chief economists, associations, reports, or executives commenting on these topics.",
        }
    if gap.get("type") == "major_event_gap":
        return {
            "type": "major_event_gap",
            "priority": "high",
            "query": gap.get("suggested_query", ""),
            "goal": "Find fresh national, international, macro, regulatory, or industry-wide events; avoid routine local activities and single-point notices.",
        }
    if gap.get("type") == "authority_viewpoint_gap":
        return {
            "type": "authority_viewpoint_gap",
            "priority": "high",
            "query": gap.get("suggested_query", ""),
            "goal": "Find dated, event-relevant viewpoints from authoritative domestic/international institutions or clearly affiliated subject experts.",
        }
    if gap.get("type") == "rss_heavy_shortlist":
        return {
            "type": "source_replacement",
            "priority": "medium",
            "query": "同题 财新 OR 第一财经 OR 21世纪经济报道 OR 证券时报 OR Reuters OR Bloomberg OR 智库 OR 协会",
            "goal": "Replace low-weight RSS-heavy leads with diverse business, industry, institutional, or original sources.",
        }
    return None


def tasks_from_leads(scored, limit):
    tasks = []
    for item in scored.get("lead_candidates", []):
        reasons = item.get("admission_reasons", [])
        if not reasons:
            continue
        title = clean(item.get("title", ""))
        if not title:
            continue
        tasks.append(
            {
                "type": "lead_resolution",
                "priority": "medium",
                "source": item.get("source", ""),
                "section": item.get("assigned_section") or (item.get("normalized_sections") or [""])[0],
                "query": f'"{title}" 全国性 OR 国际性影响 最新观点 权威机构 OR 专家 OR 原始报告',
                "goal": "Use this lead only after establishing wider significance and finding a recent authoritative viewpoint, stronger source, or original report.",
                "lead_reasons": reasons,
                "lead_url": item.get("url", ""),
            }
        )
        if len(tasks) >= limit:
            break
    return tasks


def main():
    parser = argparse.ArgumentParser(description="Generate AI/web follow-up search tasks from scored candidate gaps.")
    parser.add_argument("scored_json")
    parser.add_argument("--out", required=True)
    parser.add_argument("--max-leads", type=int, default=20)
    args = parser.parse_args()

    scored = load_json(args.scored_json)
    tasks = []
    for gap in scored.get("search_gaps", []):
        task = task_from_gap(gap)
        if task:
            tasks.append(task)
    tasks.extend(tasks_from_leads(scored, args.max_leads))

    payload = {
        "brief_date": scored.get("brief_date"),
        "date_window": scored.get("date_window", []),
        "source_scored_json": str(Path(args.scored_json).resolve()),
        "task_count": len(tasks),
        "tasks": tasks,
    }
    Path(args.out).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"tasks={len(tasks)}")
    print(args.out)


if __name__ == "__main__":
    main()
