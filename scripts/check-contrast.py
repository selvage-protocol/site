#!/usr/bin/env python3
"""Fails the tree when the page's rendered text contrast drops below WCAG AA.

Parses the theme tokens out of `style.css` and asserts the pairs the page
actually renders: body and muted prose, prose links (with the underline
affordance WCAG 1.4.1 allows in place of a 3.0:1 colour difference from the
prose beside them), the code sample's token colours on the code figure's
ground, the default button's label on its fill, and the outline button
boundary the second hero CTA renders. A palette edit that makes real text
unreadable is a silent regression the build cannot see.

Thresholds are WCAG 2.2 AA: 4.5:1 for normal text, 3.0:1 for non-text UI.
The outline boundary is decorative hairline `--color-surface1`, held to
1.5:1, the floor below which a reader loses it.

Exit 0 lists every asserted pair with its measured ratio. Exit 1 names the
pairs below threshold. Exit 2 means the check itself cannot run.

`STYLE_CSS` overrides the stylesheet under test and `BUTTON_TSX` the button
component, so a probe can run the check against deliberately broken copies.
"""

from __future__ import annotations

import os
import re
import sys

TEXT_MIN = 4.5
NON_TEXT_MIN = 3.0
DECORATIVE_MIN = 1.5


def lum(hexcode: str) -> float:
    rgb = [int(hexcode[i : i + 2], 16) / 255 for i in (1, 3, 5)]

    def channel(c: float) -> float:
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    return 0.2126 * channel(rgb[0]) + 0.7152 * channel(rgb[1]) + 0.0722 * channel(rgb[2])


def ratio(a: str, b: str) -> float:
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def composite(fg: str, bg: str, alpha: float) -> str:
    f = [int(fg[i : i + 2], 16) for i in (1, 3, 5)]
    b = [int(bg[i : i + 2], 16) for i in (1, 3, 5)]
    mixed = [round(f[i] * alpha + b[i] * (1 - alpha)) for i in range(3)]
    return "#%02x%02x%02x" % tuple(mixed)


def tokens(css: str) -> dict[str, str]:
    found = dict(re.findall(r"--([\w-]+)\s*:\s*(#[0-9a-fA-F]{6})", css))
    out: dict[str, str] = {}
    for key, value in found.items():
        out.setdefault(key.removeprefix("color-"), value.lower())
    return out


def rgba_fill(css: str, selector: str) -> tuple[str, float] | None:
    """The fill of the rule whose selector list contains `selector`, as (hex, alpha)."""
    rule = re.search(r"([^{}]*" + selector + r"[^{}]*)\{([^{}]*)\}", css, re.DOTALL)
    if rule is None:
        return None
    fill = re.search(
        r"background\s*:\s*rgba\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*([0-9.]+)\s*\)",
        rule.group(2),
    )
    if fill is None:
        return None
    red, green, blue = (int(fill.group(i)) for i in (1, 2, 3))
    try:
        alpha = float(fill.group(4))
    except ValueError:
        return None
    if not all(0 <= c <= 255 for c in (red, green, blue)):
        return None
    if not 0 < alpha <= 1:
        return None
    return "#%02x%02x%02x" % (red, green, blue), alpha


class FillError(ValueError):
    """A button variant the check cannot measure."""


def variant_classes(tsx: str, name: str) -> str:
    """The class string of one cva variant, or raise `FillError`."""
    match = re.search(rf"{name}:\s*\"([^\"]*)\"", tsx)
    if match is None:
        raise FillError(f"no {name} variant")
    return match.group(1)


def underlines(css: str, selector: str) -> bool:
    """Whether the rule for `selector` puts an underline on a link."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)
    found = False
    for rule in re.finditer(r"([^{}]+)\{([^{}]*)\}", css):
        if selector not in [s.strip() for s in rule.group(1).split(",")]:
            continue
        for declaration in rule.group(2).split(";"):
            name, separator, value = declaration.partition(":")
            if separator and name.strip() in ("text-decoration", "text-decoration-line"):
                found = "underline" in value
    return found


def main() -> int:
    here = os.path.dirname(os.path.abspath(__file__))
    path = os.environ.get("STYLE_CSS", os.path.join(here, "..", "style.css"))
    try:
        with open(path, encoding="utf-8") as handle:
            css = handle.read()
    except OSError as exc:
        print(f"check-contrast: cannot read {path}: {exc}", file=sys.stderr)
        return 2
    tok = tokens(css)
    need = [
        "bg",
        "fg",
        "muted",
        "link",
        "code-bg",
        "code-comment",
        "code-keyword",
        "code-fn",
        "code-string",
        "code-number",
        "code-type",
    ]
    missing = [n for n in need if n not in tok]
    if missing:
        print(
            f"check-contrast: style.css has no --{', --'.join(missing)}; "
            "a contrast check that cannot find its tokens passes everything",
            file=sys.stderr,
        )
        return 2
    bg, fg, muted = tok["bg"], tok["fg"], tok["muted"]
    for theme_key, var_key in (
        ("base", "bg"),
        ("mantle", "code-bg"),
        ("text", "fg"),
        ("subtext", "muted"),
        ("mauve", "link"),
    ):
        if tok.get(theme_key) != tok.get(var_key):
            print(
                f"check-contrast: --color-{theme_key} ({tok.get(theme_key)}) disagrees "
                f"with --{var_key} ({tok.get(var_key)}); the asserted pairs do not "
                "describe what the classes render",
                file=sys.stderr,
            )
            return 2
    link, code_bg = tok["link"], tok["code-bg"]

    checks: list[tuple[str, str, str, float]] = [
        ("body text", fg, bg, TEXT_MIN),
        ("muted prose", muted, bg, TEXT_MIN),
        ("link", link, bg, TEXT_MIN),
        ("button label on mauve fill", bg, link, TEXT_MIN),
        ("code text", fg, code_bg, TEXT_MIN),
        ("muted text on code background", muted, code_bg, TEXT_MIN),
    ]

    # The code sample's ground is read out of the stylesheet: the figure's own
    # fill over the card it sits in over the page.
    figure = rgba_fill(css, r"\.prose-body pre\.fig-code")
    card = rgba_fill(css, r"\.prose-body ul\.cards > li")
    if figure is None or card is None:
        print(
            "check-contrast: no usable rgba() background on the code figure or on the card "
            "it sits in; the ground the sample's own colours are measured against cannot "
            "be computed",
            file=sys.stderr,
        )
        return 2
    figure_ground = composite(figure[0], composite(card[0], bg, card[1]), figure[1])
    for token, colour in (
        ("comment", tok["code-comment"]),
        ("keyword", tok["code-keyword"]),
        ("function", tok["code-fn"]),
        ("string", tok["code-string"]),
        ("number", tok["code-number"]),
        ("type", tok["code-type"]),
    ):
        checks.append((f"code {token} on the code figure", colour, figure_ground, TEXT_MIN))

    tsx_path = os.environ.get(
        "BUTTON_TSX", os.path.join(here, "..", "components", "ui", "button.tsx")
    )
    try:
        with open(tsx_path, encoding="utf-8") as handle:
            tsx = handle.read()
    except OSError as exc:
        print(f"check-contrast: cannot read {tsx_path}: {exc}", file=sys.stderr)
        return 2
    try:
        outline = variant_classes(tsx, "outline")
    except FillError as exc:
        print(
            f"check-contrast: {exc}; the boundary of the button the page renders cannot be "
            "measured",
            file=sys.stderr,
        )
        return 2
    outline_border = re.search(r"(?<![\w-])border-([\w]+)", outline)
    outline_hex = tok.get(outline_border.group(1)) if outline_border else None
    if outline_hex is None:
        print(
            "check-contrast: the outline variant names no `border-<token>` the palette carries, "
            "so the boundary of the button the page renders has nothing to measure it from",
            file=sys.stderr,
        )
        return 2
    checks.append(("outline button boundary on the page", outline_hex, bg, DECORATIVE_MIN))

    notes: list[str] = [
        f"the outline button's boundary ({outline_hex} on {bg}) is {ratio(outline_hex, bg):.2f}:1, "
        "below the 3.0:1 a boundary that identifies a control would need and above the "
        f"{DECORATIVE_MIN:.1f}:1 a reader loses it at; the label and the focus ring identify the "
        "button, and the design draws the boundary at this tone"
    ]
    if underlines(css, ".prose-body a"):
        notes.append(
            f"prose links are underlined, the non-colour affordance WCAG 1.4.1 allows "
            f"instead of 3.0:1 against the text beside them ({link} on {fg} would be "
            f"{ratio(link, fg):.2f}:1)"
        )
    else:
        checks.append(("link vs body text, colour alone", link, fg, NON_TEXT_MIN))

    failures = 0
    for name, a, b, minimum in checks:
        measured = ratio(a, b)
        mark = "ok" if measured >= minimum else "FAIL"
        print(f"check-contrast: [{mark}] {name}: {a} on {b} = {measured:.2f}:1 (needs {minimum:.1f}:1)")
        if measured < minimum:
            failures += 1
    for note in notes:
        print(f"check-contrast: [ok] {note}")
    if failures:
        print(f"check-contrast: {failures} pair(s) below their floor")
        return 1
    print(f"check-contrast: {len(checks)} pairs at or above their floors")
    return 0


if __name__ == "__main__":
    sys.exit(main())
