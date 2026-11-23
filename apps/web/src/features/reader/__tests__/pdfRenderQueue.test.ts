import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";

const { mockGetDocument } = vi.hoisted(() => ({
  mockGetDocument: vi.fn(),
}));

vi.mock("../lib/pdfjs-init", () => ({
  pdfjsLib: {
    getDocument: mockGetDocument,
  },
}));

import {
  PDF_CACHE_NAME,
  PDF_LRU_META_KEY,
  MAX_PDF_CACHE_ENTRIES,
  MAX_PDF_CACHE_BYTES,
  readCachedPdfBinary,
  loadPdfBinaryWithCache,
  warmPdfCacheInBackground,
  getCachedPdfDocument,
  clearCachedPdfDocument,
  clearAllPdfCaches,
} from "../lib/pdfRenderQueue";
import { useAuthStore, AUTH_TOKEN_STORAGE_KEY } from "@/features/auth/stores/useAuthStore";

describe("pdfRenderQueue CacheStorage integration", () => {
  beforeEach(async () => {
    vi.restoreAllMocks();
    mockGetDocument.mockReset();
    localStorage.clear();
    delete (window as any).caches;
    if (typeof clearAllPdfCaches === "function") {
      await clearAllPdfCaches();
    }
  });

  afterEach(async () => {
    localStorage.clear();
    delete (window as any).caches;
    if (typeof clearAllPdfCaches === "function") {
      await clearAllPdfCaches();
    }
  });

  it("verifies PDF_CACHE_NAME constant", () => {
    expect(PDF_CACHE_NAME).toBe("verischolar-pdfs-v1");
    expect(PDF_LRU_META_KEY).toBe("verischolar-pdf-lru-v1");
    expect(MAX_PDF_CACHE_ENTRIES).toBe(15);
    expect(MAX_PDF_CACHE_BYTES).toBe(25 * 1024 * 1024);
  });

  it("returns null when window.caches is not available", async () => {
    const originalCaches = (window as any).caches;
    delete (window as any).caches;

    const result = await loadPdfBinaryWithCache("https://example.com/test.pdf");
    expect(result).toBeNull();

    if (originalCaches) {
      (window as any).caches = originalCaches;
    }
  });

  it("loads and returns Uint8Array from CacheStorage when cached", async () => {
    const fakeData = new Uint8Array([1, 2, 3, 4]);
    const mockArrayBuffer = fakeData.buffer;

    const mockMatch = vi.fn().mockResolvedValue({
      arrayBuffer: () => Promise.resolve(mockArrayBuffer),
    });

    const mockCache = {
      match: mockMatch,
      put: vi.fn(),
      delete: vi.fn(),
    };

    (window as any).caches = {
      open: vi.fn().mockResolvedValue(mockCache),
    };

    const result = await loadPdfBinaryWithCache("https://example.com/test.pdf");
    expect((window as any).caches.open).toHaveBeenCalledWith("verischolar-pdfs-v1");
    expect(mockMatch).toHaveBeenCalledWith("https://example.com/test.pdf");
    expect(result).toBeInstanceOf(Uint8Array);
    expect(result?.length).toBe(4);

    delete (window as any).caches;
  });

  it("fetches and caches PDF binary on first download", async () => {
    const fakeData = new Uint8Array([5, 6, 7, 8]);
    const mockMatch = vi.fn().mockResolvedValue(null);
    const mockPut = vi.fn().mockResolvedValue(undefined);

    const mockCache = {
      match: mockMatch,
      put: mockPut,
      delete: vi.fn(),
    };

    (window as any).caches = {
      open: vi.fn().mockResolvedValue(mockCache),
    };

    const mockResponse = {
      ok: true,
      clone: () => mockResponse,
      arrayBuffer: () => Promise.resolve(fakeData.buffer),
    };

    globalThis.fetch = vi.fn().mockResolvedValue(mockResponse) as any;

    const result = await loadPdfBinaryWithCache("https://example.com/download.pdf", "test-token");
    expect(globalThis.fetch).toHaveBeenCalledWith("https://example.com/download.pdf", {
      headers: { Authorization: "Bearer test-token" },
    });
    expect(mockPut).toHaveBeenCalled();
    expect(result).toBeInstanceOf(Uint8Array);

    delete (window as any).caches;
  });

  it("deletes from CacheStorage upon clearCachedPdfDocument", async () => {
    const mockDelete = vi.fn().mockResolvedValue(true);
    const mockCache = {
      delete: mockDelete,
    };

    (window as any).caches = {
      open: vi.fn().mockResolvedValue(mockCache),
    };

    clearCachedPdfDocument("https://example.com/clear-test.pdf");
    expect((window as any).caches.open).toHaveBeenCalledWith("verischolar-pdfs-v1");

    delete (window as any).caches;
  });

  it("test_getCachedPdfDocument_cold_miss_uses_http_range_streaming_without_blocking_fetch", async () => {
    const url = "https://api.example.com/api/v1/documents/1/file";
    localStorage.setItem(AUTH_TOKEN_STORAGE_KEY, "stream-token");

    const mockMatch = vi.fn().mockResolvedValue(null);
    const mockCache = {
      match: mockMatch,
      put: vi.fn(),
      delete: vi.fn(),
    };
    (window as any).caches = {
      open: vi.fn().mockResolvedValue(mockCache),
    };

    const fetchSpy = vi.fn();
    globalThis.fetch = fetchSpy as any;

    const fakeDoc = { numPages: 10, destroy: vi.fn() } as any;
    mockGetDocument.mockReturnValue({
      promise: Promise.resolve(fakeDoc),
    } as any);

    const doc = await getCachedPdfDocument(url);
    expect(doc).toBe(fakeDoc);
    expect(fetchSpy).not.toHaveBeenCalled();
    expect(mockGetDocument).toHaveBeenCalledTimes(1);
    expect(mockGetDocument).toHaveBeenCalledWith({
      url,
      httpHeaders: { Authorization: "Bearer stream-token" },
      withCredentials: false,
      rangeChunkSize: 262144,
      disableAutoFetch: false,
      disableStream: false,
    });
  });

  it("test_getCachedPdfDocument_warm_hit_serves_from_CacheStorage_with_zero_range_network", async () => {
    const url = "https://api.example.com/api/v1/documents/2/file";
    const cachedBytes = new Uint8Array([37, 80, 68, 70]);

    const mockMatch = vi.fn().mockResolvedValue({
      arrayBuffer: () => Promise.resolve(cachedBytes.buffer),
    });
    const mockCache = {
      match: mockMatch,
      put: vi.fn(),
      delete: vi.fn(),
    };
    (window as any).caches = {
      open: vi.fn().mockResolvedValue(mockCache),
    };

    const fetchSpy = vi.fn();
    globalThis.fetch = fetchSpy as any;

    const fakeDoc = { numPages: 5, destroy: vi.fn() } as any;
    mockGetDocument.mockReturnValue({
      promise: Promise.resolve(fakeDoc),
    } as any);

    const binary = await readCachedPdfBinary(url);
    expect(binary).toBeInstanceOf(Uint8Array);
    expect(Array.from(binary!)).toEqual([37, 80, 68, 70]);

    const doc = await getCachedPdfDocument(url);
    expect(doc).toBe(fakeDoc);
    expect(fetchSpy).not.toHaveBeenCalled();
    expect(mockGetDocument).toHaveBeenCalledTimes(1);
    const callArg = mockGetDocument.mock.calls[0][0] as { data?: Uint8Array; url?: string };
    expect(callArg.data).toBeInstanceOf(Uint8Array);
    expect(Array.from(callArg.data!)).toEqual([37, 80, 68, 70]);
    expect(callArg.url).toBeUndefined();
  });

  it("test_getCachedPdfDocument_skips_CacheStorage_for_blob_urls", async () => {
    const blobUrl = "blob:http://localhost/abc";
    const openSpy = vi.fn();
    (window as any).caches = {
      open: openSpy,
    };

    const fakeDoc = { numPages: 2, destroy: vi.fn() } as any;
    mockGetDocument.mockReturnValue({
      promise: Promise.resolve(fakeDoc),
    } as any);

    const doc = await getCachedPdfDocument(blobUrl);
    expect(doc).toBe(fakeDoc);
    expect(openSpy).not.toHaveBeenCalled();
    expect(mockGetDocument).toHaveBeenCalledWith({ url: blobUrl });
  });

  it("test_lru_eviction_caps_cache_at_15_entries", async () => {
    const stored = new Map<string, Uint8Array>();
    const mockDelete = vi.fn(async (key: string) => stored.delete(key));
    const mockPut = vi.fn(async (key: string) => {
      stored.set(key, new Uint8Array([1, 2, 3]));
    });
    const mockMatch = vi.fn(async (key: string) => {
      const val = stored.get(key);
      return val ? { arrayBuffer: () => Promise.resolve(val.buffer) } : null;
    });

    (window as any).caches = {
      open: vi.fn().mockResolvedValue({
        match: mockMatch,
        put: mockPut,
        delete: mockDelete,
      }),
    };

    globalThis.fetch = vi.fn(async () => ({
      ok: true,
      headers: new Headers({ "content-length": "3" }),
      clone: () => ({
        arrayBuffer: async () => new Uint8Array([1, 2, 3]).buffer,
      }),
      arrayBuffer: async () => new Uint8Array([1, 2, 3]).buffer,
    })) as any;

    for (let i = 1; i <= 16; i++) {
      await loadPdfBinaryWithCache(`https://example.com/doc-${i}.pdf`, "token");
    }

    expect(mockDelete).toHaveBeenCalledWith("https://example.com/doc-1.pdf");
    const manifest = JSON.parse(localStorage.getItem(PDF_LRU_META_KEY) || "{}");
    expect(Object.keys(manifest).length).toBeLessThanOrEqual(MAX_PDF_CACHE_ENTRIES);
    expect(manifest["https://example.com/doc-1.pdf"]).toBeUndefined();
    expect(manifest["https://example.com/doc-16.pdf"]).toBeDefined();
  });

  it("skips CacheStorage put when PDF exceeds MAX_PDF_CACHE_BYTES", async () => {
    const mockPut = vi.fn();
    (window as any).caches = {
      open: vi.fn().mockResolvedValue({
        match: vi.fn().mockResolvedValue(null),
        put: mockPut,
        delete: vi.fn(),
      }),
    };

    const oversized = MAX_PDF_CACHE_BYTES + 1;
    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      headers: new Headers({ "content-length": String(oversized) }),
      clone: vi.fn(),
      arrayBuffer: async () => new Uint8Array([9, 8, 7]).buffer,
    }) as any;

    const result = await loadPdfBinaryWithCache("https://example.com/huge.pdf", "token");
    expect(result).toBeInstanceOf(Uint8Array);
    expect(mockPut).not.toHaveBeenCalled();
  });

  it("warmPdfCacheInBackground skips blob/data URLs and logged-out sessions and ignores fetch errors", async () => {
    const fetchSpy = vi.fn().mockRejectedValue(new Error("network down"));
    globalThis.fetch = fetchSpy as any;
    const openSpy = vi.fn().mockResolvedValue({
      match: vi.fn().mockResolvedValue(null),
      put: vi.fn(),
      delete: vi.fn(),
    });
    (window as any).caches = { open: openSpy };

    await warmPdfCacheInBackground("blob:http://localhost/123", "token");
    await warmPdfCacheInBackground("data:application/pdf;base64,abc", "token");
    await warmPdfCacheInBackground("https://example.com/no-auth.pdf", null);
    expect(fetchSpy).not.toHaveBeenCalled();

    await expect(
      warmPdfCacheInBackground("https://example.com/err.pdf", "token")
    ).resolves.toBeUndefined();
    expect(fetchSpy).toHaveBeenCalledTimes(1);
  });

  it("test_useAuthStore_logout_purges_docCache_CacheStorage_and_lru_manifest", async () => {
    const url = "https://api.example.com/api/v1/documents/99/file";
    localStorage.setItem(AUTH_TOKEN_STORAGE_KEY, "user-token");
    localStorage.setItem(
      PDF_LRU_META_KEY,
      JSON.stringify({ [url]: Date.now() })
    );

    const mockDestroy = vi.fn();
    const fakeDoc = { numPages: 3, destroy: mockDestroy } as any;
    mockGetDocument.mockReturnValue({
      promise: Promise.resolve(fakeDoc),
    } as any);

    const mockDeleteCache = vi.fn().mockResolvedValue(true);
    const mockMatch = vi.fn().mockResolvedValue(null);
    (window as any).caches = {
      open: vi.fn().mockResolvedValue({
        match: mockMatch,
        put: vi.fn(),
        delete: vi.fn(),
      }),
      delete: mockDeleteCache,
    };

    await getCachedPdfDocument(url);
    expect(mockGetDocument).toHaveBeenCalledTimes(1);

    useAuthStore.getState().logout();

    // Flush microtasks for async docCache destroy & caches.delete
    await Promise.resolve();
    await Promise.resolve();

    expect(mockDestroy).toHaveBeenCalledTimes(1);
    expect(mockDeleteCache).toHaveBeenCalledWith(PDF_CACHE_NAME);
    expect(localStorage.getItem(PDF_LRU_META_KEY)).toBeNull();

    // Subsequent call after logout should not hit stale docCache
    await getCachedPdfDocument(url);
    expect(mockGetDocument).toHaveBeenCalledTimes(2);
  });
});
