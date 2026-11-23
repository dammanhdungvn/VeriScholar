import { apiClient, apiClientBlob } from "@/lib/api-client";
import { AUTH_TOKEN_STORAGE_KEY } from "@/features/auth/stores/useAuthStore";

export type AttachmentWorkspaceType = "reading" | "graph" | "writing";

export interface UploadedAttachmentItem {
  id: string;
  filename: string;
  mime_type: string;
  size_bytes: number;
  url: string;
  text_summary?: string | null;
  previewUrl?: string | null;
}

export const MAX_IMAGE_ATTACHMENTS = 4;
export const MAX_IMAGE_SIZE_BYTES = 10 * 1024 * 1024; // 10 MB
export const IMAGE_ACCEPT_ATTRIBUTE =
  "image/png,image/jpeg,image/webp,.png,.jpg,.jpeg,.webp";

const ALLOWED_IMAGE_MIME_TYPES = new Set([
  "image/png",
  "image/jpeg",
  "image/jpg",
  "image/webp",
]);

const ALLOWED_IMAGE_EXTENSIONS = [".png", ".jpg", ".jpeg", ".webp"];

export function isValidImageFile(file: File): boolean {
  if (!file || file.size <= 0 || file.size > MAX_IMAGE_SIZE_BYTES) {
    return false;
  }
  const type = (file.type || "").toLowerCase().trim();
  if (ALLOWED_IMAGE_MIME_TYPES.has(type)) {
    return true;
  }
  const lowerName = (file.name || "").toLowerCase().trim();
  return ALLOWED_IMAGE_EXTENSIONS.some((ext) => lowerName.endsWith(ext));
}

export function appendStagedImages(prev: File[], incoming: File[]): File[] {
  const valid = incoming.filter(isValidImageFile);
  if (valid.length === 0) return prev;
  const combined = [...prev];
  for (const file of valid) {
    if (combined.length >= MAX_IMAGE_ATTACHMENTS) break;
    const isDup = combined.some(
      (f) =>
        f.name === file.name &&
        f.size === file.size &&
        f.lastModified === file.lastModified
    );
    if (!isDup) {
      combined.push(file);
    }
  }
  return combined.slice(0, MAX_IMAGE_ATTACHMENTS);
}

export function extractImageFilesFromClipboard(
  clipboardData: DataTransfer | null | undefined
): File[] {
  if (!clipboardData) return [];
  const extracted: File[] = [];
  if (clipboardData.files && clipboardData.files.length > 0) {
    for (const file of Array.from(clipboardData.files)) {
      if (isValidImageFile(file)) {
        extracted.push(file);
      }
    }
  }
  if (extracted.length === 0 && clipboardData.items && clipboardData.items.length > 0) {
    for (const item of Array.from(clipboardData.items)) {
      if (item.kind === "file" && item.type.startsWith("image/")) {
        const file = item.getAsFile();
        if (file && isValidImageFile(file)) {
          extracted.push(file);
        }
      }
    }
  }
  return extracted;
}

export function createSafeObjectUrl(file: File): string | null {
  try {
    if (typeof URL !== "undefined" && typeof URL.createObjectURL === "function") {
      return URL.createObjectURL(file);
    }
  } catch {
    // Ignore in environments without object URL support
  }
  return null;
}

export function revokeSafeObjectUrl(url?: string | null): void {
  if (!url || !url.startsWith("blob:")) return;
  try {
    if (typeof URL !== "undefined" && typeof URL.revokeObjectURL === "function") {
      URL.revokeObjectURL(url);
    }
  } catch {
    // Ignore revoke errors
  }
}

export function normalizeAttachmentsMetadata(
  raw: unknown
): UploadedAttachmentItem[] | undefined {
  if (!Array.isArray(raw) || raw.length === 0) return undefined;
  const normalized: UploadedAttachmentItem[] = [];
  raw.forEach((entry, idx) => {
    if (!entry || typeof entry !== "object") return;
    const obj = entry as Record<string, unknown>;
    const id =
      typeof obj.id === "string" && obj.id.trim()
        ? obj.id.trim()
        : `att-${idx}`;
    const filename =
      typeof obj.filename === "string" && obj.filename.trim()
        ? obj.filename.trim()
        : "image.png";
    const mimeType =
      typeof obj.mime_type === "string" && obj.mime_type.trim()
        ? obj.mime_type.trim()
        : typeof obj.mimeType === "string" && obj.mimeType.trim()
        ? obj.mimeType.trim()
        : "image/png";
    const rawSize = obj.size_bytes ?? obj.sizeBytes ?? 0;
    const sizeBytes =
      typeof rawSize === "number" && Number.isFinite(rawSize) ? rawSize : 0;
    const url =
      typeof obj.url === "string" && obj.url.trim()
        ? obj.url.trim()
        : `/api/v1/attachments/${id}`;
    const textSummary =
      typeof obj.text_summary === "string"
        ? obj.text_summary
        : typeof obj.textSummary === "string"
        ? obj.textSummary
        : null;
    const previewUrl =
      typeof obj.previewUrl === "string" && obj.previewUrl
        ? obj.previewUrl
        : null;

    normalized.push({
      id,
      filename,
      mime_type: mimeType,
      size_bytes: sizeBytes,
      url,
      text_summary: textSummary,
      ...(previewUrl ? { previewUrl } : {}),
    });
  });
  return normalized.length > 0 ? normalized : undefined;
}

export function mergeAttachmentMetadataWithPreviews(
  serverList: UploadedAttachmentItem[] | undefined,
  localList: UploadedAttachmentItem[] | undefined
): UploadedAttachmentItem[] | undefined {
  if (!serverList || serverList.length === 0) return localList;
  if (!localList || localList.length === 0) return serverList;
  return serverList.map((item, idx) => {
    const matchedLocal =
      localList.find((loc) => loc.id === item.id) ?? localList[idx];
    const previewUrl = item.previewUrl ?? matchedLocal?.previewUrl ?? null;
    return previewUrl ? { ...item, previewUrl } : item;
  });
}

export async function uploadImageAttachment(
  file: File,
  workspaceType: AttachmentWorkspaceType
): Promise<UploadedAttachmentItem> {
  const formData = new FormData();
  formData.append("file", file);
  formData.append("workspace_type", workspaceType);

  return apiClient<UploadedAttachmentItem>("/attachments:upload", {
    method: "POST",
    body: formData,
  });
}

const API_PREFIX = import.meta.env.VITE_API_PREFIX || "/api/v1";

export async function fetchAttachmentBlobUrl(url: string): Promise<string> {
  if (!url) {
    throw new Error("Attachment URL is required");
  }
  if (url.startsWith("blob:") || url.startsWith("data:")) {
    return url;
  }

  let blob: Blob;
  if (/^https?:\/\//i.test(url)) {
    const headers: Record<string, string> = {};
    if (typeof window !== "undefined") {
      try {
        const token = localStorage.getItem(AUTH_TOKEN_STORAGE_KEY);
        if (token) {
          headers.Authorization = `Bearer ${token}`;
        }
      } catch {
        // Ignore storage errors
      }
    }
    const res = await fetch(url, { method: "GET", headers });
    if (!res.ok) {
      throw new Error(`Failed to fetch attachment (${res.status})`);
    }
    blob = await res.blob();
  } else {
    const endpoint = url.startsWith(API_PREFIX)
      ? url.slice(API_PREFIX.length) || "/"
      : url;
    blob = await apiClientBlob(endpoint, { method: "GET" });
  }

  if (typeof URL !== "undefined" && typeof URL.createObjectURL === "function") {
    return URL.createObjectURL(blob);
  }
  throw new Error("Object URL creation is unavailable");
}
