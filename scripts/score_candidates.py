import argparse
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path


SECTIONS = ["科技创新", "医疗卫生", "数字经济", "服务业/消费", "就业", "货币金融/投资", "外资外贸"]
HIGH_PRIORITY_SECTIONS = {"科技创新", "医疗卫生"}

SECTION_KEYWORDS = {
    "科技创新": ["AI", "AIGC", "人工智能", "大模型", "算力", "芯片", "晶圆", "半导体", "机器人", "低空", "通信", "数据中心", "科技", "高科技", "ChatGPT", "OpenAI"],
    "医疗卫生": ["医疗", "医药", "医保", "创新药", "医院", "健康产业", "养老", "脑机", "临床", "药企", "药品", "康复"],
    "数字经济": ["数字", "平台", "数据", "算法", "电商", "网购", "互联网", "智能体", "网络测评", "AIGC"],
    "服务业/消费": ["消费", "服务", "零售", "餐饮", "文旅", "文创", "酒店", "商圈", "首发", "618", "网购", "茶", "影视"],
    "就业": ["就业", "招聘", "岗位", "人才", "劳动", "工资", "职业", "青年", "毕业生", "员工"],
    "货币金融/投资": ["央行", "外汇", "黄金", "融资", "基金", "券商", "晨会", "港股", "股票", "股", "债", "投资", "利率", "银行", "金融", "收益", "估值"],
    "外资外贸": ["外贸", "外资", "出口", "进口", "贸易", "欧洲", "关税", "出海", "跨境", "全球", "开放", "自贸"],
}

VIEWPOINT_MARKERS = ["认为", "表示", "指出", "建议", "显示", "报告", "首席", "研究员", "专家", "分析师", "称"]
DATA_MARKERS = ["同比", "环比", "%", "亿元", "万", "指数", "数据", "规模", "增速", "下降", "增长", "连续"]
PROBLEM_MARKERS = ["风险", "瓶颈", "挑战", "约束", "短板", "痛点", "分化", "失衡", "监管", "合规", "警惕"]

RSS_HEAVY = ["中新网", "36氪", "人民网", "央视", "新华社", "人民日报"]
VALUABLE_SOURCE_NAMES = [
    "第一财经", "财新", "证券时报", "上海证券报", "中国证券报", "21世纪", "经济观察报",
    "财联社", "Reuters", "Bloomberg", "FT", "WSJ", "RAND", "PIIE", "NIFD", "国家金融与发展实验室",
]

AUTHORITATIVE_SOURCE_NAMES = [
    "国务院", "国家发展改革委", "国家统计局", "中国人民银行", "财政部", "商务部", "工业和信息化部",
    "国家卫生健康委", "国家金融监督管理总局", "中国证监会", "中国科学院", "中国社会科学院",
    "IMF", "World Bank", "世界银行", "OECD", "WTO", "WHO", "ILO", "联合国", "NBER",
    "Brookings", "PIIE", "RAND", "CSIS", "CSET", "国家金融与发展实验室",
]
MAJOR_EVENT_MARKERS = [
    "国务院", "中央", "全国", "国家级", "多部门", "央行", "全球", "国际", "跨境", "主要经济体",
    "全行业", "产业链", "供应链", "宏观", "白皮书", "年度报告", "季度报告", "监管新规", "重大政策",
]
LOCAL_SMALL_EVENT_MARKERS = [
    "举办", "召开", "开幕", "闭幕", "签约", "推介会", "招聘会", "交流会", "座谈会", "启动仪式",
    "项目开工", "项目落地", "调研行", "表彰", "获奖", "揭牌",
]
WIDER_SIGNIFICANCE_MARKERS = [
    "全国首", "国内首", "首个", "试点", "示范", "可复制", "推广", "行业影响", "结构性", "全国范围",
]

SEARCH_SOURCE_HINTS = {
    "科技创新": "机器之心 OR 量子位 OR 晚点 OR InfoQ OR Reuters",
    "医疗卫生": "健康界 OR 动脉网 OR 医药魔方 OR 证券时报 OR 医学界",
    "数字经济": "第一财经 OR 21世纪经济报道 OR 财新 OR 界面新闻",
    "服务业/消费": "第一财经 OR 经济观察报 OR 观潮新消费 OR 窄门餐眼",
    "就业": "人社部 OR 智联招聘 OR 猎聘 OR ILO OR WEF OR 上海证券报",
    "货币金融/投资": "第一财经 OR 证券时报 OR 上海证券报 OR Reuters OR 国家金融与发展实验室",
    "外资外贸": "Reuters OR FT OR WTO OR 商务部 OR 中国贸促会 OR 21世纪经济报道",
}


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def candidates_from(data):
    if "raw_candidates" in data:
        return data.get("raw_candidates", [])
    if "candidates" in data:
        return data.get("candidates", [])
    if "items" in data:
        return data.get("items", [])
    if "top_candidates" in data:
        return data.get("top_candidates", [])
    return []


def date_allowed(item, date_window, keep_undated=False, include_outside_window=False):
    source_date = item.get("source_date") or ""
    if not source_date:
        return keep_undated
    if source_date not in date_window:
        return include_outside_window
    return True


def clean_text(value):
    return re.sub(r"\s+", " ", str(value or "")).strip()


def text_blob(item):
    return clean_text(
        " ".join(str(item.get(key, "")) for key in ["title", "summary", "extracted_text", "body", "viewpoint", "source"])
    )


def key_for(item):
    url = clean_text(item.get("url", ""))
    if url:
        return "url:" + url
    title = re.sub(r"\s+", "", item.get("title", ""))
    return "title:" + title[:80]


def normalize_sections(item):
    text = text_blob(item)
    inferred = []
    for section, keywords in SECTION_KEYWORDS.items():
        hits = sum(1 for keyword in keywords if keyword in text)
        if hits:
            inferred.append((section, hits))
    if inferred:
        inferred.sort(key=lambda item: item[1], reverse=True)
        return [section for section, _ in inferred[:3]]

    configured = [section for section in (item.get("candidate_sections") or [item.get("section", "")]) if section in SECTIONS]
    if configured:
        if len(configured) > 3:
            return ["数字经济"]
        return configured
    return ["数字经济"]


def source_quality(source, source_type):
    if any(name in source for name in VALUABLE_SOURCE_NAMES):
        return 8, "valuable_source"
    if any(marker in source_type for marker in ["thinktank", "research", "exchange", "global", "industry"]):
        return 7, "valuable_source_type"
    if "official" in source_type:
        return 4, "official_source"
    if any(name in source for name in RSS_HEAVY):
        return -5, "rss_heavy_source"
    return 0, "neutral_source"


def source_role(source, source_type):
    if any(name in source for name in RSS_HEAVY):
        return "low_weight_discovery"
    if any(name in source for name in VALUABLE_SOURCE_NAMES):
        return "priority_discovery"
    if "official" in source_type:
        return "verification"
    if any(marker in source_type for marker in ["thinktank", "research", "exchange", "global", "industry"]):
        return "priority_discovery"
    return "neutral_discovery"


def major_event_signal(item):
    text = text_blob(item)
    source_type = clean_text(item.get("source_type", ""))
    return any(marker in text for marker in MAJOR_EVENT_MARKERS) or any(
        marker in source_type for marker in ["global", "international", "national", "central"]
    )


def local_small_event_signal(item):
    text = text_blob(item)
    has_local_scope = bool(re.search(r"(?:省|市|县|区|镇|街道|园区)", text))
    routine_local_action = any(marker in text for marker in LOCAL_SMALL_EVENT_MARKERS)
    wider_significance = major_event_signal(item) or any(marker in text for marker in WIDER_SIGNIFICANCE_MARKERS)
    return has_local_scope and routine_local_action and not wider_significance


def authoritative_viewpoint_signal(item):
    text = text_blob(item)
    source = clean_text(item.get("source", ""))
    source_type = clean_text(item.get("source_type", ""))
    has_viewpoint = bool(clean_text(item.get("viewpoint", ""))) or any(marker in text for marker in VIEWPOINT_MARKERS)
    authoritative = any(name in text or name in source for name in AUTHORITATIVE_SOURCE_NAMES) or any(
        marker in source_type for marker in ["official", "thinktank", "research", "global", "international", "university", "association"]
    )
    return has_viewpoint and authoritative


def admission_layer(item, score, reasons):
    text = text_blob(item)
    source = item.get("source", "")
    source_type = item.get("source_type", "")
    source_level = item.get("source_level", "")
    risk = item.get("risk", "")
    role = source_role(source, source_type)
    has_signal = any(reason in reasons for reason in ["viewpoint_signal", "data_signal", "problem_signal"])
    has_viewpoint = "viewpoint_signal" in reasons or bool(clean_text(item.get("viewpoint", "")))
    has_body = len(clean_text(item.get("summary", ""))) >= 30 or bool(item.get("extracted_text"))

    if any(marker in source_level for marker in ["广告"]) or any(marker in risk for marker in ["软文", "广告"]):
        return "rejected", ["ad_or_soft_marketing"]
    if not clean_text(item.get("title", "")) or not clean_text(item.get("url", "")):
        return "rejected", ["missing_title_or_url"]
    if not has_body:
        return "lead", ["thin_content_needs_manual_check"]
    if "local_small_event_signal" in reasons:
        return "lead", ["local_small_event_needs_wider_significance"]
    if role == "low_weight_discovery" and not has_viewpoint:
        return "lead", ["low_weight_source_needs_replacement_or_viewpoint"]
    if not has_signal:
        return "lead", ["no_viewpoint_data_or_problem_signal"]
    if score < 20:
        return "lead", ["low_score_needs_targeted_verification"]
    if role == "verification":
        return "lead", ["official_source_for_verification_not_discovery"]
    return "screening_pool", ["eligible_for_ai_screening"]


def score_item(item, source_counts, brief_date, date_window):
    score = 0
    reasons = []
    text = text_blob(item)
    source = item.get("source", "")
    source_type = item.get("source_type", "")
    source_date = item.get("source_date", "")
    sections = normalize_sections(item)

    if source_date == brief_date:
        score += 20
        reasons.append("same_day")
    elif source_date in date_window:
        score += 12
        reasons.append("in_window")
    elif not source_date:
        score -= 10
        reasons.append("blank_date")
    else:
        score -= 35
        reasons.append("outside_window")

    if HIGH_PRIORITY_SECTIONS & set(sections):
        score += 8
        reasons.append("priority_section")
    if {"就业", "外资外贸"} & set(sections):
        score += 5
        reasons.append("thin_section_help")

    if major_event_signal(item):
        score += 14
        reasons.append("major_event_signal")
    if local_small_event_signal(item):
        score -= 18
        reasons.append("local_small_event_signal")

    quality_score, quality_reason = source_quality(source, source_type)
    score += quality_score
    reasons.append(quality_reason)

    if any(marker in text for marker in VIEWPOINT_MARKERS):
        score += 10
        reasons.append("viewpoint_signal")
    if authoritative_viewpoint_signal(item):
        score += 10
        reasons.append("authoritative_viewpoint_signal")
    if any(marker in text for marker in DATA_MARKERS):
        score += 8
        reasons.append("data_signal")
    if any(marker in text for marker in PROBLEM_MARKERS):
        score += 8
        reasons.append("problem_signal")
    if item.get("extracted_text"):
        score += 5
        reasons.append("has_extracted_text")

    if source_counts[source] > 20:
        score -= 5
        reasons.append("source_overrepresented")
    if len(clean_text(item.get("summary", ""))) < 30 and not item.get("extracted_text"):
        score -= 8
        reasons.append("thin_summary")
    if len(clean_text(item.get("title", ""))) < 8:
        score -= 8
        reasons.append("weak_title")

    return score, reasons, sections


def dedupe_and_score(raw_items, brief_date, date_window):
    source_counts = Counter(item.get("source", "") for item in raw_items)
    best_by_key = {}
    duplicate_count = 0
    for item in raw_items:
        score, reasons, sections = score_item(item, source_counts, brief_date, date_window)
        enriched = dict(item)
        enriched["score"] = score
        enriched["score_reasons"] = reasons
        enriched["normalized_sections"] = sections
        layer, admission_reasons = admission_layer(enriched, score, reasons)
        enriched["admission_layer"] = layer
        enriched["admission_reasons"] = admission_reasons
        enriched["source_role"] = source_role(enriched.get("source", ""), enriched.get("source_type", ""))
        key = key_for(item)
        if key in best_by_key:
            duplicate_count += 1
            if score <= best_by_key[key]["score"]:
                continue
        best_by_key[key] = enriched
    scored = sorted(best_by_key.values(), key=lambda item: item["score"], reverse=True)
    return scored, duplicate_count, source_counts


def build_balanced_shortlist(scored, target_count, per_section, max_per_source):
    by_section = defaultdict(list)
    for item in scored:
        for section in item["normalized_sections"]:
            by_section[section].append(item)

    selected = []
    selected_keys = set()
    selected_sources = Counter()
    selected_sections = Counter()

    def choose_section(item):
        options = item["normalized_sections"]
        for section in options:
            if selected_sections[section] < per_section:
                return section
        return min(options, key=lambda section: selected_sections[section])

    def try_add(item, section=None, respect_source=True):
        key = key_for(item)
        source = item.get("source", "")
        if key in selected_keys:
            return False
        if respect_source and selected_sources[source] >= max_per_source:
            return False
        assigned_section = section or choose_section(item)
        copied = dict(item)
        copied["assigned_section"] = assigned_section
        selected.append(copied)
        selected_keys.add(key)
        selected_sources[source] += 1
        selected_sections[assigned_section] += 1
        return True

    for section in SECTIONS:
        for item in by_section.get(section, []):
            if selected_sections[section] >= per_section:
                break
            try_add(item, section=section, respect_source=True)

    for item in scored:
        if len(selected) >= target_count:
            break
        try_add(item, respect_source=True)

    overflow = [item for item in scored if key_for(item) not in selected_keys]
    return selected, overflow, selected_sources, selected_sections


def build_gaps(selected, scored, raw_items, target_count, per_section, max_per_source, brief_date, date_window):
    selected_sections = Counter(item.get("assigned_section", "") for item in selected)
    selected_sources = Counter(item.get("source", "") for item in selected)
    raw_sources = Counter(item.get("source", "") for item in raw_items)
    raw_sections = Counter(section for item in scored for section in item["normalized_sections"])

    gaps = []
    for section in SECTIONS:
        if selected_sections[section] < per_section:
            gaps.append(
                {
                    "type": "section_gap",
                    "section": section,
                    "selected": selected_sections[section],
                    "target": per_section,
                    "raw_available": raw_sections[section],
                    "suggested_query": f"{brief_date} {section} 观点 报告 问题 {SEARCH_SOURCE_HINTS.get(section, '')}",
                }
            )

    if len(selected) < target_count:
        gaps.append(
            {
                "type": "shortlist_underfilled",
                "selected": len(selected),
                "target": target_count,
                "reason": "source caps or weak candidate diversity prevented filling the shortlist",
                "suggested_action": "Run targeted AI/web searches for section gaps and non-RSS-heavy sources.",
            }
        )

    rss_heavy_selected = sum(count for source, count in selected_sources.items() if any(name in source for name in RSS_HEAVY))
    if selected and rss_heavy_selected / len(selected) > 0.45:
        gaps.append(
            {
                "type": "rss_heavy_shortlist",
                "rss_heavy_selected": rss_heavy_selected,
                "selected": len(selected),
                "suggested_action": "Use RSS-heavy items as leads; replace final selections with business media, industry media, institutions, or original sources where possible.",
            }
        )

    missing_viewpoint = [
        item for item in selected
        if "viewpoint_signal" not in item.get("score_reasons", []) and not clean_text(item.get("viewpoint", ""))
    ]
    if missing_viewpoint:
        gaps.append(
            {
                "type": "viewpoint_gap",
                "count": len(missing_viewpoint),
                "sample_titles": [item.get("title", "") for item in missing_viewpoint[:5]],
                "suggested_action": "For these topics, run targeted searches for named experts, institutions, chief economists, industry associations, reports, or company executives before drafting.",
            }
        )

    major_count = sum("major_event_signal" in item.get("score_reasons", []) for item in selected)
    major_target = int(len(selected) * 0.7 + 0.999) if selected else 0
    if selected and major_count < major_target:
        gaps.append(
            {
                "type": "major_event_gap",
                "count": major_count,
                "target": major_target,
                "suggested_query": f"{' OR '.join(sorted(date_window))} 全国 OR 全球 重大政策 OR 宏观数据 OR 行业影响 报告",
                "suggested_action": "Replace ordinary local or narrow items with national, international, or industry-wide events.",
            }
        )

    authority_count = sum("authoritative_viewpoint_signal" in item.get("score_reasons", []) for item in selected)
    authority_target = int(len(selected) * 0.5 + 0.999) if selected else 0
    if selected and authority_count < authority_target:
        gaps.append(
            {
                "type": "authority_viewpoint_gap",
                "count": authority_count,
                "target": authority_target,
                "suggested_query": f"{' OR '.join(sorted(date_window))} 最新观点 报告 IMF OR 世界银行 OR OECD OR 国务院 OR 央行 OR 国家统计局 OR 智库",
                "suggested_action": "Add current-window, attributable viewpoints from authoritative domestic or international institutions and relevant experts.",
            }
        )

    overrepresented_raw = [
        {"source": source, "count": count}
        for source, count in raw_sources.most_common()
        if count > max(10, len(raw_items) * 0.15)
    ]
    if overrepresented_raw:
        gaps.append(
            {
                "type": "raw_source_concentration",
                "sources": overrepresented_raw[:8],
                "suggested_action": "Do not read raw pool linearly; use balanced shortlist and targeted search gaps.",
            }
        )

    blank_date_count = sum(1 for item in raw_items if not item.get("source_date"))
    if blank_date_count:
        gaps.append(
            {
                "type": "blank_date_candidates",
                "count": blank_date_count,
                "suggested_action": "Use blank-date items only after manual date verification.",
            }
        )

    return gaps


def main():
    parser = argparse.ArgumentParser(description="Build a balanced candidate shortlist and gap diagnosis for AI screening.")
    parser.add_argument("candidate_json", nargs="+")
    parser.add_argument("--brief-date", required=True)
    parser.add_argument("--window", nargs="+", required=True)
    parser.add_argument("--top", type=int, default=80, help="Maximum balanced shortlist size.")
    parser.add_argument("--per-section", type=int, default=2)
    parser.add_argument("--max-top-per-source", type=int, default=3)
    parser.add_argument("--keep-undated", action="store_true")
    parser.add_argument("--include-outside-window", action="store_true")
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    raw_items = []
    dropped = Counter()
    date_window = set(args.window)
    for path in args.candidate_json:
        data = load_json(path)
        for item in candidates_from(data):
            if not date_allowed(item, date_window, keep_undated=args.keep_undated, include_outside_window=args.include_outside_window):
                dropped["undated" if not item.get("source_date") else "outside_window"] += 1
                continue
            copied = dict(item)
            copied["candidate_pool_source"] = str(path)
            raw_items.append(copied)

    scored, duplicate_count, source_counts = dedupe_and_score(raw_items, args.brief_date, date_window)
    screening_pool = [item for item in scored if item.get("admission_layer") == "screening_pool"]
    lead_candidates = [item for item in scored if item.get("admission_layer") == "lead"]
    rejected_candidates = [item for item in scored if item.get("admission_layer") == "rejected"]
    selected, overflow, selected_sources, selected_sections = build_balanced_shortlist(
        screening_pool,
        target_count=args.top,
        per_section=args.per_section,
        max_per_source=args.max_top_per_source,
    )
    gaps = build_gaps(
        selected,
        screening_pool,
        raw_items,
        target_count=args.top,
        per_section=args.per_section,
        max_per_source=args.max_top_per_source,
        brief_date=args.brief_date,
        date_window=set(args.window),
    )

    output = {
        "brief_date": args.brief_date,
        "date_window": args.window,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "raw_count": len(raw_items),
        "dropped": dict(dropped),
        "deduped_count": len(scored),
        "duplicate_count": duplicate_count,
        "screening_pool_count": len(screening_pool),
        "lead_count": len(lead_candidates),
        "rejected_count": len(rejected_candidates),
        "target_count": args.top,
        "per_section": args.per_section,
        "max_top_per_source": args.max_top_per_source,
        "screening_pool": screening_pool,
        "lead_candidates": lead_candidates[: args.top],
        "rejected_candidates": rejected_candidates[: args.top],
        "balanced_count": len(selected),
        "balanced_candidates": selected,
        "top_candidates": selected,
        "overflow_candidates": overflow[: args.top],
        "search_gaps": gaps,
        "source_counts": source_counts.most_common(),
        "balanced_source_counts": selected_sources.most_common(),
        "balanced_section_counts": selected_sections.most_common(),
    }
    Path(args.out).write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"raw={len(raw_items)}")
    print("dropped=" + json.dumps(dict(dropped), ensure_ascii=False, sort_keys=True))
    print(f"deduped={len(scored)}")
    print(f"duplicates={duplicate_count}")
    print(f"screening_pool={len(screening_pool)}")
    print(f"leads={len(lead_candidates)}")
    print(f"rejected={len(rejected_candidates)}")
    print(f"balanced={len(selected)}")
    print("balanced_sources=" + json.dumps(selected_sources.most_common(), ensure_ascii=False))
    print("balanced_sections=" + json.dumps(selected_sections.most_common(), ensure_ascii=False))
    print(f"gaps={len(gaps)}")
    for gap in gaps[:8]:
        print("GAP: " + json.dumps(gap, ensure_ascii=False))
    print(args.out)


if __name__ == "__main__":
    main()
