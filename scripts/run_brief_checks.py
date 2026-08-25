import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile


SCRIPT_DIR = Path(__file__).resolve().parent
MIN_NEWS_ITEMS = 20


def run_step(label, command):
    print(f"== {label} ==")
    env = os.environ.copy()
    env.setdefault("PYTHONIOENCODING", "utf-8")
    result = subprocess.run(
        command,
        text=True,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        env=env,
    )
    if result.stdout:
        print(result.stdout.rstrip())
    if result.stderr:
        print(result.stderr.rstrip(), file=sys.stderr)
    return result.returncode


def check_docx(path, expected_items=None):
    try:
        from docx import Document
    except Exception as exc:
        print(f"WARNING: python-docx unavailable for structure check: {exc!r}")
        return 0

    docx_path = Path(path)
    if not docx_path.exists():
        print(f"ERROR: docx missing: {docx_path}")
        return 1

    doc = Document(str(docx_path))
    texts = [paragraph.text for paragraph in doc.paragraphs if paragraph.text.strip()]
    numbered = [
        text for text in texts
        if any(text.startswith(f"{idx}. ") for idx in range(1, 80))
    ]
    has_source_list = any("来源清单" in text for text in texts)

    with ZipFile(docx_path) as archive:
        document_xml = archive.read("word/document.xml").decode("utf-8", errors="replace")
    hyperlink_count = document_xml.count("<w:hyperlink")
    viewpoint_label_count = sum(text.count("观点/判断：") for text in texts)

    errors = []
    if expected_items is not None and len(numbered) != expected_items:
        errors.append(f"numbered_items {len(numbered)} != expected_items {expected_items}")
    if expected_items is not None and hyperlink_count < expected_items:
        errors.append(f"hyperlinks {hyperlink_count} < expected_items {expected_items}")
    if expected_items is not None and viewpoint_label_count != expected_items:
        errors.append(f"viewpoint_labels {viewpoint_label_count} != expected_items {expected_items}")
    if has_source_list:
        errors.append("unexpected source list found")

    print("== docx_structure ==")
    print(f"exists=True size={docx_path.stat().st_size}")
    print(f"paragraphs={len(texts)}")
    print(f"numbered_items={len(numbered)}")
    print(f"hyperlinks={hyperlink_count}")
    print(f"viewpoint_labels={viewpoint_label_count}")
    print(f"has_source_list={has_source_list}")
    if numbered:
        print(f"first_item={numbered[0]}")
        print(f"last_item={numbered[-1]}")
    for error in errors:
        print("ERROR: " + error)
    return 1 if errors else 0


def main():
    parser = argparse.ArgumentParser(description="Run final brief validation in one command.")
    parser.add_argument("items_json")
    parser.add_argument("--docx")
    parser.add_argument("--min-items", type=int, default=20)
    parser.add_argument("--min-body-chars", type=int, default=150)
    parser.add_argument("--max-body-chars", type=int, default=180)
    parser.add_argument("--max-source-share", type=float, default=0.15)
    parser.add_argument("--strict-body-warnings", action="store_true")
    args = parser.parse_args()
    args.min_items = max(MIN_NEWS_ITEMS, args.min_items)

    data = json.loads(Path(args.items_json).read_text(encoding="utf-8"))
    expected_items = len(data.get("items", []))

    failures = 0
    failures += run_step(
        "brief_data",
        [
            sys.executable,
            str(SCRIPT_DIR / "validate_brief_data.py"),
            args.items_json,
            "--min-items",
            str(args.min_items),
            "--min-body-chars",
            str(args.min_body_chars),
            "--max-body-chars",
            str(args.max_body_chars),
            *("--strict-warnings".split() if args.strict_body_warnings else []),
        ],
    )
    failures += run_step(
        "source_diversity",
        [
            sys.executable,
            str(SCRIPT_DIR / "validate_source_diversity.py"),
            args.items_json,
            "--strict",
            "--max-source-share",
            str(args.max_source_share),
        ],
    )
    failures += run_step(
        "insight_titles",
        [
            sys.executable,
            str(SCRIPT_DIR / "validate_insight_titles.py"),
            args.items_json,
        ],
    )
    if args.docx:
        failures += check_docx(args.docx, expected_items=expected_items)

    print("== summary ==")
    print(f"items={expected_items}")
    print(f"failures={failures}")
    raise SystemExit(1 if failures else 0)


if __name__ == "__main__":
    main()
