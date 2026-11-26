/** Sticky “điểm nhấn” rail copy keyed by method section (vi / en). */

export type MethodHighlight = {
  match: RegExp; // tested against H2 title (plain) or slug
  title: { vi: string; en: string };
  bullets: { vi: string; en: string }[];
};

export const METHOD_HIGHLIGHTS: MethodHighlight[] = [
  {
    match: /(?:module|mô-đun)\s*b|book\s*integrity|sổ lệnh/i,
    title: { vi: "Mô-đun B — ví dụ", en: "Module B — case" },
    bullets: [
      {
        vi: "VHM bán 60 600 · rút 201 900 cp (tường 228 200)",
        en: "VHM ask 60,600 · pull 201,900 sh (wall 228,200)",
      },
      {
        vi: "2026-11-23 11:17:30 — rút ròng ~88% so với tường",
        en: "2026-11-23 11:17:30 — net pull ~88% of wall",
      },
    ],
  },
  {
    match: /(?:module|mô-đun)\s*c|pre-?trade|impact|tca|limit\s*gate/i,
    title: { vi: "Mô-đun C / chi phí — ví dụ", en: "Module C / TCA — case" },
    bullets: [
      {
        vi: "Lệnh 42 VIC 10 tỷ: IS 14,01 vs 16,18–30,35 bps",
        en: "Order 42 VIC 10bn: IS 14.01 vs 16.18–30.35 bps",
      },
      {
        vi: "Chi phí thực dưới giữa dải dự báo — phát lại vòng hở",
        en: "IS below mid band — open-loop replay",
      },
    ],
  },
  {
    match: /(?:module|mô-đun)\s*a|foreign|radar|nước ngoài/i,
    title: { vi: "Mô-đun A — điểm nhấn", en: "Module A — highlight" },
    bullets: [
      {
        vi: "CUSUM S± / zA trên ΔNFV — âm thầm vs mạnh",
        en: "CUSUM S± / zA on ΔNFV — stealth vs aggressive",
      },
      {
        vi: "Hạng theo tầng + |zA|; khởi động → chỉ Thông tin",
        en: "Rank by tier + |zA|; warm-up capped at info",
      },
    ],
  },
];

const FALLBACK: MethodHighlight = {
  match: /.*/,
  title: { vi: "Điểm nhấn", en: "Highlights" },
  bullets: [
    {
      vi: "A / B / C + chi phí trên cùng tầng lưu thô NEO; SSI chỉ nến ngày",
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
