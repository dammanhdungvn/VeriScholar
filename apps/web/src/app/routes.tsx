import { lazy, Suspense, type ReactNode } from "react";
import {
  createBrowserRouter,
  Navigate,
  useLocation,
  useParams,
  type RouteObject,
} from "react-router-dom";
import { Loader2 } from "lucide-react";
import { LandingPageContainer } from "@/features/landing/components/LandingPageContainer";
import { AuthLayout } from "@/features/auth/components/AuthLayout";
import { LoginForm } from "@/features/auth/components/LoginForm";
import { RegisterForm } from "@/features/auth/components/RegisterForm";
import { AppLayout } from "@/features/dashboard/components/AppLayout";

const DashboardPage = lazy(() =>
  import("@/features/dashboard/components/DashboardPage").then((m) => ({
    default: m.DashboardPage,
  }))
);
const WritingPage = lazy(() =>
  import("@/features/writing/components/WritingPage").then((m) => ({
    default: m.WritingPage,
  }))
);
const ProfilePage = lazy(() =>
  import("@/features/auth/components/ProfilePage").then((m) => ({
    default: m.ProfilePage,
  }))
);
const SettingsPage = lazy(() =>
  import("@/features/auth/components/SettingsPage").then((m) => ({
    default: m.SettingsPage,
  }))
);
const LibraryPage = lazy(() =>
  import("@/features/library/components/LibraryPage").then((m) => ({
    default: m.LibraryPage,
  }))
);
const DiscoveryPage = lazy(() =>
  import("@/features/discovery/components/DiscoveryPage").then((m) => ({
    default: m.DiscoveryPage,
  }))
);
const KnowledgeGraphPage = lazy(() =>
  import("@/features/graph/components/KnowledgeGraphPage").then((m) => ({
    default: m.KnowledgeGraphPage,
  }))
);
const SessionsManagerPage = lazy(() =>
  import("@/features/sessions/components/SessionsManagerPage").then((m) => ({
    default: m.SessionsManagerPage,
  }))
);
const NotesHubPage = lazy(() =>
  import("@/features/notes/components/NotesHubPage").then((m) => ({
    default: m.NotesHubPage,
  }))
);

function RouteLoadingFallback() {
  return (
    <div
      role="status"
      aria-label="Loading workspace"
      className="flex-1 flex flex-col items-center justify-center h-full min-h-[240px] w-full bg-canvas dark:bg-[#181715] text-ink dark:text-zinc-200"
    >
      <Loader2 className="w-7 h-7 animate-spin text-coral-500" />
    </div>
  );
}

function withRouteSuspense(node: ReactNode) {
  return <Suspense fallback={<RouteLoadingFallback />}>{node}</Suspense>;
}

function LegacySessionRedirect() {
  const { sessionId } = useParams<{ sessionId: string }>();
  return <Navigate to={sessionId ? `/reading/${sessionId}` : "/dashboard"} replace />;
}

function ReadingQueryRedirect() {
  const { search } = useLocation();
  return <Navigate to={`/dashboard${search}`} replace />;
}

export const appRoutes: RouteObject[] = [
  {
    path: "/",
    element: <LandingPageContainer />,
  },
  // Main Application with Persistent Taskbar Layout
  {
    element: <AppLayout />,
    children: [
      {
        path: "/dashboard",
        element: withRouteSuspense(<DashboardPage />),
      },
      {
        path: "/reading",
        element: <ReadingQueryRedirect />,
      },
      {
        path: "/reading/:sessionId",
        element: withRouteSuspense(<DashboardPage />),
      },
      {
        path: "/dashboard/:sessionId",
        element: <LegacySessionRedirect />,
      },
      {
        path: "/research",
        element: <Navigate to="/dashboard" replace />,
      },
      {
        path: "/research/:sessionId",
        element: <LegacySessionRedirect />,
      },
      {
        path: "/search",
        element: withRouteSuspense(<DiscoveryPage hideTaskbar={true} />),
      },
      {
        path: "/discovery",
        element: withRouteSuspense(<DiscoveryPage hideTaskbar={true} />),
      },
      {
        path: "/sessions",
        element: withRouteSuspense(<SessionsManagerPage />),
      },
      {
        path: "/library",
        element: withRouteSuspense(<LibraryPage />),
      },
      {
        path: "/notes",
        element: withRouteSuspense(<NotesHubPage />),
      },
      {
        path: "/graph",
        element: withRouteSuspense(<KnowledgeGraphPage />),
      },
      {
        path: "/wiki-graph",
        element: <Navigate to="/graph" replace />,
      },
      {
        path: "/writing",
        element: withRouteSuspense(<WritingPage />),
      },
      {
        path: "/writing/:draftId",
        element: withRouteSuspense(<WritingPage />),
      },
      {
        path: "/profile",
        element: withRouteSuspense(<ProfilePage />),
      },
      {
        path: "/settings",
        element: withRouteSuspense(<SettingsPage />),
      },
    ],
  },

  // Authentication Flows
  {
    element: <AuthLayout />,
    children: [
      {
        path: "/login",
        element: <LoginForm />,
      },
      {
        path: "/register",
        element: <RegisterForm />,
      },
    ],
  },
  {
    path: "*",
    element: <LandingPageContainer />,
  },
];

export const router = createBrowserRouter(appRoutes);
