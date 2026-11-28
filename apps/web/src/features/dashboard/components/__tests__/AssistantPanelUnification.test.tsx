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

  it("does not render bottom-right VerticalEdgeDock or legacy corner FAB when assistant is closed", () => {
    renderWithClient(<DashboardWorkspace initialAssistantOpen={false} />);

    expect(screen.queryByTestId("vertical-edge-dock")).toBeNull();
    expect(screen.queryByTestId("edge-dock-info-btn")).toBeNull();
    expect(screen.queryByTestId("edge-dock-notes-btn")).toBeNull();
    expect(screen.queryByTestId("edge-dock-assistant-btn")).toBeNull();
    expect(screen.queryByTestId("floating-assistant-fab")).toBeNull();
    expect(screen.getByTestId("paper-reader-container")).toHaveStyle({ width: "100%" });
  });

  it("renders Assistant in sticky header and removes duplicate scroll badge", () => {
    renderWithClient(<DashboardWorkspace initialAssistantOpen={true} />);
    const header = screen.getByTestId("assistant-header");
    expect(header).toHaveTextContent("Assistant");
    expect(screen.queryByTestId("chat-scroll-header-badge")).toBeNull();
  });
});
