"""Reads config, fetches live jobs, and applies location / title-family / skill filters."""

from __future__ import annotations

import html as html_mod
import re
import time
import warnings
from pathlib import Path
from typing import Any, Collection

import requests
import yaml

import workday_cache

from closed_posting import ClosedPosting
from workday_inventory import WorkdayPage, complete_inventory
from fetcher import _HEADERS, PartialIndiaInventory, RateLimitError, fetch_jobs

_DETAIL_BASE = "https://apply.careers.microsoft.com/api/apply/v2/jobs"

# ---------------------------------------------------------------------------
# Config helpers
# ---------------------------------------------------------------------------


def load_config(path: str | Path) -> dict[str, Any]:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


# ---------------------------------------------------------------------------
# Text helpers
# ---------------------------------------------------------------------------


def _strip_html(raw: str) -> str:
    """Strip HTML tags and decode entities, returning a single whitespace-normalised string."""
    text = re.sub(r"<[^>]+>", " ", raw)
    text = html_mod.unescape(text)
    return " ".join(text.split())


def _normalize_text(text: str) -> str:
    """Normalise text so equivalent phrasings compare equal.

    Applied to both the job text and every search term before comparison, so
    whichever side uses an alias the match still fires.

    Transformations (in order):
      - Lowercase
      - ASP.NET → aspnet  (must precede the general .NET rule)
      - .NET (and variants) → dotnet
      - C# / C-Sharp / CSharp → csharp  (must precede hyphen normalisation)
      - Hyphens → spaces  (full-stack → full stack)
      - Roman numeral level suffixes: III → 3, II → 2  (whole word)
    """
    t = text.lower()
    # .NET family — ASP.NET first so it isn't partially consumed by the .NET rule
    t = t.replace("asp.net", "aspnet")
    t = re.sub(r"\.net\b", "dotnet", t)
    t = re.sub(r"\bdot\s+net\b", "dotnet", t)
    # C# family — before hyphen normalisation so "c-sharp" → "csharp" not "c sharp"
    t = re.sub(r"\bc#", "csharp", t)
    t = t.replace("c-sharp", "csharp")
    # Hyphens → spaces (covers full-stack, full-time, etc.)
    t = t.replace("-", " ")
    # Roman numeral level suffixes (whole word, already lowercased)
    t = re.sub(r"\biii\b", "3", t)
    t = re.sub(r"\bii\b", "2", t)
    return t


_OPTIONAL_SECTION_MARKERS = (
    "nice to have",
    "nice-to-have",
    "good to have",
    "good-to-have",
    "bonus points",
    "bonus if",
    "would be a plus",
    "a plus if",
    "optional skills",
)


def _strip_optional_sections(text: str) -> str:
    """Truncate *text* at the first unambiguous "not required" section heading.

    Real production false positive (Citi, 2026-09-09): a Core Java/Spring Boot
    role got tagged [AI / ML / Python] purely because its "Nice to Have"
    section named "RAG (Retrieval-Augmented Generation)" as optional tooling
    exposure, not an actual job requirement. Used only for primary_skills /
    require_tech_in_description matching -- the broad `skills` gate still
    reads the full text.

    Deliberately narrow: only headings that unambiguously mean "not required"
    are cut. "Preferred Qualifications" is intentionally NOT in this list --
    several real AI/.NET roles genuinely gate their core stack behind that
    heading (see PLAYBOOK.md), so cutting there would trade this false
    positive for new false negatives.
    """
    lowered = text.lower()
    cut_at = len(text)
    for marker in _OPTIONAL_SECTION_MARKERS:
        idx = lowered.find(marker)
        if idx != -1:
            cut_at = min(cut_at, idx)
    return text[:cut_at]


# Matches any years-of-experience mention in a JD (required OR preferred sections).
# Captures the lower bound so a range like "5-10" yields 5, not 10.
_YOE_RE = re.compile(
    r"(?:minimum\s+(?:of\s+)?|at\s+least\s+)?"
    r"(\d{1,2})\s*(?:\+|or\s+more|\s*[-–]\s*\d{1,2})?\s*"
    r"(?:years?|yrs?)\s+(?:of\s+)?"
    # Qualifier words that can precede "experience", e.g. "10+ years of
    # professional software development experience" or "relevant industry
    # experience". Kept as a whitelist (not a generic "any word(s)"
    # wildcard) so the filter stays tight and doesn't start matching
    # unrelated "N years ... <two random words> ... experience" phrasing.
    r"(?:(?:relevant|total|professional|work|industry|software|development|"
    r"technical|engineering|coding|programming|hands-on|it)\s+){0,3}"
    r"experience\b",
    re.IGNORECASE,
)
_MAX_EXPERIENCE_YEARS = 10  # reject jobs whose minimum required YOE reaches this


def _requires_excessive_experience(description: str) -> bool:
    """True if the JD mentions 10+ years anywhere, including preferred/nice-to-have."""
    return any(
        int(m.group(1)) >= _MAX_EXPERIENCE_YEARS
        for m in _YOE_RE.finditer(description)
    )


def _contains_any(text: str, terms: list[str]) -> bool:
    """Normalised substring check: does *text* contain at least one item from *terms*?"""
    normed = _normalize_text(text)
    return any(_normalize_text(t) in normed for t in terms)


def _contains_any_whole_word(text: str, terms: list[str]) -> bool:
    """Normalised whole-word/phrase check: does *text* contain any of *terms*
    with a word boundary on both sides (not embedded in a longer word)?

    Used for exclude_terms, where a plain substring check has real false
    positives short single-word terms are prone to — "VP" inside "AVP"/"SVP",
    "director" inside "Active Directory" (see PLAYBOOK "Batch Onboarding
    Wave 1/2"). title_family/skills/primary_skills deliberately keep plain
    substring matching instead (e.g. "SDE" must still match inside "SDE2").
    """
    normed = _normalize_text(text)
    for t in terms:
        normed_term = _normalize_text(t)
        if re.search(rf"\b{re.escape(normed_term)}\b", normed):
            return True
    return False


# ---------------------------------------------------------------------------
# Individual filter predicates (pure functions, easy to unit-test)
# ---------------------------------------------------------------------------


def is_india_job(job: dict) -> bool:
    """True if the job's location string mentions India."""
    return "india" in job["location"].lower()


def passes_title_family_check(job: dict, title_family: list[str]) -> bool:
    """True if the job title belongs to the software-engineer family.

    Matching is fully normalised (case, hyphens, numeral variants, C#/.NET aliases).
    No specific seniority level is required — any level in the family passes.
    """
    return _contains_any(job["title"], title_family)


def passes_exclude_check(job: dict, exclude_terms: list[str]) -> bool:
    """True if the job title contains *none* of the configured exclude terms
    as a whole word/phrase (not embedded inside an unrelated word)."""
    return not _contains_any_whole_word(job["title"], exclude_terms)


def matches_skills(description: str, skills: list[str]) -> bool:
    """True if the plain-text description mentions at least one required skill."""
    return _contains_any(description, skills)


def _near_miss_line(tag: str, job: dict, extra: str = "", source_label: str = "") -> str:
    """Format one near-miss log line, tagged and carrying enough job identity
    (company, id, location) for offline audit tooling (see
    ``near_miss_audit.py``) to reconstruct which real posting each rejection
    refers to without changing any pass/fail decision made above.

    The company label is embedded in every line, not inferred from
    surrounding print-order, because ``run_all.py`` runs multiple companies'
    pipelines concurrently in threads sharing one stdout — their near-miss
    blocks can interleave in the captured log."""
    parts = [f"[{tag}]".ljust(16), job["title"]]
    if extra:
        parts.append(f"({extra})")
    parts.append(
        f"[co={source_label or '?'} id={job.get('id', '')} loc={job.get('location', '')}]"
    )
    return " ".join(parts)


def _derive_tags(normed_description: str, primary_skill_groups: dict[str, list[str]]) -> list[str]:
    """Return the name of every primary_skills group with a hit in *normed_description*.

    *normed_description* must already be normalised (see ``_normalize_text``); each
    group's own terms are normalised here before comparison. A job can carry more
    than one tag if it genuinely mentions terms from multiple groups (e.g. a hybrid
    role) — that's surfaced as-is in the outgoing alert rather than picking one.
    """
    return [
        name
        for name, terms in primary_skill_groups.items()
        if any(_normalize_text(t) in normed_description for t in terms)
    ]


def _title_track_tags(title: str, normed_description: str, tracks: dict[str, dict]) -> list[str]:
    """Return every title track whose title AND description terms both match.

    Title terms match whole words, so "AI" does not match inside "Maintenance".
    """
    return [
        name
        for name, track in tracks.items()
        if _contains_any_whole_word(title, track["title"])
        and any(_normalize_text(t) in normed_description for t in track["description"])
    ]


# ---------------------------------------------------------------------------
# Detail fetcher
# ---------------------------------------------------------------------------


def _ef_id_from_url(application_url: str) -> str:
    """Extract the numeric Eightfold job ID from the application URL.

    e.g. 'https://apply.careers.microsoft.com/careers/job/12345?domain=...' → '12345'
    """
    return application_url.split("/careers/job/")[1].split("?")[0]


def fetch_job_description(application_url: str, timeout: int = 20) -> str:
    """Fetch the full job description (plain text) for a single job.

    Uses the Eightfold detail endpoint; strips HTML before returning.
    """
    ef_id = _ef_id_from_url(application_url)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        r = requests.get(
            f"{_DETAIL_BASE}/{ef_id}",
            headers=_HEADERS,
            params={"domain": "microsoft.com"},
            timeout=timeout,
            verify=False,
        )
    r.raise_for_status()
    raw_html = r.json().get("job_description", "")
    return _strip_html(raw_html)


# ---------------------------------------------------------------------------
# Main orchestrator
# ---------------------------------------------------------------------------


def find_matching_jobs(
    config_path_or_cfg,   # str | Path for existing callers; dict for new multi-board callers
    fetcher=None,         # None → use module-level MS functions; pass optum_fetcher for Optum
    known_ids: Collection[str] | None = None,
    *,
    source_label: str = "",
) -> tuple[int, list[dict]]:
    """Fetch all jobs from the API, apply every filter, and return results.

    Returns
    -------
    total_fetched : int
        Total unique jobs retrieved across all keyword/location combinations.
    matched : list[dict]
        Jobs that passed every filter.  Each dict has the standard five fields
        plus a ``description`` key with the plain-text job description, and a
        ``tags`` key (list[str]) naming which ``primary_skills`` group(s) it
        matched on — e.g. ``[".NET / C#"]`` or ``["AI / ML / Python"]`` — or
        ``["Unverified"]`` if the description fetch failed and no skill check
        actually ran.
    """
    cfg = (
        config_path_or_cfg
        if isinstance(config_path_or_cfg, dict)
        else load_config(config_path_or_cfg)
    )
    _fetch_jobs     = fetcher.fetch_jobs            if fetcher else fetch_jobs
    _fetch_desc     = fetcher.fetch_job_description if fetcher else fetch_job_description
    _RateLimitError = fetcher.RateLimitError        if fetcher else RateLimitError
    keywords: list[str] = cfg["search"]["keywords"]
    locations: list[str] = cfg["search"].get("locations", [])
    exclude_locs: list[str] = [loc.lower() for loc in cfg["search"].get("exclude_locations", [])]
    matching: dict = cfg.get("matching", {})
    skills: list[str] = matching.get("skills", [])
    # A mapping of tag name -> hard-skill terms (e.g. ".NET / C#", "AI / ML / Python").
    # Flattened into a plain list for the pass/fail check below; kept as a mapping
    # so a matched job can also be tagged with which group(s) it hit on.
    primary_skill_groups: dict[str, list[str]] = matching.get("primary_skills", {}) or {}
    primary_skills: list[str] = [term for terms in primary_skill_groups.values() for term in terms]
    title_tracks: dict[str, dict] = matching.get("title_tracks", {}) or {}
    title_family: list[str] = matching.get("title_family", [])
    exclude: list[str] = matching.get("exclude_terms", [])

    # --- Step 1: Fetch & deduplicate across all keyword × location combinations ---
    # Empty locations list means fetch without a location filter (date sort works).
    # A non-empty list drives one search pass per location value.
    _PAGE_SIZE = 20
    _MAX_LISTINGS_PER_COMBO: int = cfg["search"].get("max_listings", 500)
    _INTER_PAGE_DELAY: float = cfg["search"].get("inter_page_delay", 1.5)

    fetched_ids: set[str] = set()
    all_jobs: list[dict] = []
    last_search_error: Exception | None = None
    completed_searches = 0
    ms_inventory = getattr(fetcher, "microsoft_india_inventory", None)
    if source_label == "Microsoft" and callable(ms_inventory) and not locations and len(keywords) > 1:
        try:
            inventory = ms_inventory(_MAX_LISTINGS_PER_COMBO, _INTER_PAGE_DELAY)
        except PartialIndiaInventory as exc:
            all_jobs = exc.jobs
            last_search_error = exc
            keywords = []
        except _RateLimitError:
            raise
        except Exception as exc:
            print(f"[Microsoft] India search unavailable, retaining keyword searches: {exc}")
        else:
            if inventory:
                print(f"[Microsoft] Verified full India inventory of {len(inventory)} postings")
                all_jobs = inventory
                keywords = []
    if (getattr(fetcher, "INDIA_INVENTORY", False) is True
            and len(keywords) > 1 and locations == ["India"]):
        try:
            inventory = complete_inventory(_fetch_jobs, "India", _MAX_LISTINGS_PER_COMBO, _INTER_PAGE_DELAY)
        except Exception as exc:
            print(f"[{source_label}] India inventory unavailable, retaining keyword searches: {exc}")
            if "429" in str(exc):
                time.sleep(15)
        else:
            if inventory:
                print(f"[{source_label}] Verified full India inventory of {len(inventory)} postings")
                all_jobs = inventory
                keywords = []
    # Native Workday fetchers already retry individual HTTP requests. Give
    # a throttled tenant one cooldown per scan. Subsequent keywords can
    # still succeed, so never abort them based on an earlier keyword.
    cooled_down = False
    for keyword in keywords:
        for location in (locations or [""]):
            start = 0
            declared_total = None
            first_page = True
            while start < _MAX_LISTINGS_PER_COMBO:
                if not first_page:
                    time.sleep(_INTER_PAGE_DELAY)
                first_page = False
                try:
                    page = _fetch_jobs(keyword, location, num=_PAGE_SIZE, start=start)
                except _RateLimitError as exc:
                    if re.search(r"Workday: 429 rate-limited$", str(exc)):
                        if not cooled_down:
                            cooled_down = True
                            print(f"[{source_label}] Workday 429, pausing 30s before retrying offset {start}")
                            time.sleep(30)
                            continue
                    last_search_error = exc
                    print(
                        f"  [warn] [{source_label or 'matcher'}] rate-limited for '{keyword}' / '{location}' "
                        f"after {start} results — {exc}; skipping remaining pages"
                    )
                    break
                except Exception as exc:
                    last_search_error = exc
                    # Fetchers only convert *some* persistent failures into
                    # RateLimitError (e.g. a 429). An occasional HTTP 200 with
                    # an empty/non-JSON body -- observed intermittently under
                    # load -- raises a raw JSONDecodeError instead, which used
                    # to propagate uncaught and crash this company's entire
                    # pipeline. Treat any other exception the same as a rate
                    # limit: stop paginating this keyword/location, keep going.
                    print(
                        f"  [warn] [{source_label or 'matcher'}] search fetch failed for '{keyword}' / '{location}' "
                        f"after {start} results — {exc}; skipping remaining pages"
                    )
                    break
                # A global Workday page may have no Indian roles. Offsets and
                # completion refer to provider rows, not the filtered subset.
                count = len(page)
                if isinstance(page, WorkdayPage):
                    count = page.raw_count
                    if start == 0 and type(page.total) is int and page.total > 0:
                        declared_total = page.total
                if not count:
                    if declared_total and start < declared_total:
                        last_search_error = ValueError(f"Inventory ended at {start} of {declared_total}")
                        break
                    completed_searches += 1
                    break
                for job in page:
                    if job["id"] not in fetched_ids:
                        fetched_ids.add(job["id"])
                        all_jobs.append(job)
                start += count
                if declared_total and start >= declared_total:
                    completed_searches += 1
                    break

    if last_search_error is not None and not all_jobs and not completed_searches:
        raise RuntimeError(f"Every job search failed: {last_search_error}") from last_search_error
    if last_search_error is not None:
        print(f"[{source_label or 'matcher'}] Search coverage incomplete: {last_search_error}")
    total_fetched = len(all_jobs)

    # Sort newest-first; YYYY-MM-DD strings are lexicographically correct
    all_jobs.sort(key=lambda j: j["posting_date"], reverse=True)

    if all_jobs:
        print(
            f"Fetched {total_fetched} unique jobs — "
            f"newest: {all_jobs[0]['posting_date']}, "
            f"oldest: {all_jobs[-1]['posting_date']}"
        )

    # --- Step 2: Quick title/location filters (no extra HTTP calls) ---
    candidates: list[dict] = []
    filtered_out: list[str] = []
    known_ids = set(known_ids or ())
    known_candidates = 0
    enrich = vars(fetcher).get("enrich_candidate") if hasattr(fetcher, "__dict__") else None
    enriched_ids = set()
    for job in all_jobs:
        if not is_india_job(job):
            continue
        if exclude_locs and any(loc in job["location"].lower() for loc in exclude_locs):
            continue
        if not passes_exclude_check(job, exclude):
            filtered_out.append(_near_miss_line("exclude", job, source_label=source_label))
            continue
        if not passes_title_family_check(job, title_family):
            filtered_out.append(
                _near_miss_line("title family", job, source_label=source_label)
            )
            continue
        if enrich:
            try:
                job = enrich(job, timeout=15)
            except ClosedPosting:
                continue
            except _RateLimitError as exc:
                print(f"[warn] [{source_label}] candidate lookup failed: {exc}")
                filtered_out.append(_near_miss_line("unverified", job, source_label=source_label))
                continue
            if not is_india_job(job) or any(loc in job["location"].lower() for loc in exclude_locs):
                continue
            if job["id"] in enriched_ids:
                continue
            enriched_ids.add(job["id"])
        # Known jobs cannot generate another alert.  Prune them only after the
        # cheap filters so fetched/matching diagnostics remain useful, but
        # before the comparatively expensive description request.
        if job["id"] in known_ids:
            known_candidates += 1
            continue
        candidates.append(job)

    if known_candidates:
        print(
            f"Skipped {known_candidates} already-seen candidate(s) before "
            "description fetch"
        )

    # --- Step 3: Skill filter — fetch description only for remaining candidates ---
    # Each fetch gets one retry and a short inter-request delay to stay friendly
    # under the heavier load that pagination introduced.
    _TIMEOUT = 15       # seconds per attempt
    _RETRIES = 1        # one retry after the initial attempt
    _INTER_DELAY = 0.5  # seconds between consecutive detail fetches
    _RETRY_DELAY = 1.0  # seconds to wait before the retry attempt

    matched: list[dict] = []
    consecutive_throttles = 0
    paused_error = None
    deferred = 0
    hits = 0
    for i, job in enumerate(candidates):
        inline = job.get("description")
        if not isinstance(inline, str) or not inline.strip():
            inline = None
        cache_path = None if inline else workday_cache.cache_file(source_label, job)
        cached = workday_cache.read(cache_path, throttled=paused_error is not None)
        if paused_error is not None and not (inline or cached):
            deferred += 1
            continue
        if cached:
            hits += 1
            inline = cached
        if i > 0 and not inline:
            time.sleep(_INTER_DELAY)

        # Fetch with retry; stays None if all attempts fail.
        # optum_fetcher returns (description, posting_date); MS fetcher returns str.
        _fetch_result = inline
        last_exc: Exception | None = None
        for attempt in range(0 if inline else 1 + _RETRIES):
            try:
                _fetch_result = _fetch_desc(
                    job["application_url"], timeout=_TIMEOUT
                )
                last_exc = None
            except ClosedPosting as exc:
                last_exc = exc
                break
            except Exception as exc:
                last_exc = exc
                _fetch_result = None

            if (last_exc and "429" in str(last_exc)
                    and ".myworkdayjobs.com/" in job["application_url"]
                    and source_label not in {"Accenture", "Maersk", "JLL"}):
                from _gcc_workday_html import published_detail, RateLimitError as PublicBoardError
                try:
                    _fetch_result = published_detail(job["application_url"], _TIMEOUT)
                except (ValueError, TypeError, AttributeError, KeyError, PublicBoardError):
                    # Keep the original throttle for the consecutive-failure limit.
                    break
                last_exc = None

            # A 200 response with no extractable description (e.g. a transient
            # bot-check/CDN page swapped in for the real one) is retried just
            # like an exception — otherwise a single bad response silently
            # becomes an [Unverified] alert instead of a real skill match.
            _desc_so_far = (
                _fetch_result[0] if isinstance(_fetch_result, tuple) else _fetch_result
            )
            if _desc_so_far:
                break
            if attempt < _RETRIES:
                time.sleep(_RETRY_DELAY)

        if isinstance(last_exc, ClosedPosting):
            consecutive_throttles = 0
            print(f"[{source_label}] Employer confirmed closure of {job['id']}")
            continue
        # Inventory is always live. Reuse an identical listing's prior body
        # only after throttling, without extending its original timestamp.
        if last_exc and "429" in str(last_exc) and cache_path and not _fetch_result:
            cached = workday_cache.read(cache_path, throttled=True)
            if cached:
                _fetch_result = cached
                print(f"[{source_label}] HTTP 429, reused description under 24h for {job['id']}")
        if isinstance(_fetch_result, tuple):
            description, fetched_date = _fetch_result
            if fetched_date:
                job["posting_date"] = fetched_date
        else:
            description = _fetch_result

        if cache_path and not cached and description:
            workday_cache.write(cache_path, description,
                                fetched_date if isinstance(_fetch_result, tuple) else "")
        if not description:
            throttled = isinstance(last_exc, _RateLimitError) and "429" in str(last_exc)
            consecutive_throttles = consecutive_throttles + 1 if throttled else 0
            if consecutive_throttles >= 5:
                # Stop sending requests, but never discard later inline or
                # recently verified descriptions for live listings.
                paused_error = last_exc
            reason = f": {last_exc}" if last_exc else " (API returned empty body)"
            print(
                f"  [warn] description unavailable for '{job['title']}'"
                f"{reason} — skipping"
            )
            filtered_out.append(
                _near_miss_line("unverified", job, source_label=source_label)
            )
            continue

        consecutive_throttles = 0
        normed_desc = _normalize_text(description)
        required_normed_desc = _normalize_text(_strip_optional_sections(description))

        if _requires_excessive_experience(description):
            filtered_out.append(
                _near_miss_line("10+ yoe", job, source_label=source_label)
            )
            continue
        found = [s for s in skills if _normalize_text(s) in normed_desc]
        non_react = [s for s in found if _normalize_text(s) != "react"]
        primary_found = (
            [s for s in primary_skills if _normalize_text(s) in required_normed_desc]
            if primary_skills else non_react  # empty primary_skills → no extra check
        )
        title_tags = _title_track_tags(job["title"], normed_desc, title_tracks)
        if non_react and (primary_found or title_tags):
            tags = _derive_tags(required_normed_desc, primary_skill_groups)
            tags += [tag for tag in title_tags if tag not in tags]
            matched.append({**job, "description": description, "tags": tags,
                            "title_match": bool(title_tags)})
        elif non_react:  # broad skills only (Azure/Angular/TypeScript etc.)
            filtered_out.append(
                _near_miss_line(
                    "broad-only",
                    job,
                    extra=f"skills={','.join(non_react)}",
                    source_label=source_label,
                )
            )
        elif found:  # React is the only match
            filtered_out.append(
                _near_miss_line("react-only", job, source_label=source_label)
            )
        else:
            filtered_out.append(
                _near_miss_line(
                    "skill",
                    job,
                    extra=f"desc={len(description)} chars, skills_found=none",
                    source_label=source_label,
                )
            )

    if paused_error is not None:
        message = (f"[{source_label or 'matcher'}] Five consecutive HTTP 429 detail failures "
                   f"after retries, deferring {deferred} remaining candidates to the next scan")
        if not matched:
            raise RuntimeError(message) from paused_error
        print(f"[warn] Partial coverage: {message}")
    if hits:
        print(f"[{source_label}] Reused {hits} recent public descriptions")
    if filtered_out:
        print("India jobs filtered out (near-misses):")
        for line in filtered_out:
            print(f"  {line}")

    return total_fetched, matched
