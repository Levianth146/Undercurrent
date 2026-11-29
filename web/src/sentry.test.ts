import { describe, expect, it } from "vitest";
import { scrubString, sentryEnvironment } from "./sentry";

describe("sentry scrubString", () => {
  it("redacts every token= occurrence (g flag)", () => {
    const s = scrubString("a token=one mid token=two end");
    expect(s).not.toContain("token=one");
    expect(s).not.toContain("token=two");
    expect(s.match(/token=<REDACTED>/g)?.length).toBe(2);
  });

  it("strips query on wss URL-shaped substrings", () => {
    const s = scrubString("up wss://x/y?token=abc&z=1 down https://a/b?t=1");
    expect(s).toContain("wss://x/y");
    expect(s).not.toContain("token=abc");
    expect(s).toContain("https://a/b");
    expect(s).not.toContain("?t=1");
  });

  it("redacts JSON-style secrets", () => {
    const s = scrubString('{"access_token": "sekret", \'password\': \'x\'}');
    expect(s).not.toContain("sekret");
    expect(s).not.toMatch(/'password': 'x'/);
    expect(s).toContain("<REDACTED>");
  });
});

describe("sentry environment from env", () => {
  it("passes a configured name through and defaults to dev", () => {
    expect(sentryEnvironment("public")).toBe("public");
    expect(sentryEnvironment(" ec2 ")).toBe("ec2");
    expect(sentryEnvironment(undefined)).toBe("dev");
    expect(sentryEnvironment("")).toBe("dev");
    expect(sentryEnvironment("has spaces/slash")).toBe("dev");
  });
});
