import { useState, useRef } from "react";
import { FileText, X, Plus } from "lucide-react";
import ConfirmDialog from "./ConfirmDialog.jsx";

export default function DocumentSidebar({ folderName, documents, onUpload, onDelete, uploading }) {
  const [expandedId, setExpandedId] = useState(null);
  const [pendingDelete, setPendingDelete] = useState(null);
  const [pendingFile, setPendingFile] = useState(null); // { name, file } — attached but not yet added
  const fileInputRef = useRef(null);

  function confirmAdd() {
    if (!pendingFile) return;
    onUpload(pendingFile.file);
    setPendingFile(null);
  }

  return (
    <div style={styles.section}>
      <div style={styles.sectionHeader}>
        <span style={styles.sectionLabel}>Files — {folderName}</span>
        <button
          className="sidebar-icon-btn"
          onClick={() => fileInputRef.current?.click()}
          title="Attach a file"
        >
          <Plus size={15} />
        </button>
        <input
          ref={fileInputRef}
          type="file"
          accept=".pdf,.docx,.txt,.csv"
          style={{ display: "none" }}
          onChange={(e) => {
            if (e.target.files[0]) setPendingFile({ name: e.target.files[0].name, file: e.target.files[0] });
            e.target.value = "";
          }}
        />
      </div>

      {pendingFile && (
        <div className="attachment-card" style={{ maxWidth: "none" }}>
          <div className="attachment-icon" style={{ background: "var(--accent)" }}>
            <FileText size={16} />
          </div>
          <div className="attachment-meta" style={{ flex: 1 }}>
            <span className="attachment-name">{pendingFile.name}</span>
            <span className="attachment-sub">Ready to add</span>
          </div>
          <button className="btn-primary" style={{ padding: "5px 10px", fontSize: 12 }} onClick={confirmAdd} disabled={uploading}>
            {uploading ? "Adding…" : "Add"}
          </button>
          <button className="attachment-remove" onClick={() => setPendingFile(null)} title="Cancel">
            <X size={13} />
          </button>
        </div>
      )}

      {documents.length === 0 && !pendingFile ? (
        <p style={styles.empty}>No documents yet. Add a PDF, DOCX, TXT, or CSV to get started.</p>
      ) : (
        <ul style={styles.list}>
          {documents.map((doc) => {
            const expanded = expandedId === doc._id;
            return (
              <li key={doc._id} style={styles.item} className="msg-in">
                <div style={styles.itemRow}>
                  <button
                    style={styles.filenameBtn}
                    onClick={() => setExpandedId(expanded ? null : doc._id)}
                    title="Show details"
                  >
                    <FileText size={14} color="var(--text-muted)" style={{ flexShrink: 0 }} />
                    <span style={styles.filename}>{doc.filename}</span>
                  </button>
                  <span style={{ ...styles.status, ...statusStyle(doc.status) }}>{doc.status}</span>
                  <button
                    style={styles.deleteBtn}
                    onClick={() => setPendingDelete(doc)}
                    title="Delete document"
                  >
                    <X size={13} />
                  </button>
                </div>

                {expanded && (
                  <div style={styles.previewPanel} className="msg-in">
                    <div style={styles.previewRow}>
                      <span style={styles.previewLabel}>Chunks</span>
                      <span>{doc.chunksCreated ?? "—"}</span>
                    </div>
                    <div style={styles.previewRow}>
                      <span style={styles.previewLabel}>Uploaded</span>
                      <span>{new Date(doc.createdAt).toLocaleDateString()}</span>
                    </div>
                    {doc.summary && (
                      <div style={styles.excerptBox}>
                        <span style={styles.excerptLabel}>Preview</span>
                        <p style={styles.excerptText}>{doc.summary}</p>
                      </div>
                    )}
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      )}

      <ConfirmDialog
        open={!!pendingDelete}
        title={`Delete "${pendingDelete?.filename}"?`}
        message="This removes the document and its indexed content from this folder."
        onConfirm={() => { onDelete(pendingDelete._id); setPendingDelete(null); }}
        onCancel={() => setPendingDelete(null)}
      />
    </div>
  );
}

function statusStyle(status) {
  if (status === "ready") return { color: "var(--success)" };
  if (status === "failed") return { color: "var(--danger)" };
  return { color: "#D9A544" };
}

const styles = {
  section: { padding: "8px 12px 16px", display: "flex", flexDirection: "column", gap: 8, flex: 1, minHeight: 0, overflowY: "auto" },
  sectionHeader: { display: "flex", justifyContent: "space-between", alignItems: "center", padding: "8px 4px 0", gap: 8 },
  sectionLabel: {
    fontSize: 11.5,
    fontWeight: 700,
    letterSpacing: "0.04em",
    textTransform: "uppercase",
    color: "var(--text-muted)",
    overflow: "hidden",
    textOverflow: "ellipsis",
    whiteSpace: "nowrap",
  },
  empty: { color: "var(--text-muted)", fontSize: 13, lineHeight: 1.6, padding: "4px 4px" },
  list: { listStyle: "none", margin: 0, padding: 0, display: "flex", flexDirection: "column", gap: 6 },
  item: { background: "var(--surface-2)", borderRadius: 8, overflow: "hidden" },
  itemRow: { display: "flex", alignItems: "center", gap: 4, padding: "7px 6px 7px 10px" },
  filenameBtn: {
    flex: 1,
    textAlign: "left",
    background: "none",
    border: "none",
    display: "flex",
    alignItems: "center",
    gap: 7,
    minWidth: 0,
    padding: 0,
  },
  filename: { fontSize: 13, fontWeight: 500, color: "var(--text-primary)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
  status: { fontSize: 10, fontWeight: 700, textTransform: "uppercase", letterSpacing: "0.04em", flexShrink: 0 },
  deleteBtn: { background: "none", border: "none", color: "var(--text-muted)", padding: "2px 4px", display: "flex", flexShrink: 0 },
  previewPanel: {
    borderTop: "1px solid var(--border)",
    padding: "8px 10px 10px",
    display: "flex",
    flexDirection: "column",
    gap: 5,
    fontSize: 11.5,
    color: "var(--text-muted)",
  },
  previewRow: { display: "flex", justifyContent: "space-between" },
  previewLabel: { textTransform: "uppercase", letterSpacing: "0.03em", fontWeight: 600 },
  excerptBox: { marginTop: 4, background: "var(--bg)", borderRadius: 5, padding: "8px 9px" },
  excerptLabel: { fontSize: 10, textTransform: "uppercase", letterSpacing: "0.05em", color: "var(--text-muted)", fontWeight: 700 },
  excerptText: { fontSize: 12.5, lineHeight: 1.5, color: "var(--text-secondary)", margin: "4px 0 0" },
};