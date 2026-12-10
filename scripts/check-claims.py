#!/usr/bin/env python3
"""Fails the shipped page on a phrase the project cannot back today.

This is a filter, not a proof. It matches a list of known wordings; a false claim written in
different words, a synonym, a superlative, a wrong number the corpus does not pin, or any
sentence that is merely unbacked all pass it. What it does guarantee is narrower and still
worth having: those known wordings do not appear, even when the page wraps them across lines or
encodes the characters as HTML entities.

Facts are asserted in the positive instead, because a phrase list cannot reach them: the images
the section's `docker run`s hand a reader and which of the two sits on which run, the disclosures the page owes a reader of what the
sealed relay still sees and of the terms `selvaged` is under, and the identity the extension is
published under with the two registries the release publishes it to, and that no link points at a
listing other than those two or the JetBrains plugin's one listing. Each is
a fact with an artefact behind it, and a wrong tag is a command that fails rather than a wording
that lies. See
`PUBLISHED_IMAGES`, `RELAY_DISCLOSURE`, `FSL_DISCLOSURE`, `PUBLISHED_EXTENSION`,
`check_run_section_command`, `check_run_section_address`,
`check_command_prompt_selection` below.

Each entry below pairs a phrase the page must not carry with the reason it must not. The reasons
are not this script's opinion: every one of them is a claim the research record already checked
and found false or unbacked. A scan that reaches no file is a failure (exit 2), so a clean page
cannot come from scanning nothing; whether a pattern still matches anything is not checked.

The scan normalises what it reads before it matches: inline markup (spans, links, comments)
is removed without a trace, so a phrase split by a tag is still the same phrase; `script` and
`style` elements are skipped whole, so the rendered page's framework runtime never scans as
prose; block markup
leaves a single space, so a phrase ending one block and starting the next is two phrases, not
one written across a boundary. Entities are decoded, unicode dashes become hyphens, and runs of whitespace (including the line breaks the
page wraps at) collapse to a single space. A phrase that only looks absent because it happened to
wrap, or because a hyphen was written as `&#45;`, would otherwise pass.

Prose the page carries in a `meta` attribute is scanned beside its body text, because a link unfurl
prints that prose verbatim and a claim written there is a claim: `description`, `og:*` and
`twitter:*` are read as text of their own. Tags are stripped otherwise, so without that half a
page could carry an overclaim only the unfurl and no reader's eye would meet.

The same holds for prose in an `alt`, `aria-label`, `title` or `placeholder` attribute, which a
reader meets without the body text moving. Every stream is scanned under both readings of its
invisible separators (deleted, and as spaces), because a separator inside a word and one between
words break a phrase differently.

Run from anywhere; the repository root is resolved from this file's location. Arguments are paths
(files or directories) to scan instead of the whole checkout.

    scripts/check-claims.py              # every *.html in the checkout
    scripts/check-claims.py .tmp/empty   # reaches no file: that is a failure, not a pass

Exit 0 when the page is clean of every known wording and the positive claims hold up, 1 when it
carries a forbidden wording or a positive claim is wrong, 2 when the check itself cannot run
(nothing to scan).
"""

from __future__ import annotations

import html
import json
import os
import re
import shlex
import sys
import traceback
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from urllib.parse import urlsplit

# Directories that never hold the shipped page.
SKIP_DIRS = {".git", ".tmp", "node_modules"}

# A claimed corpus number that is not the one `specification/schema/validate.py` pins is a wrong
# number the page would otherwise show without failing anything. The lookahead is what makes the
# pinned value the only one that passes. There are two layers and each is pinned on its own — the
# wire corpus's 25 vectors, 33,784 frame checks and 8,394 assertions, and the peer corpus's 27
# vectors, 232 checks and 74 assertions — so a number before one of those nouns has to be that
# layer's pin, and the peer layer's count is written with the layer named ('27 peer vectors').
#
# The wire layer's two largest counts are written with their thousands separated on the page,
# because a reader has to read them; `33,?784` accepts either spelling so a count written without
# the separator is still recognised rather than read as a number that is missing.
VEHICLE = r"\d[\d,]*"

# The address the project's own landing page is served at. The browser entry holds a claim that
# this origin is a place to join a room, while the site itself is not a client.
SITE_ORIGIN = r"selvage\.dontblameme\.dev"

# The host of the retired public demo. A page may no longer name it or link to it. This is a
# static check on the rendered page: the instance is gone, so there is nothing to probe.
RETIRED_DEMO_HOST = "selvage-demo.dontblameme.dev"

DASHES = re.compile("[\u2010-\u2015\u2212\ufe58\ufe63\uff0d]")

# Invisible separators a phrase can hide behind: a soft hyphen or zero-width character between
# two words is not whitespace and not punctuation a reader sees, so `normalise` deletes them
# rather than splitting the phrase apart.
INVISIBLE = re.compile("[\\u00ad\\u200b-\\u200d\\u2060\\ufeff]")

# The page's happy path is a `docker run` a reader pastes, so the tag in it is a claim with an
# artefact behind it: a wrong tag is `manifest unknown`, not a wording a phrase list can
# enumerate. It is therefore a *required* claim, pinned once here and asserted twice: every
# reference the rendered page carries must be one of the two below, and the registry must serve
# it.
#
# Two packages are involved, and a reader needs both: the server is the room, and the page image
# is the browser client, which reaches that room across the network the two containers share. Each
# has a tag of its own, so a page that names one of the two where the other belongs fails on the
# reference that is missing rather than passing on the one it got right.
#
# The tag is one the release publishes rather than a version, because a version written into a
# reader's command goes stale the moment the page's copy of it does. `latest` resolves to a built
# artefact all the same, which is what the registry half reaches, and any other tag on the page
# fails the first half rather than passing as a live command.
#
# The registry half is the one that reaches the artefact, and it holds the distinction that
# matters: a platform entry in an image index proves only that a slot is *labelled* arm64.
# The check compares the layer digests of the two per-platform manifests and fails when they are
# the same set, which is what a mislabelled leg
# looks like, and it pulls them with no credential in the request, because no account is the
# point of the command the page hands over. It runs per package, so the page half of the command
# is held to the same proof as the server half.
PUBLISHED_IMAGES = (
    "ghcr.io/selvage-protocol/selvaged",
    "ghcr.io/selvage-protocol/selvage-web",
)
PUBLISHED_IMAGE_TAG = "latest"
# The two references the page may print, in the order its commands name them. `SERVER_IMAGE` is
# the server artefact the published image runs; `PAGE_IMAGE` is the one that relays to it.
SERVER_IMAGE, PAGE_IMAGE = PUBLISHED_IMAGES
IMAGE_REFERENCES = tuple(f"{image}:{PUBLISHED_IMAGE_TAG}" for image in PUBLISHED_IMAGES)
# The same pair as the section prints them, tag and all: the section prints the repository alone, because
# a bare repository is the tag above, and what the section's own reading compares is the reference.
SERVER_REFERENCE, PAGE_REFERENCE = IMAGE_REFERENCES
# Every reference under the project's own namespace, so a typo, another tag or a package the
# project does not publish is read and refused rather than passed over for naming nothing. The
# tag cannot end on a dot, which is how a sentence ends.
IMAGE_REFERENCE = re.compile(
    r"ghcr\.io/selvage-protocol/[\w-]+(?:\.[\w-]+)*(?::[\w](?:[\w.+-]*[\w+-])?)?"
)


def with_default_tag(reference: str) -> str:
    """A reference with no tag written as the `:latest` docker reads it as.

    The section prints the repository alone — `ghcr.io/selvage-protocol/selvaged` — because docker
    reads a bare repository as `:latest` and the shorter string is the one a reader reads. The
    reference is what is compared, so both spellings are read as the same one and any other tag is
    still a reference this project does not publish. The tag has one home: `PUBLISHED_IMAGE_TAG`
    above.
    """
    _, _, tail = reference.rpartition("/")
    return reference if ":" in tail else f"{reference}:{PUBLISHED_IMAGE_TAG}"


REGISTRY_HOST = "ghcr.io"
REQUEST_TIMEOUT_SECONDS = 20

# The Run section hands a reader three commands, one line each, and this host has no Docker, so what
# is read is the shape of those commands rather than the run itself: the network the two containers
# share is created in the first, before either run names it, and the server and the page are started
# in the others; every run is detached,
# because one that is not holds the reader's terminal instead of returning their prompt; every run
# joins the network the first command creates, read as a whole name, because that is how the page
# reaches its server; the address the page container is given names the server container on that
# network, and sits on the run that publishes the port a reader opens; each of the two runs carries
# the reference the project publishes for it, the page image on the run the address is given to and
# the server's on the other, and the server's run publishes nothing, because the page's own `-p`
# would collide with it and the page would never start.
RUN_BLOCK_CLASS = "command"
# The section's printed blocks, in the order the page puts them: one command each, so a reader who
# selects one does not take the next with it. The class is matched
# as a whole name rather than a prefix, or the `command-line` paragraphs inside a block would be
# read as blocks of their own.
COMMAND_BLOCK = re.compile(
    rf'<(?P<tag>[a-z][\w-]*)\b[^>]*\bclass="[^"]*(?<![\w-]){re.escape(RUN_BLOCK_CLASS)}(?![\w-])[^"]*"[^>]*>',
    re.IGNORECASE,
)
# One printed line of a block.
RUN_BLOCK_LINE = re.compile(
    r'<p\b[^>]*\bclass="[^"]*\bcommand-line\b[^"]*"[^>]*>(?P<line>.*?)</p>',
    re.IGNORECASE | re.DOTALL,
)
CONTAINER_NAME = re.compile(r"--name[=\s]+(?P<name>[^\s;|&]+)")
NETWORK_CREATE = re.compile(r"\bdocker\s+network\s+create\b")
# The network a run attaches its container to: the page reaches its server by that name, so a
# container on another network is one the page cannot reach.
NETWORK_FLAG = re.compile(r"--network[=\s]+(?P<name>[^\s;|&]+)")
# The address a container is pointed at its server with. The host in it is a claim of its own:
# the command has to give some container that name, on the network they share.
SERVER_ADDRESS = re.compile(r"-e\s+SELVAGE_SERVER=(?P<url>[^\s;|&]+)")
# The container a reader opens, which is the one that address belongs on: the page image serves
# that port and relays through it, so an address the command gives to another container is one
# the page never sees.
PUBLISHED_PORT = re.compile(r"(?:\s|^)(?:-p|--publish)[=\s]")
# The mapping that flag publishes, so the address on this machine can be read out of it and
# compared with the address the section prints. Docker's form is
# `[host-ip:][host-port:]container-port[/proto]`, and only the field before the last colon is a port
# on the host: `-p 8080` publishes the container's port on one docker picks, which is not an
# address a page can tell a reader to open. The host it names is read beside the port, because the
# section's own address is a claim about both: `-p 192.168.1.5:8080:8080` publishes the page where a
# browser sent to `http://127.0.0.1:8080/` never reaches it.
PUBLISHED_MAPPING = re.compile(r"(?:\s|^)(?:-p|--publish)[=\s](?P<mapping>[^\s;|&]+)")
# The loopback the section's own address may name, in the two spellings `RUN_OPENED_AT` accepts. A
# mapping that names one of these on its host side publishes where the address the section prints
# reaches; a mapping that names no host at all is left to docker and is read as naming none.
LOOPBACK_NAMES = ("127.0.0.1", "localhost")
# The address the section tells a reader to open, read out of the section's own text rather than off the
# command: the run's `-e SELVAGE_SERVER` is the address the page container relays to, and this is
# the one a browser opens. They are two copies of one fact, which is why they are compared. The
# lookahead is where the address ends rather than a character to consume — a slash, a space or a
# full stop after it is the prose around it, while a colon or a word character means what matched
# is not the address — so what the rule is handed is the address itself and not the space after it.
RUN_OPENED_AT = re.compile(r"http://(?:127\.0\.0\.1|localhost)(?::(?P<port>\d+))?(?![\w:])")
# Where the Run section is drawn: the page's own section between the band and the clients, the one
# that puts the three commands in it, above the terminal a reader installs one from.
RUN_SECTION_CLASS = "run-section"
# Where one command in a chain ends and the next begins: a block is one line the section prints, and
# a line may be several clauses.
COMMAND_SEPARATOR = re.compile(r";|&&")
DOCKER_RUN = re.compile(r"\bdocker\s+run\b")
# The detachment a run needs, alone or among bundled short flags. Without it the run holds the
# reader's terminal instead of returning their prompt.
DETACHED = re.compile(r"(?:\s|^)(?:-\w*d\w*|--detach)(?=\s|$)")

# The section prints two kinds of text that are not the command: the `$ ` prompt in front of a
# block's command, and the label above the block. Both sit inside the selection a reader makes
# over the section, so both have to be out of it — a `$ ` or a label pasted into a shell is a
# command that does not exist — and that is a property of the stylesheet the served page loads
# rather than of its markup: the prompt is drawn by a rule, and deleting the rule brings the
# pasted prompt back with nothing else in the tree to say so. The prompt's class is read out of
# the page's own markup, so a section that renames the prompt and its rule together still passes;
# the label's is named here, the way `command-line` is.
RUN_BLOCK_LABEL_CLASS = "command-label"
# An element that carries a class, with the names read as whole words, or `command-line` would
# answer for `command-label`.
CLASSED_ELEMENT = re.compile(
    r'<(?P<tag>[a-z][\w-]*)\b[^>]*\bclass="(?P<classes>[^"]*)"[^>]*>', re.IGNORECASE
)
# The innermost elements of a markup, with their attributes and their own text: the prompt is the
# element whose whole text is the `$ ` the section prints.
INNER_ELEMENT = re.compile(
    r'<(?P<tag>[a-z][\w-]*)\b(?P<attrs>[^>]*)>(?P<text>[^<]*)</(?P=tag)>', re.IGNORECASE
)
CLASS_ATTRIBUTE = re.compile(r'\bclass="(?P<classes>[^"]*)"', re.IGNORECASE)
# The stylesheet the served page loads, named in the page's own markup: the `rel` and the `href`
# of a `link` element. The build puts the files a browser is served under `static/`, which
# `next start` answers under the `/_next/static/` prefix, so that is the part of the build this
# reads and the part a page naming anything else is refused for.
STYLESHEET_LINK = re.compile(r"<link\b[^>]*>", re.IGNORECASE)
STYLESHEET_REL = re.compile(r"\brel=\"(?P<rel>[^\"]*)\"", re.IGNORECASE)
STYLESHEET_HREF = re.compile(r"\bhref=\"(?P<href>[^\"]*)\"", re.IGNORECASE)
BUILD_PREFIX = "/_next/static/"
# The declaration that keeps an element out of a selection, and the rule that has to carry it:
# the selector is read too, so a rule taking some other element out of a selection does not
# stand in for the class the page actually prints.
USER_SELECT_NONE = re.compile(r"(?:^|[\s;{])user-select\s*:\s*none\b", re.IGNORECASE)
CSS_RULE = re.compile(r"(?P<selectors>[^{}@]+)\{(?P<body>[^{}]*)\}", re.DOTALL)

# The page's statement of what the sealed relay still sees is a claim the gate has to *require*,
# not just permit: the `clean` fixtures above only prove the pattern does not reject those
# sentences, and an editor who deleted the statement would leave every one of them green. What is
# required is the facts, one pattern each, so a rewrite that keeps them passes and a page that
# drops one fails. The panel carries them in two shapes: the chips name three of them a line at a
# time, and the fourth is the heading's "What the server can still see" read with the chip under it
# that completes it.
#
# Two of the four are phrased as the panel's own statement rather than as a bare subject and verb,
# because the page states those two a second time in *The session layer is written down*: "Which
# rooms exist, who is in one, ...", which is a sentence about what every collaborative tool
# decides for itself and not a statement of relay visibility at all. A loose pattern would let
# that paragraph stand in for the panel's statement, so the two are read as the panel's wording:
# `who is in it` is the panel's wording and `who is in one` is the donor's;
# the existence fact is the heading's "still see" with the chip's clause after it, not the bare
# "rooms exist" the donor paragraph writes.
RELAY_DISCLOSURE = (
    (
        "the room's existence",
        re.compile(
            r"\bsees that an? (?:room|session)s? exists?\b"
            r"|\bstill (?:sees|reads)\b[^.]{0,40}\b(?:room|session)s?\b[^.]{0,24}\bexists?\b"
            r"|\bstill see\b[^.]{0,120}\bthat an? (?:room|session)s? exists?\b",
            re.IGNORECASE,
        ),
    ),
    (
        "its membership",
        re.compile(
            r"\bwho is in (?:it|the room)\b|\bmembership\b|\bwho (?:has )?joined\b",
            re.IGNORECASE,
        ),
    ),
    (
        "the display names",
        re.compile(
            r"\bdisplay names?\b|\btheir names\b|\b(?:members?|participants?)'? names\b",
            re.IGNORECASE,
        ),
    ),
    (
        "the sizes and timing of what moves",
        re.compile(r"\bsizes?\b[^.]{0,32}\btiming\b", re.IGNORECASE),
    ),
)
# The disclosure the page owes a reader of the server's licence, required the way the relay's is:
# the `open source` entry forbids one false wording, and this holds the page to the truth a reader
# must meet instead. Each part is a pattern of its own, so a rewrite that keeps the facts passes
# and a page that drops or contradicts a part fails. The identifier bound to `selvaged`, the
# source-available term, the OSI denial, the grant for non-competing use and the MIT conversion
# are read together from one page: the disclosure is one claim, and a page that states four of
# its five parts has not stated it.
FSL_DISCLOSURE = (
    (
        "that `selvaged` is FSL-1.1-MIT",
        re.compile(
            r"\bselvaged\b[^.]{0,64}\bFSL-1\.1-MIT\b|\bFSL-1\.1-MIT\b[^.]{0,64}\bselvaged\b",
            re.IGNORECASE,
        ),
    ),
    (
        "that it is source-available",
        re.compile(r"\bsource[-\s]available\b", re.IGNORECASE),
    ),
    (
        "that it is not OSI-approved",
        re.compile(r"\bnot\b[^.]{0,40}\bOSI[-\s]?approved\b", re.IGNORECASE),
    ),
    (
        "that it is free for non-competing use",
        # A `not` in front of the grant or inside it denies it rather than stating it.
        re.compile(
            r"(?<!\bnot )(?<!n't )\bfree\b(?:(?!\bnot\b)[^.]){0,64}\bnon[-\s]?competing\b",
            re.IGNORECASE,
        ),
    ),
    (
        "that it converts to MIT two years after each release",
        re.compile(r"\bMIT\b[^.]{0,64}\b(?:two|2)\s+years\b", re.IGNORECASE),
    ),
)

# The extension's published identity and the registries the release publishes that one `.vsix`
# to. `selvage-protocol.selvage` is the `publisher` and `name` in `vscode_client/package.json`,
# and the two registries are the two publish steps in that repository's `release.yml`; the page
# hands a reader an install, so these are facts with artefacts behind them rather than wordings.
#
# Naming the two registries is required, and what is forbidden is a registry the project does not
# publish to — or "the extension gallery" without naming one, which is a channel the page cannot
# point at.
PUBLISHED_EXTENSION = "selvage-protocol.selvage"
PUBLISHED_REGISTRIES = (
    (
        "the VS Code Marketplace",
        re.compile(r"\b(?:VS ?Code|Visual Studio)\s+Marketplace\b", re.IGNORECASE),
    ),
    ("Open VSX", re.compile(r"\bOpen\s*VSX\b", re.IGNORECASE)),
)
# The two listings, and the identity is inside both. Both registries answer, so the VS Code route
# is required to link the Marketplace listing, read in `onboarding_problems` from that route's own
# panel. What is read here is the other direction — a page that links a listing has to link one of
# these two, so a listing that is not one of them fails on the destination rather than on the label.
EXTENSION_LISTINGS = (
    "https://marketplace.visualstudio.com/items?itemName=" + PUBLISHED_EXTENSION,
    "https://open-vsx.org/extension/" + PUBLISHED_EXTENSION.replace(".", "/"),
)
JETBRAINS_LISTING = "https://plugins.jetbrains.com/plugin/34763-selvage"
REGISTRY_LISTING = re.compile(
    r"marketplace\.visualstudio\.com/items\b|open-vsx\.org/extension/"
    r"|plugins\.jetbrains\.com/plugin/",
    re.IGNORECASE,
)

KNOWN_LISTINGS = (*EXTENSION_LISTINGS, JETBRAINS_LISTING)

EXTENSION_PUBLICATION = (
    (
        "the extension's published identity",
        re.compile(rf"\b{re.escape(PUBLISHED_EXTENSION)}\b", re.IGNORECASE),
    ),
    *(
        (f"{name} as a registry it is published on", pattern)
        for name, pattern in PUBLISHED_REGISTRIES
    ),
    )

# A link's destination lives in an attribute, and the visible text carries only its label, so both
# are scanned: an anchor labelled like an address can point somewhere else entirely.
DESTINATION = re.compile(r"\b(?:href|src|action)\s*=\s*(?:\"([^\"]*)\"|'([^']*)')", re.IGNORECASE)
# Prose an attribute carries rather than the body. A `meta` element's `content` is what a link
# unfurl prints, which is the surface a person deciding whether to paste the link meets before the
# page renders; the tags themselves are stripped from the visible text, so this prose is invisible
# to every pattern above unless it is read as text of its own.
META_ELEMENT = re.compile(r"<meta\b[^>]*>", re.IGNORECASE)
META_KEY = re.compile(r"\b(?:name|property)\s*=\s*(?:\"([^\"]*)\"|'([^']*)')", re.IGNORECASE)
META_CONTENT = re.compile(r"\bcontent\s*=\s*(?:\"([^\"]*)\"|'([^']*)')", re.IGNORECASE)
# `description` alone, and the two prefixed families. `og:image` and friends are URLs rather than
# prose and are not read here: a URL is checked where it is a destination, not as a sentence.
META_PROSE_KEYS = ("description",)
META_PROSE_PREFIXES = ("og:", "twitter:")
# Prose an element carries in an attribute a reader meets without the body text: image alt text,
# accessible names, tooltips and prompt placeholders. Each value is its own stream below, the way
# a `meta` content is.
PROSE_ATTRIBUTE_NAMES = ("alt", "aria-label", "title", "placeholder")
# One assignment at a time, quoted value consumed whole: the sequential parse `attribute_streams`
# walks a tag with, so prose quoted inside another attribute's value stays that value's text.
ATTRIBUTE_ASSIGNMENT = re.compile(
    r"""([a-zA-Z_:][\w:.-]*)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))"""
)
MANIFEST_TYPES = (
    "application/vnd.oci.image.index.v1+json",
    "application/vnd.docker.distribution.manifest.list.v2+json",
    "application/vnd.oci.image.manifest.v1+json",
    "application/vnd.docker.distribution.manifest.v2+json",
)


@dataclass(frozen=True)
class Scanned:
    """One rendered file, as the scan read it.

    `text` and `line_of` are the visible page — what a reader sees, which is what a phrase claim
    is made of. `destinations` are the URL-bearing attributes with the line each sits on, because
    a link's destination is not visible: `<a href="https://elsewhere.example">selvage.example</a>`
    renders as the label alone.
    """

    path: str
    text: str
    line_of: list[int]
    destinations: list[tuple[str, int]]
    # The bytes the scan read, kept so a fact that has to be read out of an element's own
    # markup — a grid row whose name, description, pill and destination are one claim — can be
    # read from where it sits rather than from the page's flattened text.
    raw: str
    # Prose carried in attributes rather than in the body: one normalised stream per `meta`
    # element, each with the source line of every character. Scanned beside `text`, never
    # instead of it, so a claim in a link unfurl fails the same way one in a paragraph does.
    prose: list[tuple[str, list[int]]]


@dataclass(frozen=True)
class Phrase:
    pattern: str
    reason: str
    # Wordings the pattern matches that are backed all the same, because one of these matches a
    # sentence the hit sits in.
    permitted_when: tuple[str, ...] = ()
    # Wordings that cancel a permit: the sentence names the permitted material and denies it.
    voided_when: tuple[str, ...] = ()


FORBIDDEN: list[Phrase] = [
    Phrase(
        pattern=r"open[- ]sourc\w*",
        reason="the server binary `selvaged` is FSL-1.1-MIT: source-available, not OSI-approved. Name "
        "the licences instead; 'open source' is false of the server and of the project as a whole",
    ),
    Phrase(
        pattern=r"\b(?:nobody|no[ -]?one)\b[^.]{0,24}\bcan\b[^.]{0,16}"
        r"\b(?:read|see|open|decrypt|view)\b"
        r"|\bonly\b[^.]{0,32}\bcan\b[^.]{0,16}\b(?:read|see|open|decrypt|view)\b"
        r"|\bthe (?:server|relay|box|binary|instance)\b[^.]{0,64}"
        r"\b(?:learns|knows|sees|reads)\b[^.]{0,24}\bnothing\b"
        r"|\bfully encrypted\b"
        r"|\bzero[- ]knowledge\b",
        reason="the relay is sealed, not omniscient: it still reads the room's existence, membership, "
        "display names, sizes and timing, and the keys are in the link a human pastes. Whoever "
        "holds that link can read the room, its fragment included",
    ),
    Phrase(
        pattern=r"\bend[- ]to[- ]end\b|\be2ee\b"
        r"|\b(?:server|relay|box)\b[^.]{0,12}\b(?:is|stays?|remains?|goes)\b[^.]{0,8}"
        r"\b(?:blind|oblivious)\b",
        reason="the seal covers the room's text and not its shape: the relay still reads a room's "
        "existence, its membership, the display names, the sizes and timing of what moves, the "
        "epoch, how many documents and files a room has and when one is fetched, and it can "
        "drop, delay, reorder, refuse or end a room. An unqualified 'end-to-end encrypted' or "
        "'the relay is blind' claims the shape too",
        permitted_when=(
            # What stays visible, named in the same sentence, is what makes the claim specific.
            # 180 lines away is not beside the claim: the fact has to sit in the sentence.
            r"\bstill (?:sees|reads|learns|knows)\b"
            r"|\b(?:existence|membership)\b"
            r"|\b(?:their|display|member|participant) names\b"
            r"|\bsizes?\b[^.]{0,32}\btiming\b",
        ),
        voided_when=(
            # The permit is an honest sentence naming what the relay still reads. A sentence
            # that names it and denies it reads the same noun the other way round — "the relay
            # learns no membership" — and is the unqualified claim the permit exists to tell
            # apart from this one.
            r"\b(?:no|not|never|without|nothing|neither|nor)\b[^.]{0,16}"
            r"\b(?:existence|membership|names?)\b",
        ),
    ),
    Phrase(
        pattern=r"\b(?:the\s+(?:server|relay|box|binary|instance|daemon)|selvaged|your\s+server|it)\b"
        r"[^.]{0,24}\b(?:cannot|can't|can not|never|has no way to|is unable to)\b"
        r"[^.]{0,20}\b(?:read|see|open|decrypt|view)\w*\b",
        reason="the relay is sealed, not omniscient: it reads no text, no cursor, no file name and no "
        "role, and it cannot forge, mis-attribute or replay a frame, but it still reads a room's "
        "existence, its membership, the display names and the sizes and timing of what moves, "
        "and it can drop, delay, reorder or refuse frames and end any room. 'It cannot read' or "
        "'it cannot read the room' without naming sealed material is the unqualified form, and "
        "naming the material is what makes the sentence specific: the sentence the hit sits in "
        "has to name what stays unread, in whatever order it puts the two",
        permitted_when=(
            # What it cannot read, named in the same sentence: sealed material by name, or the
            # material the fragment carries, which a user agent never puts in a request. A
            # sentence naming none of them is the unqualified claim, whatever its subject is.
            r"\b(?:sealed|encrypted|ciphertext)\b"
            r"|\b(?:text|documents?|cursors?|file ?names?|roles?|listings?|bytes|contents?|"
            r"keystrokes?|characters?|lines?|words?|titles?|selections?|edits?|editing|"
            r"fragments?|invite link)\b",
        ),
        voided_when=(
            # A permit reads the material the sentence names. `anything` is the object that
            # names none of it: "the server cannot see anything, not even your text" names text
            # and claims everything besides, which is the unqualified form.
            r"\b(?:anything|everything|nothing)\b",
        ),
    ),
    Phrase(
        pattern=r"\b(?:the\s+(?:server|relay|box|binary|instance|daemon)|selvaged|your\s+server|it)\b"
        r"[^.]{0,24}\b(?:cannot|can't|can not|never|has no way to|is unable to)\b"
        r"[^.]{0,16}\b(?:tell|know|learn|say)\b[^.]{0,12}\b(?:who|which)\b",
        reason="the relay reads the cleartext `kind` byte of every frame, and `kind = 1` is the room "
        "state the host publishes (`CANONICAL.md` §6.1, `PROTOCOL.md` §7.1), so it can tell "
        "which connection is the host; it reads membership besides. The role is a peer's signed "
        "claim and the page may say that: the server cannot seat a host, prove one, or take the "
        "role",
    ),
    Phrase(
        pattern=r"\bnever (?:reaches|leaves)\b[^.]{0,32}\b(?:the server|your machine)\b"
        r"|\bleaves? your machine\b|\bstays? on your machine\b",
        reason="document payloads travel through the server to the peers that ask for them, sealed "
        "in `selvage/2` but still leaving the machine. What the page may say is what the relay "
        "cannot read, naming the sealed material",
    ),
    Phrase(
        pattern=r"\bno[ -]clouds?\b",
        reason="a self-hosted server can itself run on a cloud VM, so only the weak reading is "
        "backed: no third party's cloud holding the room",
        permitted_when=(r"\bno third[- ]party",),
    ),
]

def root_of_this_checkout() -> str:
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.dirname(here)


def html_files(under: list[str]) -> list[str]:
    found: list[str] = []
    for start in under:
        if os.path.isfile(start):
            if start.endswith(".html"):
                found.append(start)
            continue
        for directory, subdirs, names in os.walk(start):
            subdirs[:] = [d for d in subdirs if d not in SKIP_DIRS and not d.startswith(".")]
            for name in names:
                if name.endswith(".html"):
                    found.append(os.path.join(directory, name))
    return sorted(set(found))


# Tags whose rendering separates text: a phrase ending one block and starting the next is two
# phrases, not one written across a boundary. Anything else inline — spans, links, comments —
# renders nothing between its neighbours, so removing it must join them rather than split them.
# That join holds even for the line breaks inside the markup: a comment holding a newline still
# renders nothing, so the sides meet with no space. Reported hits still name source lines,
# because every visible character keeps the number of the line it came from.
BLOCK_TAGS = frozenset(
    "address article aside blockquote br dd details div dl dt fieldset figcaption figure"
    " footer form h1 h2 h3 h4 h5 h6 header hr li main nav ol p pre section table td th tr ul".split()
)


def _tag_end(text: str, start: int) -> int:
    """Index of the `>` closing the tag at `start`, or -1.

    Quote-aware: a `>` inside a single- or double-quoted attribute value does not end the tag,
    so `<span title=">">` is one tag rather than two fragments with `"` left over as prose.
    """
    quote = ""
    for i in range(start + 1, len(text)):
        char = text[i]
        if quote:
            if char == quote:
                quote = ""
        elif char in ("'", '"'):
            quote = char
        elif char == ">":
            return i
    return -1


def _element_end(text: str, tag_name: str, start: int) -> int:
    """Index just past the closing tag of the element opened before `start`, or -1.

    Only a real closer counts: the name must end at whitespace, `/` or `>`, so `</scripts>`
    does not close a `script` element. A closer whose `>` is never found is skipped rather
    than trusted.
    """
    pattern = re.compile(r"</\s*" + tag_name + r"(?=[\s>/])", re.IGNORECASE)
    pos = start
    while True:
        found = pattern.search(text, pos)
        if found is None:
            return -1
        end = _tag_end(text, found.start())
        if end != -1:
            return end + 1
        pos = found.start() + 1


def _visible(text: str) -> tuple[list[str], list[int], list[bool]]:
    """The page's visible characters, each with its source line.

    Tags and comments are skipped, so they contribute no text and no spacing — not even the
    line breaks inside them, which only advance the line count. A `script` or `style` element
    is skipped whole, closer included: the rendered page carries its framework runtime in
    `script` blocks, whose bytes would otherwise scan as prose. A `<` with no closing `>` is
    prose rather than markup and is kept. The third list marks each character that starts a
    fresh source line after a real line break, so joining can tell a wrap (a space, the way
    the browser collapses it) from markup that rendered nothing (no space).
    """
    chars: list[str] = []
    lines: list[int] = []
    fresh: list[bool] = []
    line = 1
    at_break = True
    i = 0
    while i < len(text):
        if text.startswith("<!--", i):
            end = text.find("-->", i + 4)
            skipped = text[i + 4 :] if end == -1 else text[i : end + 3]
            line += skipped.count("\n")
            i = len(text) if end == -1 else end + 3
            continue
        if text[i] == "<":
            end = _tag_end(text, i)
            if end == -1:
                chars.append("<")
                lines.append(line)
                fresh.append(at_break)
                at_break = False
                i += 1
                continue
            tag = text[i : end + 1]
            name = re.match(r"</?\s*([a-zA-Z][a-zA-Z0-9]*)", tag)
            tag_name = name.group(1).lower() if name is not None else ""
            if (
                tag_name in ("script", "style")
                and re.match(r"<\s*/", tag) is None
                and re.search(r"/\s*>$", tag) is None
            ):
                close = _element_end(text, tag_name, end + 1)
                if close != -1:
                    line += text.count("\n", i, close)
                    i = close
                    continue
            if tag_name in BLOCK_TAGS:
                # A block boundary is a text boundary; the space keeps the two sides apart
                # the way a line break in the source does.
                chars.append(" ")
                lines.append(line)
                fresh.append(at_break)
                at_break = False
            line += tag.count("\n")
            i = end + 1
            continue
        if text[i] in ("\r", "\n"):
            if text[i] == "\r" and text.startswith("\r\n", i):
                i += 1
            line += 1
            at_break = True
            i += 1
            continue
        chars.append(text[i])
        lines.append(line)
        fresh.append(at_break)
        at_break = False
        i += 1
    return chars, lines, fresh


def destinations(raw: str) -> list[tuple[str, int]]:
    """Every URL-bearing attribute the raw page carries, with the line each sits on.

    The visible text keeps a link's label and drops its destination, so this is the other half of
    what the page tells a reader. Values are unescaped the way the text is, so an `&amp;` is not a
    different URL; the line is the one the tag is on.
    """
    found: list[tuple[str, int]] = []
    for match in DESTINATION.finditer(raw):
        value = match.group(1) if match.group(1) is not None else match.group(2)
        if value:
            found.append((html.unescape(value), raw.count("\n", 0, match.start()) + 1))
    return found


def retired_demo_references(page: Scanned) -> list[tuple[str, int]]:
    """Every mention of the retired demo host in visible text, metadata and destinations."""
    found: list[tuple[str, int]] = []
    for stream, lines in [(page.text, page.line_of), *page.prose]:
        for match in re.finditer(re.escape(RETIRED_DEMO_HOST), stream, re.IGNORECASE):
            found.append((match.group(0), lines[match.start()]))
    for destination, line in page.destinations:
        if RETIRED_DEMO_HOST.lower() in destination.lower():
            found.append((destination, line))
    return found


def check_retired_demo_reference(pages: list[Scanned]) -> int:
    root = root_of_this_checkout()
    found = False
    for page in pages:
        for reference, line in retired_demo_references(page):
            print(
                f"check-claims: {os.path.relpath(page.path, root)}:{line} names the retired demo "
                f"host {reference!r}; the instance is gone and no page may point at it",
                file=sys.stderr,
            )
            found = True
    return 1 if found else 0




def normalise(text: str, invisible: str = "") -> tuple[str, list[int]]:
    """The page's visible text, with the source line of every character.

    Comments, tags, scripts and styles are not rendered, so they are not claims: tags and
    comments are removed, and `script`/`style` elements are skipped whole — the rendered page
    carries its framework runtime in `script` blocks, whose bytes would otherwise scan as
    prose. Entities are
    decoded after the tags are gone, so an escaped angle bracket in the prose is not mistaken for
    a tag. Dashes are flattened and whitespace collapsed, because a phrase split across the
    page's ~90-column wrapping is not absent — it is the same phrase with a line break in it.
    A line break inside removed markup collapses differently: the markup rendered nothing, so
    its sides join with no space.
    """
    chars, lines, fresh = _visible(text)
    visible: list[str] = []
    line_of: list[int] = []
    word: list[str] = []
    word_line: list[int] = []

    def flush() -> None:
        segment = html.unescape("".join(word))
        segment = INVISIBLE.sub(invisible, segment)
        segment = DASHES.sub("-", segment)
        segment = re.sub(r"\s+", " ", segment).strip()
        if segment:
            if visible:
                visible.append(" ")
                line_of.append(word_line[0])
            for char in segment:
                visible.append(char)
                line_of.append(word_line[0])
        word.clear()
        word_line.clear()

    for char, number, starts in zip(chars, lines, fresh):
        if char.isspace():
            if word and not word[-1].isspace():
                word.append(" ")
                word_line.append(number)
            continue
        if starts and word:
            flush()
        word.append(char)
        word_line.append(number)
    flush()
    if visible:
        visible.append(" ")
        line_of.append(line_of[-1])
    return "".join(visible), line_of


# How far either side of a hit a permit may sit before it stops being part of the same claim. The
# sentence is the bound; this only keeps a sentence with no full stop in it from becoming the whole
# page.
CLAUSE_WINDOW = 120


def clause_around(text: str, start: int, end: int) -> str:
    """The sentence a hit sits in, clipped to a window either side of it.

    A claim and the material it is about are written in one sentence; an exemption read from
    anywhere on the page is the one the review reproduced, where a paragraph 180 lines away
    supplied the fact. Clipping matters only for text that carries no full stop at all.
    """
    left = max(text.rfind(".", 0, start) + 1, start - CLAUSE_WINDOW)
    stop = text.find(".", end)
    right = len(text) if stop == -1 else min(stop + 1, end + CLAUSE_WINDOW)
    return text[left:right]


def hits(
    pattern: re.Pattern[str],
    permits: list[re.Pattern[str]],
    text: str,
    voiding: tuple[re.Pattern[str], ...] = (),
) -> list[re.Match[str]]:
    """Every match that is a hit: the pattern matched and no permit that stands matched its
    sentence.

    A phrase with no permits is its own matches, so this is the only path a hit takes. A permit
    that matched is not enough on its own: a `voiding` pattern cancels it when the sentence
    denies the material the permit names, which is a sentence the permit was never meant to
    rescue.
    """
    if not permits:
        return list(pattern.finditer(text))
    found: list[re.Match[str]] = []
    for match in pattern.finditer(text):
        clause = clause_around(text, match.start(), match.end())
        if any(void.search(clause) for void in voiding) or not any(
            permit.search(clause) for permit in permits
        ):
            found.append(match)
    return found


def readings(value: str, line: int) -> list[tuple[str, list[int]]]:
    """One attribute value under both readings of its invisible separators.

    Deleting them joins a split word back together; reading them as spaces keeps two words
    apart. A value carrying either is scanned both ways, because a separator placed inside a
    word and one placed between words are different evasions of the same phrase.
    """
    escaped = value.replace("<", "&lt;").replace(">", "&gt;")
    plain, _ = normalise(escaped)
    found = [(plain, [line] * len(plain))] if plain else []
    if INVISIBLE.search(html.unescape(value)):
        spaced, _ = normalise(escaped, invisible=" ")
        if spaced and spaced != plain:
            found.append((spaced, [line] * len(spaced)))
    return found


def meta_streams(raw: str) -> list[tuple[str, list[int]]]:
    """The prose a page carries in its `meta` attributes, normalised, with its source line.

    Each `content` is normalised on its own, because it is its own text: a sentence there is not a
    continuation of the body's prose, and joining the two would invent a phrase neither carries.
    The line is the tag's, which is where somebody reading the source finds it.
    """
    found: list[tuple[str, list[int]]] = []
    for tag in META_ELEMENT.finditer(raw):
        element = tag.group(0)
        key = META_KEY.search(element)
        if key is None:
            continue
        name = (key.group(1) or key.group(2) or "").lower()
        if name not in META_PROSE_KEYS and not name.startswith(META_PROSE_PREFIXES):
            continue
        content = META_CONTENT.search(element)
        if content is None:
            continue
        value = content.group(1) or content.group(2) or ""
        line = raw.count("\n", 0, tag.start()) + 1
        found.extend(readings(value, line))
    return found


def _without_comments_or_scripts(raw: str) -> str:
    """`raw` with comments and script/style bodies blanked, newlines kept.

    Attribute prose is read out of real elements only: a regex over the whole page also
    matches an `alt=` quoted inside a comment or a script string, where no reader meets it
    as an attribute. Blanking (rather than cutting) keeps every line number honest.
    """

    def blank(match: re.Match[str]) -> str:
        return "".join("\n" if char == "\n" else " " for char in match.group(0))

    out = re.sub(r"<!--.*?-->", blank, raw, flags=re.DOTALL)
    return re.sub(
        r"<(script|style)\b[^>]*>.*?</\1\s*>", blank, out, flags=re.DOTALL | re.IGNORECASE
    )


def attribute_streams(raw: str) -> list[tuple[str, list[int]]]:
    """The prose elements carry in `alt`, `aria-label`, `title` and `placeholder` attributes.

    A reader meets these without the body text moving: alt text on an image, the name an
    accessible control announces, a tooltip, a prompt's placeholder. Tag stripping made them
    invisible to the phrase scan, so a claim written only there passed. Each value is its own
    stream, normalised on its own, at the line the attribute sits on.
    """
    found: list[tuple[str, list[int]]] = []
    cleaned = _without_comments_or_scripts(raw)
    # Actual start tags only, walked quote-aware: an `alt=` quoted inside another
    # attribute's value is that value's text, not an attribute a reader meets.
    at = 0
    while at < len(cleaned):
        lt = cleaned.find("<", at)
        if lt == -1:
            break
        end = _tag_end(cleaned, lt)
        if end == -1:
            break
        tag = cleaned[lt : end + 1]
        if re.match(r"<\s*[a-zA-Z]", tag):
            # Sequential parse: each quoted value is consumed whole, so an `alt=` quoted
            # inside another attribute's value is never read as an attribute of its own.
            for match in ATTRIBUTE_ASSIGNMENT.finditer(tag):
                if match.group(1).lower() not in PROSE_ATTRIBUTE_NAMES:
                    continue
                value = match.group(2) or match.group(3) or match.group(4) or ""
                if not value.strip():
                    continue
                line = cleaned.count("\n", 0, lt + match.start()) + 1
                found.extend(readings(value, line))
        at = end + 1
    return found


def _registry_json(path: str, token: str | None = None) -> dict:
    request = urllib.request.Request(f"https://{REGISTRY_HOST}/v2/{path}")
    request.add_header("Accept", ", ".join(MANIFEST_TYPES))
    if token is not None:
        request.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
        return json.loads(response.read())


def anonymous_pull_token(repository: str) -> str:
    """The token a `docker pull` gets with no credentials: ghcr mints one to a bare GET."""
    with urllib.request.urlopen(
        f"https://{REGISTRY_HOST}/token?scope=repository:{repository}:pull"
        f"&service={REGISTRY_HOST}",
        timeout=REQUEST_TIMEOUT_SECONDS,
    ) as response:
        return json.loads(response.read())["token"]


def published_tag_legs(repository: str) -> dict[str, tuple[str, ...]]:
    """{platform: layer digests} for one package's tag, from the per-platform manifests.

    The tag's own document is an index that points at those; the layers live in the manifests
    it names, which is why the index alone cannot answer what this asks. Attestation entries
    carry `platform: unknown/unknown` and are skipped by the `os` filter.
    """
    token = anonymous_pull_token(repository)
    index = _registry_json(f"{repository}/manifests/{PUBLISHED_IMAGE_TAG}", token)
    legs: dict[str, tuple[str, ...]] = {}
    for entry in index.get("manifests", []):
        platform = entry.get("platform", {})
        if platform.get("os") != "linux":
            continue
        manifest = _registry_json(f"{repository}/manifests/{entry['digest']}", token)
        layers = tuple(layer["digest"] for layer in manifest.get("layers", []))
        if layers:
            legs[f"linux/{platform.get('architecture')}"] = layers
    return legs


def check_published_tag(reference: str) -> int:
    """One pinned reference against the registry its tag names.

    Returns 0 when the tag pulls anonymously and carries two builds, 1 when it does not, 2 when
    the registry cannot be asked.
    """
    # The reference without its registry host and its tag: what a pull token is scoped to.
    repository = reference.split("/", 1)[1].rsplit(":", 1)[0]
    try:
        legs = published_tag_legs(repository)
    except (urllib.error.URLError, OSError, ValueError, KeyError) as error:
        print(
            f"check-claims: cannot ask {REGISTRY_HOST} for {reference} ({error}); the tag "
            "cannot be checked against the artefact it names, so this is a failure rather "
            "than a pass",
            file=sys.stderr,
        )
        return 2

    absent = sorted({"linux/amd64", "linux/arm64"} - set(legs))
    if absent:
        print(
            f"check-claims: {reference} carries no manifest for {' or '.join(absent)}; the "
            "image commands the page hands a reader have to run on the machine they run it on",
            file=sys.stderr,
        )
        return 1
    amd64, arm64 = legs["linux/amd64"], legs["linux/arm64"]
    if amd64 == arm64:
        print(
            f"check-claims: the amd64 and arm64 manifests of {reference} carry identical "
            f"layers ({' '.join(amd64)}). A platform entry only labels a slot: an arm64 leg "
            "holding the other platform's build is the defect this asserts against",
            file=sys.stderr,
        )
        return 1
    print(
        f"check-claims: the published image {reference} pulls anonymously and carries two "
        f"builds — amd64 {' '.join(d.removeprefix('sha256:')[:12] for d in amd64)}, "
        f"arm64 {' '.join(d.removeprefix('sha256:')[:12] for d in arm64)}"
    )
    return 0


def check_published_image(pages: list[Scanned]) -> int:
    """The page's image references against the two the project publishes, and each against the
    registry its tag names.

    The section prints the repository without its tag — docker reads a bare repository as `:latest` —
    so a reference is read as its `:latest` form (`with_default_tag`) before it is compared, and
    the same page still may not name a version the release does not publish.

    Returns 0 when all of that holds, 1 when the page names something else or names only one of
    the two, 2 when the registry cannot be asked.
    """
    root = root_of_this_checkout()
    named: list[str] = []
    wrong: list[str] = []
    for page in pages:
        for match in IMAGE_REFERENCE.finditer(page.text):
            printed = match.group(0)
            reference = with_default_tag(printed)
            named.append(reference)
            if reference not in IMAGE_REFERENCES:
                where = os.path.relpath(page.path, root)
                wrong.append(f"{where}:{page.line_of[match.start()]}: {printed!r}")
    if wrong:
        for where in wrong:
            print(
                f"check-claims: the page hands a reader {where}, and the references it may "
                f"name are {', '.join(repr(one) for one in IMAGE_REFERENCES)}",
                file=sys.stderr,
            )
        return 1
    if not named:
        print(
            f"check-claims: none of {len(pages)} scanned file(s) carries a reference to an "
            f"image this project publishes, and the references the page may hand a reader are "
            f"{', '.join(repr(one) for one in IMAGE_REFERENCES)}: the page's happy path is "
            "where they are handed over, so a scan that never reaches them is not checking "
            "the tags",
            file=sys.stderr,
        )
        return 1
    absent = [reference for reference in IMAGE_REFERENCES if reference not in named]
    if absent:
        print(
            f"check-claims: the page names {', '.join(sorted(set(named)))} and not "
            f"{', '.join(absent)}; the command it hands a reader runs both containers, so one "
            "of the two packages standing in for the other is a command that pulls an image "
            "the page is not about",
            file=sys.stderr,
        )
        return 1

    for reference in IMAGE_REFERENCES:
        status = check_published_tag(reference)
        if status != 0:
            return status
    return 0


def command_block_markups(page: Scanned) -> list[str]:
    """The Run section's printed blocks, as markup, in the order the page puts them.

    Answers [] for a page that carries no such block, which is a failure where the block is
    required rather than a quiet pass: a scan that reaches no command is not checking one. Each
    command is read as the block it is printed in, because a reader selects a block, and the three
    steps are three selections.
    """
    markups: list[str] = []
    at = 0
    while True:
        match = COMMAND_BLOCK.search(page.raw, at)
        if match is None:
            return markups
        found = element_from(page.raw, match)
        if found is None:
            return markups
        _tag, markup = found
        markups.append(markup)
        at = match.start() + len(markup)


def command_blocks(page: Scanned) -> list[list[str]]:
    """Those blocks' printed lines, one list each: what the command is read out of."""
    return [
        [normalise(line.group("line"))[0] for line in RUN_BLOCK_LINE.finditer(markup)]
        for markup in command_block_markups(page)
    ]


def command_clauses(command: str) -> list[str]:
    """One command of the chain each.

    A clause ends where a failure would stop the rest of the chain, so a `||` guarding one stays
    inside it rather than starting another.
    """
    clauses: list[str] = []
    start = 0
    for separator in COMMAND_SEPARATOR.finditer(command):
        clauses.append(command[start : separator.start()])
        start = separator.end()
    clauses.append(command[start:])
    return clauses


def network_named_in(clause: str, verb: re.Match[str]) -> ParsedName | None:
    """The network a `docker network …` clause names, or None when it names none.

    Read from the clause's own words rather than from a spelling of its own: a flag is not a name,
    and neither is what a redirection writes, so `docker network create --driver bridge selvage`
    and `docker network create selvage 2>/dev/null` both name `selvage`.
    """
    tail = re.split(r"\|\||&&|;|[|&<>]", clause[verb.end() :])[0]
    named = [
        word
        for word in tail.split()
        if not word.startswith("-") and re.search(r"[A-Za-z]", word) is not None
    ]
    return ParsedName(named[-1]) if named else None


class UnseamedComparison(Exception):
    """A name read out of a command, compared outside the seam that holds the reading."""


# Set while `reads_the_name` is comparing, and only then: a reading is swappable there, so that is
# the one place a comparison of two names is allowed to answer.
reading_a_name = False


class ParsedName(str):
    """A container name, a network name or an image reference, read out of a command.

    Comparing two of these is a claim that two readings name the same thing, and every such claim
    has to be one the fixture harness can swap for the weaker reading a later edit would leave in
    its place: `selvage-net` is a different name from `selvage`, a `\b` search does not say so
    because a hyphen is one, and a comparison written around `reads_the_name` is one nothing swaps
    and nothing notices. That is
    what this class closes: the operators below answer inside the seam alone and name the line that
    wrote them otherwise, so a comparison written where no fixture can hold it fails the check
    rather than passing the page.

    Holding the text this way costs nothing a rule needs. The value still formats and prints as the
    string it was read from, so every message a rule emits is unchanged. Ordering one of these is a
    comparison like any other and is refused with the rest, so a rule that wants names in order
    sorts their text instead.

    A `str` this is, so what it can refuse is bounded by which side does the answering. The
    operators and methods below are the ones Python hands the subclass: `==`, `!=` and the four
    orderings answer for a `plain` receiver too, because a subclass's reflected method is tried
    first, and `in` is refused where this is the `str` it searches and `startswith`, `endswith`,
    `find`, `index` and `count` where this is the object they are called on. A plain receiver
    answers for the rest — `name in plain_text`, `plain.startswith(name)`, `plain.find(name)`, and
    the `str` side of any operator that answers with plain text, `"-" + name` among them — and so
    does any method that answers with plain text, `name.lower()` and `name.strip()` among them.
    `docs/claim-filter.md` writes that limit out with the edit that defeats each, and
    `seam_problems` fails this check when one of the refusals goes.

    What it does not close either is a comparison of the text a name was read from — a `.split()` of
    the clause, a fresh pattern matched against it — because that value is not one of these and
    carries no record of where it came from. `unseamed_field_problems` scans this file for the
    reads that would produce one, and the reach of both halves is written out in
    `docs/claim-filter.md`.
    """

    __hash__ = str.__hash__

    def _through_the_seam_alone(self) -> None:
        if not reading_a_name:
            # The third frame up is the line that wrote the comparison: this method, the operator
            # that called it, and the rule body.
            written = traceback.extract_stack()[-3]
            raise UnseamedComparison(
                f"{self!r} is a name read out of a command and is compared outside "
                f"`reads_the_name` at {written.filename}:{written.lineno}, where no fixture can "
                "hold the reading: name the place in `RUN_READINGS` and compare through the "
                "seam"
            )

    def __eq__(self, other: object) -> bool:
        self._through_the_seam_alone()
        return str.__eq__(self, other)

    def __ne__(self, other: object) -> bool:
        self._through_the_seam_alone()
        return str.__ne__(self, other)

    def __contains__(self, other: object) -> bool:
        self._through_the_seam_alone()
        return str.__contains__(self, other)

    def __lt__(self, other: object) -> bool:
        self._through_the_seam_alone()
        return str.__lt__(self, other)

    def __le__(self, other: object) -> bool:
        self._through_the_seam_alone()
        return str.__le__(self, other)

    def __gt__(self, other: object) -> bool:
        self._through_the_seam_alone()
        return str.__gt__(self, other)

    def __ge__(self, other: object) -> bool:
        self._through_the_seam_alone()
        return str.__ge__(self, other)

    def startswith(self, prefix: str | tuple[str, ...], *rest: int) -> bool:
        self._through_the_seam_alone()
        return str.startswith(self, prefix, *rest)

    def endswith(self, suffix: str | tuple[str, ...], *rest: int) -> bool:
        self._through_the_seam_alone()
        return str.endswith(self, suffix, *rest)

    def find(self, sub: str, *rest: int) -> int:
        self._through_the_seam_alone()
        return str.find(self, sub, *rest)

    def index(self, sub: str, *rest: int) -> int:
        self._through_the_seam_alone()
        return str.index(self, sub, *rest)

    def count(self, sub: str, *rest: int) -> int:
        self._through_the_seam_alone()
        return str.count(self, sub, *rest)


def container_name_in(clause: str) -> ParsedName | None:
    """The name a clause gives its container, or None when it gives it none."""
    found = CONTAINER_NAME.search(clause)
    return ParsedName(found.group("name")) if found is not None else None


def network_attached_in(clause: str) -> ParsedName | None:
    """The network a clause attaches its container to, or None when it attaches it to none."""
    found = NETWORK_FLAG.search(clause)
    return ParsedName(found.group("name")) if found is not None else None


def server_address_in(clause: str) -> str | None:
    """The address a clause points its container at its server with, as the section prints it, or None.

    The address is text a rule prints and reads a host out of, not a name two rules are about: the
    *host* is the name a rule compares against the containers the command gives names to, and
    `server_address_host` is what reads that out as one.
    """
    found = SERVER_ADDRESS.search(clause)
    return found.group("url") if found is not None else None


# The places the rules compare two names, each named because a name read as a search is what a
# fixture has to hold: `selvage-net` is a different name from `selvage`, a `\b` boundary does not
# say so because a hyphen is one, and read as a search `selvage-net` stands in for `selvage`. The
# shape reaches the network each run is attached to, the container the address names and the
# references the two runs carry: `selvage-net` read as `selvage` is a page container off the network
# its server is on, and `selvaged:latest-extra` read as `selvaged:latest` is a run this project
# publishes no image for. Every one of these places reads through `reads_the_name`,
# `run_section_reading_problems` swaps one place at a time for the search and requires a fixture to go
# red, and a comparison written outside it is refused where it is written — so a place no fixture
# distinguishes is reported rather than left in place, and a place nobody named is not silent.
READING_CONTAINER_NETWORK = "the network each run attaches its container to"
READING_ADDRESSED_CONTAINER = "the container the server's address names"
READING_PAGE_IMAGE_RUN = "the page image on the run the address is given to"
READING_SERVER_IMAGE_RUN = "the server image on the run beside it"
READING_TEARDOWN_NAME = "the teardown operands against the startup names"


def the_same_name(one: str, other: str) -> bool:
    """Whether the whole of `one` is the whole of `other`, which is what a name claim reads.

    The two are the pair the place compares: two network names, a container name against a host an
    address names, or a reference a run carries against the one it has to be. An empty name — a run
    that gives no container a name, an address whose host is missing — is not the whole of any name
    but itself.
    """
    return one == other


def the_same_name_as_a_search(one: str, other: str) -> bool:
    """`the_same_name` weakened the way a search weakens a name: one inside the other reads as it.

    That is the reading a later edit reaches for — `selvage` inside `selvage-net`, `selvaged:latest`
    inside `selvaged:latest-extra` — and it is what these places are written to refuse.
    """
    return one in other or other in one


def names_something(name: ParsedName) -> bool:
    """Whether a name read out of the section names anything at all.

    The empty name is what a reading answers when there was nothing to read: a run that gives its
    container no name, an address whose host is missing. Two of those are not two names that are
    the same, and a rule that read them as one passed a section whose page container is pointed at
    `http://:8080` beside a server run it gives no name to — a pair that relays to nothing, read
    as satisfied by the very emptiness that is the defect. So the rule that compares a host against
    the containers the command names asks this of both, and an empty name is never evidence.
    """
    return str.__len__(name) > 0


# `(the reading the place does, the search it must not be)`.
RUN_READINGS: dict[str, tuple[Callable[[str, str], bool], Callable[[str, str], bool]]] = {
    READING_CONTAINER_NETWORK: (the_same_name, the_same_name_as_a_search),
    READING_ADDRESSED_CONTAINER: (the_same_name, the_same_name_as_a_search),
    READING_PAGE_IMAGE_RUN: (the_same_name, the_same_name_as_a_search),
    READING_SERVER_IMAGE_RUN: (the_same_name, the_same_name_as_a_search),
    READING_TEARDOWN_NAME: (the_same_name, the_same_name_as_a_search),
}

# Which places the fixtures reached, which of them read a name the search would read differently,
# and which of them the harness has swapped for the search. A place nothing reached is a place the
# rules no longer read; a place reached without a disagreement is one no fixture tells the search
# apart at; a place that disagreed without reddening a fixture is one where the difference never
# reaches a rule's answer.
readings_reached: set[str] = set()
readings_disagreed: set[str] = set()
swapped_readings: set[str] = set()


def reads_the_name(site: str, one: str, other: str) -> bool:
    """Whether the field `one` reads as the field `other`, the way the place `site` reads a pair.

    The two are the pair the place compares, in the order its reading documents them: a clause and
    the name it has to carry, or two names a rule is about to call the same. The place is passed by
    its caller rather than inferred from the fields, because it is what the fixture harness swaps:
    one place weakened at a time is what says a fixture holds *that* place, where a reading weakened
    everywhere would be held by whichever fixture noticed it first.

    A `ParsedName` answers nowhere else. That is what keeps a claim about two names inside the table
    of places a fixture can hold, and it is why the flag below is set here and unset everywhere
    else.
    """
    global reading_a_name
    readings_reached.add(site)
    reading, weakened = RUN_READINGS[site]
    was_reading = reading_a_name
    reading_a_name = True
    try:
        if site not in swapped_readings:
            return reading(one, other)
        if reading(one, other) != weakened(one, other):
            readings_disagreed.add(site)
        return weakened(one, other)
    finally:
        reading_a_name = was_reading


def server_address_host(address: str) -> ParsedName:
    """The host an address names, in either form the page image accepts.

    `http://selvaged:8080` is a URL and is read as one. A bare `selvaged:8080` is not: as a URL
    its scheme is `selvaged`, which has no host at all, so the bare form — the one
    `web_client`'s README documents and `reference_server`'s README uses — is read as a host and
    an optional port instead. An address that names no host answers '' here, and '' names nothing:
    the rule that compares this against the containers the command names fails on it, because
    `names_something` says an empty name is not a host any container can be.

    The parameter is the address as text, and the host is the one thing read out of it that is a
    name: a rule compares that against the names the command gives its containers, and it is read
    as a `ParsedName` here so that comparison goes through the seam like any other.
    """
    if "://" in address:
        return ParsedName(urlsplit(address).hostname or "")
    host = address.split("/", 1)[0]
    if host.startswith("["):
        return ParsedName(host[1:].split("]", 1)[0])
    name, _, port = host.rpartition(":")
    return ParsedName(name if name and port.isdigit() else host)


def port_named_by(address: str) -> int | None:
    """The port the address the section prints names, or None when it names none."""
    match = RUN_OPENED_AT.search(address)
    if match is None or match.group("port") is None:
        return None
    return int(match.group("port"))


def mapping_fields(mapping: str) -> tuple[str, str, str]:
    """Docker's `-p` value as `(the host it names, its host port, its container port)`.

    The form is `[host-ip:][host-port:]container-port[/proto]`, and each of the first two may be
    absent. The host may be an IPv6 address, which is bracketed because it carries colons of its
    own, so it is read before the rest is split on them: `[::1]:8080:8080` is the host `::1` with
    the two ports after it, not five fields.
    """
    body = mapping.split("/", 1)[0]
    host = ""
    if body.startswith("["):
        host, _, body = body[1:].partition("]")
        body = body.removeprefix(":")
    fields = body.split(":")
    if len(fields) >= 3:
        return fields[0], fields[-2], fields[-1]
    if len(fields) == 2:
        return host, fields[0], fields[1]
    return host, "", fields[0]


def host_port_of_mapping(mapping: str) -> int | None:
    """The port a mapping publishes on the host, or None when it publishes none.

    Only the field before the last colon is a port on the host: `-p 8080` publishes the container's
    port on one docker picks, which is not a port the section's address can name.
    """
    host_port = mapping_fields(mapping)[1]
    return int(host_port) if host_port.isdigit() else None


def container_port_of_mapping(mapping: str) -> int | None:
    """The published port read as the mapping's last field: the edit this file has to refuse.

    Docker's last field is the container's port, and the guard above is left where it is: a mapping
    that names no host port is still read as naming none, and only the field the port comes out of
    moves. That is the shape a later hand reaches for — `fields[-1]` in place of `fields[-2]` — and
    the fixture that refuses it is a mapping
    whose two fields differ.
    """
    host_port, container_port = mapping_fields(mapping)[1:]
    if not host_port.isdigit() or not container_port.isdigit():
        return None
    return int(container_port)


# The mapping reading the fixture harness swaps, and the one it swaps in.
published_port_reading: Callable[[str], int | None] = host_port_of_mapping


def published_host_port(clause: str) -> int | None:
    """The host port a clause publishes, or None when it publishes none."""
    found = PUBLISHED_MAPPING.search(clause)
    if found is None:
        return None
    return published_port_reading(found.group("mapping"))


def published_host_address(clause: str) -> str:
    """The host address a clause publishes on, '' when its mapping names none.

    Docker leaves the host to itself when the mapping names none, and what is read here is the
    mapping and not docker's choice: an address nobody wrote is not one the section's own address can
    be held to, and the fixture that holds this reading is a mapping that names another one.
    """
    found = PUBLISHED_MAPPING.search(clause)
    if found is None:
        return ""
    return mapping_fields(found.group("mapping"))[0]


def run_image_operand(clause: str) -> ParsedName:
    """The reference a run names as its image, or '' when it names none.

    Docker's grammar puts the image after the options, so the reference read is the first token
    that is one of the project's references and nothing else, and a token that is an option or
    carries one (`--label note=ghcr.io/…`, `-v ghcr.io/…:/data`) is not it: read as `search`
    would, a reference in an option's value classifies the run as the image that value names, and
    a command with the two images in each other's place would pass.

    The section prints the repository without its tag, and docker reads a bare repository as
    `:latest`, so what is handed back is the reference with that tag spelled out: the comparison
    against the pinned reference is then the whole-name reading it has always been, and a run
    carrying any other tag of the same package is still refused.
    """
    for token in clause.split():
        if token.startswith("-") or "=" in token:
            continue
        if IMAGE_REFERENCE.fullmatch(token):
            return ParsedName(with_default_tag(token))
    return ParsedName("")


def classed_elements(raw: str, wanted: str) -> list[str]:
    """The markup of every element of `raw` whose class list carries `wanted`.

    The class is read as a whole name out of the class attribute's own tokens, so `command-line`
    does not answer for `command-label`. An element the scan cannot follow to its own closer is
    left out rather than guessed at.
    """
    found: list[str] = []
    for match in CLASSED_ELEMENT.finditer(raw):
        if wanted not in match.group("classes").split():
            continue
        element = element_from(raw, match)
        if element is not None:
            found.append(element[1])
    return found


def run_section_problems(blocks: list[list[str]]) -> list[str]:
    """What the section's commands have to be, one problem each.

    The section hands a reader three lines: the network the two containers share, the server that
    holds the room, and the page that reaches it. The first has to create that network before
    either run names it, every run
    has to join it, every run has to be detached, and the address the page container is given is
    read as two claims about the others: some run has to give that host a name on the network the
    two are attached to, and the run carrying the address has to be the one that publishes a port,
    or the page asks for a server nothing answers for. Neither side of that first claim may be the
    empty name — an address whose host is empty names no container, a run given no `--name` names
    none — because the two of those are equal and a section that relays to nothing would read as
    satisfied. The address is also read against the two references the page publishes: the run a
    reader opens carries the page image and the run beside it the server's, so the two swapped is a
    reader sent to the server's port for a page, and the server's run publishes nothing, because a
    port there collides with the page's own.

    Every rule here carries a fixture in `RUN_FIXTURES`, and each fixture pins the fragment
    its rule emits, so a rule removed is a rule this file fails on rather than one nothing reads.
    Every comparison of two names goes through `reads_the_name` with one of the places named at the
    top of this file, and it is a fixture rather than the code that says each place is held:
    `run_section_reading_problems` swaps each place in turn for the search it must not be and requires
    a fixture to go red, so a place whose fixtures all stay green is a reading nobody holds. A
    comparison written straight into this body instead is refused where it is written, because the
    names here are `ParsedName` and only the seam answers for one of those.

    What it does not read is anything about a second paste: the section promises nothing about one, so
    there is no shape here for it to hold.
    """
    problems: list[str] = []
    # Each block is one line a reader pastes, so the clauses of a block are read together and the
    # blocks are not joined to each other: two commands printed one above the other are not a chain.
    clauses = [
        clause for block in blocks for clause in command_clauses(" ".join(block))
    ]

    network: ParsedName | None = None
    created_at: int | None = None
    first_run: int | None = None
    for index, clause in enumerate(clauses):
        if first_run is None and DOCKER_RUN.search(clause) is not None:
            first_run = index
        created = NETWORK_CREATE.search(clause)
        if created is not None and network is None:
            network = network_named_in(clause, created)
            created_at = index
    if network is None:
        problems.append("does not create the network the two containers share")
    elif created_at is not None and first_run is not None and first_run < created_at:
        # The first command is the network's: a run that names a network nothing has created yet
        # fails where the reader pastes it, so the creation has to stand before every run.
        problems.append(
            f"runs a container before the command that creates {network}, so the run reaches "
            "a network nothing has made yet"
        )

    # The containers the runs start: the name each runs under, the network it is attached to, and
    # the clause itself, so the address one of them carries can be read against the others.
    started: list[tuple[ParsedName, ParsedName | None, str]] = []
    for clause in clauses:
        if DOCKER_RUN.search(clause) is None:
            continue
        named = container_name_in(clause)
        attached = network_attached_in(clause)
        started.append((named if named is not None else ParsedName(""), attached, clause))
        if DETACHED.search(clause) is None:
            problems.append(
                "runs a container without `-d`, so the run holds the reader's terminal instead "
                "of returning their prompt"
            )
        if network is not None and not (
            attached is not None
            and reads_the_name(READING_CONTAINER_NETWORK, attached, network)
        ):
            problems.append(
                f"runs a container that is not on {network}, the network it creates, so the "
                "page cannot reach its server by the name it is given"
            )
    if not started:
        problems.append("runs no container")

    addressed = 0
    for _name, _attached, clause in started:
        address = server_address_in(clause)
        if address is None:
            continue
        addressed += 1
        host = server_address_host(address)
        # A name that names nothing is not a name: `http://:8080` gives the page container no host
        # and a run given no `--name` gives it no container, and the two compared equal, so this
        # rule read a section whose page relays to nothing as satisfied. Both sides are asked here
        # rather than leaving it to the reading, because `reads_the_name` is the place a fixture
        # harness swaps for a weaker one, and a weaker reading is what `''` slips through.
        elsewhere = [
            one
            for one, _network, other in started
            if names_something(one)
            and names_something(host)
            and reads_the_name(READING_ADDRESSED_CONTAINER, one, host)
            and other != clause
        ]
        if not names_something(host):
            problems.append(
                f"points a container at {address} and names no host in it, so that address "
                "reaches nothing"
            )
        elif not elsewhere:
            problems.append(
                f"points a container at {address} and gives no other container "
                f"the name {host!r}, so that address reaches nothing"
            )
        elif PUBLISHED_PORT.search(clause) is None:
            problems.append(
                f"gives {address} to a container that publishes no port, so the "
                "page a reader opens is not the one that relays to the server"
            )
    if not addressed:
        problems.append(
            "gives no container `-e SELVAGE_SERVER`, so the page image it publishes has no "
            "server to relay to"
        )

    # Which of the two references the page hands a reader sits on which run, read only when the
    # command names them at all: a shape carrying neither is one with nothing to compare, which is
    # why the fixture shapes are written with names of their own. The run the address is given to is
    # the container a reader opens, so that run is the page image and the run beside it is the
    # server's: the two swapped is a reader sent to the server's port for a page, and the address on
    # the server's run is one sent to a container that serves no page. The server's run publishes
    # nothing, because the page container is the only one the section publishes: a second `-p` there
    # is a collision that leaves the page container never starting.
    named_runs: list[tuple[str, ParsedName]] = [
        (clause, run_image_operand(clause)) for _name, _attached, clause in started
    ]
    if any(reference for _clause, reference in named_runs):
        for clause, reference in named_runs:
            given = SERVER_ADDRESS.search(clause) is not None
            shown = reference or "a container this project publishes no image for"
            if given and not reads_the_name(READING_PAGE_IMAGE_RUN, reference, PAGE_REFERENCE):
                problems.append(
                    f"gives `-e SELVAGE_SERVER` to the run carrying {shown}, and the address "
                    f"belongs on the page image {PAGE_REFERENCE}: the container that publishes "
                    "the port a reader opens is the server's own"
                )
            on_the_server = reads_the_name(
                READING_SERVER_IMAGE_RUN, reference, SERVER_REFERENCE
            )
            if not given and reference and not on_the_server:
                problems.append(
                    f"runs {shown} on the container that is given no `-e SELVAGE_SERVER`, which "
                    f"is the container the server's image belongs on, {SERVER_REFERENCE}"
                )
            elif not given and not reference:
                problems.append(
                    "runs a container this project publishes no image for on the container that "
                    "is given no `-e SELVAGE_SERVER`, and the section hands a reader two runs: the "
                    f"page image {PAGE_REFERENCE} on the one the address is given to and the "
                    f"server's {SERVER_REFERENCE} beside it"
                )
            if on_the_server and PUBLISHED_PORT.search(clause) is not None:
                problems.append(
                    f"publishes a port on the run carrying the server image {SERVER_REFERENCE}, "
                    "and the server has none on the host: a server that takes 8080 leaves the "
                    "page container's own `-p` nothing to bind and the page never starts"
                )
    return problems


def docker_command_words(clause: str) -> list[str]:
    """Read a Docker invocation at the start of one command_clauses clause, not arbitrary shell."""
    try:
        words = shlex.split(clause)
    except ValueError:
        return []
    if not words or words[0] != "docker":
        return []
    index = 1
    valued_options = {
        "--config", "--context", "-c", "--host", "-H", "--log-level", "-l",
        "--tlscacert", "--tlscert", "--tlskey",
    }
    daemon_options = (valued_options - {"--log-level", "-l"}) | {"--tls", "--tlsverify"}
    while index < len(words) and words[index].startswith("-"):
        option = words[index]
        selects_daemon = option.split("=", 1)[0] in daemon_options
        if not option.startswith("--"):
            for flag in option[1:]:
                if flag in {"c", "H"}:
                    selects_daemon = True
                    break
                if flag in {"l", "="}:
                    break
        if selects_daemon:
            raise ValueError(f"must not select a Docker daemon using {option}")
        index += 1
        if option in valued_options:
            index += 1
    return words[index:]


def teardown_problems(blocks: list[list[str]]) -> list[str]:
    """Require teardown after startup, using the names startup actually creates."""
    clauses = [
        re.sub(r"^\$\s*", "", clause.strip())
        for block in blocks
        for clause in command_clauses(" ".join(block))
    ]
    try:
        invocations = [(index, docker_command_words(clause)) for index, clause in enumerate(clauses)]
    except ValueError as error:
        return [str(error)]
    runs = [(index, clause) for index, clause in enumerate(clauses) if DOCKER_RUN.search(clause)]
    page_names = [container_name_in(clause) for _, clause in runs if SERVER_ADDRESS.search(clause)]
    server_names = [container_name_in(clause) for _, clause in runs if not SERVER_ADDRESS.search(clause)]
    networks = [
        network_named_in(clause, found)
        for clause in clauses
        if (found := NETWORK_CREATE.search(clause)) is not None
    ]
    if len(page_names) != 1 or len(server_names) != 1 or len(networks) != 1:
        return ["cannot derive teardown names from one network and two startup runs"]
    expected = [page_names[0], server_names[0], networks[0]]
    if any(name is None or not names_something(name) for name in expected):
        return ["cannot derive teardown names from unnamed startup resources"]
    stops = [(index, words) for index, words in invocations if words[:1] == ["stop"]]
    removals = [(index, words) for index, words in invocations if words[:2] == ["network", "rm"]]
    problems: list[str] = []
    if len(stops) != 1:
        problems.append("must print one docker stop naming both startup containers")
    if len(removals) != 1:
        problems.append("must print one docker network rm naming the startup network")
    if problems:
        return problems
    stop_at, stop = stops[0]
    remove_at, remove = removals[0]
    if len(stop) != 3:
        return ["must print one docker stop naming both startup containers"]
    if len(remove) != 3:
        return ["must print one docker network rm naming the startup network"]
    actual = [ParsedName(stop[1]), ParsedName(stop[2]), ParsedName(remove[2])]
    for given, wanted in zip(actual, expected):
        if wanted is not None and not reads_the_name(READING_TEARDOWN_NAME, given, wanted):
            problems.append(f"teardown names {given!r} instead of startup resource {wanted!r}")
    if not max(index for index, _ in runs) < stop_at < remove_at:
        problems.append("must stop after startup and remove the network after stopping both containers")
    return problems


def check_run_section_teardown(pages: list[Scanned]) -> int:
    reached = 0
    failed = False
    for page in pages:
        blocks = command_blocks(page)
        if not any(blocks):
            continue
        reached += 1
        for problem in teardown_problems(blocks):
            print(f"check-claims: teardown at {page.path} {problem}", file=sys.stderr)
            failed = True
    if failed:
        return 1
    if not reached:
        print("check-claims: reached no command blocks for teardown", file=sys.stderr)
        return 2
    print("check-claims: teardown stops both startup containers, then removes their network")
    return 0


def run_section_region(page: Scanned) -> str:
    """The Run section's own text, the region the address it prints for a reader is read out of.

    The section prints the address and the command that publishes it inside one element, and the class
    is the section's own, so what is asked for is the element carrying both: a section the scan cannot
    follow to its closer, or one that carries an address and no command, answers '' rather than a
    fragment, which is a page this check refuses to pass.
    """
    for markup in classed_elements(page.raw, RUN_SECTION_CLASS):
        if any(RUN_BLOCK_LINE.finditer(markup)):
            return normalise(markup)[0]
    return ""


def run_section_opened_at_problems(opened_at: str, blocks: list[list[str]]) -> list[str]:
    """The address the section prints against the address its command publishes on, one problem each.

    The reader is told to open an address and the command maps one, and those are two copies of one
    fact: `http://127.0.0.1:8080/` in the section's own copy and `-p 127.0.0.1:8080:8080` in the
    command under it. A command that publishes another port, or only the container's port on one
    this machine picks, sends the reader to an address nothing answers on while the copy beside it
    says it does; an address that names no port is one no command can publish to; and a mapping
    that names a host other than the loopback the section prints — `-p 192.168.1.5:8080:8080`,
    `-p [::1]:8080:8080` — publishes the page where a browser sent to the section's own address never
    reaches it. A mapping that names no host at all is left to docker, which publishes it on every
    interface the machine has, and passes: what is read here is the address a mapping carries and
    not the one docker picks. The run the address is given to is the one read, because that is the
    container the reader opens, and it is read in whichever of the section's blocks it is printed in:
    the section hands a reader three commands, and the address belongs on the one that serves the page.
    """
    port = port_named_by(opened_at)
    if port is None:
        return [
            f"prints {opened_at} as the address a reader opens, and it names no port for the "
            "command beside it to publish"
        ]
    problems: list[str] = []
    for block in blocks:
        for clause in command_clauses(" ".join(block)):
            if SERVER_ADDRESS.search(clause) is None:
                continue
            published = published_host_port(clause)
            if published is None:
                problems.append(
                    f"gives the address {opened_at} to a run that publishes no port on the "
                    "host, so the address a reader opens answers nothing"
                )
            elif published != port:
                problems.append(
                    f"publishes {published} and the section tells the reader to open {opened_at}, "
                    "so the address it prints is on a port its own command does not serve"
                )
            bound = published_host_address(clause)
            if bound and bound not in LOOPBACK_NAMES:
                problems.append(
                    f"publishes on {bound} and the section tells the reader to open {opened_at}, "
                    "so the address it prints is not one its own command serves"
                )
    return problems


def check_run_section_address(pages: list[Scanned]) -> int:
    """The address the Run section tells a reader to open, against the address its command publishes.

    The section prints one address and its command publishes one, and those are two copies of one
    fact that nothing compared: a page saying `http://127.0.0.1:8080/` over a command publishing
    `-p 127.0.0.1:9090:8080` sends every reader it has to an address nothing answers on, and the
    check that reads the command's shape cannot see it, because the command is a correct command.
    The mapping's host is read the same way: `-p 192.168.1.5:8080:8080` publishes the page where
    the section's own loopback address reaches nothing, and a page that says its container is
    published on this machine's loopback while its command puts the page on a LAN address or on
    `::1` is one whose copy and command are two different facts.

    The address is read out of the section's own text, not off the command: what the run's
    `-e SELVAGE_SERVER` names is the address the page container relays to, which is a different
    address on a different network. It is read out of that one region for the same reason: an
    address another part of the page prints is a different fact, and a section whose own copy and
    command agree is a section that is right. Every place the section states it in that region is read,
    not the first one: the section prints three commands now, so there is no longer a single block a
    section's copy could be assumed to sit beside, and the run the address belongs to is looked for in
    whichever block carries it.

    Returns 0 when the address the section prints is the address its command publishes — its host
    port, and the host that mapping names where it names one — 1 when it is not, and 2 when no
    scanned page prints a loopback address inside the section that carries a command: an address the
    check cannot find is not an address it checked.
    """
    root = root_of_this_checkout()
    failures: list[tuple[str, list[str]]] = []
    reached = 0
    for page in pages:
        blocks = command_blocks(page)
        if not any(blocks):
            continue
        region = run_section_region(page)
        addresses = sorted({match.group(0) for match in RUN_OPENED_AT.finditer(region)})
        if not addresses:
            continue
        reached += 1
        problems = [
            problem
            for opened_at in addresses
            for problem in run_section_opened_at_problems(opened_at, blocks)
        ]
        if problems:
            failures.append((os.path.relpath(page.path, root), problems))
    if failures:
        for where, problems in failures:
            for problem in problems:
                print(
                    f"check-claims: the Run section at {where} {problem}; the section prints that "
                    "address for the command beside it, and a reader who opens it reaches what "
                    "the command published or nothing",
                    file=sys.stderr,
                )
        return 1
    if not reached:
        print(
            f"check-claims: none of {len(pages)} scanned file(s) carries the address the Run section "
            "tells a reader to open inside the section that prints the command beside it, and that "
            "section prints one, so a scan that reads no address is not checking one",
            file=sys.stderr,
        )
        return 2
    print(
        "check-claims: the address the Run section tells a reader to open is the address its command "
        "publishes, its host port and the loopback its mapping names where it names one, so the "
        "address the page sends a browser to is one the run beside it serves"
    )
    return 0


def check_run_section_command(pages: list[Scanned]) -> int:
    """The Run section's three commands, against what each of them has to be.

    The section hands a reader the network the two containers share, the server that holds the room and
    the page that reaches it, one command each. What is required is that the first creates their
    network, that every run joins it under the same name, that every run is detached, that the
    address the page is given names the container its server runs in on the network both are on and
    sits on the container a reader opens, that each of the two runs carries the reference the page
    publishes for it — the page image on the run the address is given to and the server's on the
    other — and that the run carrying the server image publishes no port.

    This host has no Docker, so this reads a shape and not a run, and it knows one way of writing
    each part of it: a command that is correct but spells one of them differently fails here, and
    a broken one that keeps these words together passes it. That is the limit of the reading.
    Returns 0 when a scanned page's section carries all of it, 1 when one part is missing, and 2
    when no scanned page carries the command blocks at all.
    """
    root = root_of_this_checkout()
    failures: list[tuple[str, list[str]]] = []
    reached = 0
    for page in pages:
        blocks = command_blocks(page)
        if not any(blocks):
            continue
        reached += 1
        problems = run_section_problems(blocks)
        if problems:
            failures.append((os.path.relpath(page.path, root), problems))
    if failures:
        for where, problems in failures:
            for problem in problems:
                print(
                    f"check-claims: the Run section's commands at {where} {problem}; the section hands "
                    "them to a reader to paste, and they have to run there",
                    file=sys.stderr,
                )
        return 1
    if not reached:
        print(
            f"check-claims: none of {len(pages)} scanned file(s) carries the Run section's "
            "command block, and that block is where the project hands a reader two containers "
            "to run, so a scan that reaches no command is not checking one",
            file=sys.stderr,
        )
        return 2
    print(
        "check-claims: the Run section creates the network the two containers share before the runs "
        "that name it, runs every "
        "container detached and on that network, points the page container at the server "
        "container, gives the address to the run carrying the page image, and publishes nothing "
        "on the run carrying the server's. This reads the shape of the commands and not a run, "
        "and it knows one way of writing each part of it: a correct command in other words fails "
        "here, and a broken one that keeps these words can pass"
    )
    return 0
def served_stylesheets(page: Scanned) -> tuple[list[str], str]:
    """The CSS the served page loads, and why it could not be read, one of the two empty.

    The page names its own stylesheet, and `next start` answers the `_next/static/` prefix out of
    the build this checkout made, so the bytes are read there rather than out of the source tree: a
    rule the build pipeline drops or rewrites is not in what a reader's browser gets, and what is
    pinned here is what the page loads. Nothing outside that prefix is read, because nothing
    outside it is served.
    """
    root = root_of_this_checkout()
    hrefs: list[str] = []
    for link in STYLESHEET_LINK.finditer(page.raw):
        rel = STYLESHEET_REL.search(link.group(0))
        if rel is None or "stylesheet" not in rel.group("rel").split():
            continue
        href = STYLESHEET_HREF.search(link.group(0))
        if href is not None:
            hrefs.append(href.group("href"))
    if not hrefs:
        return [], (
            "the served page names no stylesheet, so the rule that keeps the section's prompt and "
            "labels out of a copy was not reached; a page whose stylesheet cannot be read is not "
            "a page whose selection behaviour was checked"
        )
    sheets: list[str] = []
    for href in hrefs:
        if not href.startswith(BUILD_PREFIX):
            return [], (
                f"the served page loads a stylesheet from {href!r}, which is not this "
                f"checkout's own build under {BUILD_PREFIX}, so the rule that keeps the section's "
                "prompt and labels out of a copy is not the one this build produced"
            )
        # The page names the file with the build's own root-relative href, so what is opened is
        # the file the server serves and nothing else: the path is resolved, and a page whose
        # href walks out of the served part of the build (`.next/../style.css`, or a query string
        # trying to) is refused rather than read from the source tree a rule this check exists to
        # keep out of it was written in.
        build = os.path.realpath(os.path.join(root, ".next", "static"))
        path = os.path.realpath(
            os.path.join(build, href[len(BUILD_PREFIX) :].split("?", 1)[0])
        )
        if os.path.commonpath([build, path]) != build:
            return [], (
                f"the served page loads the stylesheet {href!r}, which resolves to {path}, "
                f"outside this checkout's build at {build}; a stylesheet the build did not "
                "produce is not the one the page loads"
            )
        try:
            with open(path, encoding="utf-8") as handle:
                sheets.append(handle.read())
        except OSError as error:
            return [], (
                f"the served page loads the stylesheet {href!r} and {path} does not carry it "
                f"({error}); the page was not served by this checkout's build"
            )
    return sheets, ""


def neutralised(sheets: list[str], class_name: str) -> bool:
    """Whether a rule in one of `sheets` takes elements classed `class_name` out of a selection.

    The rule is read as a rule: the declaration has to sit in a block whose selector names that
    class, so a stylesheet that excludes some other element from the selection does not stand in
    for the one the page prints.
    """
    if not class_name:
        return False
    selector = re.compile(rf"(?:^|[^\w-])\.{re.escape(class_name)}(?![\w-])")
    for sheet in sheets:
        for rule in CSS_RULE.finditer(sheet):
            if USER_SELECT_NONE.search(rule.group("body")) and selector.search(
                rule.group("selectors")
            ):
                return True
    return False


def prompt_classes(markup: str) -> list[list[str]]:
    """The class tokens of every element of `markup` whose whole visible text is the `$ ` prompt.

    Read out of the section's own markup rather than off a class name of this file's choosing, so a
    section that renames the prompt and its rule together still passes: what is required is that the
    rule the stylesheet carries names the element the page prints.
    """
    found: list[list[str]] = []
    for match in INNER_ELEMENT.finditer(markup):
        if normalise(match.group("text"))[0].strip() != "$":
            continue
        classes = CLASS_ATTRIBUTE.search(match.group("attrs"))
        found.append(classes.group("classes").split() if classes is not None else [])
    return found


def check_command_prompt_selection(pages: list[Scanned]) -> int:
    """The section's `$ ` prompt and its labels, against the stylesheet the served page loads.

    The section prints each command under a `$ ` prompt, and the prompt is not part of the command:
    a triple-click takes the whole line, and a `$ ` pasted into a shell is `command not found` on
    the first clause of it. The labels above the blocks are the same kind of text with the same
    consequence, and a selection that reaches across two blocks takes both. What keeps them out
    of a copy is a rule in the stylesheet the page loads — `user-select: none` — so this reads
    that rule out of the built stylesheet the server is serving and requires it to name the class
    the page prints. Removing the declaration brings the pasted prompt back with nothing else in
    the tree to say so, which is the hole this closes.

    A command line whose visible text begins with `$` but which carries no prompt element is the
    same defect written into the command's own text, and fails here.

    Returns 0 when every prompt and label the section prints is out of the selection, 1 when one is
    in it, and 2 when the check cannot reach what it has to read: a section that prints no prompt
    element at all, or a stylesheet this checkout's build does not carry.
    """
    root = root_of_this_checkout()
    failures: list[tuple[str, list[str]]] = []
    promptless: list[str] = []
    reached = 0
    for page in pages:
        markups = command_block_markups(page)
        if not markups:
            continue
        reached += 1
        where = os.path.relpath(page.path, root)
        problems: list[str] = []
        sheets, why = served_stylesheets(page)
        if not sheets:
            print(f"check-claims: {why}", file=sys.stderr)
            return 2
        chrome: list[tuple[str, list[str]]] = []
        for markup in markups:
            for line in RUN_BLOCK_LINE.finditer(markup):
                inner = line.group("line")
                prompts = prompt_classes(inner)
                if not prompts and normalise(inner)[0].startswith("$"):
                    problems.append(
                        "prints a `$ ` prompt as the command's own text, so a copy takes the "
                        "prompt with it and a shell refuses the first clause"
                    )
                for tokens in prompts:
                    chrome.append(("a `$ ` prompt", tokens))
        if not any(what == "a `$ ` prompt" for what, _tokens in chrome):
            promptless.append(where)
        for label in classed_elements(page.raw, RUN_BLOCK_LABEL_CLASS):
            chrome.append((f"the label {normalise(label)[0].strip()!r}", [RUN_BLOCK_LABEL_CLASS]))
        for what, tokens in chrome:
            if not tokens:
                problems.append(
                    f"prints {what} carrying no class, so no rule can keep it out of a copy"
                )
            elif not any(neutralised(sheets, token) for token in tokens):
                problems.append(
                    f"prints {what} and no rule in the stylesheet the page loads keeps it out "
                    "of a copy, so a reader's selection takes it"
                )
        if problems:
            failures.append((where, problems))
    if failures:
        for where, problems in failures:
            for problem in problems:
                print(
                    f"check-claims: the Run section at {where} {problem}; a `$ ` or a label "
                    "pasted into a shell is a command that does not exist",
                    file=sys.stderr,
                )
        return 1
    if promptless:
        print(
            f"check-claims: the Run section at {', '.join(promptless)} prints no prompt element, "
            "and the section's design prints a `$ ` in front of each block; a pin that reaches no "
            "prompt is not checking one",
            file=sys.stderr,
        )
        return 2
    if not reached:
        print(
            f"check-claims: none of {len(pages)} scanned file(s) carries the Run section's "
            "command block, so no prompt or label of it was read",
            file=sys.stderr,
        )
        return 2
    print(
        "check-claims: every `$ ` prompt and label the Run section prints is named by a rule in "
        "the stylesheet the served page loads that takes it out of a selection, so a reader's "
        "copy of the command does not carry the prompt or the labels"
    )
    return 0




def disclosure_region(page: Scanned) -> str:
    """The page from its own `docker run` on: the text the relay's disclosure is read from.

    The paragraph sits under the packed command because a reader can take the claim and the
    command together, which is also what tells the paragraph apart from the hero. What is read is
    the page from its image's own reference onwards, so the hero cannot stand in for it —
    its chips name the same properties in a word each, and a hero line that states a fact in full
    would be the same defect again. Returns "" when the page carries no such reference, which the
    image half also fails on; this one names the absence rather than reporting four missing facts.
    """
    match = IMAGE_REFERENCE.search(page.text)
    if match is None:
        return ""
    # Bounded below by the next section's heading: the panels under the command are the
    # disclosure's place, and facts moved into the footer or a later section are not under
    # the command a reader takes them with. A missing heading fails closed (empty region,
    # so the facts report missing) rather than silently restoring the whole page.
    end = page.text.find("See it working", match.start())
    return page.text[match.start() : end] if end != -1 else ""


def first_page_stating(
    pages: list[Scanned], facts, region_of=None
) -> tuple[Scanned | None, list[tuple[str, list[str]]]]:
    """The first page that states every fact, and every page's missing ones.

    A disclosure is required, not permitted: a `clean` fixture proves a pattern does not reject a
    sentence, never that the page carries one. What is required is the facts, one pattern each, so
    a rewritten paragraph that keeps them passes and one that drops a fact fails. `region_of`
    bounds where they may be read, for the one whose place is part of the claim (see
    `disclosure_region`); the default reads the whole page.
    """
    root = root_of_this_checkout()
    failures: list[tuple[str, list[str]]] = []
    for page in pages:
        text = page.text if region_of is None else region_of(page)
        absent = [label for label, pattern in facts if not pattern.search(text)]
        if not absent:
            return page, []
        failures.append((os.path.relpath(page.path, root), absent))
    return None, failures


def check_relay_disclosure(pages: list[Scanned]) -> int:
    """The page's statement of what the sealed relay still sees, required rather than permitted.

    The facts are the panel's, and they are read from the visible text: a fact stated only in
    a link unfurl is not on the page a reader reads. Each fact has a pattern of its own, so a
    rewritten panel that keeps them passes and one that drops a fact fails. Two of the four
    are read as the panel's own wording rather than as a bare subject and verb, because the page
    states the same two nouns a second time in *The session layer is written down*, about what
    every collaborative tool decides for itself, so those two have to be read as the panel's own
    wording. The region is the page from the
    `docker run` that pulls the page's image onwards: the panel's place under that command is
    part of the claim, the chips and the heading over them state the facts a line at a time, and a
    hero line above the command is not where a reader is owed them. Returns 0 when a
    scanned page carries all four below its own command and 1 when none does; it asks no network.
    """
    if not any(IMAGE_REFERENCE.search(page.text) for page in pages):
        print(
            f"check-claims: none of {len(pages)} scanned file(s) carries a reference to "
            f"{' or '.join(PUBLISHED_IMAGES)}, and what the relay still sees is read from "
            "the page's own `docker run` onwards: without that command the panel has "
            "nowhere its place puts it",
            file=sys.stderr,
        )
        return 1
    page, failures = first_page_stating(pages, RELAY_DISCLOSURE, disclosure_region)
    if page is not None:
        print(
            "check-claims: the page states what the sealed relay still sees — the room's "
            "existence, its membership, the display names and the sizes and timing of "
            "what moves"
        )
        return 0
    for where, absent in failures:
        print(
            f"check-claims: {where} does not state what the sealed relay still sees: it is "
            f"missing {', '.join(absent)}. That statement is read from the page's own "
            "`docker run` onwards, which is where the panel sits and where a hero line above "
            "the command does not reach, so a page that drops a fact from the panel claims more "
            "than the relay does",
            file=sys.stderr,
        )
    return 1


def check_fsl_disclosure(pages: list[Scanned]) -> int:
    """The server's licence disclosure, required rather than permitted.

    The page owes a reader of `selvaged` the terms it is under, and a phrase list can only forbid
    the false wording (`open source`): it can never require the true one. So each part of the
    disclosure is a required fact of its own, read from the page's visible text, and a rewrite
    that keeps the facts passes while a page that drops or contradicts one fails. The parts are
    the `FSL-1.1-MIT` identifier beside `selvaged`, source-available, not OSI-approved, free for
    non-competing use, and the conversion to MIT two years after each release.

    Returns 0 when a scanned page states every part and 1 when none does; it asks no network.
    """
    page, failures = first_page_stating(pages, FSL_DISCLOSURE)
    if page is not None:
        print(
            "check-claims: the page discloses the server's licence — `selvaged` is FSL-1.1-MIT: "
            "source-available, not OSI-approved, free for non-competing use, and MIT two years "
            "after each release"
        )
        return 0
    for where, absent in failures:
        print(
            f"check-claims: {where} does not disclose the server's licence: it is missing "
            f"{', '.join(absent)}. A reader is owed the terms `selvaged` is under, and a page "
            "that states some of them reads as if it stated all",
            file=sys.stderr,
        )
    return 1


def check_published_extension(pages: list[Scanned]) -> int:
    """The page names the published extension identity and both registries, and links no
    other listing. Returns 0 when that holds and 1 when it does not. Asks no network.
    """
    root = root_of_this_checkout()
    page, failures = first_page_stating(pages, EXTENSION_PUBLICATION)
    if page is None:
        for where, absent in failures:
            print(
                f"check-claims: {where} does not say where the extension is published: it is "
                f"missing {', '.join(absent)}. A reader installs from one of the two registries "
                f"the release publishes `{PUBLISHED_EXTENSION}` to",
                file=sys.stderr,
            )
        return 1
    missing = [
        f"{os.path.relpath(scanned.path, root)}:{line}: {destination!r}"
        for scanned in pages
        for destination, line in scanned.destinations
        if REGISTRY_LISTING.search(destination) and destination not in KNOWN_LISTINGS
    ]
    if missing:
        for where in missing:
            print(
                f"check-claims: the page links a listing at {where}, and the extension is "
                f"published as `{PUBLISHED_EXTENSION}`, whose listings are "
                f"{' and '.join(KNOWN_LISTINGS)}. A link to another listing sends a "
                "reader to a listing that does not hold it",
                file=sys.stderr,
            )
        return 1
    print(
        f"check-claims: the page hands a reader `{PUBLISHED_EXTENSION}` on "
        f"{' and '.join(name for name, _ in PUBLISHED_REGISTRIES)}, and links no other listing"
    )
    return 0


ALLOWED_REGISTRY = re.compile(
    r"\b(?:VS ?Code|Visual Studio)\s+Marketplace\b|\bJetBrains\s+Marketplace\b|\bOpen\s*VSX\b",
    re.IGNORECASE,
)
REGISTRY_WORD = re.compile(
    r"\bmarketplaces?\b|\bgaller(?:y|ies)\b|\bopen\s*vsx\b"
    r"|\b(?:extension|plugin|add-?on)s?\s+stores?\b|\b(?:extension|plugin)s?\s+registr(?:y|ies)\b",
    re.IGNORECASE,
)


def check_registry_words(pages: list[Scanned]) -> int:
    """No registry is named on the page except the ones the project publishes to."""
    root = root_of_this_checkout()
    found = False
    for page in pages:
        for stream, lines in [(page.text, page.line_of), *page.prose]:
            scrubbed = ALLOWED_REGISTRY.sub(lambda m: " " * len(m.group(0)), stream)
            for match in REGISTRY_WORD.finditer(scrubbed):
                print(
                    f"check-claims: {os.path.relpath(page.path, root)}:{lines[match.start()]}: "
                    f"names {match.group(0)!r}, a registry the project does not publish to",
                    file=sys.stderr,
                )
                found = True
    return 1 if found else 0


def check_hosted_row(pages: list[Scanned]) -> int:
    """The hosted tier's card stays a plan: no control inside it."""
    root = root_of_this_checkout()
    for page in pages:
        card = element_by_class(page.raw, "try-card-planned")
        if card is not None and re.search(r"<\s*(?:button|a)\b", card[1], re.IGNORECASE):
            print(
                f"check-claims: {os.path.relpath(page.path, root)} draws a control in the "
                "hosted tier's card, so it offers a room the project does not run yet",
                file=sys.stderr,
            )
            return 1
    return 0

def element_by_class(raw: str, class_name: str) -> tuple[str, str] | None:
    """The first element whose `class` names `class_name`: its tag and its whole markup.

    The element is read to its own closer rather than the first inner one, so a card that holds a
    head, a body and a row ends where the card ends and not at its first `</div>`. A tag the
    markup never closes answers None rather than a fragment, so an element that cannot be read
    fails where one is required rather than passing quietly.
    """
    opening = re.compile(
        rf"<(?P<tag>[a-z][\w-]*)\b[^>]*\bclass=\"[^\"]*\b{re.escape(class_name)}\b[^\"]*\"[^>]*>",
        re.IGNORECASE,
    )
    match = opening.search(raw)
    return element_from(raw, match) if match is not None else None


def element_from(raw: str, match: re.Match[str]) -> tuple[str, str] | None:
    """The element whose opening tag `match` is, read to its own closer: its tag and its markup."""
    name = match.group("tag")
    scanner = re.compile(rf"<\s*(?P<close>/?)\s*{re.escape(name)}(?=[\s>/])", re.IGNORECASE)
    depth = 1
    pos = match.end()
    while depth and pos < len(raw):
        found = scanner.search(raw, pos)
        if found is None:
            return None
        end = _tag_end(raw, found.start())
        if end == -1:
            return None
        if found.group("close"):
            depth -= 1
        elif not raw[found.start():end + 1].rstrip().endswith("/>"):
            depth += 1
        pos = end + 1
    return name, raw[match.start():pos]



def scan(targets: list[str]) -> int:
    compiled: list[
        tuple[Phrase, re.Pattern[str], list[re.Pattern[str]], tuple[re.Pattern[str], ...]]
    ] = []
    for phrase in FORBIDDEN:
        pattern = re.compile(phrase.pattern, re.IGNORECASE)
        permits = [re.compile(one, re.IGNORECASE) for one in phrase.permitted_when]
        voiding = tuple(re.compile(one, re.IGNORECASE) for one in phrase.voided_when)
        compiled.append((phrase, pattern, permits, voiding))

    root = root_of_this_checkout()
    os.chdir(root)
    paths = html_files(targets)
    if not paths:
        print(
            f"check-claims: reached no .html file under {targets}; a scan that finds nothing "
            "would report a clean page, so this is a failure rather than a pass",
            file=sys.stderr,
        )
        return 2

    found_hits = 0
    scanned: list[Scanned] = []
    spaced_scanned: list[Scanned] = []
    for path in paths:
        with open(path, encoding="utf-8") as handle:
            raw = handle.read()
        text, line_of = normalise(raw)
        prose = meta_streams(raw) + attribute_streams(raw)
        scanned.append(
            Scanned(
                path=path,
                text=text,
                line_of=line_of,
                destinations=destinations(raw),
                raw=raw,
                prose=prose,
            )
        )
        # The same page with invisible separators read as spaces: deleting them joins a
        # split word back together, but a separator placed between two words joins them into
        # one, which no spaced pattern matches. Both readings are scanned, and the second only
        # when the page carries an invisible at all, so an honest page is not scanned twice.
        spaced = None
        if INVISIBLE.search(html.unescape(raw)):
            spaced = normalise(raw, invisible=" ")
            if spaced[0] == text:
                spaced = None
        if spaced is not None:
            # The registry check reads stored page text, so the spaced reading goes to it as
            # its own page: a separator between two words is the word boundary it looks for.
            spaced_scanned.append(
                Scanned(
                    path=path,
                    text=spaced[0],
                    line_of=spaced[1],
                    destinations=destinations(raw),
                    raw=raw,
                    prose=prose,
                )
            )
        where = os.path.relpath(path, root)
        for phrase, pattern, permits, voiding in compiled:
            for stream, lines in [(text, line_of), *([spaced] if spaced else []), *prose]:
                for match in hits(pattern, permits, stream, voiding):
                    found_hits += 1
                    print(
                        f"{where}:{lines[match.start()]}: forbidden phrase "
                        f"{match.group(0)!r}\n    {phrase.reason}"
                    )

    if found_hits:
        print(f"check-claims: {found_hits} forbidden phrase(s) in {len(paths)} file(s)")
        return 1

    for check in (
        check_relay_disclosure,
        check_fsl_disclosure,
        check_published_extension,
        check_published_image,
        check_run_section_command,
        check_run_section_teardown,
        check_run_section_address,
        check_command_prompt_selection,
        check_retired_demo_reference,
        check_registry_words,
        check_hosted_row,
    ):
        status = check(scanned + spaced_scanned) if check is check_registry_words else check(scanned)
        if status != 0:
            return status

    print(
        f"check-claims: {len(compiled)} known wordings checked over {len(paths)} file(s), none "
        "found. This is a filter, not a proof: a false claim in other words passes it"
    )
    return 0


def main() -> int:
    """The check's entry point, and the one place a name compared outside the seam is turned into
    the exit this check promises for a check that cannot run rather than for a page that is wrong.
    """
    try:
        return scan(sys.argv[1:] or ["."])
    except UnseamedComparison as unseamed:
        print(f"check-claims: {unseamed}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
