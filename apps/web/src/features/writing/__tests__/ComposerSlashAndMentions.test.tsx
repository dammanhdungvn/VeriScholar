import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { WritingAssistantPane } from "../components/WritingAssistantPane";
import { draftsApi } from "../api/draftsApi";
import { useWritingStore } from "../stores/useWritingStore";
import { useDashboardStore } from "@/features/dashboard/stores/useDashboardStore";

vi.mock("../api/draftsApi", () => ({
  draftsApi: {
    undoDraft: vi.fn(),
    getPreviewPdfBlob: vi.fn(),
    streamDraftChat: vi.fn(),
    streamCoauthorChat: vi.fn(),
    listDraftThreads: vi.fn(),
    createDraftThread: vi.fn(),
    listThreadMessages: vi.fn(),
    saveWorkspaceFileContent: vi.fn(),
    updateDraft: vi.fn(),
    renameDraftThread: vi.fn(),
    listWorkspaceSkills: vi.fn(),
  },
}));

describe("ComposerSlashAndMentions", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
    useWritingStore.getState().reset();
    useWritingStore.setState({
      activeDraftId: "draft-slash-123",
      workspaceFiles: [
        {
          path: "chapters",
          name: "chapters",
          type: "directory",
          children: [
            {
              path: "chapters/ch1.tex",
              name: "ch1.tex",
              type: "file",
            },
          ],
        },
        {
          path: "main.tex",
          name: "main.tex",
          type: "file",
        },
        {
          path: "references.bib",
          name: "references.bib",
          type: "file",
        },
      ],
    });
    useDashboardStore.setState({
      selectedModel: "gpt-6-luna",
      reasoningEffort: "medium",
    });

    vi.mocked(draftsApi.listDraftThreads).mockResolvedValue([]);
    vi.mocked(draftsApi.listThreadMessages).mockResolvedValue([]);
    vi.mocked(draftsApi.listWorkspaceSkills).mockResolvedValue([
      {
        name: "brainstorming",
        command: "/brainstorming",
        description: "Explore ideas, angles, and counterarguments before writing",
        category: "workflow",
      },
      {
        name: "writing-plans",
        command: "/writing-plans",
        description: "Structure research sections, milestones, and proofs step-by-step",
        category: "workflow",
      },
      {
        name: "systematic-debugging",
        command: "/systematic-debugging",
        description: "Diagnose LaTeX compilation errors, broken refs, and bad macros",
        category: "workflow",
      },
      {
        name: "verification",
        command: "/verification",
        description: "Verify claims, theorem consistency, equations, and tables",
        category: "workflow",
      },
      {
        name: "review",
        command: "/review",
        description: "Perform peer-review pass for clarity, rigor, and scholarly style",
        category: "workflow",
      },
      {
        name: "create-skill",
        command: "/create-skill",
        description: "Author a new workspace skill in .agents/skills/ for your paper",
        category: "workflow",
      },
    ]);
  });

  it("1. typing / opens composer-command-menu listing skills, and ArrowDown + Enter activates active-skill-chip without sending premature prompt", async () => {
    render(<WritingAssistantPane />);

    await waitFor(() => {
      expect(draftsApi.listWorkspaceSkills).toHaveBeenCalledWith("draft-slash-123");
    });

    const textarea = screen.getByRole("textbox") as HTMLTextAreaElement;

    // Type "/" to trigger skills menu
    fireEvent.change(textarea, { target: { value: "/" } });

    const menu = await screen.findByTestId("composer-command-menu");
    expect(menu).toBeInTheDocument();

    // Verify all 6 skills are listed
    expect(screen.getByText("/brainstorming")).toBeInTheDocument();
    expect(screen.getByText("/writing-plans")).toBeInTheDocument();
    expect(screen.getByText("/systematic-debugging")).toBeInTheDocument();
    expect(screen.getByText("/verification")).toBeInTheDocument();
    expect(screen.getByText("/review")).toBeInTheDocument();
    expect(screen.getByText("/create-skill")).toBeInTheDocument();

    // Press ArrowDown to highlight /brainstorming, then Enter to activate
    fireEvent.keyDown(textarea, { key: "ArrowDown" });
    fireEvent.keyDown(textarea, { key: "Enter" });

    // Menu should be closed
    expect(screen.queryByTestId("composer-command-menu")).not.toBeInTheDocument();

    // active-skill-chip should be activated
    const skillChip = await screen.findByTestId("active-skill-chip");
    expect(skillChip).toBeInTheDocument();
    expect(skillChip).toHaveTextContent(/brainstorming/i);

    // Premature send MUST NOT have occurred
    expect(draftsApi.streamCoauthorChat).not.toHaveBeenCalled();
    expect(draftsApi.streamDraftChat).not.toHaveBeenCalled();
  });

  it("2. typing @ after space opens mention menu listing folders (chapters/) first; selecting chapters/ adds mention pill; typing test@example.com does NOT trigger menu", async () => {
    render(<WritingAssistantPane />);

    const textarea = screen.getByRole("textbox") as HTMLTextAreaElement;

    // Typing @ after space opens menu
    fireEvent.change(textarea, { target: { value: "Review @" } });

    const menu = await screen.findByTestId("composer-command-menu");
    expect(menu).toBeInTheDocument();

    // Folders (chapters/) must be listed
    const chapterItem = screen.getByText("chapters/");
    expect(chapterItem).toBeInTheDocument();

    // Selecting chapters/ adds mention
    fireEvent.click(chapterItem);

    // Menu should close
    expect(screen.queryByTestId("composer-command-menu")).not.toBeInTheDocument();

    // Mention pill or token should be present
    expect(await screen.findByTestId("mention-pill-chapters/")).toBeInTheDocument();

    // Typing an email address like test@example.com does NOT trigger menu
    fireEvent.change(textarea, { target: { value: "Contact test@example.com" } });
    expect(screen.queryByTestId("composer-command-menu")).not.toBeInTheDocument();
  });

  it("3. submitting 'Review @chapters/ch1.tex' or manual '/brainstorming Outline intro' sends active_skill and mentions cleanly in streamCoauthorChat, and clicking × removes skill/mention pills", async () => {
    render(<WritingAssistantPane />);

    const textarea = screen.getByRole("textbox") as HTMLTextAreaElement;

    // --- Submitting "Review @chapters/ch1.tex" sends mentions: ["chapters/ch1.tex"] ---
    fireEvent.change(textarea, { target: { value: "Review @chapters/ch1.tex" } });
    const sendBtn = screen.getByRole("button", { name: /Send prompt|Gửi yêu cầu/i });
    fireEvent.click(sendBtn);

    await waitFor(() => {
      expect(draftsApi.streamCoauthorChat).toHaveBeenCalledWith(
        "draft-slash-123",
        expect.stringContaining("Review @chapters/ch1.tex"),
        expect.objectContaining({
          mentions: ["chapters/ch1.tex"],
        })
      );
    });

    vi.clearAllMocks();

    // --- Manual "/brainstorming Outline intro" sends active_skill: "brainstorming" ---
    fireEvent.change(textarea, { target: { value: "/brainstorming Outline intro" } });
    fireEvent.click(sendBtn);

    await waitFor(() => {
      expect(draftsApi.streamCoauthorChat).toHaveBeenCalledWith(
        "draft-slash-123",
        expect.stringContaining("Outline intro"),
        expect.objectContaining({
          active_skill: "brainstorming",
        })
      );
    });

    vi.clearAllMocks();

    // --- Test clicking × removes skill chip ---
    // Trigger / menu and select brainstorming
    fireEvent.change(textarea, { target: { value: "/" } });
    await screen.findByTestId("composer-command-menu");
    fireEvent.keyDown(textarea, { key: "ArrowDown" });
    fireEvent.keyDown(textarea, { key: "Enter" });

    const skillChip = await screen.findByTestId("active-skill-chip");
    expect(skillChip).toBeInTheDocument();

    const removeSkillBtn = screen.getByTestId("remove-skill-chip");
    fireEvent.click(removeSkillBtn);
    expect(screen.queryByTestId("active-skill-chip")).not.toBeInTheDocument();

    // --- Test clicking × removes mention pill ---
    fireEvent.change(textarea, { target: { value: "@" } });
    await screen.findByTestId("composer-command-menu");
    fireEvent.click(screen.getByText("chapters/"));

    const mentionPill = await screen.findByTestId("mention-pill-chapters/");
    expect(mentionPill).toBeInTheDocument();

    const removeMentionBtn = screen.getByTestId("remove-mention-chapters/");
    fireEvent.click(removeMentionBtn);
    expect(screen.queryByTestId("mention-pill-chapters/")).not.toBeInTheDocument();
  });

  it("4. dragging/adding a file via Explorer onDrop / Add to Chat populates mention pill and sends in mentions on submit", async () => {
    render(<WritingAssistantPane />);

    const dropZone = screen.getByTestId("writing-assistant-pane-root");
    fireEvent.drop(dropZone, {
      dataTransfer: {
        types: ["application/x-verischolar-path"],
        getData: (type: string) => {
          if (type === "application/x-verischolar-path") {
            return JSON.stringify({ path: "chapters/ch1.tex", isDir: false });
          }
          return "";
        },
      },
    });

    // Mention pill must be rendered
    const mentionPill = await screen.findByTestId("mention-pill-chapters/ch1.tex");
    expect(mentionPill).toBeInTheDocument();

    const textarea = screen.getByRole("textbox") as HTMLTextAreaElement;
    fireEvent.change(textarea, { target: { value: "Please summarize this chapter." } });

    const sendBtn = screen.getByRole("button", { name: /Send prompt|Gửi yêu cầu/i });
    fireEvent.click(sendBtn);

    await waitFor(() => {
      expect(draftsApi.streamCoauthorChat).toHaveBeenCalledWith(
        "draft-slash-123",
        expect.stringContaining("Please summarize this chapter"),
        expect.objectContaining({
          mentions: expect.arrayContaining(["chapters/ch1.tex"]),
        })
      );
    });
  });

  it("5. skill.command span has shrink-0 font-mono text-xs and description has truncate min-w-0 flex-1 hidden sm:block", async () => {
    render(<WritingAssistantPane />);

    const textarea = screen.getByRole("textbox") as HTMLTextAreaElement;
    fireEvent.change(textarea, { target: { value: "/" } });

    await screen.findByTestId("composer-command-menu");

    const cmdItem = screen.getByTestId("command-item-brainstorming");
    const cmdSpan = cmdItem.querySelector("span.font-semibold");
    expect(cmdSpan?.className).toContain("shrink-0");
    expect(cmdSpan?.className).toContain("font-mono");
    expect(cmdSpan?.className).toContain("text-xs");

    const descSpan = cmdItem.querySelector("span.text-\\[11px\\]");
    expect(descSpan?.className).toContain("min-w-0");
    expect(descSpan?.className).toContain("flex-1");
    expect(descSpan?.className).toContain("sm:block");
    expect(descSpan?.className).not.toContain("sm:inline");
  });

  it("6. typing @ -> dismissing with Escape -> typing @ again at index 0 opens mention menu even if selectionStart was initially 0 before focus", async () => {
    render(<WritingAssistantPane />);

    const textarea = screen.getByRole("textbox") as HTMLTextAreaElement;

    // First time typing @
    fireEvent.change(textarea, { target: { value: "@" } });
    expect(await screen.findByTestId("composer-command-menu")).toBeInTheDocument();

    // Dismiss with Escape
    fireEvent.keyDown(textarea, { key: "Escape" });
    expect(screen.queryByTestId("composer-command-menu")).not.toBeInTheDocument();

    // Clear input
    fireEvent.change(textarea, { target: { value: "" } });

    // Type @ again (with unfocused programmatic change where selectionStart is 0)
    fireEvent.change(textarea, { target: { value: "@" } });
    expect(await screen.findByTestId("composer-command-menu")).toBeInTheDocument();
  });
});
