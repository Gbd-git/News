import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path


MIN_NEWS_ITEMS = 20
REQUIRED_ITEM_FIELDS = ["title", "field", "section", "source", "source_date", "url", "viewpoint", "body"]
REQUIRED_DOMAINS = ["科技创新", "医疗卫生", "数字经济", "服务业", "消费", "就业", "货币金融", "投资", "外资外贸"]
AUTHORITATIVE_MARKERS = [
    "国务院", "国家发展改革委", "国家统计局", "中国人民银行", "财政部", "商务部", "工业和信息化部",
    "国家卫生健康委", "国家金融监督管理总局", "中国证监会", "中国科学院", "中国社会科学院",
    "IMF", "世界银行", "World Bank", "OECD", "WTO", "WHO", "ILO", "联合国", "NBER",
    "Brookings", "PIIE", "RAND", "CSIS", "CSET", "智库", "研究院", "大学", "协会", "首席经济学家",
]
MAJOR_SCOPE_MARKERS = [
    "国务院", "中央", "全国", "国家级", "多部门", "央行", "全球", "国际", "跨境", "主要经济体",
    "全行业", "产业链", "供应链", "宏观", "监管新规", "重大政策", "结构性",
]
LOCAL_ROUTINE_MARKERS = [
    "举办", "召开", "开幕", "签约", "推介会", "招聘会", "交流会", "座谈会", "启动仪式",
    "项目开工", "项目落地", "表彰", "揭牌",
]
EXPERT_TITLE_PATTERN = re.compile(
    r"(教授|副教授|研究员|主任|院长|董事长|总经理|首席经济学家|博士|秘书长)"
)
WRITING_MODES = {"problem", "practice", "data_alert"}


def item_text(item):
    return " ".join(str(item.get(key, "")) for key in [
        "title", "field", "section", "source", "body", "viewpoint", "viewpoint_org", "viewpoint_person"
    ])


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def compact_length(value):
    return len(re.sub(r"\s+", "", str(value or "")))


def validate(data, min_body_chars=150, max_body_chars=180, min_items=20):
    errors = []
    warnings = []
    date_window = set(data.get("date_window", []))
    sections = data.get("sections", [])
    items = data.get("items", [])

    if not data.get("brief_date"):
        errors.append("missing brief_date")
    if not date_window:
        errors.append("missing date_window")
    if not sections:
        errors.append("missing sections")
    if not items:
        errors.append("missing items")
    effective_min_items = max(MIN_NEWS_ITEMS, min_items)
    if items and len(items) < effective_min_items:
        errors.append(f"too few items: {len(items)} < {effective_min_items}; news brief minimum is fixed at 20")

    seen_urls = Counter()
    section_counts = Counter()
    domain_text = []

    for idx, item in enumerate(items, 1):
        for field in REQUIRED_ITEM_FIELDS:
            if not item.get(field):
                errors.append(f"item {idx} missing {field}")

        viewpoint_person = str(item.get("viewpoint_person", "")).strip()
        viewpoint_org = str(item.get("viewpoint_org", "")).strip()
        if viewpoint_person and not viewpoint_org:
            errors.append(f"item {idx} named viewpoint must include viewpoint_org for organization + name attribution")
        if viewpoint_person and EXPERT_TITLE_PATTERN.search(viewpoint_person):
            errors.append(f"item {idx} viewpoint_person contains a title; keep only organization + name")

        writing_mode = str(item.get("writing_mode", "")).strip()
        if writing_mode and writing_mode not in WRITING_MODES:
            errors.append(
                f"item {idx} invalid writing_mode: {writing_mode}; "
                f"expected one of {sorted(WRITING_MODES)}"
            )

        source_date = item.get("source_date")
        if source_date and source_date not in date_window:
            errors.append(f"item {idx} source_date outside window: {source_date}")

        source = item.get("source", "")
        if source.strip().startswith("来源："):
            errors.append(f"item {idx} source must not include the 来源： prefix")
        source_dates = set(re.findall(r"20\d{2}-\d{2}-\d{2}", source))
        outside_source_dates = source_dates - date_window
        if outside_source_dates:
            errors.append(f"item {idx} source contains outside-window dates: {sorted(outside_source_dates)}")

        section = item.get("section")
        if section not in sections:
            errors.append(f"item {idx} section not in sections: {section}")
        section_counts[section] += 1

        seen_urls[item.get("url", "")] += 1
        domain_text.extend([item.get("field", ""), item.get("section", ""), item.get("title", ""), item.get("body", "")])

        body_len = compact_length(item.get("body", ""))
        if body_len < min_body_chars:
            errors.append(f"item {idx} body too short after whitespace removal: {body_len} < {min_body_chars}")
        if body_len > max_body_chars:
            errors.append(f"item {idx} body too long after whitespace removal: {body_len} > {max_body_chars}")

    combined = "\n".join(domain_text)
    missing_domains = [domain for domain in REQUIRED_DOMAINS if domain not in combined]
    if missing_domains:
        errors.append(f"missing required domains: {missing_domains}")

    thin_sections = [section for section in sections if section_counts[section] < 1]
    if thin_sections:
        errors.append(f"sections with no items: {thin_sections}")

    duplicate_urls = {url: count for url, count in seen_urls.items() if url and count > 1}
    if duplicate_urls:
        warnings.append(f"duplicate urls: {duplicate_urls}")

    viewpoint_count = sum(1 for item in items if item.get("viewpoint_person") or item.get("viewpoint_org") or item.get("viewpoint"))
    if items and viewpoint_count < max(1, int(len(items) * 0.6)):
        warnings.append(f"low viewpoint coverage: {viewpoint_count}/{len(items)} items")

    major_scope_count = sum(any(marker in item_text(item) for marker in MAJOR_SCOPE_MARKERS) for item in items)
    if items and major_scope_count < max(1, int(len(items) * 0.7)):
        warnings.append(f"low major-event coverage: {major_scope_count}/{len(items)} items show national/global or industry-wide significance")

    authority_viewpoint_count = sum(
        bool(item.get("viewpoint_person") or item.get("viewpoint_org") or item.get("viewpoint"))
        and any(marker in item_text(item) for marker in AUTHORITATIVE_MARKERS)
        for item in items
    )
    if items and authority_viewpoint_count < max(1, int(len(items) * 0.5)):
        warnings.append(f"low authoritative recent-viewpoint coverage: {authority_viewpoint_count}/{len(items)} items")

    routine_local_count = sum(
        bool(re.search(r"(?:省|市|县|区|镇|街道|园区)", item_text(item)))
        and any(marker in item_text(item) for marker in LOCAL_ROUTINE_MARKERS)
        and not any(marker in item_text(item) for marker in MAJOR_SCOPE_MARKERS)
        for item in items
    )
    if items and routine_local_count > max(2, int(len(items) * 0.2)):
        warnings.append(f"too many routine local/small events: {routine_local_count}/{len(items)} items")

    return errors, warnings, section_counts


def main():
    parser = argparse.ArgumentParser(description="Validate structured news brief data.")
    parser.add_argument("input_json")
    parser.add_argument(
        "--min-body-chars",
        type=int,
        default=150,
        help="Hard minimum for body length after whitespace removal.",
    )
    parser.add_argument(
        "--max-body-chars",
        type=int,
        default=180,
        help="Hard maximum for body length after whitespace removal.",
    )
    parser.add_argument("--min-items", type=int, default=20)
    parser.add_argument(
        "--strict-warnings",
        action="store_true",
        help="Exit non-zero when warnings are present. Default only fails hard errors.",
    )
    args = parser.parse_args()

    data = load_json(args.input_json)
    errors, warnings, section_counts = validate(
        data,
        min_body_chars=args.min_body_chars,
        max_body_chars=args.max_body_chars,
        min_items=args.min_items,
    )

    print(f"items={len(data.get('items', []))}")
    print(f"date_window={','.join(data.get('date_window', []))}")
    print("section_counts=" + json.dumps(section_counts, ensure_ascii=False, sort_keys=True))
    print(f"errors={len(errors)}")
    for error in errors:
        print("ERROR: " + error)
    print(f"warnings={len(warnings)}")
    for warning in warnings:
        print("WARNING: " + warning)
    raise SystemExit(1 if errors or (args.strict_warnings and warnings) else 0)


if __name__ == "__main__":
    main()
