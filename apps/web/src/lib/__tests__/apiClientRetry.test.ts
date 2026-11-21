import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import {
  apiClientWithHeaders,
  apiClientWithMeta,
  apiClientBlob,
} from "../api-client";
import {
  useAuthStore,
  AUTH_TOKEN_STORAGE_KEY,
  AUTH_REFRESH_TOKEN_STORAGE_KEY,
} from "@/features/auth/stores/useAuthStore";

describe("apiClient 401 Auth Retry Parity", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    localStorage.clear();
  });

  afterEach(() => {
    vi.restoreAllMocks();
    localStorage.clear();
  });

  it("apiClientWithMeta refreshes expired access token on 401 and retries request once", async () => {
    localStorage.setItem(AUTH_TOKEN_STORAGE_KEY, "expired-tok");
    localStorage.setItem(AUTH_REFRESH_TOKEN_STORAGE_KEY, "refresh-tok");
    useAuthStore.setState({ accessToken: "expired-tok", refreshToken: "refresh-tok", isAuthenticated: true });

    const fetchSpy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(new Response("Unauthorized", { status: 401 }))
      .mockResolvedValueOnce(new Response(JSON.stringify({ access_token: "fresh-tok" }), { status: 200 }))
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            data: [{ id: "s1" }],
            meta: { total: 1, page: 1, per_page: 15, total_pages: 1 },
            links: { self: "/sessions", next: null, prev: null },
          }),
          { status: 200 }
        )
      );

    const res = await apiClientWithMeta<Array<{ id: string }>>("/sessions?page=1&per_page=15");
    expect(res.data).toHaveLength(1);
    expect(res.meta.total).toBe(1);
    expect(fetchSpy).toHaveBeenCalledTimes(3);
  });

  it("apiClientWithHeaders refreshes expired access token on 401 and retries request once", async () => {
    localStorage.setItem(AUTH_TOKEN_STORAGE_KEY, "expired-tok");
    localStorage.setItem(AUTH_REFRESH_TOKEN_STORAGE_KEY, "refresh-tok");
    useAuthStore.setState({ accessToken: "expired-tok", refreshToken: "refresh-tok", isAuthenticated: true });

    const fetchSpy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(new Response("Unauthorized", { status: 401 }))
      .mockResolvedValueOnce(new Response(JSON.stringify({ access_token: "fresh-tok" }), { status: 200 }))
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ data: { title: "Draft 1" } }), {
          status: 200,
          headers: { ETag: '"etag-123"' },
        })
      );

    const res = await apiClientWithHeaders<{ title: string }>("/drafts/d1");
    expect(res.data.title).toBe("Draft 1");
    expect(res.etag).toBe('"etag-123"');
    expect(fetchSpy).toHaveBeenCalledTimes(3);
  });

  it("apiClientBlob refreshes expired access token on 401 and retries request once", async () => {
    localStorage.setItem(AUTH_TOKEN_STORAGE_KEY, "expired-tok");
    localStorage.setItem(AUTH_REFRESH_TOKEN_STORAGE_KEY, "refresh-tok");
    useAuthStore.setState({ accessToken: "expired-tok", refreshToken: "refresh-tok", isAuthenticated: true });

    const fetchSpy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(new Response("Unauthorized", { status: 401 }))
      .mockResolvedValueOnce(new Response(JSON.stringify({ access_token: "fresh-tok" }), { status: 200 }))
      .mockResolvedValueOnce(
        new Response("pdf content", {
          status: 200,
          headers: { "Content-Type": "application/pdf" },
        })
      );

    const res = await apiClientBlob("/documents/doc-1/pdf");
    expect(Object.prototype.toString.call(res)).toBe("[object Blob]");
    expect(res.size).toBe(11);
    expect(res.type).toContain("application/pdf");
    expect(fetchSpy).toHaveBeenCalledTimes(3);
  });
});
