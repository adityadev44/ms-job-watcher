"""Run registered company watchers with bounded concurrency."""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed, wait
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, str(Path(__file__).parent))

import _workday_gate
import notifier
import run_company
from company_registry import COMPANY_REGISTRY

_ROOT = Path(__file__).parent.parent
_DEFAULT_CONFIG = _ROOT / "config.yaml"
_DEFAULT_WORKERS = 10
# With ~500 third-party career sites, a handful are always down, throttling or
# blocking hosted runners. Fail the run only when failures look systemic.
_DEFAULT_MAX_FAILURE_RATIO = 0.25


def _worker_default() -> int:
    raw = os.getenv("JOB_WATCHER_WORKERS", str(_DEFAULT_WORKERS))
    try:
        value = int(raw)
    except ValueError:
        return _DEFAULT_WORKERS
    return value if value > 0 else _DEFAULT_WORKERS


def _positive_int(value: str) -> int:
    parsed = int(value)
    if parsed < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return parsed


def _selected_companies(groups: list[list[str]] | None) -> list[str]:
    if not groups:
        return sorted(COMPANY_REGISTRY)
    requested = []
    for group in groups:
        for value in group:
            requested.extend(part.strip() for part in value.split(",") if part.strip())
    unknown = sorted(set(requested) - COMPANY_REGISTRY.keys())
    if unknown:
        raise ValueError(f"unknown companies: {', '.join(unknown)}")
    # Stable order and de-duplication make both execution logs and summaries predictable.
    return sorted(set(requested))


def validate_companies(companies: list[str], config_path: Path) -> dict[str, str]:
    """Validate config sections and fetcher contracts without making web requests."""
    errors: dict[str, str] = {}
    try:
        whole_config = run_company.load_config(config_path)
    except Exception as exc:
        return {slug: f"config could not be loaded: {exc}" for slug in companies}

    for slug in companies:
        spec = COMPANY_REGISTRY[slug]
        try:
            run_company._pipeline_config(whole_config, spec)
            run_company._load_fetcher(spec)
        except Exception as exc:
            errors[slug] = str(exc)
    return errors


_RUN_COMPANY_SCRIPT = Path(__file__).parent / "run_company.py"


# Share a small worker budget across Workday tenants to reduce simultaneous
# requests. Keep unrelated boards moving while these sources back off.
# These start only once every other Workday source has finished, so they cannot
# affect it. Most of their failures are a Cloudflare bot check, not a rate limit.
_WORKDAY_LAST = frozenset("""
alcon amlrightsource arcticwolf assetmark bp candescent insulet onemagnify proofpoint
samsungelectronics sandvik siliconlabs sonoco thestandard trubridge tvh vanderlande
veradigm virainsight
""".split())


_WORKDAY = _WORKDAY_LAST | frozenset("""
abcfitness aig airbus alegeus alkami amadeus ameriprise apexgroup autodesk
automationanywhere availity blackstone broadcom broadridge browserstack cadence
caterpillar ciena crowdstrike deutsche dover duckcreek equifax factset fico fidelity
fidelityinternational finastra firstamerican insightsoftware fractal generalmotors genpact guidewire ing
intel invesco jll jnj lloyds lonza lowes lplfinancial lseg maersk medtronic merck micron
mks mufg murex nasdaq nationwide netsmart northerntrust nvidia omnissa pfizer postman
priceline prudential pwcac quantiphi rockwell sabre saxobank shell simcorp spglobal
sprinklr ssc stellantis sunlife synchrony target thomsonreuters threem transunioncibil
syneoshealth uniphore verizon visa walmart warnerbros wellsfargo wolterskluwer workday zebra generalmills crowe kla agilent regeneron bms
arctera clearwater rapid7 zendesk
""".split())


_DARWINBOX = frozenset("""
airtel ashokleyland darwinbox hcahealthcare latentview perfios porter rapido
sonatasoftware toyota unacademy upgrad vedanta
""".split())


def run_companies(
    companies: list[str], config_path: Path, max_workers: int
) -> dict[str, str]:
    """Run every selected pipeline, allowing failures without cancelling peers.

    Playwright-based fetchers (COMPANY_REGISTRY[...].uses_playwright) run
    each in its own subprocess, not a thread in the shared pool. Two prior
    in-process fixes (dedicated threads, then a shared startup lock) were
    each verified against real production runs and still failed with
    "Playwright Sync API inside the asyncio loop" -- Playwright's sync API
    checks `asyncio.get_running_loop()` (thread-local in principle), but
    something about GitHub Actions' constrained runner made this fire across
    supposedly-independent dedicated threads even with startup fully
    serialized. A subprocess gets a completely fresh interpreter with no
    possible shared Python state at all (no shared threads, no shared
    module-level singletons, no shared event loop of any kind), which
    removes every mechanism that could cause this rather than continuing to
    patch symptoms of one not fully understood.
    """
    statuses: dict[str, str] = {}

    def invoke(slug: str) -> int:
        return run_company.main([slug, "--config", str(config_path)])

    def invoke_isolated(slug: str) -> int:
        result = subprocess.run(
            [sys.executable, str(_RUN_COMPANY_SCRIPT), slug, "--config", str(config_path)]
        )
        return result.returncode

    playwright_companies = [s for s in companies if COMPANY_REGISTRY[s].uses_playwright]
    general_companies = sorted(
        (s for s in companies if not COMPANY_REGISTRY[s].uses_playwright),
        key=_WORKDAY_LAST.__contains__,
    )

    # Serialize Candidate V2 boards to avoid simultaneous browser bursts.
    darwin = [s for s in playwright_companies if s in _DARWINBOX]
    other_browsers = [s for s in playwright_companies if s not in _DARWINBOX]
    limited = [s for s in general_companies if s in _WORKDAY] if max_workers > 1 else []
    provider_workers = min(6, max_workers // 2, len(limited))
    with (
        ThreadPoolExecutor(max_workers=provider_workers or 1, thread_name_prefix="workday") as provider_pool,
        ThreadPoolExecutor(max_workers=max_workers - provider_workers, thread_name_prefix="watcher") as general_pool,
        ThreadPoolExecutor(max_workers=1, thread_name_prefix="darwinbox") as darwin_pool,
        ThreadPoolExecutor(
            # Browser processes compete for memory on the hosted runner.
            max_workers=min(4 - bool(darwin), len(other_browsers) or 1), thread_name_prefix="watcher-pw"
        ) as playwright_pool,
    ):
        future_to_slug = {
            (provider_pool if slug in limited else general_pool).submit(invoke, slug): slug
            for slug in general_companies if slug not in _WORKDAY_LAST
        } | {
            playwright_pool.submit(invoke_isolated, slug): slug for slug in other_browsers
        } | {
            darwin_pool.submit(invoke_isolated, slug): slug for slug in darwin
        }
        wait([future for future, slug in future_to_slug.items() if slug in limited])
        future_to_slug |= {
            (provider_pool if slug in limited else general_pool).submit(invoke, slug): slug
            for slug in general_companies if slug in _WORKDAY_LAST
        }
        for future in as_completed(future_to_slug):
            slug = future_to_slug[future]
            try:
                statuses[slug] = "ok" if future.result() == 0 else "failed"
            except Exception as exc:
                # The generic runner normally contains pipeline errors. This guard ensures
                # an orchestration bug still cannot prevent other futures from finishing.
                print(f"[{slug}] LAUNCHER ERROR: {exc}", file=sys.stderr)
                statuses[slug] = "failed"
    return statuses


def _print_summary(statuses: dict[str, str], *, validation: bool = False) -> None:
    label = "VALIDATION SUMMARY" if validation else "PIPELINE SUMMARY"
    print(f"\n=== {label} ===")
    for slug in sorted(statuses):
        print(f"{slug}: {statuses[slug]}")
    failed = sum(status != "ok" for status in statuses.values())
    print(f"Total: {len(statuses)} | Succeeded: {len(statuses) - failed} | Failed: {failed}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--companies",
        action="append",
        nargs="+",
        metavar="SLUG",
        help="run a subset (space- or comma-separated); may be repeated",
    )
    parser.add_argument("--config", type=Path, default=_DEFAULT_CONFIG)
    parser.add_argument(
        "--workers",
        type=_positive_int,
        default=_worker_default(),
        help="maximum concurrent pipelines (default: %(default)s; env: JOB_WATCHER_WORKERS)",
    )
    parser.add_argument(
        "--max-failure-ratio",
        type=float,
        default=float(os.getenv("JOB_WATCHER_MAX_FAILURE_RATIO", _DEFAULT_MAX_FAILURE_RATIO)),
        help="exit non-zero only when more than this share of pipelines fail "
        "(default: %(default)s; env: JOB_WATCHER_MAX_FAILURE_RATIO; 0 = any failure)",
    )
    parser.add_argument(
        "--validate",
        action="store_true",
        help="validate registry, config, and fetcher contracts without running watchers",
    )
    args = parser.parse_args(argv)

    try:
        companies = _selected_companies(args.companies)
    except ValueError as exc:
        parser.error(str(exc))

    if args.validate:
        errors = validate_companies(companies, args.config)
        statuses = {slug: errors.get(slug, "ok") for slug in companies}
        _print_summary(statuses, validation=True)
        return 1 if errors else 0

    parked = []
    if not args.companies:  # an explicit selection always runs
        waiting = notifier.parked_sources()
        parked = [slug for slug in companies if COMPANY_REGISTRY[slug].source in waiting]
        companies = [slug for slug in companies if slug not in parked]
        if parked:
            print(f"Parked after repeated failures, retried later: {', '.join(parked)}")

    _workday_gate.install()
    statuses = run_companies(companies, args.config, args.workers)
    _print_summary(statuses)
    if parked:
        print(f"Parked: {len(parked)}")
    return _exit_code(statuses, args.max_failure_ratio)


def _exit_code(statuses: dict[str, str], max_failure_ratio: float) -> int:
    failed = sorted(slug for slug, status in statuses.items() if status != "ok")
    if not failed:
        return 0
    ratio = len(failed) / len(statuses)
    if ratio > max_failure_ratio:
        print(f"::error::{len(failed)}/{len(statuses)} pipelines failed "
              f"({ratio:.0%} > {max_failure_ratio:.0%} limit): {', '.join(failed)}")
        return 1
    print(f"::warning::{len(failed)}/{len(statuses)} pipelines failed "
          f"(within {max_failure_ratio:.0%} limit): {', '.join(failed)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
