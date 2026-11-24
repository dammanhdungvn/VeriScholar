import { render, screen } from "@testing-library/react";
import { describe, it, expect } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { DashboardWorkspace } from "../DashboardWorkspace";

function renderWithClient(ui: React.ReactElement) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
    },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>{ui}</MemoryRouter>
    </QueryClientProvider>
  );
}

describe("Assistant Panel Header and Floating Bubble Unification", () => {
  it("does not render New Chat, Settings, Dark/light or Zen Chat in Assistant header", () => {
    renderWithClient(<DashboardWorkspace initialAssistantOpen={true} />);

    // Bỏ New Chat, Bỏ Setting, Bỏ Darklight, Bỏ Zen Chat, Bỏ chữ Assistant
    expect(screen.queryByTestId("new-chat-btn")).toBeNull();
    expect(screen.queryByText("New Chat")).toBeNull();
    expect(screen.queryByLabelText("Cài đặt phiên nghiên cứu")).toBeNull();
    expect(screen.queryByTestId("zen-chat-btn")).toBeNull();
    expect(screen.queryByTestId("workspace-tools-menu-btn")).toBeNull();
  });

  it("displays dynamic Assistant title instead of Socratic Copilot", () => {
    renderWithClient(<DashboardWorkspace initialAssistantOpen={true} />);

    const header = screen.getByTestId("assistant-header");
    expect(header).toHaveTextContent("Assistant");
    expect(screen.queryByText(/Socratic Copilot/i)).toBeNull();
  });

  it("renders bottom-right 3-circle VerticalEdgeDock instead of legacy single corner FAB", () => {
    renderWithClient(<DashboardWorkspace initialAssistantOpen={false} />);

    const dock = screen.getByTestId("vertical-edge-dock");
    expect(dock).toBeDefined();
    expect(dock.className).toContain("fixed");
    expect(dock.className).toContain("bottom-5");
    expect(dock.className).toContain("right-5");
    expect(screen.getByTestId("edge-dock-info-btn")).toBeDefined();
    expect(screen.getByTestId("edge-dock-notes-btn")).toBeDefined();
    expect(screen.getByTestId("edge-dock-assistant-btn")).toBeDefined();
    expect(screen.queryByTestId("floating-assistant-fab")).toBeNull();
  });

  it("renders Assistant in sticky header and removes duplicate scroll badge", () => {
    renderWithClient(<DashboardWorkspace initialAssistantOpen={true} />);
    const header = screen.getByTestId("assistant-header");
    expect(header).toHaveTextContent("Assistant");
    expect(screen.queryByTestId("chat-scroll-header-badge")).toBeNull();
  });
});
