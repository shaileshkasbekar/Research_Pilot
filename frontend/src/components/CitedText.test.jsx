import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import CitedText from "./CitedText";

const sources = {
  1: { title: "Solar report", domain: "iea.org", url: "https://iea.org/solar" },
  2: { title: "notes.txt", domain: "uploaded document", url: "document://4/notes.txt" },
};

describe("CitedText", () => {
  it("turns [n] citations into source chips", () => {
    render(<CitedText text="Capacity grew 20 percent [1, 2]. Costs fell **sharply**." sources={sources} />);
    const web = screen.getByText("1", { selector: "a" });
    expect(web).toHaveAttribute("href", "https://iea.org/solar");
    expect(web).toHaveAttribute("target", "_blank");
    // An uploaded document is shown as a citation but is not a link.
    expect(screen.getByText("2", { selector: "a" })).not.toHaveAttribute("href");
    expect(screen.getByText("sharply").tagName).toBe("STRONG");
  });

  it("renders bullet lists and keeps unknown citations visible", () => {
    render(<CitedText text={"- first point [1]\n- second point [9]"} sources={sources} />);
    expect(screen.getAllByRole("listitem")).toHaveLength(2);
    expect(screen.getByText("9")).toBeInTheDocument();
  });
});
