"use client";

import { useEffect, useRef, useState } from "react";
import type { Document } from "@/lib/api";

export default function UploadPanel({ initial }: { initial: Document[] }) {
  const [docs, setDocs] = useState<Document[]>(initial);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [deletingId, setDeletingId] = useState<number | null>(null);
  const [notice, setNotice] = useState("");

  const activePoll = useRef<AbortController | null>(null);
  const hasPending = docs.some((doc) => doc.status === "pending");

  useEffect(() => {
    if (!hasPending) return;

    async function poll() {
      if (activePoll.current) return;
      const controller = new AbortController();
      activePoll.current = controller;
      try {
        const res = await fetch("/api/documents", {
          cache: "no-store",
          signal: controller.signal,
        });
        if (res.ok) {
          const updated: Document[] = await res.json();
          if (!controller.signal.aborted) setDocs(updated);
        }
      } catch {
        // Giữ danh sách hiện tại khi mất kết nối để thử lại ở nhịp kế tiếp.
      } finally {
        activePoll.current = null;
      }
    }

    const interval = window.setInterval(poll, 2000);
    return () => {
      window.clearInterval(interval);
      activePoll.current?.abort();
    };
  }, [hasPending]);

  async function handleUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const fd = new FormData();
      fd.append("file", file);
      const res = await fetch("/api/proxy?target=upload", {
        method: "POST",
        body: fd,
      });
      if (!res.ok) {
        const d = await res.json().catch(() => ({}));
        throw new Error(d.detail || `Upload lỗi: ${res.status}`);
      }
      const uploaded: Omit<Document, "created_at"> = await res.json();
      // Danh sách đang tải có thể được lấy trước khi API tiếp nhận file mới.
      activePoll.current?.abort();
      setDocs((current) => [
        { ...uploaded, created_at: null },
        ...current.filter((doc) => doc.id !== uploaded.id),
      ]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Lỗi không xác định");
    } finally {
      setBusy(false);
      e.target.value = "";
    }
  }

  async function handleDelete(doc: Document) {
    if (!window.confirm(`Xóa “${doc.filename}” và toàn bộ nội dung đã lập chỉ mục?`)) {
      return;
    }
    setDeletingId(doc.id);
    setError("");
    setNotice("");
    try {
      const res = await fetch(`/api/documents/${doc.id}`, { method: "DELETE" });
      if (res.status !== 204 && res.status !== 404) {
        const data = await res.json().catch(() => ({}));
        throw new Error(data.detail || `HTTP ${res.status}`);
      }
      // Lượt poll đang chạy có thể vẫn chứa tài liệu vừa xóa.
      activePoll.current?.abort();
      setDocs((current) => current.filter((item) => item.id !== doc.id));
      setNotice(res.status === 204
        ? `Đã xóa “${doc.filename}”.`
        : `“${doc.filename}” đã được xóa trước đó.`);
    } catch (err) {
      const detail = err instanceof Error ? err.message : "Lỗi không xác định";
      setError(`Không thể xóa “${doc.filename}”. ${detail}`);
    } finally {
      setDeletingId(null);
    }
  }

  return (
    <div className="panel">
      <h2>Tài liệu</h2>
      <input
        type="file"
        accept=".txt,.md,.pdf"
        onChange={handleUpload}
        disabled={busy}
      />
      {busy && <p className="meta">Đang tải tài liệu lên...</p>}
      {hasPending && (
        <p className="meta" role="status">Worker đang xử lý — tự động cập nhật...</p>
      )}
      {notice && <p className="meta" role="status">{notice}</p>}
      {error && <p className="error" role="alert">{error}</p>}
      <ul className="doc-list" style={{ marginTop: "1rem" }}>
        {docs.length === 0 && (
          <li className="meta">Chưa có tài liệu. Upload .txt / .md / .pdf.</li>
        )}
        {docs.map((d) => (
          <li key={d.id} className="doc-item">
            <span>
              {d.filename}{" "}
              <span className="meta">({d.chunk_count} chunks)</span>
            </span>
            <div className="doc-actions">
              <span className={`badge ${d.status}`}>{d.status}</span>
              <button
                type="button"
                className="delete-document"
                aria-label={`Xóa ${d.filename}`}
                aria-busy={deletingId === d.id}
                disabled={deletingId !== null}
                onClick={() => handleDelete(d)}
              >
                {deletingId === d.id ? "Đang xóa…" : "Xóa"}
              </button>
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
