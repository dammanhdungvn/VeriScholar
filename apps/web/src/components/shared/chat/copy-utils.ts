const PROTECTED_BLOCK_REGEX =
  /(```[\s\S]*?```|~~~[\s\S]*?~~~|\$\$[\s\S]*?\$\$|\$(?:\\.|[^$\n])+\$|\\\[[\s\S]*?\\\]|\\\([\s\S]*?\\\)|`[^`\n]+`)/g;

/**
 * Strips VeriScholar inline citation markup ([Cite:N|Label], legacy [Cite:N], [ ↪ Label ])
 * when copying an assistant response as clean Markdown, while preserving headings, lists,
 * fenced code blocks, and LaTeX math brackets inside $...$, $$...$$, \(...\), and \[...\].
 */
export function stripCitationMarkupForCopy(markdown: string): string {
  if (!markdown) return "";

  const protectedBlocks: string[] = [];
  const withPlaceholders = markdown.replace(PROTECTED_BLOCK_REGEX, (match) => {
    const token = `\uE000PROTECTED_${protectedBlocks.length}\uE000`;
    protectedBlocks.push(match);
    return token;
  });

  let cleaned = withPlaceholders
    .replace(/\[(?:cite|Cite):[^\]]+\]/g, "")
    .replace(/\[\s*↪\s*[^\]]+\]/g, "");

  // Collapse repeated horizontal spaces introduced by stripping adjacent citations,
  // without altering leading indentation on lines.
  cleaned = cleaned.replace(/(?<=\S)[ \t]{2,}/g, " ");

  // Remove orphaned horizontal whitespace directly before punctuation (e.g. "WMT ." -> "WMT.").
  cleaned = cleaned.replace(/[ \t]+([.,;:?!])/g, "$1");

  // Trim trailing horizontal spaces at the end of lines while keeping newlines intact.
  cleaned = cleaned.replace(/[ \t]+$/gm, "");

  return cleaned.replace(/\uE000PROTECTED_(\d+)\uE000/g, (_, idx) => {
    return protectedBlocks[Number(idx)] ?? "";
  });
}

/**
 * Finds the user prompt immediately preceding an assistant message in a chat stream.
 */
export function findPrecedingUserPrompt(
  messages: ReadonlyArray<{ id: string; role: string; content: string }>,
  targetMessageId: string
): string | null {
  const targetIdx = messages.findIndex((m) => m.id === targetMessageId);
  if (targetIdx <= 0) return null;
  for (let i = targetIdx - 1; i >= 0; i--) {
    const candidate = messages[i];
    if (candidate?.role === "user" && candidate.content.trim()) {
      return candidate.content.trim();
    }
  }
  return null;
}
