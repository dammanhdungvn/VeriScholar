import { createBrowserRouter, Navigate, useParams, type RouteObject } from "react-router-dom";
import { LandingPageContainer } from "@/features/landing/components/LandingPageContainer";
import { AuthLayout } from "@/features/auth/components/AuthLayout";
import { LoginForm } from "@/features/auth/components/LoginForm";
import { RegisterForm } from "@/features/auth/components/RegisterForm";
import { AppLayout } from "@/features/dashboard/components/AppLayout";
import { DashboardPage } from "@/features/dashboard/components/DashboardPage";
import { WritingPage } from "@/features/writing/components/WritingPage";
import { ProfilePage } from "@/features/auth/components/ProfilePage";
import { SettingsPage } from "@/features/auth/components/SettingsPage";
import { LibraryPage } from "@/features/library/components/LibraryPage";
import { DiscoveryPage } from "@/features/discovery/components/DiscoveryPage";
import { WikiGraphPage } from "@/features/wiki/components/WikiGraphPage";
import { WikiKnowledgeBasePage } from "@/features/wiki/components/WikiKnowledgeBasePage";
import { ClusterSynthesisWorkspacePage } from "@/features/library/components/ClusterSynthesisWorkspacePage";
import { SessionsManagerPage } from "@/features/sessions/components/SessionsManagerPage";

function LegacySessionRedirect() {
  const { sessionId } = useParams<{ sessionId: string }>();
  return <Navigate to={sessionId ? `/reading/${sessionId}` : "/dashboard"} replace />;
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
        element: <DashboardPage />,
      },
      {
        path: "/reading",
        element: <Navigate to="/dashboard" replace />,
      },
      {
        path: "/reading/:sessionId",
        element: <DashboardPage />,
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
        element: <DiscoveryPage hideTaskbar={true} />,
      },
      {
        path: "/discovery",
        element: <DiscoveryPage hideTaskbar={true} />,
      },
      {
        path: "/sessions",
        element: <SessionsManagerPage />,
      },
      {
        path: "/library",
        element: <LibraryPage />,
      },
      {
        path: "/graph",
        element: <WikiGraphPage />,
      },
      {
        path: "/graph/clusters/:clusterId",
        element: <ClusterSynthesisWorkspacePage />,
      },
      {
        path: "/wiki",
        element: <WikiKnowledgeBasePage />,
      },
      {
        path: "/wiki/:slug",
        element: <WikiKnowledgeBasePage />,
      },
      {
        path: "/wiki-graph",
        element: <Navigate to="/graph" replace />,
      },
      {
        path: "/writing",
        element: <WritingPage />,
      },
      {
        path: "/writing/:draftId",
        element: <WritingPage />,
      },
      {
        path: "/profile",
        element: <ProfilePage />,
      },
      {
        path: "/settings",
        element: <SettingsPage />,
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
