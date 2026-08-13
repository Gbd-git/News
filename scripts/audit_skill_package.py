import argparse
import ast
import json
from pathlib import Path


REQUIRED_FILES = [
    "SKILL.md",
    "references/item_schema.json",
    "references/candidate_pool_schema.json",
    "references/default_rss_feeds.json",
    "references/rsshub_routes.json",
    "references/wechat_public_accounts.json",
    "references/wechat_source_routes.json",
    "scripts/collect_rss_candidates.py",
    "scripts/generate_news_brief.py",
    "scripts/generate_followup_search_tasks.py",
    "scripts/run_daily_brief.py",
    "scripts/run_brief_checks.py",
    "scripts/score_candidates.py",
]


def rel(path, root):
    return path.relative_to(root).as_posix()


def main():
    parser = argparse.ArgumentParser(description="Audit the news brief skill package for common maintenance issues.")
    parser.add_argument("--root", default=str(Path(__file__).resolve().parent.parent))
    args = parser.parse_args()

    root = Path(args.root).resolve()
    errors = []
    warnings = []

    for required in REQUIRED_FILES:
        if not (root / required).exists():
            errors.append(f"missing required file: {required}")

    skill_md = root / "SKILL.md"
    if skill_md.exists():
        text = skill_md.read_text(encoding="utf-8")
        line_count = len(text.splitlines())
        if line_count > 180:
            warnings.append(f"SKILL.md may be too long: {line_count} lines")
        if "来源清单" in text and "do not add a separate source list" not in text:
            warnings.append("SKILL.md mentions source list without no-source-list guard")

    for json_path in sorted(root.rglob("*.json")):
        try:
            json.loads(json_path.read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"invalid json: {rel(json_path, root)} {exc!r}")

    for script_path in sorted((root / "scripts").glob("*.py")):
        try:
            source = script_path.read_text(encoding="utf-8")
            tree = ast.parse(source, filename=str(script_path))
            compile(tree, str(script_path), "exec")
        except Exception as exc:
            errors.append(f"python compile failed: {rel(script_path, root)} {exc!r}")

    pycaches = [rel(path, root) for path in root.rglob("__pycache__")]
    if pycaches:
        warnings.append("remove __pycache__: " + ", ".join(pycaches))

    generated_patterns = ["*_candidates_*.json", "*_feeds_*.json", "*_health_*.json", "*_brief_*.docx"]
    generated = []
    for pattern in generated_patterns:
        generated.extend(rel(path, root) for path in root.glob(pattern))
    if generated:
        warnings.append("generated run artifacts in skill root: " + ", ".join(sorted(generated)[:20]))

    print(f"root={root}")
    print(f"errors={len(errors)}")
    for error in errors:
        print("ERROR: " + error)
    print(f"warnings={len(warnings)}")
    for warning in warnings:
        print("WARNING: " + warning)
    raise SystemExit(1 if errors else 0)


if __name__ == "__main__":
    main()
