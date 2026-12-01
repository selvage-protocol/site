import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";
import { Geist, JetBrains_Mono } from "next/font/google";
import { Analytics } from "@vercel/analytics/next";
import { SpeedInsights } from "@vercel/speed-insights/next";
import "../style.css";

// Both families are served from this origin: `next/font` fetches the glyphs at build
// time and writes no request to a font host into the page. The two variables are what
// `style.css` reads from, so the Tailwind classes and the page's own rules resolve to
// the same families.
const geistSans = Geist({
  subsets: ["latin"],
  weight: ["400", "500", "600"],
  variable: "--font-geist-sans",
  display: "swap",
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin"],
  weight: ["400", "500"],
  variable: "--font-jetbrains-mono",
  display: "swap",
});

const title = "Selvage: edit the same file together, on a server you run";
const description =
  "One Rust binary you host holds the room. An invite link is the whole permission: VS Code, Neovim, JetBrains IDEs, a browser page and an agent over MCP edit the same file, with no account and no third party's cloud holding the room. The session layer is written down as a specification, with JSON Schema and conformance vectors.";

// The page's home. `metadataBase` resolves the file conventions' paths against it, and the
// canonical link and `og:url` name it, so one constant decides all three. `check-csp.py`'s own
// `DEFAULT_ORIGIN` names the same origin.
const LIVE_ORIGIN = "https://selvage.dontblameme.dev";

export const metadata: Metadata = {
  // A crawler or a link unfurl cannot fetch the convention paths under `app/`, so the
  // framework needs an origin to write them absolute against. Without one it falls back to
  // `http://localhost:3000`, which is what a local or preview build then publishes in
  // `og:image`.
  metadataBase: new URL(LIVE_ORIGIN),
  title,
  description,
  alternates: { canonical: "/" },
  openGraph: {
    title,
    description,
    url: "/",
    type: "website",
  },
  // The page is dark and only dark, and it says so before `style.css` arrives: without this
  // the browser paints its own light canvas first.
  other: { "text-scale": "scale", "color-scheme": "dark" },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  colorScheme: "dark",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html
      lang="en"
      className={`${geistSans.variable} ${jetbrainsMono.variable}`}
    >
      <body>
        {children}
        <Analytics />
        <SpeedInsights />
      </body>
    </html>
  );
}
