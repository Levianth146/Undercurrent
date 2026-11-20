export function canSimSubmit(overall: string | undefined | null): boolean {
  return overall === "PASS" || overall === "WARN";
}
