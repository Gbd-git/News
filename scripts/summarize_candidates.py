import argparse
import json
from collections import Counter
from pathlib import Path


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def candidates_from(data):
    if "raw_candidates" in data:
        return data.get("raw_candidates", [])
    if "candidates" in data:
        return data.get("candidates", [])
    if "items" in data:
        return data.get("items", [])
    return []


def main():
    parser = argparse.ArgumentParser(description="Summarize candidate pool distribution before manual/AI screening.")
    parser.add_argument("candidate_json", nargs="+")
    parser.add_argument("--top", type=int, default=12)
    parser.add_argument("--window", nargs="+", help="Active date window. When provided, report screening eligibility.")
    parser.add_argument("--keep-undated", action="store_true", help="Treat undated items as screening-eligible.")
    parser.add_argument("--include-outside-window", action="store_true", help="Treat outside-window items as screening-eligible.")
    args = parser.parse_args()

    total = 0
    eligible = 0
    source_counts = Counter()
    eligible_source_counts = Counter()
    date_counts = Counter()
    eligible_date_counts = Counter()
    section_counts = Counter()
    eligible_section_counts = Counter()
    blank_dates = 0
    errors = 0
    dropped = Counter()
    screening_dropped = Counter()
    window = set(args.window or [])

    for path in args.candidate_json:
        data = load_json(path)
        items = candidates_from(data)
        total += len(items)
        errors += len(data.get("fetch_errors", []))
        dropped.update(data.get("dropped", {}))
        for item in items:
            source_counts[item.get("source") or "(missing source)"] += 1
            source_date = item.get("source_date") or "(blank)"
            date_counts[source_date] += 1
            if source_date == "(blank)":
                blank_dates += 1
            sections = item.get("candidate_sections") or [item.get("section") or "(blank)"]
            for section in sections:
                section_counts[section or "(blank)"] += 1

            is_eligible = True
            if window:
                if source_date == "(blank)" and not args.keep_undated:
                    is_eligible = False
                    screening_dropped["undated"] += 1
                elif source_date != "(blank)" and source_date not in window and not args.include_outside_window:
                    is_eligible = False
                    screening_dropped["outside_window"] += 1
            if is_eligible:
                eligible += 1
                eligible_source_counts[item.get("source") or "(missing source)"] += 1
                eligible_date_counts[source_date] += 1
                for section in sections:
                    eligible_section_counts[section or "(blank)"] += 1

    print(f"files={len(args.candidate_json)}")
    print(f"candidates={total}")
    if window:
        print(f"screening_eligible={eligible}")
        print("screening_dropped=" + json.dumps(screening_dropped, ensure_ascii=False, sort_keys=True))
    print(f"fetch_errors={errors}")
    print(f"blank_dates={blank_dates}")
    print("dropped=" + json.dumps(dropped, ensure_ascii=False, sort_keys=True))
    print("top_sources=" + json.dumps(source_counts.most_common(args.top), ensure_ascii=False))
    print("date_counts=" + json.dumps(date_counts.most_common(), ensure_ascii=False))
    print("section_counts=" + json.dumps(section_counts.most_common(args.top), ensure_ascii=False))
    if window:
        print("eligible_top_sources=" + json.dumps(eligible_source_counts.most_common(args.top), ensure_ascii=False))
        print("eligible_date_counts=" + json.dumps(eligible_date_counts.most_common(), ensure_ascii=False))
        print("eligible_section_counts=" + json.dumps(eligible_section_counts.most_common(args.top), ensure_ascii=False))

    if total:
        top_source, top_count = source_counts.most_common(1)[0]
        print(f"top_source_share={top_source}:{top_count}/{total} ({top_count / total:.0%})")
    if window and eligible:
        top_source, top_count = eligible_source_counts.most_common(1)[0]
        print(f"eligible_top_source_share={top_source}:{top_count}/{eligible} ({top_count / eligible:.0%})")


if __name__ == "__main__":
    main()
