# Chinese Supplier Company Background Check Skill (公司背调 / 海外宣传背调)

A reusable Codex Skill for **company background checks** focused on **Chinese suppliers / B2B prospects**.

It helps teams (including OKKI CRM users) quickly assess whether a company shows real overseas presence by combining:
- company name normalization
- brand guess inference
- public web evidence collection
- domain capture + tolerant fuzzy matching
- explainable overseas-promotion scoring

## Keywords (for search)

Chinese supplier background check, company due diligence, 公司背调, 企业背调, 海外宣传, 品牌出海验证, B2B lead enrichment, OKKI CRM 潜客筛选, OSINT company research

## What This Skill Solves

When you only have a company name (sometimes noisy), this skill can:
- strip location / industry / legal suffix noise from names
- infer likely brand labels
- collect evidence from public search results
- capture discovered domains and row-provided seed domains
- apply exact + fuzzy domain matching
- output a score and evidence summary for overseas promotion signals

This is designed for lawful business due diligence and lead-prioritization workflows.

## Main Features

- Single-company mode and batch mode (`csv/xlsx/xls/numbers`)
- Works directly on OKKI-scored files via one-command wrapper
- Domain extraction from row fields (`website/url/domain/email`)
- Forced domain recording in batch outputs (`captured_domains`)
- Fuzzy-tolerant match for near-similar brand/domain labels
- Explainable output with logic JSON

## Repository Layout

```text
skills/
  company-background-overseas-check/
    SKILL.md
    agents/openai.yaml
    scripts/
      company_background_checker.py
      run_okki_background_pipeline.py
    references/
      scoring-method.md
```

## Quick Start

### 1) Run Single Company Check

```bash
python3 skills/company-background-overseas-check/scripts/company_background_checker.py \
  --company "Shenzhen Anker Innovations Co., Ltd." \
  --seed-domain anker.com
```

### 2) Run Batch File Check

```bash
python3 skills/company-background-overseas-check/scripts/company_background_checker.py \
  /path/to/leads.csv \
  --company-column "company_name" \
  --domain-columns "website,email,domain" \
  -o ./leads_background_checked.csv
```

### 3) Run Directly on OKKI Output

```bash
python3 skills/company-background-overseas-check/scripts/run_okki_background_pipeline.py \
  /path/to/leads_okki_scored.csv
```

## Output Fields (Key)

- `brand_guesses`
- `search_queries`
- `seed_domains_from_row`
- `captured_domains`
- `matched_domains`
- `fuzzy_matched_domains`
- `official_site_domains`
- `overseas_channels`
- `overseas_promo_score`
- `overseas_promo_level`
- `evidence_summary`
- `top_evidence_urls`

## Logic Overview

1. Normalize company name
2. Generate candidate names (remove location/industry/legal suffix)
3. Infer brand guesses
4. Build multi-query search set
5. Parse public search evidence
6. Capture all usable domains
7. Match domains (exact + fuzzy)
8. Score overseas-promotion signals
9. Export enriched CSV + logic JSON

Detailed scoring rules: `skills/company-background-overseas-check/references/scoring-method.md`

## Safe Example

Example company (public, low-risk):
- `Shenzhen Anker Innovations Co., Ltd.`

The skill can identify likely official domains such as `anker.com`-related properties when evidence is available.

## Data Safety and Compliance

- Do not commit private customer lists, personal contact data, or regulated information.
- Keep example files sanitized and minimal.
- Respect platform ToS, local law, and internal compliance policies.
- Use this project for lawful OSINT and business due diligence only.

## Dependencies

- Python 3.9+
- Optional:
  - `pandas` + `openpyxl` for `xlsx/xls`
  - `numbers-parser` for `.numbers`

## Install as Codex Skill

Option A: copy this skill folder to `$CODEX_HOME/skills/`.

Option B: clone repository and use the skill directly from this repo path according to your Codex environment.

## Acknowledgement

This skill workflow is inspired by practical Sherlock-based due diligence workflows in supplier research contexts.

## License

MIT
