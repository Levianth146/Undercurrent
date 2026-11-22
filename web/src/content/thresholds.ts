// js-yaml: faithful parse of configs/analytics.yaml nested maps and YAML numeric underscores.
import { load as loadYaml } from "js-yaml";
import analyticsRaw from "../../../configs/analytics.yaml?raw";
import limitsRaw from "../../../configs/limits.yaml?raw";

const analytics = loadYaml(analyticsRaw) as Record<string, unknown>;
const limits = loadYaml(limitsRaw) as Record<string, unknown>;

export const THRESHOLDS = {
  analytics,
  limits,
} as const;

function getByPath(root: Record<string, unknown>, path: string): unknown {
  const parts = path.split(".");
  let cur: unknown = root;
  for (const p of parts) {
    if (cur === null || cur === undefined || typeof cur !== "object") return undefined;
    cur = (cur as Record<string, unknown>)[p];
  }
  return cur;
}

function formatScalar(v: unknown): string {
  if (v === null || v === undefined) return "—";
  if (typeof v === "number") {
    if (Number.isInteger(v) && Math.abs(v) >= 1_000) {
      return v.toLocaleString("en-US");
    }
    return String(v);
  }
  if (typeof v === "boolean") return v ? "true" : "false";
  if (typeof v === "string") return v;
  return String(v);
}

function formatValue(v: unknown): string {
  if (Array.isArray(v)) {
    return v.map(formatScalar).join(", ");
  }
  if (v !== null && typeof v === "object") {
    const o = v as Record<string, unknown>;
    if ("warn" in o || "reject" in o) {
      const w = o.warn !== undefined ? `warn ${formatScalar(o.warn)}` : "";
      const r = o.reject !== undefined ? `reject ${formatScalar(o.reject)}` : "";
      return [w, r].filter(Boolean).join("; ");
    }
    return JSON.stringify(v);
  }
  return formatScalar(v);
}

const PLACEHOLDER = /\{\{([^}]+)\}\}/g;

/** Replace `{{analytics.foreign_flow.spike_z}}` style paths from THRESHOLDS. */
export function fillThresholds(md: string): string {
  return md.replace(PLACEHOLDER, (_, rawPath: string) => {
    const path = rawPath.trim();
    const value = getByPath(THRESHOLDS as unknown as Record<string, unknown>, path);
    if (value === undefined) return `{{${path}}}`;
    return formatValue(value);
  });
}