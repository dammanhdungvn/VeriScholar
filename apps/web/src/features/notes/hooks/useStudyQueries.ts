import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { studyApi } from "../api/studyApi";
import type {
  LessonFolderCreateRequest,
  LessonFolderUpdateRequest,
  ListStudyLessonsParams,
  PaperScratchpadResponse,
  StudyLessonCreateRequest,
  StudyLessonUpdateRequest,
  StudyThreadCreateRequest,
  StudyThreadUpdateRequest,
} from "@/types/study";

export const STUDY_QUERY_KEYS = {
  all: ["study"] as const,
  scratchpads: () => [...STUDY_QUERY_KEYS.all, "scratchpad"] as const,
  scratchpad: (documentId: string) => [...STUDY_QUERY_KEYS.scratchpads(), documentId] as const,
  folders: () => [...STUDY_QUERY_KEYS.all, "folders"] as const,
  lessons: () => [...STUDY_QUERY_KEYS.all, "lessons"] as const,
  lessonList: (params: ListStudyLessonsParams = {}) =>
    [...STUDY_QUERY_KEYS.lessons(), "list", params] as const,
  lessonDetail: (lessonId: string) =>
    [...STUDY_QUERY_KEYS.lessons(), "detail", lessonId] as const,
  threads: () => [...STUDY_QUERY_KEYS.all, "threads"] as const,
  threadMessages: (threadId: string) =>
    [...STUDY_QUERY_KEYS.all, "thread-messages", threadId] as const,
};

// ============================================================================
// Paper Scratchpads
// ============================================================================

export function usePaperScratchpad(
  documentId: string | null | undefined,
  options: { enabled?: boolean } = {}
) {
  const normalizedId = documentId && documentId !== "doc-default" ? documentId : null;
  return useQuery({
    queryKey: STUDY_QUERY_KEYS.scratchpad(normalizedId ?? ""),
    queryFn: () => studyApi.getScratchpad(normalizedId!),
    enabled: Boolean(normalizedId) && (options.enabled ?? true),
    staleTime: 1000 * 30,
  });
}

export function useUpdatePaperScratchpad() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ documentId, content }: { documentId: string; content: string }) =>
      studyApi.upsertScratchpad(documentId, { content }),
    onSuccess: (updated: PaperScratchpadResponse, { documentId }) => {
      queryClient.setQueryData(STUDY_QUERY_KEYS.scratchpad(documentId), updated);
    },
  });
}

// ============================================================================
// Lesson Folders
// ============================================================================

export function useLessonFolders(options: { enabled?: boolean } = {}) {
  return useQuery({
    queryKey: STUDY_QUERY_KEYS.folders(),
    queryFn: () => studyApi.listFolders(),
    enabled: options.enabled ?? true,
    staleTime: 1000 * 30,
  });
}

export function useCreateLessonFolder() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (data: LessonFolderCreateRequest) => studyApi.createFolder(data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: STUDY_QUERY_KEYS.folders() });
    },
  });
}

export function useUpdateLessonFolder() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ folderId, data }: { folderId: string; data: LessonFolderUpdateRequest }) =>
      studyApi.updateFolder(folderId, data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: STUDY_QUERY_KEYS.folders() });
      queryClient.invalidateQueries({ queryKey: STUDY_QUERY_KEYS.lessons() });
    },
  });
}

export function useDeleteLessonFolder() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (folderId: string) => studyApi.deleteFolder(folderId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: STUDY_QUERY_KEYS.folders() });
      queryClient.invalidateQueries({ queryKey: STUDY_QUERY_KEYS.lessons() });
    },
  });
}

// ============================================================================
// Study Lessons
// ============================================================================

export function useStudyLessons(
  params: ListStudyLessonsParams = {},
  options: { enabled?: boolean } = {}
) {
  return useQuery({
    queryKey: STUDY_QUERY_KEYS.lessonList(params),
    queryFn: () => studyApi.listLessons(params),
    enabled: options.enabled ?? true,
    staleTime: 1000 * 30,
  });
}

export function useStudyLesson(lessonId: string | null | undefined) {
  return useQuery({
    queryKey: STUDY_QUERY_KEYS.lessonDetail(lessonId ?? ""),
    queryFn: () => studyApi.getLesson(lessonId!),
    enabled: Boolean(lessonId),
    staleTime: 1000 * 30,
  });
}

export function useCreateStudyLesson() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (data: StudyLessonCreateRequest) => studyApi.createLesson(data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: STUDY_QUERY_KEYS.lessons() });
      queryClient.invalidateQueries({ queryKey: STUDY_QUERY_KEYS.folders() });
    },
  });
}

export function useUpdateStudyLesson() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ lessonId, data }: { lessonId: string; data: StudyLessonUpdateRequest }) =>
      studyApi.updateLesson(lessonId, data),
    onSuccess: (updated, { lessonId }) => {
      queryClient.setQueryData(STUDY_QUERY_KEYS.lessonDetail(lessonId), updated);
      queryClient.invalidateQueries({ queryKey: STUDY_QUERY_KEYS.lessons() });
      queryClient.invalidateQueries({ queryKey: STUDY_QUERY_KEYS.folders() });
    },
  });
}

export function useDeleteStudyLesson() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (lessonId: string) => studyApi.deleteLesson(lessonId),
    onSuccess: (_data, lessonId) => {
      queryClient.removeQueries({ queryKey: STUDY_QUERY_KEYS.lessonDetail(lessonId) });
      queryClient.invalidateQueries({ queryKey: STUDY_QUERY_KEYS.lessons() });
      queryClient.invalidateQueries({ queryKey: STUDY_QUERY_KEYS.folders() });
    },
  });
}

// ============================================================================
// Study Assistant Threads
// ============================================================================

export function useStudyThreads(options: { enabled?: boolean } = {}) {
  return useQuery({
    queryKey: STUDY_QUERY_KEYS.threads(),
    queryFn: () => studyApi.listThreads(),
    enabled: options.enabled ?? true,
    staleTime: 1000 * 30,
  });
}

export function useStudyThreadMessages(
  threadId: string | null | undefined,
  options: { enabled?: boolean } = {}
) {
  return useQuery({
    queryKey: STUDY_QUERY_KEYS.threadMessages(threadId ?? ""),
    queryFn: () => studyApi.listThreadMessages(threadId!),
    enabled: Boolean(threadId) && (options.enabled ?? true),
    staleTime: 1000 * 15,
  });
}

export function useCreateStudyThread() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (data?: StudyThreadCreateRequest) => studyApi.createThread(data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: STUDY_QUERY_KEYS.threads() });
      queryClient.invalidateQueries({ queryKey: ["sessions"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard", "sessions"] });
    },
  });
}

export function useUpdateStudyThread() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ threadId, data }: { threadId: string; data: StudyThreadUpdateRequest }) =>
      studyApi.updateThread(threadId, data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: STUDY_QUERY_KEYS.threads() });
      queryClient.invalidateQueries({ queryKey: ["sessions"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard", "sessions"] });
    },
  });
}

export function useDeleteStudyThread() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (threadId: string) => studyApi.deleteThread(threadId),
    onSuccess: (_data, threadId) => {
      queryClient.removeQueries({ queryKey: STUDY_QUERY_KEYS.threadMessages(threadId) });
      queryClient.invalidateQueries({ queryKey: STUDY_QUERY_KEYS.threads() });
      queryClient.invalidateQueries({ queryKey: ["sessions"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard", "sessions"] });
    },
  });
}
