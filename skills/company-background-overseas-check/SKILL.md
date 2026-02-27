---
name: company-background-overseas-check
description: Background-check Chinese supplier or B2B company names (single or batch from CSV/XLSX/XLS/Numbers), infer possible brand names by stripping location/industry/legal suffixes, search public web evidence, and score whether the company has overseas promotion presence (official site, global/export messaging, overseas social channels). Use when users want due diligence on OKKI CRM potential customer companies or supplier lists.
---

# Company Background Overseas Check

## Overview

Use this skill to run lightweight company due diligence with a focus on overseas promotion signals.  
It supports both single company names and batch tables (for example OKKI CRM lead lists).

## Workflow

1. Prepare input:
- Single company name: use `--company`.
- Batch file: provide `csv/xlsx/xls/numbers` with a company column.

2. Run the checker script:
- Script path: `scripts/company_background_checker.py`
- Output:
  - Result CSV with score and evidence fields.
  - Logic JSON with name-candidate inference, search queries, and parsed search results.

3. Review key fields:
- `brand_guesses`
- `official_site_domains`
- `overseas_channels`
- `overseas_promo_score`
- `overseas_promo_level`
- `evidence_summary`

4. Tune depth when needed:
- Increase `--max-queries`.
- Increase `--max-results-per-query`.
- Use `--company-column` explicitly if header inference is ambiguous.

## Commands

Single company:

```bash
python3 scripts/company_background_checker.py --company "Shenzhen Anker Innovations Co., Ltd."
```

Single company with custom output:

```bash
python3 scripts/company_background_checker.py \
  --company "Guangzhou XXX Technology Co., Ltd." \
  -o ./xxx_background.csv \
  --logic-output ./xxx_background.logic.json
```

Single company with known domain seeds (for tolerant matching):

```bash
python3 scripts/company_background_checker.py \
  --company "Shenzhen XXX Innovations Co., Ltd." \
  --seed-domain xxx.com \
  --seed-domain xxx-tech.com
```

Batch file:

```bash
python3 scripts/company_background_checker.py /path/to/okki_leads.csv
```

Batch file with explicit company column and faster smoke test:

```bash
python3 scripts/company_background_checker.py /path/to/okki_leads.xlsx \
  --company-column "Company Name" \
  --limit 20 \
  --max-queries 5 \
  --max-results-per-query 4 \
  -o ./okki_leads_background_checked.csv
```

Batch file with explicit domain seed columns (website/email/domain):

```bash
python3 scripts/company_background_checker.py /path/to/okki_leads.csv \
  --company-column "company_name" \
  --domain-columns "website,email,domain" \
  -o ./okki_leads_background_checked.csv
```

One-command pipeline for OKKI output:

```bash
python3 scripts/run_okki_background_pipeline.py /path/to/leads_okki_scored.csv
```

## Input Expectations

- Preferred column names include:
  - `Company Name`
  - `company`
  - `客户名称`
  - `公司名称`
- If no obvious header exists, pass `--company-column` directly.

## Output Fields

Added fields in result CSV:

- `source_company_name`
- `normalized_company_name`
- `brand_guesses`
- `search_queries`
- `seed_domains_from_row`
- `official_site_domains`
- `captured_domains` (always record discovered/seed domains)
- `matched_domains` (exact + fuzzy)
- `fuzzy_matched_domains`
- `overseas_channels`
- `overseas_promo_score` (0-100)
- `overseas_promo_level` (`strong` / `medium` / `weak` / `none`)
- `evidence_summary`
- `top_evidence_urls`

## References

- Scoring details and interpretation:
  - `references/scoring-method.md`
