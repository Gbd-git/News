---
name: news-brief-workflow
description: Produce reproducible Chinese daily news brief DOCX reports for policy, economy, technology, healthcare, consumption, employment, finance, investment, and trade. Use when Codex needs to run today's news, update a daily brief, or create a concise 20-item information bulletin with strict date windows, 150–180-character bodies, precise source attribution, one-expert-one-viewpoint writing, original links, and validation.
---

# News Brief Workflow

Produce a concise, traceable Chinese daily news brief. Treat factual accuracy, source-to-claim matching, and the 150–180-character body limit as hard delivery gates.

## Operating Defaults

- Date window:
  - Monday: use Saturday, Sunday, and Monday.
  - Tuesday–Friday: use the current day and previous day.
  - Weekend: ask for the intended brief date unless obvious.
- Deliver at least 20 qualified items. Never lower the minimum because collection is difficult.
- Use these default sections: 科技创新、医疗卫生、数字经济、服务业/消费、就业、货币金融/投资、外资外贸。
- Keep the source and original hyperlink under each item. Do not add a separate source list unless requested.
- Deliver a DOCX and visually inspect every rendered page before handoff.

## Fast Daily Run

When the user asks to “跑今天的新闻” or similar:

1. Run the discovery controller:

   ```bash
   python scripts/run_daily_brief.py --date YYYY-MM-DD --out-dir RUN_DIR
   ```

2. Read `scored_candidates_YYYY-MM-DD.json`:
   - screen only `screening_pool`;
   - read `top_candidates` and `balanced_candidates` first;
   - treat `lead_candidates` as clues requiring source replacement, viewpoint enrichment, or manual verification;
   - never draft from `rejected_candidates`.
3. Read `followup_search_tasks_YYYY-MM-DD.json` and fill only verified gaps:
   - thin sections;
   - missing national/global or industry-wide events;
   - missing named or institutional viewpoints;
   - over-concentrated sources;
   - items needing an original or more authoritative source.
4. Open the original page for every selected item. Verify the date, names, organization, figures, policy recommendations, and quoted meaning against that page.
5. Draft at least 20 items into `ITEMS.json` using `references/item_schema.json`.
6. Generate the DOCX:

   ```bash
   python scripts/generate_news_brief.py ITEMS.json --out OUTPUT.docx
   ```

7. Run the hard checks:

   ```bash
   python scripts/run_brief_checks.py ITEMS.json --docx OUTPUT.docx --min-items 20 --min-body-chars 150 --max-body-chars 180 --max-source-share 0.15
   ```

8. Render the DOCX and inspect every page. Fix clipping, overlap, duplicate labels, awkward breaks, unreadable links, and inconsistent spacing before delivery.

Manual fallback commands, if the controller fails:

- RSS collection: `scripts/collect_rss_candidates.py FEEDS.json --brief-date YYYY-MM-DD --window ... --out RAW.json --timeout 10 --max-per-source 25 --low-weight-max-per-source 12`
- RSSHub health: `scripts/check_rsshub_routes.py references/rsshub_routes.json --tier core_daily --timeout 8 --cache RUN_DIR/rsshub_health_cache.json --out RSSHUB_HEALTH.json`
- Candidate scoring: `scripts/score_candidates.py RAW.json RSSHUB_RAW.json --brief-date YYYY-MM-DD --window ... --top 80 --out SCORED.json`
- Follow-up tasks: `scripts/generate_followup_search_tasks.py SCORED.json --out FOLLOWUP_TASKS.json`

## Selection and Source Rules

- Apply a major-event-first gate before balancing sections. Prefer central policy, national/global macro data, cross-border developments, industry-wide structural changes, and events affecting a large market, population, supply chain, or regulatory regime.
- Aim for at least 70% national/international or clearly industry-wide items. Do not use weak local material to fill quotas.
- Keep a local case only when it is representative, first-of-kind, data-supported, or demonstrably reusable elsewhere. State that wider significance explicitly.
- Prefer first-party sources: regulators, ministries, statistical agencies, exchanges, associations, universities, international institutions, think tanks, and company releases.
- Use media and public-account material as discovery leads. Trace important facts to an original or stable source whenever feasible.
- Keep every item inside the active date window. Reject undated or outside-window material from a daily brief.
- Discover by event/topic/date, then enrich the selected topic with a relevant person or institution. Do not search by a famous name first.
- Aim for one item per source label, allow at most two, and keep every source below 15% of the final set.
- Do not use a page title that suggests a different topic. For newsletters or roundups, identify the relevant subsection or topic in the source label.
- Store `source` without the literal prefix `来源：`; the generator adds that label once.

## Core Writing Rules

- Count the body after removing whitespace. Every body must contain 150–180 characters. The title, metadata, viewpoint line, and original link do not count.
- Refine aggressively: remove background padding, repeated conclusions, long credentials, and generic transitions.
- Each item focuses on one expert or institution and one central viewpoint. Develop that viewpoint vertically; never compress several people’s opinions into one item.
- Preserve the source’s meaning exactly, especially figures, comparisons, causal claims, policy proposals, and time ranges. Do not strengthen, weaken, or synthesize claims beyond the source.
- For a named expert, display only `单位+姓名`. Put the affiliation in `viewpoint_org` and the bare name in `viewpoint_person`; the generator combines them. Remove titles, ranks, departments, schools, and stacked affiliations.
- For an official institutional position with no relevant named speaker, leave `viewpoint_person` empty and put the institution in `viewpoint_org`.
- Keep a visible `观点/判断：` line for every item. For a data alert, this may be a restrained fact-based judgment rather than an invented expert opinion.
- Use a judgment-bearing title, not a copied news headline.

## Three Default Writing Modes

Choose exactly one mode per item.

### 1. Problem-oriented

- Use a title such as “某问题引关注” or another clear problem-and-judgment formulation.
- State who identified the problem, then explain the problem and its main cause.
- End with concrete recommendations using “一是……；二是……；三是……” or clearly separated short-term and long-term actions.
- Attribute every recommendation to the same selected expert or institution.

### 2. Practice-oriented

- Describe a concrete practice by a place, organization, or company.
- Explain its practical meaning and the verified effect already achieved.
- End by stating the conditions under which the practice is reproducible and scalable. Do not call a case “可复制、可推广” without evidence.

### 3. Time-sensitive data alert

- Use for financial, monetary, market, trade, or other highly time-sensitive data.
- Write as a direct one-paragraph news alert: event, key figures, comparison or change, and the immediate implication.
- Keep analysis restrained. Do not force a long problem-cause-policy structure onto a data release.

Read `references/accepted_brief_style.md` when drafting or polishing. Read `references/insight_title_patterns.json` only when titles are weak or fail validation.

## Validation Rules

Hard gates:

- all required fields are present;
- at least 20 final items;
- every body is 150–180 characters after whitespace removal;
- every item has one visible `观点/判断：` label;
- every date is inside the active window;
- all intended sections are represented;
- no duplicate final URLs unless explicitly justified;
- no source value begins with `来源：`;
- no misleading source title or source-to-topic mismatch;
- source diversity passes the 15% share check;
- insight-title validation has no warnings;
- the DOCX contains the expected item count and original hyperlinks;
- every rendered page passes visual inspection.

Manual editorial audit:

- verify names, units, numbers, policy proposals, and attribution against the original page;
- confirm each item contains only one expert/institution and one central viewpoint;
- confirm expert attribution is only `单位+姓名`;
- confirm the chosen writing mode fits the material;
- confirm no phrase implies stronger certainty than the source;
- confirm no duplicate “来源：” label appears.

Soft gates:

- fewer than 70% major national/global or industry-wide events;
- fewer than 50% recent attributable viewpoints from authoritative institutions or relevant experts;
- excessive ordinary local events;
- RSSHub route failures that do not affect the final verified set.

## Reference Files

- `references/item_schema.json`: final brief item shape.
- `references/candidate_pool_schema.json`: candidate-pool shape.
- `references/default_rss_feeds.json`: default RSS/list source pool.
- `references/accepted_brief_style.md`: required concise writing modes and examples.
- `references/insight_title_patterns.json`: title diagnostics.
- `references/rsshub_routes.json`: RSSHub route catalog.
- `references/ai_target_sources_expanded.json`: targeted AI/web source pool.
- `references/wechat_public_accounts.json`: public-account lead pool.
- `references/wechat_source_routes.json`: routes for resolving public-account leads.

## External Tool Policy

- Do not install or run new third-party crawler code without reviewing source, dependencies, install scripts, permissions, and license.
- Treat RSSHub, RSS, NewsNow, WeChat search, and similar feeds as discovery aids.
- Prefer this skill’s scripts over ad hoc replacements.
