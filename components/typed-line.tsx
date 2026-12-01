import type { ReactNode } from "react";

/* The line a second peer is typing, in the pieces the theme colours differently.

   The finished line is in the markup and the stylesheet uncovers it a column at a time, so
   nothing here re-renders: a reader without scripting, and a reader who asked for reduced
   motion, get the whole line rather than an empty one that is waiting for a timer. */

type Piece = { text: string; className?: string };

const TYPED: Piece[] = [
  { text: "    engine." },
  { text: "open", className: "tok-fn" },
  { text: "(file)." },
  { text: "await", className: "tok-keyword" },
];

export function TypedLine() {
  return (
    <span className="typed">
      {TYPED.map((piece, at): ReactNode => (
        <span key={at} className={piece.className}>
          {piece.text}
        </span>
      ))}
    </span>
  );
}
