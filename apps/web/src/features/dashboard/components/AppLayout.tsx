import { Outlet, useNavigate } from "react-router-dom";
import { DashboardTaskbar } from "./DashboardTaskbar";
import { useDashboardSessions } from "../hooks/useDashboardSessions";
import { useWorkspaceStore } from "../stores/useWorkspaceStore";
import { useDashboardStore } from "../stores/useDashboardStore";
import { useReaderStore } from "@/features/reader/stores/useReaderStore";

export function AppLayout() {
  const navigate = useNavigate();
  const { sessions, deleteSession, updateTitle } =
    useDashboardSessions();

  const handleNewSession = () => {
    // BẤT BIẾN 1 (Zero DB Junk): Standby mode without calling POST /api/v1/sessions
    useDashboardStore.getState().setAppMode("chat");
    useWorkspaceStore.getState().initNewStandbyChat();
    useDashboardStore.getState().setActiveSessionId(undefined);
    useDashboardStore.getState().setActiveBbox(null);
    useWorkspaceStore.getState().resetWorkspace();
    useReaderStore.getState().resetReader();
    navigate("/dashboard");
  };

  const handleSelectSession = (id: string) => {
    const session = sessions.find((s) => s.id === id);
    if (session?.target_route) {
      navigate(session.target_route);
    } else if (session?.workspace_type === "writing") {
      navigate(
        session.draft_id
          ? `/writing/${session.draft_id}?thread=${session.id}`
          : `/writing?thread=${session.id}`
      );
    } else if (session?.workspace_type === "graph") {
      navigate(`/graph?folder=${session.folder_id ?? "all"}&thread=${session.id}`);
    } else {
      navigate(`/reading/${id}`);
    }
  };

  return (
    <div className="fixed inset-0 flex h-dvh w-screen overflow-clip bg-canvas dark:bg-[#181715] text-ink dark:text-[#f3f2ef]">
      <DashboardTaskbar
        sessions={sessions}
        onSelectSession={handleSelectSession}
        onNewSession={handleNewSession}
        onRenameSession={(id, title) => updateTitle(id, title)}
        onDeleteSession={deleteSession}
      />
      <main className="flex-1 flex flex-col h-full overflow-clip relative min-w-0">
        <Outlet />
      </main>
    </div>
  );
}
