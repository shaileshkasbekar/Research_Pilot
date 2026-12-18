import { Check, FileText, Loader2, Trash2, UploadCloud } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { getErrorMessage } from "../services/api";
import { documentService } from "../services/researchService";
import ErrorAlert from "./ErrorAlert";

export const MAX_DOCUMENTS = 5;
const ACCEPT = ".pdf,.docx,.txt,.md";

function size(bytes) {
  return bytes >= 1024 * 1024 ? `${(bytes / 1024 / 1024).toFixed(1)} MB` : `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

/**
 * Upload your own files (PDF, Word, text, Markdown) and pick which ones the research should use.
 * Each selected file becomes a source next to the web results.
 */
export default function DocumentPicker({ selected, onChange }) {
  const [documents, setDocuments] = useState([]);
  const [uploading, setUploading] = useState(null); // { name, progress }
  const [error, setError] = useState("");
  const [dragging, setDragging] = useState(false);
  const input = useRef(null);

  useEffect(() => {
    documentService.list(true).then(setDocuments).catch(() => setDocuments([]));
  }, []);

  const toggle = (id) => {
    if (selected.includes(id)) onChange(selected.filter((x) => x !== id));
    else if (selected.length < MAX_DOCUMENTS) onChange([...selected, id]);
    else setError(`You can use up to ${MAX_DOCUMENTS} documents in one research project.`);
  };

  const uploadFiles = async (files) => {
    setError("");
    let chosen = [...selected];
    for (const file of files) {
      setUploading({ name: file.name, progress: 0 });
      try {
        const doc = await documentService.upload(file, (progress) => setUploading({ name: file.name, progress }));
        setDocuments((list) => [doc, ...list]);
        if (chosen.length < MAX_DOCUMENTS) chosen = [...chosen, doc.id];
        onChange(chosen);
      } catch (err) {
        setError(`${file.name}: ${getErrorMessage(err)}`);
      }
    }
    setUploading(null);
  };

  const remove = async (doc) => {
    try {
      await documentService.remove(doc.id);
      setDocuments((list) => list.filter((d) => d.id !== doc.id));
      onChange(selected.filter((x) => x !== doc.id));
    } catch (err) {
      setError(getErrorMessage(err));
    }
  };

  return (
    <div className="space-y-3">
      <div
        role="button"
        tabIndex={0}
        aria-label="Upload documents"
        onClick={() => input.current?.click()}
        onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && input.current?.click()}
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          uploadFiles([...e.dataTransfer.files]);
        }}
        className={`flex cursor-pointer flex-col items-center gap-1.5 rounded-2xl border-2 border-dashed px-4 py-5 text-center transition ${
          dragging ? "border-indigo-400 bg-indigo-50" : "border-slate-200 bg-surface hover:border-indigo-300 hover:bg-slate-50"
        }`}
      >
        {uploading ? (
          <>
            <Loader2 className="h-6 w-6 animate-spin text-indigo-500" />
            <span className="text-sm font-medium text-slate-700">
              Reading {uploading.name}… {uploading.progress < 100 ? `${uploading.progress}%` : "extracting text"}
            </span>
          </>
        ) : (
          <>
            <UploadCloud className="h-6 w-6 text-indigo-500" />
            <span className="text-sm font-medium text-slate-700">Drop files here or click to upload</span>
            <span className="text-xs text-slate-500">PDF, Word (.docx), .txt or .md · up to 10 MB · scanned PDFs need OCR first</span>
          </>
        )}
        <input
          ref={input}
          type="file"
          accept={ACCEPT}
          multiple
          className="sr-only"
          data-testid="document-input"
          onChange={(e) => {
            uploadFiles([...e.target.files]);
            e.target.value = "";
          }}
        />
      </div>

      {documents.length > 0 && (
        <ul className="divide-y divide-slate-100 overflow-hidden rounded-2xl border border-slate-200 bg-surface">
          {documents.map((doc) => {
            const active = selected.includes(doc.id);
            return (
              <li key={doc.id} className="flex items-center gap-3 px-4 py-2.5">
                <button
                  type="button"
                  onClick={() => toggle(doc.id)}
                  aria-pressed={active}
                  aria-label={`${active ? "Do not use" : "Use"} ${doc.filename}`}
                  className={`grid h-5 w-5 shrink-0 place-items-center rounded-md border transition ${
                    active ? "border-indigo-600 bg-indigo-600 text-white" : "border-slate-300 bg-surface"
                  }`}
                >
                  {active && <Check className="h-3.5 w-3.5" />}
                </button>
                <FileText className="h-4 w-4 shrink-0 text-slate-400" />
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-sm font-medium text-slate-800">{doc.filename}</span>
                  <span className="block text-xs text-slate-500">
                    {size(doc.size_bytes)}
                    {doc.pages ? ` · ${doc.pages} page${doc.pages === 1 ? "" : "s"}` : ""} · {doc.chars.toLocaleString()} characters of text
                  </span>
                </span>
                <button
                  type="button"
                  onClick={() => remove(doc)}
                  className="rounded-lg p-1.5 text-slate-400 transition hover:bg-rose-50 hover:text-rose-600"
                  aria-label={`Delete ${doc.filename}`}
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </li>
            );
          })}
        </ul>
      )}
      <ErrorAlert message={error} />
    </div>
  );
}
