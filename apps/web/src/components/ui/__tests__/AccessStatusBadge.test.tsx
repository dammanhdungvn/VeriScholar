import { render, screen } from "@testing-library/react";
import { describe, it, expect } from "vitest";
import {
  AccessStatusBadge,
  type AccessStatus,
} from "../AccessStatusBadge";

describe("AccessStatusBadge Component", () => {
  const statuses: Array<{
    status: AccessStatus;
    expectedText: string;
    expectedColorSubstr: string;
  }> = [
    {
      status: "open_access_pdf",
      expectedText: "OPEN ACCESS",
      expectedColorSubstr: "emerald",
    },
    {
      status: "abstract_only",
      expectedText: "ABSTRACT ONLY",
      expectedColorSubstr: "zinc",
    },
    {
      status: "in_session",
      expectedText: "IN SESSION",
      expectedColorSubstr: "indigo",
    },
    {
      status: "unverified",
      expectedText: "UNVERIFIED",
      expectedColorSubstr: "slate",
    },
    {
      status: "paywalled",
      expectedText: "PAYWALLED",
      expectedColorSubstr: "amber",
    },
    {
      status: "peer_reviewed",
      expectedText: "PEER REVIEWED",
      expectedColorSubstr: "purple",
    },
  ];

  statuses.forEach(({ status, expectedText, expectedColorSubstr }) => {
    it(`renders correct uppercase keyword and color theme for status "${status}"`, () => {
      const { container } = render(<AccessStatusBadge status={status} />);
      expect(screen.getByText(expectedText)).toBeInTheDocument();
      const outerSpan = container.firstElementChild;
      expect(outerSpan?.className).toContain(expectedColorSubstr);
    });
  });

  it("applies compact font size styles when size='sm'", () => {
    const { container } = render(<AccessStatusBadge status="open_access_pdf" size="sm" />);
    const outerSpan = container.firstElementChild;
    expect(outerSpan).toHaveClass("text-[10px]");
    expect(outerSpan).toHaveClass("px-2");
  });

  it("defaults to medium size styles", () => {
    const { container } = render(<AccessStatusBadge status="open_access_pdf" />);
    const outerSpan = container.firstElementChild;
    expect(outerSpan).toHaveClass("text-[11px]");
    expect(outerSpan).toHaveClass("px-2.5");
  });

  it("provides peer-reviewed-badge data-testid by default for peer_reviewed", () => {
    render(<AccessStatusBadge status="peer_reviewed" />);
    expect(screen.getByTestId("peer-reviewed-badge")).toBeInTheDocument();
  });
});
