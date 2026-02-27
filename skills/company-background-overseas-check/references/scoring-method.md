# Scoring Method

This reference defines how `scripts/company_background_checker.py` computes overseas promotion evidence.

## Name Candidate Pipeline

For each company name:

1. Keep full original company name.
2. Remove legal suffixes:
   - English: `Co., Ltd`, `Limited`, `Inc`, `Corp`, `LLC`, `Group`, etc.
   - Chinese: `有限公司`, `股份有限公司`, `集团`, `公司`, etc.
3. Remove common location and industry tokens:
   - Location examples: `Shenzhen`, `Guangzhou`, `China`, `深圳`, `广州`
   - Industry examples: `Technology`, `Machinery`, `Trading`, `科技`, `机械`, `贸易`
4. Extract meaningful English tokens as possible brand hints.
5. Keep short Chinese blocks as alternative query terms.

The script outputs:
- `name_candidates` in logic JSON
- `brand_guesses` in CSV/JSON
- `seed_domains_from_row` in CSV/JSON (when batch rows contain website/email/domain info)

## Search Collection

The script queries DuckDuckGo Lite with combinations of:
- `"candidate" official website`
- `"candidate" linkedin`
- `"candidate" facebook`
- `"candidate" international`
- `"candidate" export`
- `"candidate" brand`

The query count is controlled by `--max-queries`.

## Evidence Signals

Signals used in scoring:

- Official domain evidence:
  - Non-directory, non-social domains that match candidate tokens.
  - Top-ranked domain under official-website queries.
- Overseas social channels:
  - LinkedIn, Facebook, Instagram, YouTube, X/Twitter, TikTok.
- Overseas wording:
  - `global`, `international`, `overseas`, `export`, `跨境`, `海外`, etc.
- Domain matching:
  - Exact match between captured domains and company/seed domain labels.
  - Fuzzy-tolerant match (string similarity + containment) for minor spelling variants.

## Score Bands

- `strong`: score >= 70
- `medium`: 45 <= score < 70
- `weak`: 20 <= score < 45
- `none`: score < 20

Score components are additive with caps:

- Official domains: +45
- Fallback candidate domains: +20 (if no official domain)
- Social channels: +12 each (max +30)
- Overseas keywords: weighted count (max +20)
- Bonus for cross-signal consistency: up to +10

## Practical Interpretation

- `strong`:
  - Usually has a probable official website + at least one overseas social signal.
- `medium`:
  - Often has partial evidence (official-like domain or several global/export hints).
- `weak`:
  - Sparse clues; often marketplace-only or directory-only traces.
- `none`:
  - No reliable public evidence found with current queries.

When confidence is low, expand query depth:
- increase `--max-queries`
- increase `--max-results-per-query`
- add manual query variants for specific products/brands

## Domain Recording in Batch Mode

In batch mode, the checker auto-detects domain-like columns (`website/url/domain/email/...`) unless `--domain-columns` is provided.

Output columns:
- `seed_domains_from_row`: domains parsed from row values.
- `captured_domains`: all non-directory domains seen in search + seed domains.
- `matched_domains`: captured domains that exact/fuzzy match company/domain seeds.
- `fuzzy_matched_domains`: matched domains that rely on fuzzy tolerance.
