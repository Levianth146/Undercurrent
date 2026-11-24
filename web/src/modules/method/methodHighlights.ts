/** Sticky “điểm nhấn” rail copy keyed by method section (vi / en). */

export type MethodHighlight = {
  match: RegExp; // tested against H2 title (plain) or slug
  title: { vi: string; en: string };
  bullets: { vi: string; en: string }[];
};

export const METHOD_HIGHLIGHTS: MethodHighlight[] = [
  {
    match: /module\s*b|book\s*integrity|sổ lệnh/i,
    title: { vi: "Module B — ví dụ", en: "Module B — case" },
    bullets: [
      {
        vi: "VHM ASK 60 600 · PULL 201 900 cp (wall 228 200)",
        en: "VHM ASK 60,600 · PULL 201,900 sh (wall 228,200)",
      },
      {
        vi: "2026-11-23 11:17:30 — net_cancel ~88% gross drop",
        en: "2026-11-23 11:17:30 — net_cancel ~88% gross drop",
      },
    ],
  },
  {
    match: /module\s*c|pre-?trade|impact|tca|limit\s*gate/i,
    title: { vi: "Module C / TCA — ví dụ", en: "Module C / TCA — case" },
    bullets: [
      {
        vi: "Lệnh 42 VIC 10 tỷ: IS 14,01 vs 16,18–30,35 bps",
        en: "Order 42 VIC 10bn: IS 14.01 vs 16.18–30.35 bps",
      },
      {
        vi: "IS dưới mid band — open-loop replay",
        en: "IS below mid band — open-loop replay",
      },
    ],
  },
  {
    match: /module\s*a|foreign|radar|nước ngoài/i,
    title: { vi: "Module A — điểm nhấn", en: "Module A — highlight" },
    bullets: [
      {
        vi: "CUSUM S± / zA trên ΔNFV — STEALTH vs AGGRESSIVE",
        en: "CUSUM S± / zA on ΔNFV — STEALTH vs AGGRESSIVE",
      },
      {
        vi: "Ranking theo tier + |zA|; warm-up → INFO",
        en: "Rank by tier + |zA|; warm-up → INFO",
      },
    ],
  },
];

const FALLBACK: MethodHighlight = {
  match: /.*/,
  title: { vi: "Điểm nhấn", en: "Highlights" },
  bullets: [
    {
      vi: "A / B / C + TCA trên cùng bronze NEO; SSI chỉ bar ngày",
      en: "A / B / C + TCA on NEO bronze; SSI daily bars only",
    },
  ],
};

export function highlightForSection(titleOrSlug: string | null): MethodHighlight {
  if (!titleOrSlug) return FALLBACK;
  for (const h of METHOD_HIGHLIGHTS) {
    if (h.match.test(titleOrSlug)) return h;
  }
  return FALLBACK;
}
