#!/usr/bin/env python3
"""Property test for the CSP fetch fallback rule in scripts/check-csp.py.

Property: for every fetch kind, every combination of present or absent specific
directives, every default-src value, and every origin, the checker allows a
subresource exactly when the first directive present in that kind's fallback
chain permits its origin. The chain table and the permit rule below are written
from the fallback rule itself, not imported from the checker, so a missing link
in the checker's chain cannot cancel out here.

This is the fc4c0f0 defect as a generator. That commit added the font chain
(font-src, then default-src) after the checker had no font chain at all, so a
policy with no font-src could refuse every font the page preloads, falling
back to default-src 'none', and still pass. The parent of fc4c0f0 ignores a
font preload, so it allows font cases this test expects it to block. The
script and style cases cover the same rule that 3f307c9 needed for scripts,
where a missing script-src fell back to default-src 'none'.

Exit 0 means every generated case agreed with the oracle. Exit 1 names the
first disagreements. Exit 2 means the checker could not be loaded or judged.
No Hypothesis dependency is used: this repo has no flake and no Python package
step in CI, so a deterministic product of the small value sets sits in the
csp gate step without new machinery.

    scripts/test-csp-fallback.py
"""

from __future__ import annotations

import importlib.util
import itertools
import sys
from pathlib import Path

ORIGIN = "https://selvage.dontblameme.dev"

# Kind, fallback chain in order, and the minimal page element that carries it.
# The last directive in each chain is default-src. A kind with no directive in
# its chain present is allowed, because no directive governs the fetch.
KINDS = [
    ("script", ("script-src-elem", "script-src", "default-src"), '<script src="{url}"></script>'),
    ("style", ("style-src-elem", "style-src", "default-src"), '<link rel="stylesheet" href="{url}">'),
    ("image", ("img-src", "default-src"), '<img src="{url}">'),
    ("font", ("font-src", "default-src"), '<link rel="preload" as="font" href="{url}">'),
    ("frame", ("frame-src", "child-src", "default-src"), '<iframe src="{url}"></iframe>'),
    ("object", ("object-src", "default-src"), '<object data="{url}"></object>'),
    ("media", ("media-src", "default-src"), '<video src="{url}"></video>'),
]

# Absent, or one modelled source expression. Nothing here needs a wildcard
# host, a scheme source, a hash, or a nonce decode.
ABSENT = "absent"
DIRECTIVE_VALUES = [ABSENT, "'none'", "'self'", "*"]
URLS = [
    ("/asset", True),
    (ORIGIN + "/asset", True),
    ("https://cdn.example/asset", False),
]


def load_checker():
    path = Path(__file__).resolve().parent / "check-csp.py"
    spec = importlib.util.spec_from_file_location("check_csp_under_test", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def oracle_allows(policy: dict[str, str], chain: tuple[str, ...], same_origin: bool) -> bool:
    governing = next((name for name in chain if name in policy), None)
    if governing is None:
        return True
    source = policy[governing]
    if source == "'none'":
        return False
    if source == "'self'":
        return same_origin
    if source == "*":
        return True
    raise AssertionError(f"oracle got an unmodelled source {source!r}")


def generated_cases():
    for kind, chain, template in KINDS:
        specific = chain[:-1]
        for specific_values, default_value, (url, same_origin) in itertools.product(
            itertools.product(DIRECTIVE_VALUES, repeat=len(specific)),
            DIRECTIVE_VALUES,
            URLS,
        ):
            policy: dict[str, str] = {}
            for name, value in zip(specific, specific_values):
                if value != ABSENT:
                    policy[name] = value
            if default_value != ABSENT:
                policy["default-src"] = default_value
            csp = "; ".join(f"{name} {value}" for name, value in policy.items())
            yield kind, policy, csp, template.format(url=url), url, same_origin


def main() -> int:
    try:
        checker = load_checker()
        analyse = checker.analyse
    except Exception as exc:
        print(f"test-csp-fallback: the checker could not be loaded: {exc}", file=sys.stderr)
        return 2

    failures: list[str] = []
    total = 0
    for kind, policy, csp, html, url, same_origin in generated_cases():
        total += 1
        chain = next(chain for name, chain, _ in KINDS if name == kind)
        expected = oracle_allows(policy, chain, same_origin)
        try:
            report = analyse(csp, html)
        except Exception as exc:
            failures.append(f"{kind} {url} policy {csp!r}: checker raised {exc!r}")
            continue
        if report.unsupported:
            failures.append(f"{kind} {url} policy {csp!r}: checker could not judge {report.unsupported!r}")
            continue
        allowed = not report.blocked
        if allowed != expected:
            failures.append(
                f"{kind} {url} policy {csp!r}: oracle "
                f"{'allows' if expected else 'blocks'} but checker "
                f"{'allows' if allowed else 'blocks'}: {report.blocked or 'no block reported'}"
            )

    if failures:
        print(
            f"test-csp-fallback: {len(failures)} of {total} generated cases disagree "
            "with the fallback oracle",
            file=sys.stderr,
        )
        for failure in failures[:10]:
            print(f"  {failure}", file=sys.stderr)
        return 1
    print(f"test-csp-fallback: {total} generated cases agree with the fallback oracle")
    return 0


if __name__ == "__main__":
    sys.exit(main())
