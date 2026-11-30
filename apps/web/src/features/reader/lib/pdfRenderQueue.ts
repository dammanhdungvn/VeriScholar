import type { PDFDocumentProxy } from "pdfjs-dist";
import { pdfjsLib } from "./pdfjs-init";
import {
  useAuthStore,
  AUTH_TOKEN_STORAGE_KEY,
  registerLogoutCleanup,
} from "@/features/auth/stores/useAuthStore";

export const PDF_CACHE_NAME = "verischolar-pdfs-v1";
export const PDF_LRU_META_KEY = "verischolar-pdf-lru-v1";
export const MAX_PDF_CACHE_ENTRIES = 15;
export const MAX_PDF_CACHE_BYTES = 25 * 1024 * 1024;

let cacheGeneration = 0;
const warmingInFlight = new Map<string, Promise<void>>();

function isCachesAvailable(): boolean {
  return typeof window !== "undefined" && "caches" in window && Boolean(window.caches);
}

function isCacheablePdfUrl(url: string): boolean {
  // CacheStorage only supports http(s) and same-origin path requests (skip blob:, data:, etc.)
  return url.startsWith("http://") || url.startsWith("https://") || url.startsWith("/");
}

function readLruManifest(): Record<string, number> {
  if (typeof window === "undefined" || typeof localStorage === "undefined") {
    return {};
  }
  try {
    const raw = localStorage.getItem(PDF_LRU_META_KEY);
    if (!raw) return {};
    const parsed = JSON.parse(raw) as unknown;
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
      return {};
    }
    const manifest: Record<string, number> = {};
    for (const [k, v] of Object.entries(parsed)) {
      if (typeof v === "number" && Number.isFinite(v)) {
        manifest[k] = v;
      }
    }
    return manifest;
  } catch {
    return {};
  }
}

function writeLruManifest(manifest: Record<string, number>): void {
  if (typeof window === "undefined" || typeof localStorage === "undefined") {
    return;
  }
  try {
    localStorage.setItem(PDF_LRU_META_KEY, JSON.stringify(manifest));
  } catch {
    // Ignore storage write errors (e.g., private mode / quota)
  }
}

function nextLruTimestamp(manifest: Record<string, number>): number {
  let maxTs = 0;
  for (const ts of Object.values(manifest)) {
    if (ts > maxTs) maxTs = ts;
  }
  return Math.max(Date.now(), maxTs + 1);
}

function touchLruEntry(url: string): void {
  const manifest = readLruManifest();
  manifest[url] = nextLruTimestamp(manifest);
  writeLruManifest(manifest);
}

function removeLruEntry(url: string): void {
  const manifest = readLruManifest();
  if (url in manifest) {
    delete manifest[url];
    writeLruManifest(manifest);
  }
}

async function recordAndEvictLru(cache: Cache, url: string): Promise<void> {
  const manifest = readLruManifest();
  manifest[url] = nextLruTimestamp(manifest);

  const entries = Object.entries(manifest);
  if (entries.length > MAX_PDF_CACHE_ENTRIES) {
    entries.sort((a, b) => a[1] - b[1]);
    const excessCount = entries.length - MAX_PDF_CACHE_ENTRIES;
    for (let i = 0; i < excessCount; i++) {
      const oldestUrl = entries[i][0];
      if (oldestUrl === url) continue;
      delete manifest[oldestUrl];
      await cache.delete(oldestUrl).catch(() => {});
    }
  }

  writeLruManifest(manifest);
}

/**
 * Check browser CacheStorage for a warm cached PDF binary without performing network fetch.
 * Updates LRU access metadata on hit.
 */
export async function readCachedPdfBinary(url: string): Promise<Uint8Array | null> {
  if (!isCachesAvailable() || !isCacheablePdfUrl(url)) {
    return null;
  }

  try {
    const cache = await window.caches.open(PDF_CACHE_NAME);
    const cachedResponse = await cache.match(url);
    if (!cachedResponse) {
      return null;
    }
    touchLruEntry(url);
    const buffer = await cachedResponse.arrayBuffer();
    return new Uint8Array(buffer);
  } catch (err) {
    console.warn("[CacheStorage] Error in readCachedPdfBinary:", err);
    return null;
  }
}

/**
 * Retrieve or download and cache PDF binary using the browser CacheStorage API.
 * Enforces MAX_PDF_CACHE_BYTES and MAX_PDF_CACHE_ENTRIES LRU eviction.
 */
export async function loadPdfBinaryWithCache(
  url: string,
  token?: string | null
): Promise<Uint8Array | null> {
  if (!isCachesAvailable() || !isCacheablePdfUrl(url)) {
    return null;
  }

  const gen = cacheGeneration;

  try {
    const cache = await window.caches.open(PDF_CACHE_NAME);
    const cachedResponse = await cache.match(url);
    if (cachedResponse) {
      touchLruEntry(url);
      const buffer = await cachedResponse.arrayBuffer();
      return new Uint8Array(buffer);
    }

    // First download: fetch binary from network and store in cache
    const headers: Record<string, string> = {};
    if (token) {
      headers["Authorization"] = `Bearer ${token}`;
    }

    const response = await fetch(url, { headers });
    if (response.ok) {
      const contentLengthHeader = response.headers?.get?.("content-length");
      const declaredLength = contentLengthHeader ? Number(contentLengthHeader) : NaN;
      const exceedsDeclaredCap =
        Number.isFinite(declaredLength) && declaredLength > MAX_PDF_CACHE_BYTES;
      const responseClone = exceedsDeclaredCap ? null : response.clone();

      const buffer = await response.arrayBuffer();
      if (
        responseClone &&
        buffer.byteLength <= MAX_PDF_CACHE_BYTES &&
        gen === cacheGeneration
      ) {
        try {
          await cache.put(url, responseClone);
          await recordAndEvictLru(cache, url);
        } catch (cachePutErr) {
          console.warn("[CacheStorage] Failed storing PDF in cache:", cachePutErr);
        }
      }
      return new Uint8Array(buffer);
    }
  } catch (err) {
    console.warn("[CacheStorage] Error in loadPdfBinaryWithCache:", err);
  }

  return null;
}

/**
 * Fire-and-forget guarded background cache warming for HTTP(S) PDF URLs.
 * Skips blob:/data: URLs, already-cached entries, and logged-out sessions.
 */
export async function warmPdfCacheInBackground(
  url: string,
  token?: string | null
): Promise<void> {
  if (!isCachesAvailable() || !isCacheablePdfUrl(url)) {
    return;
  }

  const effectiveToken =
    token ||
    (typeof window !== "undefined" ? localStorage.getItem(AUTH_TOKEN_STORAGE_KEY) : null) ||
    useAuthStore.getState().token;
  if (!effectiveToken) {
    return;
  }

  const existingPromise = warmingInFlight.get(url);
  if (existingPromise) {
    return existingPromise;
  }

  const gen = cacheGeneration;
  const warmPromise = (async () => {
    try {
      const cache = await window.caches.open(PDF_CACHE_NAME);
      const alreadyCached = await cache.match(url);
      if (alreadyCached || gen !== cacheGeneration) {
        return;
      }
      await loadPdfBinaryWithCache(url, effectiveToken);
    } catch {
      // Ignore network errors silently during background cache warming
    } finally {
      warmingInFlight.delete(url);
    }
  })();

  warmingInFlight.set(url, warmPromise);
  return warmPromise;
}

/**
 * In-memory document proxy cache to eliminate duplicate network transfers
 * and re-parsing across component mounts, re-renders, and document tab switches.
 */
const docCache = new Map<string, Promise<PDFDocumentProxy>>();

export function getCachedPdfDocument(url: string): Promise<PDFDocumentProxy> {
  const existing = docCache.get(url);
  if (existing) {
    return existing;
  }

  const storedToken =
    typeof window !== "undefined" ? localStorage.getItem(AUTH_TOKEN_STORAGE_KEY) : null;
  const token = storedToken || useAuthStore.getState().token;
  const gen = cacheGeneration;

  const docPromise = (async () => {
    // 1. Try browser CacheStorage for 0ms instant reload on warm hits
    const cachedBinary = await readCachedPdfBinary(url);
    if (cachedBinary) {
      const loadingTask = pdfjsLib.getDocument({
        data: cachedBinary,
      });
      return await loadingTask.promise;
    }

    // 2. Local blob: / data: URLs bypass CacheStorage & Range headers
    if (url.startsWith("blob:") || url.startsWith("data:")) {
      const loadingTask = pdfjsLib.getDocument({ url });
      return await loadingTask.promise;
    }

    // 3. Cold miss: stream via HTTP Range chunks immediately without blocking full fetch
    const loadingTask = pdfjsLib.getDocument({
      url,
      httpHeaders: token ? { Authorization: `Bearer ${token}` } : {},
      withCredentials: false,
      rangeChunkSize: 262144,
      disableAutoFetch: false,
      disableStream: false,
    });
    const doc = await loadingTask.promise;

    if (token && docCache.has(url) && gen === cacheGeneration) {
      setTimeout(() => {
        const activeToken =
          (typeof window !== "undefined" ? localStorage.getItem(AUTH_TOKEN_STORAGE_KEY) : null) ||
          useAuthStore.getState().token;
        if (activeToken && docCache.has(url) && gen === cacheGeneration) {
          void warmPdfCacheInBackground(url, activeToken);
        }
      }, 0);
    }

    return doc;
  })();

  docCache.set(url, docPromise);

  // If loading fails, evict from cache so retry can succeed
  docPromise.catch(() => {
    docCache.delete(url);
  });

  return docPromise;
}

function destroyDocProxy(docPromise: Promise<PDFDocumentProxy>): void {
  docPromise
    .then((doc) => {
      try {
        if ("destroy" in doc && typeof (doc as { destroy?: () => void }).destroy === "function") {
          (doc as { destroy: () => void }).destroy();
        }
      } catch {
        // ignore
      }
    })
    .catch(() => {});
}

export function clearCachedPdfDocument(url: string): void {
  const existing = docCache.get(url);
  if (existing) {
    destroyDocProxy(existing);
    docCache.delete(url);
  }

  removeLruEntry(url);

  // Also purge from CacheStorage
  if (isCachesAvailable()) {
    window.caches
      .open(PDF_CACHE_NAME)
      .then((cache) => cache.delete(url))
      .catch(() => {});
  }
}

/**
 * Destroy all in-memory PDFDocumentProxy instances, clear LRU metadata,
 * and delete the persistent CacheStorage bucket (e.g. on user logout).
 */
export async function clearAllPdfCaches(): Promise<void> {
  cacheGeneration++;
  warmingInFlight.clear();

  const entries = Array.from(docCache.values());
  docCache.clear();
  for (const docPromise of entries) {
    destroyDocProxy(docPromise);
  }

  if (typeof window !== "undefined" && typeof localStorage !== "undefined") {
    try {
      localStorage.removeItem(PDF_LRU_META_KEY);
    } catch {
      // ignore
    }
  }

  if (isCachesAvailable()) {
    try {
      await window.caches.delete(PDF_CACHE_NAME);
    } catch {
      // ignore
    }
  }
}

/**
 * Concurrency-Limited Render Queue for PDF.js HTML5 Canvas Rendering.
 * Guarantees that at most MAX_CONCURRENT_RENDERS (3) canvases render simultaneously.
 * Prevents UI thread saturation while ensuring smooth page rendering.
 */
const MAX_CONCURRENT_RENDERS = 3;

interface QueuedRenderItem {
  id: string; // e.g. "docId-pageNumber-zoomRatio"
  priority: number; // lower number = higher priority
  execute: () => Promise<void>;
  cancelTask?: () => void;
  resolve: () => void;
  reject: (err: unknown) => void;
}

class PdfRenderQueue {
  private runningCount = 0;
  private queue: QueuedRenderItem[] = [];
  private activeItems = new Map<string, QueuedRenderItem>();

  /**
   * Enqueue a page canvas render task.
   */
  public enqueue(
    id: string,
    priority: number,
    renderFn: (setCancelHandler: (cancel: () => void) => void) => Promise<void>
  ): Promise<void> {
    // If a task for this id is already waiting in queue, update its priority
    const existing = this.queue.find((item) => item.id === id);
    if (existing) {
      existing.priority = priority;
      this.sortQueue();
      return new Promise<void>((res, rej) => {
        const origResolve = existing.resolve;
        const origReject = existing.reject;
        existing.resolve = () => {
          origResolve();
          res();
        };
        existing.reject = (e) => {
          origReject(e);
          rej(e);
        };
      });
    }

    return new Promise<void>((resolve, reject) => {
      const item: QueuedRenderItem = {
        id,
        priority,
        execute: async () => {
          await renderFn((cancelFn) => {
            item.cancelTask = cancelFn;
          });
        },
        resolve,
        reject,
      };

      this.queue.push(item);
      this.sortQueue();
      this.processNext();
    });
  }

  /**
   * Dynamically update the priority of a queued (not-yet-running) render task
   * so fast scrolling promotes the destination page ahead of intermediate pages.
   */
  public updatePriority(id: string, priority: number): void {
    const existing = this.queue.find((item) => item.id === id);
    if (existing && existing.priority !== priority) {
      existing.priority = priority;
      this.sortQueue();
    }
  }

  /**
   * Cancel an in-progress or queued render task for a given id.
   */
  public cancel(id: string): void {
    // 1. If in waiting queue, remove and reject with cancelled error
    const queueIdx = this.queue.findIndex((item) => item.id === id);
    if (queueIdx !== -1) {
      const [item] = this.queue.splice(queueIdx, 1);
      const cancelErr = new Error("RenderingCancelledException");
      cancelErr.name = "RenderingCancelledException";
      item.reject(cancelErr);
      return;
    }

    // 2. If actively executing, call the cancel callback
    const active = this.activeItems.get(id);
    if (active?.cancelTask) {
      try {
        active.cancelTask();
      } catch {
        // ignore
      }
    }
  }

  private sortQueue(): void {
    this.queue.sort((a, b) => a.priority - b.priority);
  }

  private async processNext(): Promise<void> {
    if (this.runningCount >= MAX_CONCURRENT_RENDERS || this.queue.length === 0) {
      return;
    }

    const item = this.queue.shift();
    if (!item) return;

    this.runningCount++;
    this.activeItems.set(item.id, item);

    try {
      await item.execute();
      item.resolve();
    } catch (err: unknown) {
      item.reject(err);
    } finally {
      this.activeItems.delete(item.id);
      this.runningCount--;
      this.processNext();
    }
  }
}

export const pdfRenderQueue = new PdfRenderQueue();

registerLogoutCleanup(() => {
  void clearAllPdfCaches();
});

/**
 * Schedule low-priority work when browser is idle (used for TextLayer DOM injection)
 */
export function runWhenIdle(callback: () => void, timeoutMs = 150): () => void {
  if (typeof window !== "undefined" && "requestIdleCallback" in window) {
    const handle = (window as unknown as {
      requestIdleCallback: (cb: () => void, opts: { timeout: number }) => number;
      cancelIdleCallback: (h: number) => void;
    }).requestIdleCallback(callback, { timeout: timeoutMs });

    return () => {
      (window as unknown as { cancelIdleCallback: (h: number) => void }).cancelIdleCallback(handle);
    };
  }

  const timer = setTimeout(callback, 50);
  return () => clearTimeout(timer);
}
