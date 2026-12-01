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

/** What a control says after a press, and the key it belongs to. */
export type CopyReport<Key extends string> = {
  key: Key;
  message: string;
  ok: boolean;
};

/**
 * The state one or more copy controls share: what the last press copied and
 * whether it worked. A control reads its own key, so the tab a reader copied
 * from is the one that answers.
 *
 * The message names what was copied, and a repeat has to differ from the one
 * before it: VoiceOver skips a message identical to the previous one from the
 * same region, even though the region was emptied in between. A no-break space
 * is enough, and it is not read aloud. One page-wide value is the simplest
 * place to track that.
 */
export function useCopy<Key extends string>() {
  const [report, setReport] = useState<CopyReport<Key> | null>(null);
  const lastMessage = useRef("");
  const timer = useRef<number | undefined>(undefined);

  useEffect(() => () => window.clearTimeout(timer.current), []);

  const copy = useCallback((key: Key, text: string, subject: string) => {
    const say = (message: string, ok: boolean) => {
      const said = message === lastMessage.current ? `${message}\u00A0` : message;
      lastMessage.current = said;
      setReport({ key, message: said, ok });
      window.clearTimeout(timer.current);
      timer.current = window.setTimeout(() => setReport(null), COPIED_MS);
    };
    void writeClipboard(text).then(
      () => say(`${subject} copied`, true),
      () => say("Copy failed", false),
    );
  }, []);

  return { report, copy };
}
