export type ModuleId =
  | "overview"
  | "foreign"
  | "book"
  | "dq"
  | "pretrade"
  | "blotter"
  | "portfolio"
  | "batch"
  | "method"
  | "pipeline"
  | "riskOverview";

export const MODULES: { id: ModuleId; navKey: string }[] = [
  { id: "overview", navKey: "nav.overview" },
  { id: "foreign", navKey: "nav.foreign" },
  { id: "book", navKey: "nav.book" },
  { id: "dq", navKey: "nav.dq" },
  { id: "pretrade", navKey: "nav.pretrade" },
  { id: "blotter", navKey: "nav.blotter" },
  { id: "portfolio", navKey: "nav.portfolio" },
  { id: "batch", navKey: "nav.batch" },
  { id: "method", navKey: "nav.method" },
  { id: "pipeline", navKey: "nav.pipeline" },
  { id: "riskOverview", navKey: "nav.riskOverview" },
];
