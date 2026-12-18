import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import DocumentPicker from "./DocumentPicker";

vi.mock("../services/researchService", () => ({
  documentService: { list: vi.fn(), upload: vi.fn(), remove: vi.fn() },
}));
const { documentService } = await import("../services/researchService");

const doc = (id, filename) => ({ id, filename, size_bytes: 2048, pages: 2, chars: 5000, content_type: "application/pdf" });

function Harness({ onChange }) {
  const [selected, setSelected] = useState([]);
  return (
    <DocumentPicker
      selected={selected}
      onChange={(ids) => {
        setSelected(ids);
        onChange(ids);
      }}
    />
  );
}

describe("DocumentPicker", () => {
  it("uploads a file and selects it automatically", async () => {
    documentService.list.mockResolvedValue([]);
    documentService.upload.mockResolvedValue(doc(5, "notes.pdf"));
    const onChange = vi.fn();
    render(<Harness onChange={onChange} />);

    const file = new File(["%PDF-1.4"], "notes.pdf", { type: "application/pdf" });
    await userEvent.upload(screen.getByTestId("document-input"), file);

    expect(await screen.findByText("notes.pdf")).toBeInTheDocument();
    expect(onChange).toHaveBeenLastCalledWith([5]);
    expect(screen.getByRole("button", { name: "Do not use notes.pdf" })).toHaveAttribute("aria-pressed", "true");
  });

  it("limits the selection to five documents", async () => {
    documentService.list.mockResolvedValue([1, 2, 3, 4, 5, 6].map((i) => doc(i, `file-${i}.pdf`)));
    const onChange = vi.fn();
    render(<Harness onChange={onChange} />);
    for (const i of [1, 2, 3, 4, 5, 6]) {
      await userEvent.click(await screen.findByRole("button", { name: `Use file-${i}.pdf` }));
    }
    expect(onChange).toHaveBeenLastCalledWith([1, 2, 3, 4, 5]);
    expect(screen.getByText(/up to 5 documents/)).toBeInTheDocument();
  });

  it("deletes an unused document", async () => {
    documentService.list.mockResolvedValue([doc(9, "old.txt")]);
    documentService.remove.mockResolvedValue({});
    render(<Harness onChange={vi.fn()} />);
    await userEvent.click(await screen.findByRole("button", { name: "Delete old.txt" }));
    await waitFor(() => expect(screen.queryByText("old.txt")).not.toBeInTheDocument());
    expect(documentService.remove).toHaveBeenCalledWith(9);
  });
});
