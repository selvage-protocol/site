import { renderToStaticMarkup } from "react-dom/server";
import { Button } from "../components/ui/button";

let failures = 0;

function check(condition: boolean, label: string, detail?: string): void {
  if (condition) {
    console.log(`ok: ${label}`);
  } else {
    failures += 1;
    console.error(`FAIL: ${label}${detail === undefined ? "" : ` (${detail})`}`);
  }
}

// The `href !== undefined` anchor branch the hero CTAs use: without it they
// render a button instead of a link.
const anchorHtml = renderToStaticMarkup(
  <Button href="https://github.com/selvage-protocol/specification">Read the spec</Button>,
);
check(anchorHtml.startsWith("<a "), "renders an anchor with href", anchorHtml);
check(
  anchorHtml.includes('href="https://github.com/selvage-protocol/specification"'),
  "href reaches the anchor",
  anchorHtml,
);

// `text-base` is a font-size utility, not `--color-base`: tailwind-merge drops it
// next to a size's `text-[15px]`, leaving the label to inherit body text. The
// default variant must carry an explicit color utility that survives merging.
const defaultButtonHtml = renderToStaticMarkup(<Button>Primary</Button>);
check(
  defaultButtonHtml.includes("text-[color:var(--color-base)]"),
  "default variant keeps an explicit text color",
  defaultButtonHtml,
);

if (failures > 0) {
  console.error(`${failures} check(s) failed`);
  process.exit(1);
}
console.log("button props reach the DOM");
