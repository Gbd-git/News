---
name: news-brief-workflow
description: Produce reproducible Chinese news brief DOCX reports with strict date-window rules, source quality checks, field coverage, viewpoint-oriented writing, and validation for policy/economic/technology/health news projects.
metadata:
  short-description: Reproducible Chinese news brief workflow
---

# News Brief Workflow

Use this skill when creating or updating a Chinese news brief covering technology innovation, healthcare, digital economy, services, consumption, employment, finance, investment, foreign investment, or trade.

## Operating Defaults

- **Date window**
  - Monday brief: use Saturday, Sunday, and Monday.
  - Tuesday-Friday brief: use current day and previous day.
  - Weekend brief: ask for intended brief date unless obvious.
- **Default length**: 20 items. Expand to 25+ only if the user asks for more items or strong fresh material is abundant.
- **Default sections**: 科技创新、医疗卫生、数字经济、服务业/消费、就业、货币金融/投资、外资外贸.
- **Time budget**: candidate collection 10-15 min; drafting 20-30 min; checks 3-5 min.
- **Visual QA**: skip unless the user explicitly asks for it.
- **Source list**: do not add a separate source list unless the user asks. Keep source and link under each item.

## Fast Daily Run

When the user says “跑今天的” or similar, use this path.

1. Run the discovery controller:

   ```bash
   python scripts/run_daily_brief.py --date YYYY-MM-DD --out-dir RUN_DIR
   ```

   It automatically:
   - sets the date window;
   - generates AI and WeChat search tasks;
   - collects default RSS candidates;
   - health-checks RSSHub with a cache;
   - collects live RSSHub candidates;
   - summarizes candidate distribution;
   - applies admission layers and de-duplicates candidates into `scored_candidates_YYYY-MM-DD.json`;
   - generates `followup_search_tasks_YYYY-MM-DD.json` for AI/web gap-filling.

2. Read `scored_candidates_YYYY-MM-DD.json` first:
   - `screening_pool`: qualified candidates for AI screening;
   - `top_candidates` / `balanced_candidates`: first reading queue;
   - `lead_candidates`: leads that need source replacement, viewpoint enrichment, or manual verification;
   - `rejected_candidates`: do not use for daily drafting.
3. Read `followup_search_tasks_YYYY-MM-DD.json` and use web/AI targeted search only for gaps found there or in the scored list:
   - thin sections;
   - missing named/institutional viewpoints;
   - over-concentrated sources;
   - official/RSS-heavy items needing alternative sources.
4. Draft selected items into `ITEMS.json` using `references/item_schema.json`.
5. Generate DOCX:
   - `scripts/generate_news_brief.py ITEMS.json --out OUTPUT.docx`
6. Run one final check:
   - `scripts/run_brief_checks.py ITEMS.json --docx OUTPUT.docx --min-items 20 --min-body-chars 250 --max-source-share 0.15`

Manual fallback commands, if the controller fails:

- RSS collection: `scripts/collect_rss_candidates.py FEEDS.json --brief-date YYYY-MM-DD --window ... --out RAW.json --timeout 10 --max-per-source 25 --low-weight-max-per-source 12`
- RSSHub health: `scripts/check_rsshub_routes.py references/rsshub_routes.json --tier core_daily --timeout 8 --cache RUN_DIR/rsshub_health_cache.json --out RSSHUB_HEALTH.json`
- Candidate scoring: `scripts/score_candidates.py RAW.json RSSHUB_RAW.json --brief-date YYYY-MM-DD --window ... --top 80 --out SCORED.json`
- Follow-up tasks: `scripts/generate_followup_search_tasks.py SCORED.json --out FOLLOWUP_TASKS.json`

Date gate defaults:

- Collection and scoring drop entries with no parseable `source_date`.
- Collection and scoring drop entries whose `source_date` is outside the active window.
- Use `--keep-undated` or `--include-outside-window` only for research/backfill audits, not for daily brief production.
- If a source has no visible date and the date cannot be confirmed quickly from the original page, do not put it into the screening pool; record it as a dropped lead if needed.

Admission layers:

- `rejected`: do not screen or draft. Typical reasons include missing URL/title, ad/soft-marketing risk, date failure, or no fast traceability.
- `lead`: useful as a clue but not directly draftable. Use it to search for stronger sources, original reports, named viewpoints, or corroborating data.
- `screening_pool`: eligible for AI screening because it is in-window, traceable enough, and has at least one data, problem, or viewpoint signal.
- `top_candidates` is a balanced reading queue drawn from `screening_pool`, not a final selection.

## Selection Rules

- Prefer first-party sources for facts: regulators, ministries, statistical agencies, exchanges, associations, universities, international institutions, think tanks, and company releases.
- Use business/industry media for timeliness, cases, and named viewpoints, but trace key facts back to original sources when feasible.
- Treat Xinhua, People’s Daily, CCTV, and similar official outlets as verification sources rather than the main discovery pool.
- Use WeChat/public-account items as leads, not final authorities, unless they provide new data, a representative case, a clear problem, or a credible expert/institutional viewpoint.
- Do not discover by person name first. Discover by event/topic/date, then enrich selected topics with named people or institutions.
- For factual items without a named viewpoint, run a follow-up search before drafting unless the item is a one-sentence data alert.
- Keep high-volume discovery/verification sources capped at ingestion. Default low-weight cap is 12 items per source label.
- Avoid source concentration:
  - aim for one item per source label;
  - allow at most two items from the same source label;
  - high-diversity gate: no source above 15% of final items.
- Keep final items inside the date window. Outside-window or undated items should be rejected at ingestion; only research/backfill audits may retain them with a rejection reason.
- Failed RSSHub routes are non-blocking telemetry. Do not keep retrying them during the same daily run.

## Writing Rules

- Each item should be a compact viewpoint card, not a generic news summary.
- Title must contain judgment or insight: risk, bottleneck, mechanism, constraint, policy implication, governance issue, or next-step recommendation.
- Body should include the best available combination of:
  - new fact/data/event;
  - new problem or constraint;
  - named person or institution viewpoint;
  - reason/mechanism;
  - policy or market implication.
- Accepted-style length:
  - 250 Chinese characters is the minimum acceptable length for dense one-point items;
  - 300-380 is preferred for major items;
  - do not pad weak material just to clear a length warning.
- Do at most one length-polish pass after validation. Spend extra time only on hard errors, factual uncertainty, weak titles, date violations, source concentration, or missing sections.
- For detailed title/style examples, read `references/accepted_brief_style.md` and `references/insight_title_patterns.json` only when drafting or debugging weak titles.

## Validation Rules

Hard gates:

- required fields present;
- every selected `source_date` is inside the active date window;
- all default sections with intended coverage have at least one item;
- no duplicate final URLs unless deliberately justified;
- no separate source list in the DOCX;
- source diversity passes strict 15% share check;
- insight-title check has no warnings.

Soft gates:

- body length warnings under 250 characters;
- missing named viewpoint on an otherwise important factual item;
- RSSHub route failures;
- blank-date candidates that are not selected.

Default final command:

```bash
python scripts/run_brief_checks.py ITEMS.json --docx OUTPUT.docx --min-items 20 --min-body-chars 250 --max-source-share 0.15
```

Strict editorial command, only when requested:

```bash
python scripts/run_brief_checks.py ITEMS.json --docx OUTPUT.docx --min-items 20 --min-body-chars 300 --max-source-share 0.15 --strict-body-warnings
```

## Reference Files

Load these only when needed:

- `references/item_schema.json`: final brief item shape.
- `references/candidate_pool_schema.json`: candidate pool shape.
- `references/default_rss_feeds.json`: default RSS/list source pool for fast daily runs.
- `references/accepted_brief_style.md`: adopted-title and viewpoint-card writing style.
- `references/insight_title_patterns.json`: title markers and weak-title diagnostics.
- `references/rsshub_routes.json`: RSSHub route catalog.
- `references/ai_target_sources_expanded.json`: targeted AI/web source pool.
- `references/wechat_public_accounts.json`: public-account lead pool.
- `references/wechat_source_routes.json`: routes for resolving public-account leads.

## External Tool Policy

- Do not install or run new third-party crawler code unless it has passed source, dependency, install-script, permission, and license review.
- RSSHub, RSS, NewsNow, WeChat search, and similar sources are discovery aids. Final facts should cite original or stable source URLs where possible.
- Prefer existing scripts in this skill over ad hoc code.
