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
        vi: "Rút lệnh: khối biến mất mà khớp hay dời giá không giải thích được",
        en: "PULL: depth removed that neither trades nor a reprice explain",
      },
      {
        vi: "Dời giá và rút lệnh loại trừ nhau trên cùng một tường",
        en: "REPRICE and PULL are mutually exclusive on one wall",
      },
    ],
  },
  {
    match: /(?:module|mô-đun)\s*c|pre-?trade|impact|tca|limit\s*gate/i,
    title: { vi: "Mô-đun C / chi phí — ví dụ", en: "Module C / TCA — case" },
    bullets: [
      {
        vi: "Dải dự báo từ mô hình căn bậc hai; cổng so với hạn mức cấu hình",
        en: "Square-root forecast band; the gate checks configured limits",
      },
      {
        vi: "Phát lại vòng hở: so chi phí thực với dải dự báo",
        en: "Open-loop replay: realised cost against the forecast band",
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
