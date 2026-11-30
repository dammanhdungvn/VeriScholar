import { Outlet, useNavigate } from "react-router-dom";
import { DashboardTaskbar } from "./DashboardTaskbar";
import { useWorkspaceStore } from "../stores/useWorkspaceStore";
import { useDashboardStore } from "../stores/useDashboardStore";
import { useReaderStore } from "@/features/reader/stores/useReaderStore";

export function AppLayout() {
  const navigate = useNavigate();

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

  return (
    <div className="fixed inset-0 flex h-dvh w-screen overflow-clip bg-canvas dark:bg-[#181715] text-ink dark:text-[#f3f2ef]">
      <DashboardTaskbar onNewSession={handleNewSession} />
      <main className="flex-1 flex flex-col h-full overflow-clip relative min-w-0">
        <Outlet />
      </main>
    </div>
  );
}
