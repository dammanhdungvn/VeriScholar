import { useRef, useEffect, useCallback, useMemo } from "react";

export type RafStreamFlushHandler<TKey extends string = string> = (
  key: TKey,
  delta: string
) => void;

export interface UseRafStreamBufferOptions<TKey extends string = string> {
  onFlush: RafStreamFlushHandler<TKey>;
}

export interface RafStreamBuffer<TKey extends string = string> {
  enqueue: (key: TKey, delta: string) => void;
  flushKey: (key: TKey) => void;
  flushAll: () => void;
  reset: (key?: TKey) => void;
}

/**
 * useRafStreamBuffer:
 * Buffers high-frequency streaming token/delta events across multiple keys (e.g. reasoning, answer)
 * and flushes batched delta strings to the caller at most once per requestAnimationFrame.
 * This prevents 60Hz+ React full-tree re-render and Markdown re-parse jank.
 *
 * Provides synchronous `flushAll()` and `flushKey(key)` so onDone/onError handlers and tests
 * never lose trailing tokens.
 */
export function useRafStreamBuffer<TKey extends string = string>(
  handlerOrOptions: RafStreamFlushHandler<TKey> | UseRafStreamBufferOptions<TKey>
): RafStreamBuffer<TKey> {
  const onFlush =
    typeof handlerOrOptions === "function"
      ? handlerOrOptions
      : handlerOrOptions.onFlush;

  const onFlushRef = useRef(onFlush);
  useEffect(() => {
    onFlushRef.current = onFlush;
  }, [onFlush]);

  const bufferRef = useRef<Map<TKey, string>>(new Map());
  const rafIdRef = useRef<number | null>(null);

  const flushAllInternal = useCallback(() => {
    if (rafIdRef.current !== null) {
      cancelAnimationFrame(rafIdRef.current);
      rafIdRef.current = null;
    }

    if (bufferRef.current.size === 0) return;

    const entries = Array.from(bufferRef.current.entries());
    bufferRef.current.clear();

    for (const [key, delta] of entries) {
      if (delta) {
        onFlushRef.current(key, delta);
      }
    }
  }, []);

  const scheduleFlush = useCallback(() => {
    if (rafIdRef.current === null) {
      rafIdRef.current = requestAnimationFrame(() => {
        rafIdRef.current = null;
        flushAllInternal();
      });
    }
  }, [flushAllInternal]);

  const enqueue = useCallback(
    (key: TKey, delta: string) => {
      if (!delta) return;
      const current = bufferRef.current.get(key) || "";
      bufferRef.current.set(key, current + delta);
      scheduleFlush();
    },
    [scheduleFlush]
  );

  const flushKey = useCallback((key: TKey) => {
    const delta = bufferRef.current.get(key);
    if (delta !== undefined) {
      bufferRef.current.delete(key);
      if (bufferRef.current.size === 0 && rafIdRef.current !== null) {
        cancelAnimationFrame(rafIdRef.current);
        rafIdRef.current = null;
      }
      if (delta) {
        onFlushRef.current(key, delta);
      }
    }
  }, []);

  const flushAll = useCallback(() => {
    flushAllInternal();
  }, [flushAllInternal]);

  const reset = useCallback((key?: TKey) => {
    if (key !== undefined) {
      bufferRef.current.delete(key);
      if (bufferRef.current.size === 0 && rafIdRef.current !== null) {
        cancelAnimationFrame(rafIdRef.current);
        rafIdRef.current = null;
      }
    } else {
      bufferRef.current.clear();
      if (rafIdRef.current !== null) {
        cancelAnimationFrame(rafIdRef.current);
        rafIdRef.current = null;
      }
    }
  }, []);

  useEffect(() => {
    return () => {
      if (rafIdRef.current !== null) {
        cancelAnimationFrame(rafIdRef.current);
        rafIdRef.current = null;
      }
      bufferRef.current.clear();
    };
  }, []);

  return useMemo(
    () => ({
      enqueue,
      flushKey,
      flushAll,
      reset,
    }),
    [enqueue, flushKey, flushAll, reset]
  );
}
