import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const vi = JSON.parse(readFileSync(join(root, "src/i18n/vi.json"), "utf8"));
const en = JSON.parse(readFileSync(join(root, "src/i18n/en.json"), "utf8"));
const vk = Object.keys(vi).sort();
const ek = Object.keys(en).sort();
const missingEn = vk.filter((k) => !(k in en));
const missingVi = ek.filter((k) => !(k in vi));
if (missingEn.length || missingVi.length) {
  console.error("i18n key mismatch", { missingEn, missingVi });
  process.exit(1);
}
console.log(`i18n ok (${vk.length} keys)`);
