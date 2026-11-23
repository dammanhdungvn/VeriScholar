import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  documentsApi,
  type ListDocumentsParams,
  type ListChunksParams,
} from "../api/documentsApi";
import type { DocumentListItem } from "@/types/document";

export type DocumentsListParams = ListDocumentsParams;
export type { ListDocumentsParams };

export const DOCUMENT_QUERY_KEYS = {
  all: ["documents"] as const,
  lists: () => [...DOCUMENT_QUERY_KEYS.all, "list"] as const,
  list: (params: ListDocumentsParams = {}) => [...DOCUMENT_QUERY_KEYS.lists(), params] as const,
  persistentAll: () => [...DOCUMENT_QUERY_KEYS.lists(), "all-persistent"] as const,
  details: () => [...DOCUMENT_QUERY_KEYS.all, "detail"] as const,
  detail: (id: string) => [...DOCUMENT_QUERY_KEYS.details(), id] as const,
  status: (id: string) => [...DOCUMENT_QUERY_KEYS.detail(id), "status"] as const,
  structure: (id: string) => [...DOCUMENT_QUERY_KEYS.detail(id), "structure"] as const,
  summary: (id: string) => [...DOCUMENT_QUERY_KEYS.detail(id), "summary"] as const,
  chunks: (id: string, params: ListChunksParams = {}) =>
    [...DOCUMENT_QUERY_KEYS.detail(id), "chunks", params] as const,
  chunkDetail: (id: string, chunkId: string) =>
    [...DOCUMENT_QUERY_KEYS.detail(id), "chunk", chunkId] as const,
  references: (id: string) => [...DOCUMENT_QUERY_KEYS.detail(id), "references"] as const,
};

export function useDocumentsList(params: ListDocumentsParams = {}) {
  return useQuery({
    queryKey: DOCUMENT_QUERY_KEYS.list(params),
    queryFn: () => documentsApi.listDocuments(params),
    staleTime: 1000 * 30,
    placeholderData: (previousData) => previousData,
  });
}

export function useAllPersistentDocuments() {
  return useQuery<DocumentListItem[]>({
    queryKey: DOCUMENT_QUERY_KEYS.persistentAll(),
    queryFn: async () => {
      const firstPage = await documentsApi.listDocuments({
        page: 1,
        per_page: 100,
        star: true,
      });
      const totalPages = Math.max(1, firstPage.meta?.total_pages ?? 1);
      const restPages =
        totalPages > 1
          ? await Promise.all(
              Array.from({ length: totalPages - 1 }, (_, i) =>
                documentsApi.listDocuments({
                  page: i + 2,
                  per_page: 100,
                  star: true,
                })
              )
            )
          : [];

      const deduped = new Map<string, DocumentListItem>();
      for (const pageRes of [firstPage, ...restPages]) {
        for (const doc of pageRes.data ?? []) {
          if (!deduped.has(doc.id)) {
            deduped.set(doc.id, doc);
          }
        }
      }
      return Array.from(deduped.values());
    },
    staleTime: 1000 * 60,
  });
}

export function useDocumentDetail(documentId: string | null | undefined) {
  return useQuery({
    queryKey: DOCUMENT_QUERY_KEYS.detail(documentId ?? ""),
    queryFn: () => documentsApi.getDocumentDetail(documentId!),
    enabled: Boolean(documentId),
    staleTime: 1000 * 60 * 10, // 10 minutes cache
  });
}

export function useDocumentStatusQuery(documentId: string | null | undefined, enabled = true) {
  return useQuery({
    queryKey: DOCUMENT_QUERY_KEYS.status(documentId ?? ""),
    queryFn: () => documentsApi.getStatus(documentId!),
    enabled: Boolean(documentId) && enabled,
    refetchInterval: (query) => {
      const data = query.state.data;
      if (!data) return 1500;
      if (
        data.status === "completed" ||
        data.status === "ready" ||
        data.status === "failed" ||
        data.status === "abstract_only"
      ) {
        return false;
      }
      return 1500;
    },
  });
}

export function useDocumentStructure(documentId: string | null | undefined) {
  return useQuery({
    queryKey: DOCUMENT_QUERY_KEYS.structure(documentId ?? ""),
    queryFn: () => documentsApi.getStructure(documentId!),
    enabled: Boolean(documentId),
    staleTime: Infinity,
  });
}

export function useDocumentSummary(documentId: string | null | undefined) {
  return useQuery({
    queryKey: DOCUMENT_QUERY_KEYS.summary(documentId ?? ""),
    queryFn: () => documentsApi.getSummary(documentId!),
    enabled: Boolean(documentId),
    staleTime: 1000 * 60 * 5, // 5 min
  });
}

export function useDocumentChunks(
  documentId: string | null | undefined,
  params: ListChunksParams = {}
) {
  return useQuery({
    queryKey: DOCUMENT_QUERY_KEYS.chunks(documentId ?? "", params),
    queryFn: () => documentsApi.getChunks(documentId!, params),
    enabled: Boolean(documentId),
    staleTime: 1000 * 60,
  });
}

export function useDocumentReferences(documentId: string | null | undefined) {
  return useQuery({
    queryKey: DOCUMENT_QUERY_KEYS.references(documentId ?? ""),
    queryFn: async () => {
      if (!documentId) {
        return { document_id: "", total_references: 0, references: [] };
      }
      try {
        const res = await documentsApi.getReferences(documentId);
        if (res && res.references && res.references.length > 0) {
          return res;
        }
      } catch {
        // Fall back cleanly to extractReferences if getReferences throws or is unavailable
      }
      return documentsApi.extractReferences(documentId);
    },
    enabled: Boolean(documentId),
    staleTime: Infinity,
  });
}

export function useChunkDetail(
  documentId: string | null | undefined,
  chunkId: string | null | undefined
) {
  return useQuery({
    queryKey: DOCUMENT_QUERY_KEYS.chunkDetail(documentId ?? "", chunkId ?? ""),
    queryFn: () => documentsApi.getChunkDetail(documentId!, chunkId!),
    enabled: Boolean(documentId && chunkId),
  });
}

export function useStarDocumentMutation() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ documentId, folderId }: { documentId: string; folderId?: string | null }) =>
      documentsApi.starDocument(documentId, folderId),
    onSuccess: (_data, { documentId }) => {
      queryClient.invalidateQueries({ queryKey: DOCUMENT_QUERY_KEYS.detail(documentId) });
      queryClient.invalidateQueries({ queryKey: DOCUMENT_QUERY_KEYS.lists() });
    },
  });
}

export function useDeleteDocumentMutation() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (documentId: string) => documentsApi.deleteDocument(documentId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: DOCUMENT_QUERY_KEYS.lists() });
    },
  });
}

export function useGenerateSummaryMutation() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ documentId, force }: { documentId: string; force?: boolean }) =>
      documentsApi.generateSummary(documentId, force),
    onSuccess: (_data, { documentId }) => {
      queryClient.invalidateQueries({ queryKey: DOCUMENT_QUERY_KEYS.summary(documentId) });
    },
  });
}

