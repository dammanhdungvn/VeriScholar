import { useEffect, useRef, useState } from "react";
import { Image as ImageIcon, X } from "lucide-react";
import {
  createSafeObjectUrl,
  fetchAttachmentBlobUrl,
  revokeSafeObjectUrl,
  type UploadedAttachmentItem,
} from "@/features/attachments/api/attachmentsApi";
import { cn } from "@/lib/utils";

function formatImageSize(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return "";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function BubbleImageChip({
  attachment,
  index,
}: {
  attachment: UploadedAttachmentItem;
  index: number;
}) {
  const [fetchedUrl, setFetchedUrl] = useState<{
    sourceUrl: string;
    blobUrl: string;
  } | null>(null);
  const [failedUrl, setFailedUrl] = useState<string | null>(null);

  useEffect(() => {
    if (attachment.previewUrl || !attachment.url) {
      return;
    }

    const targetUrl = attachment.url;
    let cancelled = false;
    let createdBlobUrl: string | null = null;

    fetchAttachmentBlobUrl(targetUrl)
      .then((blobUrl) => {
        if (cancelled) {
          revokeSafeObjectUrl(blobUrl);
          return;
        }
        createdBlobUrl = blobUrl;
        setFetchedUrl({ sourceUrl: targetUrl, blobUrl });
        setFailedUrl(null);
      })
      .catch(() => {
        if (!cancelled) {
          setFailedUrl(targetUrl);
        }
      });

    return () => {
      cancelled = true;
      if (createdBlobUrl && createdBlobUrl !== attachment.previewUrl) {
        revokeSafeObjectUrl(createdBlobUrl);
      }
    };
  }, [attachment.url, attachment.previewUrl]);

  const failed = failedUrl === attachment.url;
  const resolvedUrl =
    attachment.previewUrl ||
    (fetchedUrl?.sourceUrl === attachment.url && !failed
      ? fetchedUrl.blobUrl
      : null);

  const sizeLabel = formatImageSize(attachment.size_bytes);
  const tooltipText = attachment.text_summary || attachment.filename;

  return (
    <div
      data-testid={`bubble-image-chip-${index}`}
      title={tooltipText}
      className="inline-flex items-center gap-2 max-w-full rounded-xl border border-[#e2dcd2] dark:border-[#3b362e] bg-[#f7f4ee] dark:bg-[#1d1c19] px-2 py-1.5 text-2xs font-sans tabular-nums text-ink dark:text-zinc-200 shadow-2xs"
    >
      <div className="w-8 h-8 rounded-lg overflow-hidden bg-black/5 dark:bg-white/5 border border-[#e5dfd4] dark:border-[#38332c] flex items-center justify-center shrink-0">
        {resolvedUrl && !failed ? (
          <img
            src={resolvedUrl}
            alt={attachment.filename}
            className="w-full h-full object-cover"
            onError={() => setFailedUrl(attachment.url)}
          />
        ) : (
          <ImageIcon className="w-4 h-4 text-coral-600 dark:text-coral-400" />
        )}
      </div>
      <div className="min-w-0 flex flex-col">
        <span className="font-medium truncate max-w-[150px] sm:max-w-[200px]">
          {attachment.filename}
        </span>
        {sizeLabel && (
          <span className="text-3xs text-muted dark:text-zinc-400">
            {sizeLabel}
          </span>
        )}
      </div>
    </div>
  );
}

export interface AttachmentChipsBarProps {
  variant?: "composer" | "bubble";
  stagedImages?: File[];
  onRemoveImage?: (index: number) => void;
  attachments?: UploadedAttachmentItem[] | null;
  className?: string;
}

export function AttachmentChipsBar({
  variant = "composer",
  stagedImages = [],
  onRemoveImage,
  attachments,
  className,
}: AttachmentChipsBarProps) {
  const isComposer = variant === "composer";
  const urlCacheRef = useRef<Map<File, string>>(new Map());
  const [previewUrls, setPreviewUrls] = useState<string[]>([]);

  useEffect(() => {
    if (!isComposer) return;
    const cache = urlCacheRef.current;
    const activeSet = new Set(stagedImages);

    for (const [file, url] of Array.from(cache.entries())) {
      if (!activeSet.has(file)) {
        revokeSafeObjectUrl(url);
        cache.delete(file);
      }
    }

    const nextUrls = stagedImages.map((file) => {
      const existing = cache.get(file);
      if (existing) return existing;
      const created = createSafeObjectUrl(file) || "";
      if (created) {
        cache.set(file, created);
      }
      return created;
    });
    setPreviewUrls(nextUrls);
  }, [isComposer, stagedImages]);

  useEffect(() => {
    const cache = urlCacheRef.current;
    return () => {
      for (const url of cache.values()) {
        revokeSafeObjectUrl(url);
      }
      cache.clear();
    };
  }, []);

  if (isComposer) {
    if (!stagedImages || stagedImages.length === 0) {
      return null;
    }

    return (
      <div
        data-testid="composer-image-chips-bar"
        aria-label="Staged images"
        className={cn(
          "flex flex-wrap items-center gap-1.5 px-4 pt-3 pb-0.5 font-sans tabular-nums",
          className
        )}
      >
        {stagedImages.map((file, idx) => {
          const previewUrl = previewUrls[idx];
          const sizeLabel = formatImageSize(file.size);
          return (
            <div
              key={`${file.name}-${file.size}-${file.lastModified}-${idx}`}
              data-testid="staged-image-chip"
              className="inline-flex items-center gap-2 max-w-full rounded-xl border border-[#ded8cd] dark:border-[#3a3630] bg-[#ede8df] dark:bg-[#2a2723] text-ink dark:text-zinc-200 pl-1.5 pr-2 py-1 text-xs font-sans tabular-nums shadow-2xs animate-in fade-in"
            >
              <div className="w-7 h-7 rounded-lg overflow-hidden bg-black/5 dark:bg-white/5 border border-[#d9d2c7] dark:border-[#3e3932] flex items-center justify-center shrink-0">
                {previewUrl ? (
                  <img
                    src={previewUrl}
                    alt={file.name}
                    className="w-full h-full object-cover"
                  />
                ) : (
                  <ImageIcon className="w-3.5 h-3.5 text-coral-600 dark:text-coral-400" />
                )}
              </div>
              <span
                className="font-medium max-w-[140px] truncate"
                title={file.name}
              >
                {file.name}
              </span>
              {sizeLabel && (
                <span className="text-3xs text-muted dark:text-zinc-400">
                  ({sizeLabel})
                </span>
              )}
              {onRemoveImage && (
                <button
                  type="button"
                  data-testid={`remove-image-chip-${idx}`}
                  aria-label="Remove image"
                  title="Remove image"
                  onClick={() => onRemoveImage(idx)}
                  className="p-0.5 rounded-full text-muted hover:text-ink dark:text-zinc-400 dark:hover:text-zinc-100 hover:bg-black/10 dark:hover:bg-white/10 transition-colors cursor-pointer shrink-0"
                >
                  <X className="w-3 h-3" />
                </button>
              )}
            </div>
          );
        })}
      </div>
    );
  }

  if (!attachments || attachments.length === 0) {
    return null;
  }

  return (
    <div
      data-testid="bubble-attachment-chips-bar"
      aria-label="Attached images"
      className={cn(
        "flex flex-wrap items-center gap-1.5 pt-0.5 font-sans tabular-nums",
        className
      )}
    >
      {attachments.map((att, idx) => (
        <BubbleImageChip
          key={att.id || `${att.filename}-${idx}`}
          attachment={att}
          index={idx}
        />
      ))}
    </div>
  );
}
