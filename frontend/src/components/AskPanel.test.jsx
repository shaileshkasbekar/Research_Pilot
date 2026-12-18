import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import AskPanel from "./AskPanel";

vi.mock("../services/researchService", () => ({
  researchService: { questions: vi.fn(), ask: vi.fn() },
}));
const { researchService } = await import("../services/researchService");

const sources = { 3: { title: "Solar report", domain: "iea.org", url: "https://iea.org/solar" } };

describe("AskPanel", () => {
  beforeEach(() => {
    researchService.questions.mockResolvedValue([]);
  });

  it("asks a question and shows the cited answer", async () => {
    researchService.ask.mockResolvedValue({
      id: 1,
      question: "How fast did solar grow?",
      report_version: 2,
      created_at: "2026-12-01T10:00:00Z",
      answer: { answer: "It grew 20 percent [3].", citations: [{ number: 3 }], confidence: "high", insufficient: false },
    });
    render(<AskPanel projectId="7" sources={sources} />);
    expect(await screen.findByText(/No questions asked yet/)).toBeInTheDocument();

    await userEvent.type(screen.getByLabelText("Your question"), "How fast did solar grow?");
    await userEvent.click(screen.getByRole("button", { name: "Ask" }));

    expect(researchService.ask).toHaveBeenCalledWith("7", "How fast did solar grow?");
    expect(await screen.findByText("How fast did solar grow?")).toBeInTheDocument();
    expect(screen.getByText("high confidence")).toBeInTheDocument();
    expect(screen.getByText(/Based on 1 source · report v2/)).toBeInTheDocument();
    expect(screen.getByLabelText("Your question")).toHaveValue("");
  });

  it("rejects very short questions without calling the server", async () => {
    render(<AskPanel projectId="7" sources={sources} />);
    await userEvent.type(screen.getByLabelText("Your question"), "Why");
    await userEvent.click(screen.getByRole("button", { name: "Ask" }));
    expect(await screen.findByText(/at least 5 characters/)).toBeInTheDocument();
    expect(researchService.ask).not.toHaveBeenCalled();
  });

  it("is disabled while research is still running", async () => {
    render(<AskPanel projectId="7" sources={sources} disabled />);
    expect(screen.getByRole("button", { name: "Ask" })).toBeDisabled();
    expect(await screen.findByText(/once the research has finished/)).toBeInTheDocument();
  });
});
