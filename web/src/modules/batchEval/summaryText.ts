/** Display wording for API-built batch text: "25%" without a space, sentence case. */
export function tidyPercent(text: string): string {
  return text.replace(/(\d)\s+%/g, "$1%");
}

export function tidySummary(text: string): string {
  const s = tidyPercent(text);
  return s ? s.charAt(0).toLocaleUpperCase("vi-VN") + s.slice(1) : s;
}
