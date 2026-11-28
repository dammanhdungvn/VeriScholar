import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { useShallow } from "zustand/react/shallow";
import { WritingWorkspace } from "./WritingWorkspace";
import { PaperProjectsShelf } from "./PaperProjectsShelf";
import { useWritingStore } from "../stores/useWritingStore";
import { draftsApi } from "../api/draftsApi";
import { Loader2 } from "lucide-react";

import { useDashboardSessions } from "@/features/dashboard/hooks/useDashboardSessions";

export function WritingPage() {
  const { draftId } = useParams<{ draftId?: string }>();
  const { setDraft, activeDraftId } = useWritingStore(
    useShallow((s) => ({
      setDraft: s.setDraft,
      activeDraftId: s.activeDraftId,
    }))
  );
  const { sessions } = useDashboardSessions();
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;

    async function initDraft() {
      try {
        setLoading(true);
        if (draftId) {
          const draft = await draftsApi.getDraft(draftId);
          if (active) {
            setDraft(draft);
          }
        }
      } catch (err) {
        console.error("Failed to initialize draft:", err);
      } finally {
        if (active) {
          setLoading(false);
        }
      }
    }

    if (draftId) {
      initDraft();
    } else {
      setLoading(false);
    }

    return () => {
      active = false;
    };
  }, [draftId, setDraft]);

  if (!draftId) {
    return <PaperProjectsShelf />;
  }

  if (loading && !activeDraftId) {
    return (
      <div className="flex-1 flex flex-col items-center justify-center h-full w-full bg-canvas dark:bg-[#181715] text-ink dark:text-zinc-200">
        <Loader2 className="w-8 h-8 animate-spin text-coral-500 mb-2" />
        <p className="text-xs font-sans text-muted">Loading paper draft...</p>
      </div>
    );
  }

  return <WritingWorkspace sessions={sessions} />;
}
