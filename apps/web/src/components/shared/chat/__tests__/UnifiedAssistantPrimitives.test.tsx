import { useState } from "react";
import { render, screen, fireEvent } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import {
  UnifiedAssistantEmptyState,
  DEFAULT_ASSISTANT_PROMPTS,
} from "../UnifiedAssistantEmptyState";
import {
  UnifiedAssistantMessageList,
  type UnifiedChatMessage,
} from "../UnifiedAssistantMessageList";
import { UnifiedAssistantComposer } from "../UnifiedAssistantComposer";
import {
  WorkspaceThreadSwitcher,
  type WorkspaceThread,
} from "../WorkspaceThreadSwitcher";

describe("UnifiedAssistantEmptyState", () => {
  it("renders sparkle badge, title, subtitle, and default 2x2 hint chips", () => {
    const onSelectPrompt = vi.fn();
    render(<UnifiedAssistantEmptyState onSelectPrompt={onSelectPrompt} />);

    expect(screen.getByTestId("chat-empty-state")).toBeInTheDocument();
    expect(screen.getByText("Socratic Assistant sẵn sàng đối thoại")).toBeInTheDocument();
    expect(
      screen.getByText("Đặt câu hỏi nghiên cứu hoặc chọn gợi ý để đối thoại phản biện.")
    ).toBeInTheDocument();

    // 4 hint chips (2x2 grid)
    for (let i = 0; i < 4; i++) {
      const chip = screen.getByTestId(`empty-hint-chip-${i}`);
      expect(chip).toBeInTheDocument();
      expect(chip).toHaveTextContent(DEFAULT_ASSISTANT_PROMPTS[i].label);
    }
  });

  it("triggers onSelectPrompt with full prompt text when a chip is clicked", () => {
    const onSelectPrompt = vi.fn();
    render(<UnifiedAssistantEmptyState onSelectPrompt={onSelectPrompt} />);

    const firstChip = screen.getByTestId("empty-hint-chip-0");
    fireEvent.click(firstChip);

    expect(onSelectPrompt).toHaveBeenCalledTimes(1);
    expect(onSelectPrompt).toHaveBeenCalledWith(DEFAULT_ASSISTANT_PROMPTS[0].prompt);
  });

  it("supports custom title, subtitle, and custom prompts", () => {
    const onSelect = vi.fn();
    const customPrompts = [
      { label: "Graph Analysis", prompt: "Phân tích đồ thị trích dẫn của bài báo." },
      { label: "Formula Check", prompt: "Kiểm tra công thức toán học." },
    ];

    render(
      <UnifiedAssistantEmptyState
        title="Trợ lý Viết Khoa Học"
        subtitle="Soạn thảo và phản biện LaTeX."
        prompts={customPrompts}
        onSelectPrompt={onSelect}
      />
    );

    expect(screen.getByText("Trợ lý Viết Khoa Học")).toBeInTheDocument();
    expect(screen.getByText("Soạn thảo và phản biện LaTeX.")).toBeInTheDocument();
    expect(screen.getByTestId("empty-hint-chip-0")).toHaveTextContent("Graph Analysis");
    expect(screen.getByTestId("empty-hint-chip-1")).toHaveTextContent("Formula Check");

    fireEvent.click(screen.getByTestId("empty-hint-chip-1"));
    expect(onSelect).toHaveBeenCalledWith("Kiểm tra công thức toán học.");
  });
});

describe("UnifiedAssistantMessageList", () => {
  beforeEach(() => {
    Object.assign(navigator, {
      clipboard: {
        writeText: vi.fn().mockResolvedValue(undefined),
      },
    });
  });

  it("renders empty state when messages array is empty", () => {
    const onSelectPrompt = vi.fn();
    render(
      <UnifiedAssistantMessageList
        messages={[]}
        emptyStateProps={{ onSelectPrompt }}
      />
    );

    expect(screen.getByTestId("chat-empty-state")).toBeInTheDocument();
  });

  it("renders user bubble with calm surface and never loud orange bg-[#c15f3e]", () => {
    const messages: UnifiedChatMessage[] = [
      {
        id: "msg-user-1",
        role: "user",
        content: "Hãy phân tích phương pháp Transformer.",
      },
    ];

    render(<UnifiedAssistantMessageList messages={messages} />);

    const userBubble = screen.getByTestId("user-bubble-msg-user-1");
    expect(userBubble).toBeInTheDocument();
    expect(userBubble).toHaveTextContent("Hãy phân tích phương pháp Transformer.");
    expect(userBubble).toHaveTextContent("Học giả");

    // Calm editorial surface assertions
    expect(userBubble.className).toContain("bg-white");
    expect(userBubble.className).toContain("dark:bg-[#252320]");
    expect(userBubble.className).toContain("border-[#e8e4dc]");
    // Must NOT use legacy loud orange background
    expect(userBubble.className).not.toContain("bg-[#c15f3e]");
  });

  it("renders assistant message via AcademicMarkdownRenderer with math and code formatting", () => {
    const messages: UnifiedChatMessage[] = [
      {
        id: "msg-asst-1",
        role: "assistant",
        content:
          "Công thức năng lượng $E=mc^2$ và khối lượng.\n\n```python\nprint('hello')\n```",
      },
    ];

    render(
      <UnifiedAssistantMessageList
        messages={messages}
        assistantName="Socratic AI"
      />
    );

    // Assistant header
    expect(screen.getByText("Socratic AI")).toBeInTheDocument();

    // Formatted KaTeX element
    const katexEl = document.querySelector(".katex");
    expect(katexEl).not.toBeNull();

    // Code block inside pre tag (never flat pre-wrap string)
    const preEl = document.querySelector("pre code");
    expect(preEl).not.toBeNull();
    expect(preEl?.textContent).toContain("print('hello')");
  });

  it("renders collapsible Suy luận reasoning accordion with thought tokens", () => {
    const messages: UnifiedChatMessage[] = [
      {
        id: "msg-asst-2",
        role: "assistant",
        content: "Đây là câu trả lời cuối cùng.",
        thought: "Bước 1: Kiểm tra cấu trúc phân rã ma trận Attention.",
        thought_duration_seconds: 4,
      },
    ];

    render(<UnifiedAssistantMessageList messages={messages} />);

    const accordion = screen.getByTestId("reasoning-accordion");
    expect(accordion).toBeInTheDocument();

    // In collapsed finished state, displays single-line pill "Thought for 4s"
    const toggle = screen.getByRole("button", { name: /Thought for 4s/i });
    expect(toggle).toBeInTheDocument();
    expect(toggle).toHaveAttribute("aria-expanded", "false");

    // Click to expand reasoning monologue
    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(accordion).toHaveTextContent(
      "Bước 1: Kiểm tra cấu trúc phân rã ma trận Attention."
    );
  });

  it("renders ReAct tool call badges when toolCalls are present without timelineEvents", () => {
    const messages: UnifiedChatMessage[] = [
      {
        id: "msg-asst-3",
        role: "assistant",
        content: "Đã tìm thấy bài báo.",
        toolCalls: [
          { name: "search_arxiv", status: "done" },
          { name: "highlight_graph_nodes", status: "done" },
        ],
      },
    ];

    render(<UnifiedAssistantMessageList messages={messages} />);

    const toolContainer = screen.getByTestId("react-tool-calls");
    expect(toolContainer).toBeInTheDocument();
    const pills = screen.getAllByTestId("react-tool-pill");
    expect(pills).toHaveLength(2);
    expect(pills[0]).toHaveTextContent("search_arxiv");
    expect(pills[1]).toHaveTextContent("highlight_graph_nodes");
  });

  it("suppresses redundant react-tool-calls pills when timelineEvents or timeline_events are present", () => {
    const messages: UnifiedChatMessage[] = [
      {
        id: "msg-asst-3b",
        role: "assistant",
        content: "Đã cập nhật bài báo.",
        timelineEvents: [
          {
            id: "tl-1",
            group: "explore",
            kind: "read",
            title: "Read main.tex",
            status: "done",
          },
        ],
        toolCalls: [{ name: "read_file", status: "done" }],
      },
    ];

    const { container } = render(<UnifiedAssistantMessageList messages={messages} />);
    expect(screen.getByTestId("reasoning-accordion")).toBeInTheDocument();
    expect(screen.queryByTestId("react-tool-calls")).toBeNull();
    expect(screen.queryByTestId("react-tool-pill")).toBeNull();

    const scrollContainer = container.firstElementChild as HTMLElement;
    expect(scrollContainer.className).toContain("overflow-y-auto");
    expect(scrollContainer.className).toContain("pb-4");
  });

  it("renders extra slot via renderMessageExtras callback", () => {
    const messages: UnifiedChatMessage[] = [
      {
        id: "msg-asst-4",
        role: "assistant",
        content: "Đã trích xuất cấu trúc.",
      },
    ];

    render(
      <UnifiedAssistantMessageList
        messages={messages}
        renderMessageExtras={(msg) => (
          <div data-testid={`extras-${msg.id}`}>Custom Action Button</div>
        )}
      />
    );

    expect(screen.getByTestId("extras-msg-asst-4")).toHaveTextContent(
      "Custom Action Button"
    );
  });

  it("renders copy button and copies content to clipboard", async () => {
    const messages: UnifiedChatMessage[] = [
      {
        id: "msg-asst-5",
        role: "assistant",
        content: "Nội dung cần sao chép.",
      },
    ];

    const onCopyMessage = vi.fn();
    render(
      <UnifiedAssistantMessageList
        messages={messages}
        onCopyMessage={onCopyMessage}
      />
    );

    const copyBtn = screen.getByTestId("copy-msg-btn-msg-asst-5");
    expect(copyBtn).toBeInTheDocument();
    fireEvent.click(copyBtn);

    expect(navigator.clipboard.writeText).toHaveBeenCalledWith(
      "Nội dung cần sao chép."
    );
    expect(onCopyMessage).toHaveBeenCalledWith(
      "Nội dung cần sao chép.",
      "msg-asst-5"
    );
  });

  it("handles clipboard.writeText rejection gracefully in restricted contexts", async () => {
    Object.assign(navigator, {
      clipboard: {
        writeText: vi.fn().mockRejectedValue(new Error("Permission denied")),
      },
    });

    const messages: UnifiedChatMessage[] = [
      {
        id: "msg-asst-copy-fail",
        role: "assistant",
        content: "Nội dung cần sao chép khi cấm quyền.",
      },
    ];

    const onCopyMessage = vi.fn();
    render(
      <UnifiedAssistantMessageList
        messages={messages}
        onCopyMessage={onCopyMessage}
      />
    );

    const copyBtn = screen.getByTestId("copy-msg-btn-msg-asst-copy-fail");
    expect(() => fireEvent.click(copyBtn)).not.toThrow();
    expect(navigator.clipboard.writeText).toHaveBeenCalledWith(
      "Nội dung cần sao chép khi cấm quyền."
    );
  });

  it("supports wikilink click handling via onWikilinkClick callback", () => {
    const onWikilinkClick = vi.fn();
    const messages: UnifiedChatMessage[] = [
      {
        id: "msg-asst-6",
        role: "assistant",
        content: "Tìm hiểu thêm tại liên kết [[transformer-model]].",
      },
    ];

    render(
      <UnifiedAssistantMessageList
        messages={messages}
        onWikilinkClick={onWikilinkClick}
      />
    );

    const wikilinkBtn = screen.getByTestId("wikilink-pill");
    expect(wikilinkBtn).toBeInTheDocument();
    expect(wikilinkBtn).toHaveTextContent("transformer-model");

    fireEvent.click(wikilinkBtn);
    expect(onWikilinkClick).toHaveBeenCalledWith("transformer-model");
  });
});

describe("UnifiedAssistantComposer", () => {
  it("renders textarea, typing input, and bottom controls group", () => {
    const onChange = vi.fn();
    const onSend = vi.fn();

    render(
      <UnifiedAssistantComposer
        value="Hello AI"
        onChange={onChange}
        onSend={onSend}
        placeholder="Nhập câu hỏi..."
      />
    );

    const textarea = screen.getByPlaceholderText("Nhập câu hỏi...");
    expect(textarea).toBeInTheDocument();
    expect(textarea).toHaveValue("Hello AI");

    fireEvent.change(textarea, { target: { value: "Prompt mới" } });
    expect(onChange).toHaveBeenCalledWith("Prompt mới");
  });

  it("places model-selector-btn with model-selector-label in bottom-right group", () => {
    render(
      <UnifiedAssistantComposer
        value=""
        onChange={vi.fn()}
        onSend={vi.fn()}
        showModelSelector={true}
      />
    );

    const modelBtn = screen.getByTestId("model-selector-btn");
    expect(modelBtn).toBeInTheDocument();

    const modelLabel = screen.getByTestId("model-selector-label");
    expect(modelLabel).toBeInTheDocument();
    expect(modelLabel.textContent?.length).toBeGreaterThan(0);
  });

  it("defaults popovers to align='right' so model and reasoning popovers open inward (right-0)", () => {
    render(
      <UnifiedAssistantComposer
        value=""
        onChange={vi.fn()}
        onSend={vi.fn()}
        showModelSelector={true}
        showReasoning={true}
      />
    );

    // Open model selector popover
    const modelBtn = screen.getByTestId("model-selector-btn");
    fireEvent.click(modelBtn);

    const modelPopover = screen.getByTestId("model-selector-popover");
    expect(modelPopover).toBeInTheDocument();
    // Inward alignment over right side
    expect(modelPopover.className).toContain("right-0");
    expect(modelPopover.className).not.toContain("left-0");

    // Open reasoning popover
    const reasoningBtn = screen.getByTestId("toggle-reasoning-btn");
    fireEvent.click(reasoningBtn);

    const reasoningPopover = screen.getByTestId("reasoning-popover");
    expect(reasoningPopover).toBeInTheDocument();
    expect(reasoningPopover.className).toContain("right-0");
  });

  it("supports sendAriaLabel and sendTitle props on send button", () => {
    const onSend = vi.fn();
    render(
      <UnifiedAssistantComposer
        value="Valid prompt"
        onChange={vi.fn()}
        onSend={onSend}
        sendAriaLabel="Gửi prompt"
        sendTitle="Gửi prompt"
      />
    );

    const sendBtn = screen.getByRole("button", { name: "Gửi prompt" });
    expect(sendBtn).toBeInTheDocument();
    expect(sendBtn).toHaveAttribute("title", "Gửi prompt");

    fireEvent.click(sendBtn);
    expect(onSend).toHaveBeenCalledWith("Valid prompt");
  });

  it("triggers onSend on Enter keypress without Shift", () => {
    const onSend = vi.fn();
    render(
      <UnifiedAssistantComposer
        value="Direct enter query"
        onChange={vi.fn()}
        onSend={onSend}
      />
    );

    const textarea = screen.getByRole("textbox");
    fireEvent.keyDown(textarea, { key: "Enter", shiftKey: false });
    expect(onSend).toHaveBeenCalledWith("Direct enter query");
  });

  it("does not trigger onSend on Shift+Enter keypress", () => {
    const onSend = vi.fn();
    render(
      <UnifiedAssistantComposer
        value="Direct enter query"
        onChange={vi.fn()}
        onSend={onSend}
      />
    );

    const textarea = screen.getByRole("textbox");
    fireEvent.keyDown(textarea, { key: "Enter", shiftKey: true });
    expect(onSend).not.toHaveBeenCalled();
  });

  it("renders controlled selectedModel and updates model selection cleanly", () => {
    const onSelectModel = vi.fn();
    render(
      <UnifiedAssistantComposer
        value=""
        onChange={vi.fn()}
        onSend={vi.fn()}
        selectedModel="gpt-6.1-terra"
        onSelectModel={onSelectModel}
        showModelSelector={true}
      />
    );

    const modelLabel = screen.getByTestId("model-selector-label");
    expect(modelLabel).toHaveTextContent("GPT-6.1 Terra");

    const modelBtn = screen.getByTestId("model-selector-btn");
    fireEvent.click(modelBtn);

    const optionBtn = screen.getByTestId("model-option-gpt-6-luna");
    fireEvent.click(optionBtn);

    expect(onSelectModel).toHaveBeenCalledWith("gpt-6-luna");
  });

  it("updates send button aria-label when isGenerating is true", () => {
    render(
      <UnifiedAssistantComposer
        value="Testing"
        onChange={vi.fn()}
        onSend={vi.fn()}
        isGenerating={true}
        sendAriaLabel="Gửi prompt"
      />
    );

    const sendBtn = screen.getByRole("button", { name: "Processing..." });
    expect(sendBtn).toBeInTheDocument();
  });

  it("renders quickActionsSlot and leftToolbarSlot when provided", () => {
    render(
      <UnifiedAssistantComposer
        value=""
        onChange={vi.fn()}
        onSend={vi.fn()}
        quickActionsSlot={<div data-testid="quick-chips">Chips</div>}
        leftToolbarSlot={<button data-testid="attach-btn">Attach</button>}
      />
    );

    expect(screen.getByTestId("quick-chips")).toBeInTheDocument();
    expect(screen.getByTestId("attach-btn")).toBeInTheDocument();
  });

  it("resets internalActiveSkill and internalMentions on send in uncontrolled mode", () => {
    const onSend = vi.fn();
    const TestHost = () => {
      const [val, setVal] = useState("");
      return (
        <UnifiedAssistantComposer
          value={val}
          onChange={setVal}
          onSend={onSend}
          skills={[
            {
              name: "brainstorming",
              command: "/brainstorming",
              description: "Explore ideas and angles",
              category: "workflow",
            },
          ]}
          workspacePaths={[
            {
              path: "chapters/ch1.tex",
              isDir: false,
            },
          ]}
        />
      );
    };

    render(<TestHost />);

    const textarea = screen.getByRole("textbox") as HTMLTextAreaElement;

    // 1. Activate skill via slash menu
    fireEvent.change(textarea, { target: { value: "/" } });
    fireEvent.keyDown(textarea, { key: "ArrowDown" });
    fireEvent.keyDown(textarea, { key: "Enter" });

    expect(screen.getByTestId("active-skill-chip")).toBeInTheDocument();

    // 2. Select mention from @ menu
    fireEvent.change(textarea, { target: { value: "@" } });
    fireEvent.click(screen.getByText("chapters/ch1.tex"));

    expect(screen.getByTestId("mention-pill-chapters/ch1.tex")).toBeInTheDocument();

    // 3. Submit prompt
    fireEvent.change(textarea, { target: { value: "Review chapter" } });
    const sendBtn = screen.getByTestId("send-msg-btn");
    fireEvent.click(sendBtn);

    expect(onSend).toHaveBeenCalledWith(
      "Review chapter",
      expect.objectContaining({
        activeSkill: "brainstorming",
        mentions: expect.arrayContaining(["chapters/ch1.tex"]),
      })
    );

    // Verify uncontrolled chips are cleared after send
    expect(screen.queryByTestId("active-skill-chip")).not.toBeInTheDocument();
    expect(screen.queryByTestId("mention-pill-chapters/ch1.tex")).not.toBeInTheDocument();
  });

  it("positions ComposerCommandMenu at z-50 and pill container at relative z-30 above quickActionsSlot relative z-10", async () => {
    render(
      <UnifiedAssistantComposer
        value="/"
        onChange={vi.fn()}
        onSend={vi.fn()}
        quickActionsSlot={<div data-testid="test-quick-slot">Slot</div>}
        skills={[
          {
            name: "brainstorming",
            command: "/brainstorming",
            description: "Explore ideas",
            category: "workflow",
          },
        ]}
      />
    );

    const menu = await screen.findByTestId("composer-command-menu");
    expect(menu.className).toContain("z-50");

    const pillContainer = screen.getByTestId("chat-input-pill-container");
    expect(pillContainer.className).toContain("z-30");

    const quickSlotWrapper = screen.getByTestId("test-quick-slot").parentElement;
    expect(quickSlotWrapper?.className).toContain("z-10");
  });
});

describe("WorkspaceThreadSwitcher", () => {
  const mockThreads: WorkspaceThread[] = [
    {
      id: "thread-1",
      title: "Phân tích Attention Mechanism",
      messageCount: 5,
      updatedAt: "2026-11-08T10:00:00Z",
    },
    {
      id: "thread-2",
      title: "Hiệu chỉnh BibTeX & Trích dẫn",
      messageCount: 2,
      updatedAt: "2026-11-08T11:00:00Z",
    },
  ];

  it("defaults to compact icon-only trigger with aria-label='Chat History' and active dot when activeThreadId is set", () => {
    render(
      <WorkspaceThreadSwitcher
        threads={mockThreads}
        activeThreadId="thread-1"
        onSelectThread={vi.fn()}
        onNewThread={vi.fn()}
      />
    );

    const triggerBtn = screen.getByTestId("thread-switcher-trigger");
    expect(triggerBtn).toBeInTheDocument();
    expect(triggerBtn).toHaveAttribute("aria-label", "Chat History");
    expect(triggerBtn).not.toHaveAttribute("title");
    expect(triggerBtn).not.toHaveTextContent("Phân tích Attention Mechanism");
    expect(screen.getByTestId("thread-switcher-active-dot")).toBeInTheDocument();
  });

  it("supports triggerVariant='pill' displaying current active thread title and message count", () => {
    render(
      <WorkspaceThreadSwitcher
        threads={mockThreads}
        activeThreadId="thread-1"
        triggerVariant="pill"
        onSelectThread={vi.fn()}
        onNewThread={vi.fn()}
      />
    );

    const triggerBtn = screen.getByTestId("thread-switcher-trigger");
    expect(triggerBtn).toBeInTheDocument();
    expect(triggerBtn).toHaveTextContent("Phân tích Attention Mechanism");
    expect(triggerBtn).toHaveTextContent("5");
  });

  it("opens popover list of threads with message count and relative time metadata, and selects another thread", () => {
    const onSelectThread = vi.fn();
    render(
      <WorkspaceThreadSwitcher
        threads={mockThreads}
        activeThreadId="thread-1"
        onSelectThread={onSelectThread}
        onNewThread={vi.fn()}
      />
    );

    const triggerBtn = screen.getByTestId("thread-switcher-trigger");
    fireEvent.click(triggerBtn);

    const popover = screen.getByTestId("thread-switcher-popover");
    expect(popover).toBeInTheDocument();

    const thread1Item = screen.getByTestId("thread-item-thread-1");
    expect(thread1Item).toHaveTextContent("5 msgs");

    const thread2Item = screen.getByTestId("thread-item-thread-2");
    expect(thread2Item).toBeInTheDocument();
    expect(thread2Item).toHaveTextContent("Hiệu chỉnh BibTeX & Trích dẫn");
    expect(thread2Item).toHaveTextContent("2 msgs");

    fireEvent.click(thread2Item);
    expect(onSelectThread).toHaveBeenCalledWith("thread-2");
    // Popover closes after selection
    expect(screen.queryByTestId("thread-switcher-popover")).toBeNull();
  });

  it("renders clean 'New Conversation' CTA (never double '+ + New Thread') and calls onNewThread when clicked", () => {
    const onNewThread = vi.fn();
    render(
      <WorkspaceThreadSwitcher
        threads={mockThreads}
        activeThreadId="thread-1"
        onSelectThread={vi.fn()}
        onNewThread={onNewThread}
      />
    );

    const triggerBtn = screen.getByTestId("thread-switcher-trigger");
    fireEvent.click(triggerBtn);

    const newThreadBtn = screen.getByTestId("new-thread-btn");
    expect(newThreadBtn).toBeInTheDocument();
    expect(newThreadBtn).toHaveTextContent("New Conversation");
    expect(newThreadBtn.textContent).not.toContain("+");

    fireEvent.click(newThreadBtn);
    expect(onNewThread).toHaveBeenCalledTimes(1);
    expect(screen.queryByTestId("thread-switcher-popover")).toBeNull();
  });

  it("renders loading spinner when isLoading is true", () => {
    render(
      <WorkspaceThreadSwitcher
        threads={mockThreads}
        activeThreadId="thread-1"
        onSelectThread={vi.fn()}
        onNewThread={vi.fn()}
        isLoading={true}
      />
    );

    expect(screen.getByTestId("thread-switcher-loading")).toBeInTheDocument();
  });
});
