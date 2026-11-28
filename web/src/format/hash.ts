const SHORT = 10;

/** First 10 characters of a hash, without its "sha256:" algorithm prefix. */
export function shortHash(value: string): string {
  return value.replace(/^sha256:/, "").slice(0, SHORT);
}
