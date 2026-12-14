import { describe, it, expect } from "vitest";

const rawProductionFiles = import.meta.glob<string>("../**/*.{ts,tsx}", {
  query: "?raw",
  import: "default",
  eager: true,
});

describe("API Origin Guardrails (No Hardcoded Localhost Backend)", () => {
  it("forbids hardcoded localhost:8000 or 127.0.0.1:8000 fallbacks in production frontend code", () => {
    const violations: string[] = [];
    for (const [path, source] of Object.entries(rawProductionFiles)) {
      if (path.includes("__tests__") || path.endsWith(".test.ts") || path.endsWith(".test.tsx")) {
        continue;
      }
      if (/https?:\/\/(localhost|127\.0\.0\.1):8000/.test(source)) {
        violations.push(path);
      }
    }
    expect(
      violations,
      "Production frontend modules must use resolveApiUrl() or empty-string same-origin fallback instead of hardcoded localhost:8000"
    ).toEqual([]);
  });

  it("ensures useStreamingChat routes Reading SSE through resolveApiUrl", () => {
    const source = rawProductionFiles["../features/dashboard/hooks/useStreamingChat.ts"];
    expect(typeof source).toBe("string");
    expect(source).toContain("resolveApiUrl");
    expect(source).toContain("resolveApiUrl(`/sessions/${effectiveSessionId}/messages`)");
  });
});
