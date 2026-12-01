"use client";

import type { KeyboardEvent } from "react";
import { useState } from "react";
import { ArrowUpRight, Copy, Info } from "lucide-react";
import { CLIENTS, repositoryUrl, type InstallLine } from "@/lib/clients";
import { useCopy } from "@/lib/use-copy";

/* The terminal a reader copies from: one route per client that has one, with the command that
   route is, the note a reader needs before running it, the listing it installs from where it is
   one, and the repository it comes from. The panels are the ARIA tabs pattern — one strip, one
   panel per tab, the inactive ones `hidden` — and every panel is in the document, so the page
   still carries every route for a reader without scripting.

   The routes are the client list's own install data, and the tab labels are its chip labels:
   a client is added to the list and its route appears here, rather than being written out a
   second time. */

type Tab = {
  id: string;
  label: string;
  Icon: (typeof CLIENTS)[number]["Icon"];
  source: string;
  lines: InstallLine[];
  copy: string;
  announce: string;
  note: string;
  listing?: { label: string; href: string };
};

/* Only the clients a reader can install have a route: a plan has none, and so has no tab. */
const TABS: Tab[] = CLIENTS.flatMap((client) =>
  client.install
    ? [
        {
          id: client.id,
          label: client.chip,
          Icon: client.Icon,
          source: repositoryUrl(client.repository),
          ...client.install,
        },
      ]
    : [],
);

export function SetupTerminal() {
  const [active, setActive] = useState(TABS[0]?.id);
  const { message, copy } = useCopy();

  /* A client set where no client carries an install route leaves no tab, so there is nothing
     here to select between: nothing is drawn rather than `TABS[0]`, which would not exist. */
  if (TABS.length === 0) {
    return null;
  }

  /* The tab a reader picks has to be the one in view: the strip can be wider than its panel, so
     the tab at either end sits clipped at the edge until it is scrolled to. */
  function select(id: string) {
    setActive(id);
    const tab = document.getElementById(`install-tab-${id}`);
    tab?.scrollIntoView({ inline: "nearest", block: "nearest" });
    return tab;
  }

  /* The strip is one tab stop: arrows move between tabs, Home and End go to the
     ends, and the tab that becomes selected is the one the focus follows. */
  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    const last = TABS.length - 1;
    const at = TABS.findIndex((tab) => tab.id === active);
    let next = -1;
    if (event.key === "ArrowRight") next = at === last ? 0 : at + 1;
    else if (event.key === "ArrowLeft") next = at === 0 ? last : at - 1;
    else if (event.key === "Home") next = 0;
    else if (event.key === "End") next = last;
    if (next < 0) return;
    event.preventDefault();
    select(TABS[next].id)?.focus();
  }

  return (
    <div className="terminal">
      <div className="tab-strip">
        <div className="tabs" role="tablist" aria-label="Install routes" onKeyDown={onKeyDown}>
          {TABS.map((tab) => (
            <button
              key={tab.id}
              type="button"
              role="tab"
              id={`install-tab-${tab.id}`}
              aria-selected={tab.id === active}
              tabIndex={tab.id === active ? 0 : -1}
              className="tab"
              onClick={() => select(tab.id)}
            >
              <tab.Icon className="tab-icon" aria-hidden="true" />
              {tab.label}
            </button>
          ))}
        </div>
      </div>
      {TABS.map((tab) => (
        <div
          key={tab.id}
          id={`install-panel-${tab.id}`}
          role="tabpanel"
          aria-labelledby={`install-tab-${tab.id}`}
          hidden={tab.id !== active}
        >
          <div className="term-output">
            <button
              type="button"
              className="term-copy"
              onClick={() => copy(tab.copy, tab.announce)}
            >
              <Copy className="icon-14" aria-hidden="true" />
              Copy
            </button>
            {/* The bubble is the feedback and the live region at once, so a reader who is
                looking and a reader who is listening get the same words, and a refused
                clipboard is reported rather than drawn as a copy that happened. It sits
                outside the button because a button's children are presentational, and it
                hides with opacity rather than `display`, which would take it out of the
                accessibility tree.
                Every panel draws it, and the hidden ones are out of the accessibility tree
                anyway: the answer then follows the reader to the route they switch to
                rather than disappearing with the panel it was asked in. The message names
                what was copied, so it still reads there. */}
            <span
              className="term-copy-tip"
              role="status"
              data-filled={message ? "" : undefined}
            >
              {message}
            </span>
            {tab.lines.map((line, at) => (
              <div key={at} className="term-line">
                <span className="term-prompt">{line.prompt ?? ""}</span>
                <span className={line.comment ? "term-text term-comment" : "term-text"}>
                  {line.text}
                </span>
              </div>
            ))}
          </div>
          <div className="term-note">
            <Info className="term-info" aria-hidden="true" />
            <span className="term-note-text">{tab.note}</span>
            <span className="term-links">
              {tab.listing && (
                <a className="source-link" href={tab.listing.href}>
                  {tab.listing.label}
                  <ArrowUpRight className="icon-14" aria-hidden="true" />
                </a>
              )}
              <a className="source-link" href={tab.source}>
                Source
                <ArrowUpRight className="icon-14" aria-hidden="true" />
              </a>
            </span>
          </div>
        </div>
      ))}
    </div>
  );
}
