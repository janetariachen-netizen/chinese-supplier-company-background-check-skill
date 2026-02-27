#!/usr/bin/env python3
"""
Company background checker for overseas promotion signals.

Capabilities:
- Analyze one company name or a batch file (CSV/XLSX/XLS/Numbers).
- Generate company name variants by removing location / industry / legal suffix tokens.
- Infer possible brand names from cleaned company names and discovered domains.
- Search public web results via DuckDuckGo Lite.
- Score overseas promotion evidence (official site, social channels, global/export keywords).
- Export a result CSV and a logic JSON.
"""

from __future__ import annotations

import argparse
import csv
import html
import json
import re
import time
import unicodedata
import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import dataclass, asdict
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Iterable, Optional
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, quote_plus, unquote, urlparse
from urllib.request import Request, urlopen

try:  # Optional dependency for xlsx/xls support.
    import pandas as pd  # type: ignore
except Exception:  # pragma: no cover
    pd = None


USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
)

SUPPORTED_SUFFIXES = {".csv", ".xlsx", ".xls", ".numbers"}

COMPANY_HEADER_PATTERNS = [
    "company name",
    "company",
    "company_name",
    "account name",
    "organization",
    "supplier",
    "factory",
    "brand",
    "客户名称",
    "公司名称",
    "企业名称",
    "公司",
    "企业",
    "品牌",
]

DOMAIN_HEADER_PATTERNS = [
    "website",
    "web site",
    "site",
    "url",
    "domain",
    "homepage",
    "官网",
    "网址",
    "网站",
    "域名",
    "邮箱",
    "email",
    "mail",
]

LEGAL_SUFFIX_EN_PATTERNS = [
    r"co\.?\s*,?\s*ltd\.?",
    r"co\.?\s*limited",
    r"company\s+limited",
    r"limited",
    r"ltd\.?",
    r"inc\.?",
    r"incorporated",
    r"corp\.?",
    r"corporation",
    r"llc",
    r"plc",
    r"group",
    r"holdings?",
]

LEGAL_SUFFIX_ZH_TOKENS = {
    "有限责任公司",
    "股份有限公司",
    "有限公司",
    "集团有限公司",
    "集团",
    "公司",
    "实业",
    "工厂",
    "厂",
}

LOCATION_TOKENS_EN = {
    "china",
    "chinese",
    "shenzhen",
    "guangzhou",
    "dongguan",
    "foshan",
    "zhongshan",
    "ningbo",
    "yiwu",
    "wenzhou",
    "fujian",
    "zhejiang",
    "jiangsu",
    "shanghai",
    "beijing",
    "qingdao",
    "suzhou",
    "hangzhou",
    "xiamen",
    "taizhou",
    "tianjin",
    "chaozhou",
    "jinhua",
}

LOCATION_TOKENS_ZH = {
    "中国",
    "深圳",
    "广州",
    "东莞",
    "佛山",
    "中山",
    "宁波",
    "义乌",
    "温州",
    "福建",
    "浙江",
    "江苏",
    "上海",
    "北京",
    "青岛",
    "苏州",
    "杭州",
    "厦门",
    "台州",
    "天津",
    "潮州",
    "金华",
}

INDUSTRY_TOKENS_EN = {
    "technology",
    "tech",
    "electronic",
    "electronics",
    "machinery",
    "machine",
    "industrial",
    "industry",
    "manufacturing",
    "manufacturer",
    "textile",
    "garment",
    "apparel",
    "trading",
    "import",
    "export",
    "new",
    "energy",
    "solar",
    "battery",
    "equipment",
    "hardware",
    "software",
    "intelligent",
    "automation",
    "medical",
    "chemical",
    "plastics",
    "metal",
    "furniture",
    "lighting",
    "supplier",
}

INDUSTRY_TOKENS_ZH = {
    "科技",
    "技术",
    "电子",
    "电器",
    "机械",
    "机电",
    "设备",
    "制造",
    "制造业",
    "实业",
    "工贸",
    "贸易",
    "进出口",
    "新能源",
    "纺织",
    "服饰",
    "家居",
    "照明",
    "五金",
    "塑胶",
    "化工",
    "医药",
    "生物",
    "智能",
    "自动化",
    "供应链",
}

EN_STOPWORDS = (
    LOCATION_TOKENS_EN
    | INDUSTRY_TOKENS_EN
    | {
        "co",
        "company",
        "ltd",
        "limited",
        "inc",
        "corp",
        "llc",
        "group",
        "the",
        "and",
        "for",
        "of",
        "to",
        "in",
    }
)

SEARCH_ENGINE_DOMAIN = "duckduckgo.com"

SOCIAL_DOMAIN_TO_CHANNEL = {
    "linkedin.com": "linkedin",
    "facebook.com": "facebook",
    "instagram.com": "instagram",
    "youtube.com": "youtube",
    "x.com": "x",
    "twitter.com": "x",
    "tiktok.com": "tiktok",
}

GENERIC_DIRECTORY_DOMAINS = {
    "alibaba.com",
    "1688.com",
    "made-in-china.com",
    "globalsources.com",
    "ec21.com",
    "tradekey.com",
    "yellowpages.com",
    "dnb.com",
    "bloomberg.com",
    "crunchbase.com",
    "zoominfo.com",
    "importyeti.com",
    "opencorporates.com",
    "wikipedia.org",
}

OVERSEAS_KEYWORDS = {
    "global",
    "worldwide",
    "international",
    "overseas",
    "export",
    "distributor",
    "wholesale",
    "cross-border",
    "foreign",
    "海外",
    "国际",
    "出口",
    "全球",
    "跨境",
}

DDG_RESULT_LINK_RE = re.compile(
    r"<a[^>]*class=['\"]result-link['\"][^>]*href=['\"](?P<href>[^'\"]+)['\"][^>]*>(?P<title>.*?)</a>",
    re.IGNORECASE | re.DOTALL,
)
DDG_RESULT_SNIPPET_RE = re.compile(
    r"<td[^>]*class=['\"]result-snippet['\"][^>]*>(?P<snippet>.*?)</td>",
    re.IGNORECASE | re.DOTALL,
)
HTML_TAG_RE = re.compile(r"<[^>]+>")
MULTI_SPACE_RE = re.compile(r"\s+")
EN_WORD_RE = re.compile(r"[a-z0-9][a-z0-9&.\-]{1,}")
ZH_BLOCK_RE = re.compile(r"[\u4e00-\u9fff]{2,20}")
EMAIL_DOMAIN_RE = re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9.-]+\.[A-Za-z]{2,24})")
DOMAIN_IN_TEXT_RE = re.compile(
    r"(?:https?://)?(?:www\.)?([a-z0-9][a-z0-9-]{0,62}(?:\.[a-z0-9][a-z0-9-]{0,62})+)",
    re.IGNORECASE,
)

LEGAL_SUFFIX_EN_RE = re.compile(
    r"\b(?:%s)\b" % "|".join(LEGAL_SUFFIX_EN_PATTERNS),
    re.IGNORECASE,
)
DROP_TOKEN_EN_RE = re.compile(
    r"\b(?:%s)\b"
    % "|".join(
        sorted(
            map(
                re.escape,
                LOCATION_TOKENS_EN | INDUSTRY_TOKENS_EN | {"city", "province", "china-based"},
            ),
            key=len,
            reverse=True,
        )
    ),
    re.IGNORECASE,
)


@dataclass
class SearchResult:
    query: str
    rank: int
    title: str
    url: str
    domain: str
    snippet: str


def dedupe_keep_order(values: Iterable[Any]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for value in values:
        if value is None:
            continue
        item = str(value).strip()
        if not item:
            continue
        if item in seen:
            continue
        seen.add(item)
        ordered.append(item)
    return ordered


def normalize_text(value: Any) -> str:
    if value is None:
        return ""
    text = unicodedata.normalize("NFKC", str(value))
    text = text.replace("\u3000", " ")
    text = re.sub(r"[()（）\[\]{}<>【】]+", " ", text)
    text = re.sub(r"[,，;；/|\\]+", " ", text)
    text = re.sub(r"[.]+", " ", text)
    text = MULTI_SPACE_RE.sub(" ", text)
    return text.strip(" -_")


def normalize_header(value: Any) -> str:
    text = normalize_text(value).lower()
    text = re.sub(r"[_\-.]+", "", text)
    text = re.sub(r"\s+", "", text)
    return text


def infer_company_column(headers: list[str]) -> Optional[str]:
    best: Optional[str] = None
    best_score = 0.0
    for header in headers:
        norm = normalize_header(header)
        if not norm:
            continue
        score = 0.0
        for pattern in COMPANY_HEADER_PATTERNS:
            pn = normalize_header(pattern)
            if pn and pn in norm:
                score += len(pn)
        if norm in {"company", "companyname", "公司名称", "企业名称", "客户名称"}:
            score += 100
        if score > best_score:
            best = header
            best_score = score
    return best


def remove_zh_tokens(text: str, tokens: set[str]) -> str:
    output = text
    for token in sorted(tokens, key=len, reverse=True):
        output = output.replace(token, " ")
    return output


def remove_legal_suffix(text: str) -> str:
    output = LEGAL_SUFFIX_EN_RE.sub(" ", text)
    output = remove_zh_tokens(output, LEGAL_SUFFIX_ZH_TOKENS)
    return normalize_text(output)


def strip_noise_tokens(text: str) -> str:
    output = DROP_TOKEN_EN_RE.sub(" ", text)
    output = remove_zh_tokens(output, LOCATION_TOKENS_ZH)
    output = remove_zh_tokens(output, INDUSTRY_TOKENS_ZH)
    return normalize_text(output)


def english_tokens(text: str) -> list[str]:
    return [token.lower() for token in EN_WORD_RE.findall(text.lower())]


def meaningful_english_tokens(text: str) -> list[str]:
    output: list[str] = []
    for token in english_tokens(text):
        cleaned = token.strip(".-")
        if len(cleaned) < 3:
            continue
        if cleaned in EN_STOPWORDS:
            continue
        output.append(cleaned)
    return dedupe_keep_order(output)


def generate_company_candidates(company_name: str) -> list[str]:
    original = normalize_text(company_name)
    if not original:
        return []

    candidates: list[str] = [original]

    no_legal = remove_legal_suffix(original)
    if no_legal and no_legal.lower() != original.lower():
        candidates.append(no_legal)

    stripped = strip_noise_tokens(no_legal or original)
    if stripped and stripped.lower() not in {item.lower() for item in candidates}:
        candidates.append(stripped)

    inside_parentheses = re.findall(r"[（(]([^()（）]{2,40})[)）]", company_name)
    for part in inside_parentheses:
        normalized = normalize_text(part)
        if normalized:
            candidates.append(normalized)

    basis = stripped or no_legal or original
    en_terms = meaningful_english_tokens(basis)
    if en_terms:
        candidates.extend(en_terms[:3])
        if len(en_terms) >= 2:
            candidates.append(" ".join(en_terms[:2]))

    zh_terms = ZH_BLOCK_RE.findall(basis)
    candidates.extend(zh_terms[:3])

    normalized_candidates: list[str] = []
    for candidate in dedupe_keep_order(candidates):
        normalized = normalize_text(candidate)
        if len(normalized) < 2:
            continue
        normalized_candidates.append(normalized)

    return dedupe_keep_order(normalized_candidates)[:8]


def clean_html_fragment(fragment: str) -> str:
    text = HTML_TAG_RE.sub(" ", fragment)
    text = html.unescape(text)
    text = MULTI_SPACE_RE.sub(" ", text)
    return text.strip()


def normalize_url(url: str) -> str:
    parsed = urlparse(url)
    if not parsed.scheme:
        return url
    scheme = parsed.scheme.lower()
    netloc = parsed.netloc.lower()
    path = parsed.path or "/"
    if path != "/" and path.endswith("/"):
        path = path[:-1]
    rebuilt = f"{scheme}://{netloc}{path}"
    if parsed.query:
        rebuilt += f"?{parsed.query}"
    return rebuilt


def decode_ddg_url(href: str) -> str:
    raw_href = html.unescape(href.strip())
    if raw_href.startswith("//"):
        raw_href = f"https:{raw_href}"
    elif raw_href.startswith("/"):
        raw_href = f"https://{SEARCH_ENGINE_DOMAIN}{raw_href}"

    parsed = urlparse(raw_href)
    if parsed.netloc.endswith(SEARCH_ENGINE_DOMAIN) and parsed.path.startswith("/l/"):
        params = parse_qs(parsed.query)
        uddg = params.get("uddg")
        if uddg:
            return unquote(uddg[0])
    return raw_href


def extract_domain(url: str) -> str:
    try:
        host = urlparse(url).netloc.lower()
    except Exception:
        return ""
    if host.startswith("www."):
        host = host[4:]
    return host.strip(".")


def normalize_domain(raw: str) -> str:
    text = (raw or "").strip().lower()
    text = text.strip(".,;:!?()[]{}<>\"'")
    if "@" in text and not text.startswith("http"):
        text = text.split("@")[-1]
    if "://" in text:
        return extract_domain(text)
    if text.startswith("www."):
        text = text[4:]
    return text.strip(".")


def infer_domain_columns(headers: list[str]) -> list[str]:
    picked: list[str] = []
    for header in headers:
        norm = normalize_header(header)
        if not norm:
            continue
        for pattern in DOMAIN_HEADER_PATTERNS:
            if normalize_header(pattern) in norm:
                picked.append(header)
                break
    return dedupe_keep_order(picked)


def parse_columns_arg(raw: Optional[str]) -> list[str]:
    if not raw:
        return []
    parts = re.split(r"[,|;]+", raw)
    return dedupe_keep_order(part.strip() for part in parts if part and part.strip())


def extract_domains_from_text_value(value: Any) -> list[str]:
    text = str(value or "").strip()
    if not text:
        return []
    domains: list[str] = []
    for email_domain in EMAIL_DOMAIN_RE.findall(text):
        domain = normalize_domain(email_domain)
        if "." in domain:
            domains.append(domain)
    for match in DOMAIN_IN_TEXT_RE.findall(text):
        domain = normalize_domain(match)
        if "." in domain:
            domains.append(domain)
    return dedupe_keep_order(domains)


def extract_seed_domains_from_row(row: dict[str, Any], domain_columns: list[str]) -> list[str]:
    domains: list[str] = []
    for column in domain_columns:
        if column not in row:
            continue
        domains.extend(extract_domains_from_text_value(row.get(column)))
    return dedupe_keep_order(domains)


def second_level_label(domain: str) -> str:
    parts = domain.split(".")
    if len(parts) < 2:
        return domain
    return parts[-2]


def fetch_url(url: str, timeout: float) -> str:
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept-Language": "en-US,en;q=0.8"})
    with urlopen(request, timeout=timeout) as response:  # nosec B310
        payload = response.read()
        content_type = response.headers.get("Content-Type", "")
        encoding = "utf-8"
        match = re.search(r"charset=([a-zA-Z0-9_\-]+)", content_type)
        if match:
            encoding = match.group(1)
        return payload.decode(encoding, "ignore")


def parse_ddg_lite_results(raw_html: str, query: str, max_results: int) -> list[SearchResult]:
    parsed_results: list[SearchResult] = []
    seen_urls: set[str] = set()

    for rank, match in enumerate(DDG_RESULT_LINK_RE.finditer(raw_html), start=1):
        href = decode_ddg_url(match.group("href"))
        if not href.startswith("http"):
            continue

        normalized_url = normalize_url(href)
        if normalized_url in seen_urls:
            continue

        title = clean_html_fragment(match.group("title"))
        snippet = ""
        lookahead = raw_html[match.end() : match.end() + 1200]
        snippet_match = DDG_RESULT_SNIPPET_RE.search(lookahead)
        if snippet_match:
            snippet = clean_html_fragment(snippet_match.group("snippet"))

        domain = extract_domain(normalized_url)
        if not domain:
            continue

        parsed_results.append(
            SearchResult(
                query=query,
                rank=rank,
                title=title,
                url=normalized_url,
                domain=domain,
                snippet=snippet,
            )
        )
        seen_urls.add(normalized_url)
        if len(parsed_results) >= max_results:
            break

    return parsed_results


def search_ddg_lite(query: str, max_results: int, timeout: float) -> list[SearchResult]:
    search_url = f"https://lite.duckduckgo.com/lite/?q={quote_plus(query)}"
    try:
        page = fetch_url(search_url, timeout=timeout)
    except (URLError, HTTPError, TimeoutError):
        return []
    except Exception:
        return []
    return parse_ddg_lite_results(page, query=query, max_results=max_results)


def search_bing_rss(query: str, max_results: int, timeout: float) -> list[SearchResult]:
    rss_url = f"https://www.bing.com/search?format=rss&q={quote_plus(query)}"
    try:
        xml_text = fetch_url(rss_url, timeout=timeout)
    except (URLError, HTTPError, TimeoutError):
        return []
    except Exception:
        return []

    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return []

    parsed_results: list[SearchResult] = []
    seen_urls: set[str] = set()
    for rank, item in enumerate(root.findall("./channel/item"), start=1):
        raw_url = (item.findtext("link") or "").strip()
        title = normalize_text(item.findtext("title") or "")
        snippet = normalize_text(item.findtext("description") or "")
        if not raw_url:
            continue

        normalized_url = normalize_url(raw_url)
        if normalized_url in seen_urls:
            continue
        domain = extract_domain(normalized_url)
        if not domain:
            continue

        parsed_results.append(
            SearchResult(
                query=query,
                rank=rank,
                title=title,
                url=normalized_url,
                domain=domain,
                snippet=snippet,
            )
        )
        seen_urls.add(normalized_url)
        if len(parsed_results) >= max_results:
            break
    return parsed_results


def search_public_web(query: str, max_results: int, timeout: float) -> list[SearchResult]:
    # Prefer Bing RSS for stable parsing, then fallback to DDG lite scraping.
    bing_results = search_bing_rss(query=query, max_results=max_results, timeout=timeout)
    if bing_results:
        return bing_results
    return search_ddg_lite(query=query, max_results=max_results, timeout=timeout)


def build_queries(candidates: list[str], max_queries: int) -> list[str]:
    if not candidates:
        return []

    def candidate_priority(candidate: str) -> tuple[int, int, int]:
        words = english_tokens(candidate)
        noise = 0
        for word in words:
            if word in LOCATION_TOKENS_EN or word in INDUSTRY_TOKENS_EN or word in EN_STOPWORDS:
                noise += 1
        for token in LOCATION_TOKENS_ZH | INDUSTRY_TOKENS_ZH:
            if token in candidate:
                noise += 1
        meaningful = len(meaningful_english_tokens(candidate))
        return (noise, -meaningful, len(candidate))

    primary = candidates[0]
    ranked = sorted(candidates, key=candidate_priority)
    base = ranked[0]
    alternative = ranked[1] if len(ranked) > 1 else base
    base_terms = meaningful_english_tokens(base)
    core_term = base_terms[0] if base_terms else ""
    queue: list[str] = []
    if core_term:
        queue.extend(
            [
                f"{core_term} official website",
                f"{core_term} linkedin",
                f"{core_term} facebook",
            ]
        )
    queue.extend(
        [
            f"{base} official website",
            f"{base} linkedin",
            f"{base} facebook",
            f"{base} international",
            f"{base} export",
            f"{alternative} brand",
        ]
    )
    if primary and primary.lower() != base.lower():
        if candidate_priority(primary)[0] <= 1:
            queue.insert(0, f"{primary} official website")
        else:
            queue.append(f"{primary} official website")

    if core_term:
        queue.append(f"{core_term} international")
    return dedupe_keep_order(queue)[:max_queries]


def detect_social_channel(domain: str) -> Optional[str]:
    for key, channel in SOCIAL_DOMAIN_TO_CHANNEL.items():
        if domain == key or domain.endswith(f".{key}"):
            return channel
    return None


def is_generic_directory_domain(domain: str) -> bool:
    for generic in GENERIC_DIRECTORY_DOMAINS:
        if domain == generic or domain.endswith(f".{generic}"):
            return True
    return False


def has_overseas_keywords(text: str) -> list[str]:
    lowered = text.lower()
    hits = [keyword for keyword in OVERSEAS_KEYWORDS if keyword.lower() in lowered]
    return dedupe_keep_order(hits)


def tokenize_candidate_labels(candidates: list[str]) -> set[str]:
    labels: set[str] = set()
    for candidate in candidates:
        for token in meaningful_english_tokens(candidate):
            if len(token) >= 3:
                labels.add(token)
    return labels


def fuzzy_token_match(a: str, b: str) -> bool:
    left = (a or "").lower().strip()
    right = (b or "").lower().strip()
    if not left or not right:
        return False
    if left == right:
        return True
    if len(left) >= 4 and left in right:
        return True
    if len(right) >= 4 and right in left:
        return True
    if min(len(left), len(right)) < 4:
        return False
    threshold = 0.80 if max(len(left), len(right)) <= 6 else 0.74
    return SequenceMatcher(None, left, right).ratio() >= threshold


def domain_match_type(domain: str, seed_tokens: set[str], seed_domains: list[str]) -> str:
    label = second_level_label(domain).lower()
    if len(label) < 3:
        return "none"

    for seed_domain in seed_domains:
        seed_norm = normalize_domain(seed_domain)
        if not seed_norm:
            continue
        if domain == seed_norm or domain.endswith(f".{seed_norm}") or seed_norm.endswith(f".{domain}"):
            return "exact"
        seed_label = second_level_label(seed_norm).lower()
        if label == seed_label:
            return "exact"
        if len(seed_label) >= 4 and (seed_label in label or label in seed_label):
            return "exact"

    for token in seed_tokens:
        if token == label:
            return "exact"
        if len(token) >= 4 and (token in label or label in token):
            return "exact"

    fuzzy_pool: set[str] = set(seed_tokens)
    fuzzy_pool.update(second_level_label(normalize_domain(d)).lower() for d in seed_domains if normalize_domain(d))
    for token in fuzzy_pool:
        if fuzzy_token_match(label, token):
            return "fuzzy"
    return "none"


def is_official_domain_candidate(
    result: SearchResult,
    seed_tokens: set[str],
    seed_domains: list[str],
    all_text: str,
) -> bool:
    domain = result.domain
    if not domain:
        return False
    if domain.endswith(SEARCH_ENGINE_DOMAIN):
        return False
    if detect_social_channel(domain):
        return False
    if is_generic_directory_domain(domain):
        return False

    label = second_level_label(domain).lower()
    if len(label) < 3:
        return False

    match_type = domain_match_type(domain=domain, seed_tokens=seed_tokens, seed_domains=seed_domains)
    if match_type in {"exact", "fuzzy"}:
            return True

    # Fallback only for Chinese-only names where english seed tokens are absent.
    query_lower = result.query.lower()
    if not seed_tokens and "official website" in query_lower and result.rank <= 2:
        if "official" in all_text.lower() or "官网" in all_text:
            return True

    if not seed_tokens and "official" in all_text.lower():
        return True

    return False


def domain_matches_seed(domain: str, seed_tokens: set[str], seed_domains: list[str]) -> bool:
    return domain_match_type(domain=domain, seed_tokens=seed_tokens, seed_domains=seed_domains) in {
        "exact",
        "fuzzy",
    }


def infer_brand_guesses(
    candidates: list[str], results: list[SearchResult], seed_tokens: set[str], seed_domains: list[str]
) -> list[str]:
    guesses: list[str] = []

    # Candidate-derived guesses
    for candidate in candidates[1:]:
        normalized = normalize_text(candidate)
        if not normalized:
            continue
        guesses.append(normalized)

    # Domain-derived guesses
    domain_counter: Counter[str] = Counter()
    for result in results:
        if detect_social_channel(result.domain):
            continue
        if is_generic_directory_domain(result.domain):
            continue
        label = second_level_label(result.domain).lower()
        if len(label) < 3 or label.isdigit():
            continue
        if not domain_matches_seed(result.domain, seed_tokens, seed_domains):
            continue
        domain_counter[label] += 1

    for label, _count in domain_counter.most_common(4):
        formatted = label.upper() if len(label) <= 5 else label.title()
        guesses.append(formatted)

    return dedupe_keep_order(guesses)[:6]


def summarize_evidence(
    official_domains: list[str],
    channels: list[str],
    keyword_counter: Counter[str],
) -> str:
    parts: list[str] = []
    if official_domains:
        parts.append(f"official domains: {', '.join(official_domains[:3])}")
    if channels:
        parts.append(f"overseas channels: {', '.join(channels)}")
    if keyword_counter:
        top_keywords = [key for key, _ in keyword_counter.most_common(5)]
        parts.append(f"keywords: {', '.join(top_keywords)}")
    if not parts:
        return "No strong overseas promotion evidence found from current search results."
    return "; ".join(parts)


def score_overseas_signal(
    official_domains: list[str],
    candidate_domains: list[str],
    channels: list[str],
    keyword_counter: Counter[str],
) -> tuple[int, str]:
    score = 0
    if official_domains:
        score += 45
    elif candidate_domains:
        score += 20

    score += min(len(channels) * 12, 30)

    keyword_types = len(keyword_counter)
    keyword_volume = sum(keyword_counter.values())
    score += min(keyword_types * 4 + keyword_volume, 20)

    if official_domains and channels:
        score += 5
    if len(set(candidate_domains)) >= 3:
        score += 5

    score = min(score, 100)
    if score >= 70:
        level = "strong"
    elif score >= 45:
        level = "medium"
    elif score >= 20:
        level = "weak"
    else:
        level = "none"
    return score, level


def analyze_company(
    company_name: str,
    max_queries: int,
    max_results_per_query: int,
    timeout: float,
    sleep_seconds: float,
    seed_domains: Optional[list[str]] = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    normalized = normalize_text(company_name)
    if not normalized:
        empty_record = {
            "source_company_name": company_name,
            "normalized_company_name": "",
            "brand_guesses": "",
            "search_queries": "",
            "seed_domains_from_row": "",
            "official_site_domains": "",
            "captured_domains": "",
            "matched_domains": "",
            "fuzzy_matched_domains": "",
            "overseas_channels": "",
            "overseas_promo_score": 0,
            "overseas_promo_level": "none",
            "evidence_summary": "Empty company name.",
            "top_evidence_urls": "",
        }
        return empty_record, {"company": company_name, "error": "empty company name"}

    candidates = generate_company_candidates(normalized)
    row_seed_domains = dedupe_keep_order(normalize_domain(d) for d in (seed_domains or []) if normalize_domain(d))
    if row_seed_domains:
        domain_terms = [second_level_label(domain) for domain in row_seed_domains if second_level_label(domain)]
        candidates = dedupe_keep_order(candidates + domain_terms)
    queries = build_queries(candidates, max_queries=max_queries)

    all_results: list[SearchResult] = []
    for index, query in enumerate(queries):
        results = search_public_web(
            query=query,
            max_results=max_results_per_query,
            timeout=timeout,
        )
        all_results.extend(results)
        if index < len(queries) - 1 and sleep_seconds > 0:
            time.sleep(sleep_seconds)

    # Dedupe results by URL while preserving order.
    deduped_results: list[SearchResult] = []
    seen_urls: set[str] = set()
    for result in all_results:
        if result.url in seen_urls:
            continue
        seen_urls.add(result.url)
        deduped_results.append(result)

    seed_tokens = tokenize_candidate_labels(candidates)
    seed_tokens.update(
        second_level_label(domain)
        for domain in row_seed_domains
        if second_level_label(domain) and len(second_level_label(domain)) >= 3
    )
    official_domains: list[str] = []
    candidate_domains: list[str] = []
    captured_domains: list[str] = []
    matched_domains: list[str] = []
    fuzzy_matched_domains: list[str] = []
    channels: list[str] = []
    keyword_counter: Counter[str] = Counter()
    evidence_urls: list[str] = []

    for result in deduped_results:
        social_channel = detect_social_channel(result.domain)
        combined_text = f"{result.title} {result.snippet}"
        keyword_hits = has_overseas_keywords(combined_text)
        for keyword in keyword_hits:
            keyword_counter[keyword] += 1

        if social_channel:
            channels.append(social_channel)
            evidence_urls.append(result.url)
            continue

        if result.domain and not is_generic_directory_domain(result.domain):
            captured_domains.append(result.domain)

            match_type = domain_match_type(
                domain=result.domain, seed_tokens=seed_tokens, seed_domains=row_seed_domains
            )
            if match_type in {"exact", "fuzzy"}:
                candidate_domains.append(result.domain)
                matched_domains.append(result.domain)
                if match_type == "fuzzy":
                    fuzzy_matched_domains.append(result.domain)

            if is_official_domain_candidate(result, seed_tokens, row_seed_domains, combined_text):
                official_domains.append(result.domain)
                evidence_urls.append(result.url)
            elif keyword_hits:
                evidence_urls.append(result.url)

    captured_domains = dedupe_keep_order(captured_domains + row_seed_domains)
    official_domains = dedupe_keep_order(official_domains)
    candidate_domains = dedupe_keep_order(candidate_domains)
    matched_domains = dedupe_keep_order(matched_domains + official_domains + row_seed_domains)
    fuzzy_matched_domains = dedupe_keep_order(fuzzy_matched_domains)
    channels = dedupe_keep_order(channels)
    evidence_urls = dedupe_keep_order(evidence_urls)

    brand_guesses = infer_brand_guesses(
        candidates, deduped_results, seed_tokens=seed_tokens, seed_domains=row_seed_domains
    )
    score, level = score_overseas_signal(
        official_domains=official_domains,
        candidate_domains=candidate_domains,
        channels=channels,
        keyword_counter=keyword_counter,
    )

    record = {
        "source_company_name": company_name,
        "normalized_company_name": normalized,
        "brand_guesses": " | ".join(brand_guesses),
        "search_queries": " | ".join(queries),
        "seed_domains_from_row": " | ".join(row_seed_domains),
        "official_site_domains": " | ".join(official_domains[:5]),
        "captured_domains": " | ".join(captured_domains[:12]),
        "matched_domains": " | ".join(matched_domains[:12]),
        "fuzzy_matched_domains": " | ".join(fuzzy_matched_domains[:12]),
        "overseas_channels": " | ".join(channels),
        "overseas_promo_score": score,
        "overseas_promo_level": level,
        "evidence_summary": summarize_evidence(official_domains, channels, keyword_counter),
        "top_evidence_urls": " | ".join(evidence_urls[:8]),
    }

    logic = {
        "company": company_name,
        "normalized_company_name": normalized,
        "name_candidates": candidates,
        "brand_guesses": brand_guesses,
        "queries": queries,
        "seed_domains_from_row": row_seed_domains,
        "official_site_domains": official_domains,
        "captured_domains": captured_domains,
        "matched_domains": matched_domains,
        "fuzzy_matched_domains": fuzzy_matched_domains,
        "candidate_domains": candidate_domains,
        "overseas_channels": channels,
        "keyword_hits": dict(keyword_counter),
        "score": score,
        "level": level,
        "results": [asdict(result) for result in deduped_results],
    }
    return record, logic


def read_csv_rows(path: Path) -> list[dict[str, Any]]:
    encodings = ["utf-8-sig", "utf-8", "gb18030"]
    last_error: Optional[Exception] = None
    for encoding in encodings:
        try:
            with path.open("r", encoding=encoding, newline="") as handle:
                reader = csv.DictReader(handle)
                fieldnames = [field for field in (reader.fieldnames or []) if field is not None]
                rows: list[dict[str, Any]] = []
                for row in reader:
                    normalized_row: dict[str, Any] = {}
                    for key, value in row.items():
                        if key is None:
                            continue
                        normalized_row[str(key)] = value

                    extras = row.get(None)
                    if extras:
                        extra_values = [str(item).strip() for item in extras if str(item).strip()]
                        if extra_values:
                            if len(fieldnames) == 1 and fieldnames[0] in normalized_row:
                                base = str(normalized_row.get(fieldnames[0], "") or "").strip()
                                normalized_row[fieldnames[0]] = (
                                    f"{base},{','.join(extra_values)}".strip(",")
                                )
                            else:
                                normalized_row["_extra_unparsed"] = " | ".join(extra_values)
                    rows.append(normalized_row)
                return rows
        except Exception as exc:
            last_error = exc
            continue
    if last_error:
        raise last_error
    raise RuntimeError(f"Failed to read CSV file: {path}")


def read_numbers_rows(path: Path) -> list[dict[str, Any]]:
    try:
        from numbers_parser import Document  # type: ignore
    except Exception as exc:  # pragma: no cover
        raise RuntimeError(
            "Reading .numbers requires numbers-parser. Install with: pip install numbers-parser"
        ) from exc

    doc = Document(str(path))
    for sheet in doc.sheets:
        for table in sheet.tables:
            rows = table.rows(values_only=True)
            if not rows:
                continue
            headers = [str(cell or "").strip() for cell in rows[0]]
            if not any(headers):
                continue
            output_rows: list[dict[str, Any]] = []
            for row in rows[1:]:
                output_rows.append(
                    {
                        headers[index]: (row[index] if index < len(row) else "")
                        for index in range(len(headers))
                    }
                )
            return output_rows
    return []


def read_table_rows(path: Path, sheet_name: Optional[str]) -> list[dict[str, Any]]:
    suffix = path.suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        raise ValueError(f"Unsupported input type: {suffix}. Supported: {sorted(SUPPORTED_SUFFIXES)}")

    if suffix == ".csv":
        return read_csv_rows(path)

    if suffix == ".numbers":
        return read_numbers_rows(path)

    if suffix in {".xlsx", ".xls"}:
        if pd is None:
            raise RuntimeError(
                "Reading xlsx/xls requires pandas. Install with: pip install pandas openpyxl"
            )
        dataframe = pd.read_excel(path, sheet_name=sheet_name or 0).fillna("")
        return dataframe.to_dict(orient="records")

    raise ValueError(f"Unsupported input type: {suffix}")


def write_csv_rows(path: Path, rows: list[dict[str, Any]], field_order: Optional[list[str]] = None) -> None:
    if not rows:
        path.write_text("", encoding="utf-8")
        return

    if field_order is None:
        field_order = list(rows[0].keys())
    extras = [key for row in rows for key in row.keys() if key and key not in field_order]
    field_order = field_order + dedupe_keep_order(extras)

    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=field_order)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in field_order if key})


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Background-check company names for overseas promotion evidence."
    )
    parser.add_argument(
        "input_file",
        nargs="?",
        help="Input file path (csv/xlsx/xls/numbers) with company rows.",
    )
    parser.add_argument(
        "--company",
        help="Single company name to analyze.",
    )
    parser.add_argument(
        "--company-column",
        help="Column name for company in batch mode. If omitted, infer from headers.",
    )
    parser.add_argument(
        "--sheet",
        help="Excel sheet name/index label (optional).",
    )
    parser.add_argument(
        "--domain-columns",
        help="Batch mode: comma-separated columns to extract seed domains (website/url/email/domain).",
    )
    parser.add_argument(
        "--seed-domain",
        action="append",
        default=[],
        help="Single mode: provide one or multiple known domains as matching seeds.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="Limit batch rows for quick testing. 0 means no limit.",
    )
    parser.add_argument(
        "--max-queries",
        type=int,
        default=6,
        help="Maximum queries per company.",
    )
    parser.add_argument(
        "--max-results-per-query",
        type=int,
        default=5,
        help="Maximum search results parsed per query.",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=15.0,
        help="HTTP timeout seconds for each query.",
    )
    parser.add_argument(
        "--sleep",
        type=float,
        default=0.7,
        help="Sleep seconds between queries to reduce throttling.",
    )
    parser.add_argument(
        "-o",
        "--output",
        help="Output CSV path.",
    )
    parser.add_argument(
        "--logic-output",
        help="Output JSON path for detailed logic.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    if bool(args.input_file) == bool(args.company):
        raise SystemExit("Provide exactly one of: input_file OR --company")

    logic_payload: dict[str, Any] = {
        "skill": "company-background-overseas-check",
        "version": "1.0.0",
        "mode": "single" if args.company else "batch",
        "records": [],
    }

    if args.company:
        record, logic = analyze_company(
            company_name=args.company,
            max_queries=max(1, args.max_queries),
            max_results_per_query=max(1, args.max_results_per_query),
            timeout=max(3.0, args.timeout),
            sleep_seconds=max(0.0, args.sleep),
            seed_domains=args.seed_domain,
        )

        output_path = Path(args.output) if args.output else Path("company_background_single.csv")
        logic_path = Path(args.logic_output) if args.logic_output else output_path.with_suffix(
            ".logic.json"
        )

        write_csv_rows(output_path, [record])
        logic_payload["records"].append(logic)
        logic_path.write_text(json.dumps(logic_payload, ensure_ascii=False, indent=2), encoding="utf-8")

        print(f"[OK] analyzed 1 company")
        print(f"[OK] csv output: {output_path}")
        print(f"[OK] logic output: {logic_path}")
        return 0

    input_path = Path(args.input_file)
    if not input_path.exists():
        raise SystemExit(f"Input file not found: {input_path}")

    source_rows = read_table_rows(input_path, sheet_name=args.sheet)
    if not source_rows:
        raise SystemExit(f"No data rows found in: {input_path}")

    headers = list(source_rows[0].keys())
    company_column = args.company_column or infer_company_column(headers)
    if not company_column:
        raise SystemExit(
            "Cannot infer company column. Pass --company-column explicitly (e.g. --company-column 'Company Name')."
        )
    if company_column not in headers:
        raise SystemExit(f"Company column not found in file headers: {company_column}")

    rows_to_process = source_rows[: args.limit] if args.limit and args.limit > 0 else source_rows
    user_domain_columns = parse_columns_arg(args.domain_columns)
    if user_domain_columns:
        missing_columns = [column for column in user_domain_columns if column not in headers]
        if missing_columns:
            raise SystemExit(f"Domain column(s) not found in file headers: {', '.join(missing_columns)}")
        domain_columns = user_domain_columns
    else:
        domain_columns = infer_domain_columns(headers)

    output_rows: list[dict[str, Any]] = []
    for index, row in enumerate(rows_to_process, start=1):
        company_value = row.get(company_column, "")
        extras = row.get(None)
        if extras and isinstance(extras, list):
            company_value = f"{company_value},{','.join(str(item) for item in extras if item)}"
        company_name = str(company_value or "").strip(" ,")
        row_seed_domains = extract_seed_domains_from_row(row, domain_columns)
        record, logic = analyze_company(
            company_name=company_name,
            max_queries=max(1, args.max_queries),
            max_results_per_query=max(1, args.max_results_per_query),
            timeout=max(3.0, args.timeout),
            sleep_seconds=max(0.0, args.sleep),
            seed_domains=row_seed_domains,
        )
        merged = {str(key): value for key, value in row.items() if key is not None}
        merged.update(record)
        output_rows.append(merged)
        logic_payload["records"].append(logic)
        print(
            f"[{index}/{len(rows_to_process)}] {company_name or '<empty>'} -> "
            f"{record['overseas_promo_level']} (domains={len(row_seed_domains)} captured={len(record['captured_domains'].split(' | ')) if record['captured_domains'] else 0})"
        )

    if args.output:
        output_path = Path(args.output)
    else:
        output_path = input_path.with_name(f"{input_path.stem}_background_checked.csv")
    logic_path = Path(args.logic_output) if args.logic_output else output_path.with_suffix(".logic.json")

    output_fields = list(headers) + [
        "source_company_name",
        "normalized_company_name",
        "brand_guesses",
        "search_queries",
        "seed_domains_from_row",
        "official_site_domains",
        "captured_domains",
        "matched_domains",
        "fuzzy_matched_domains",
        "overseas_channels",
        "overseas_promo_score",
        "overseas_promo_level",
        "evidence_summary",
        "top_evidence_urls",
    ]
    write_csv_rows(output_path, output_rows, field_order=dedupe_keep_order(output_fields))
    logic_payload["input_file_name"] = input_path.name
    logic_payload["company_column"] = company_column
    logic_payload["domain_columns"] = domain_columns
    logic_payload["processed_rows"] = len(rows_to_process)
    logic_path.write_text(json.dumps(logic_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"[OK] processed rows: {len(rows_to_process)}")
    print(f"[OK] company column: {company_column}")
    print(f"[OK] csv output: {output_path}")
    print(f"[OK] logic output: {logic_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
