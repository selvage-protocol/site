#!/usr/bin/env node
// Bench: `ink_box` from scripts/make-mark.py over the real mark master.
//
// The scenario is one call over public/mark-transparent.png decoded once:
// an 800x800 RGBA raster (640,000 pixels). The master is decoded with the
// module's own decoder, so the raster timed is the one the gate derives the
// nav mark from. The Python worker reports the median of REPS calls after a
// warmup, and checks the box it returns against values worked out by hand:
// the master's ink square, a single ink pixel on a 4x3 canvas, ink in
// opposite corners, and a canvas with no ink at all, which must refuse.
//
// Run it with: node scripts/bench-perf.mjs

import { spawnSync } from "node:child_process";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const repoRoot = join(dirname(fileURLToPath(import.meta.url)), "..");
const REPS = 21;

const worker = `
import importlib.util
import statistics
import sys
import time

spec = importlib.util.spec_from_file_location("make_mark", "scripts/make-mark.py")
module = importlib.util.module_from_spec(spec)
sys.modules["make_mark"] = module
spec.loader.exec_module(module)

width, height, channels, raster = module.decode("public/mark-transparent.png")
assert (width, height, channels) == (800, 800, 4), (width, height, channels)

def canvas(pixels, width=4, height=3):
    raster = bytearray(width * height * 4)
    for x, y in pixels:
        raster[(y * width + x) * 4 + 3] = 255
    return bytes(raster)

# The master's ink square, as the current producer derives it.
assert module.ink_box(raster, width, height) == (137, 136, 517)
# One ink pixel: a 1x1 square centred on it, kept on the canvas.
assert module.ink_box(canvas([(2, 1)]), 4, 3) == (2, 1, 1)
assert module.ink_box(canvas([(0, 0)]), 4, 3) == (0, 0, 1)
assert module.ink_box(canvas([(3, 2)]), 4, 3) == (3, 2, 1)
# Ink in opposite corners: the covering square is the canvas's longer side,
# centred on the ink span and kept on the canvas.
assert module.ink_box(canvas([(0, 2), (3, 0)]), 4, 3) == (0, 0, 4)
# No ink is refused rather than boxed.
try:
    module.ink_box(canvas([]), 4, 3)
except ValueError:
    pass
else:
    raise AssertionError("a canvas with no ink was boxed")

for _ in range(3):
    module.ink_box(raster, width, height)
samples = []
for _ in range(${REPS}):
    started = time.perf_counter()
    module.ink_box(raster, width, height)
    samples.append(time.perf_counter() - started)
print(statistics.median(samples))
`;

const run = spawnSync("python3", ["-"], {
  cwd: repoRoot,
  encoding: "utf8",
  input: worker,
});
if (run.error || run.status !== 0) {
  console.error(`bench-perf: worker failed: ${run.stderr || run.error?.message || "no output"}`);
  process.exit(1);
}
const medianMs = Number(run.stdout.trim()) * 1000;
if (!Number.isFinite(medianMs) || medianMs <= 0) {
  console.error(`bench-perf: worker reported no usable median: ${JSON.stringify(run.stdout.trim())}`);
  process.exit(1);
}
console.log(
  `bench-perf: make-mark ink_box over public/mark-transparent.png ` +
    `(800x800 RGBA, 640000 pixels): median ${medianMs.toFixed(2)} ms over ${REPS} runs`,
);
