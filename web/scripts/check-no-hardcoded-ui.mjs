/** Lightweight guard: fail if JSX text-looking literals abound outside allowlist files. */
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";

const root = new URL("../src", import.meta.url).pathname;
const allow = new Set(["i18n/vi.json", "i18n/en.json", "i18n/index.ts"]);

function walk(dir, out = []) {
  for (const name of readdirSync(dir)) {
    const p = join(dir, name);
    if (statSync(p).isDirectory()) walk(p, out);
    else if (/\.(tsx|ts)$/.test(name)) out.push(p);
  }
  return out;
}

const domain = /\b(PASS|WARN|REJECT|PULL|WALL|SWEEP|OK|STALE|DEGRADED|NO_DATA|BUY|SELL|bps|VWAP|T\+2|LIVE|REPLAY)\b/;
let bad = 0;
for (const file of walk(root)) {
  const rel = relative(root, file).replaceAll("\\", "/");
  if (allow.has(rel) || rel.endsWith(".test.ts") || rel.endsWith(".test.tsx")) continue;
  const text = readFileSync(file, "utf8");
  const matches = text.match(/>\s*[A-Za-zÀ-ỹ][^<{]{3,}</g) || [];
  for (const m of matches) {
    if (domain.test(m)) continue;
    if (/className|style|http|import/.test(m)) continue;
    // Heuristic only — log, don't fail hard on first pass if few hits
    if (/Công cụ|Academic|Loading|Đang|Không/.test(m) && !m.includes("t(")) {
      console.warn(rel, m.slice(0, 80));
      bad += 1;
    }
  }
}
if (bad > 5) {
  console.error(`possible hard-coded UI strings: ${bad}`);
  process.exit(1);
}
console.log("hard-coded UI scan ok");
