"use client";

import { useCallback, useEffect, useRef, useState } from "react";

/** How long a control says what happened before it says nothing again. */
const COPIED_MS = 1600;

/**
 * Put `text` on the clipboard.
 *
 * HTTPS and `localhost` are both secure contexts, so the async clipboard is the
 * whole path: a missing clipboard or a refused write rejects here, and the
 * control says so rather than claiming a copy that did not happen. The
 * deprecated `execCommand` fallback is for a page whose host protocol its author
 * cannot choose, which this one is not.
 */
async function writeClipboard(text: string): Promise<void> {
  await navigator.clipboard.writeText(text);
}

/**
 * What the last press has to say, if anything, and the control that says it.
 *
 * The message names what was copied, so it still means something in a panel the
 * reader has since moved to. A repeat has to differ from the one before it:
 * VoiceOver skips a message identical to the previous one from the same region,
 * even though the region was emptied in between. A no-break space is enough, and
 * it is not read aloud.
 */
export function useCopy() {
  const [message, setMessage] = useState("");
  const lastMessage = useRef("");
  const timer = useRef<number | undefined>(undefined);
  /* Copy calls run in parallel and nothing orders their results, so an earlier press can
     settle after a later one. Only the newest press may speak. */
  const press = useRef(0);

  useEffect(() => () => window.clearTimeout(timer.current), []);

  const copy = useCallback((text: string, subject: string) => {
    const mine = (press.current += 1);
    const say = (said: string) => {
      if (mine !== press.current) return;
      const spoken = said === lastMessage.current ? `${said}\u00A0` : said;
      lastMessage.current = spoken;
      setMessage(spoken);
      window.clearTimeout(timer.current);
      timer.current = window.setTimeout(() => setMessage(""), COPIED_MS);
    };
    void writeClipboard(text).then(
      () => say(`${subject} copied`),
      () => say("Copy failed"),
    );
  }, []);

  return { message, copy };
}
