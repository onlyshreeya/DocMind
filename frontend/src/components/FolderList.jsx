import { useState } from "react";
import { Plus, X, Folder } from "lucide-react";
import { DOMAINS } from "../domains.js";
import ConfirmDialog from "./ConfirmDialog.jsx";

export default function FolderList({ folders, activeFolderId, onSelect, onCreate, onDelete }) {
  const [creating, setCreating] = useState(false);
  const [name, setName] = useState("");
  const [domain, setDomain] = useState("legal");
  const [pendingDelete, setPendingDelete] = useState(null);

  function submitCreate() {
    const trimmed = name.trim();
    if (!trimmed) return;
    onCreate({ name: trimmed, domain });
    setName("");
    setDomain("legal");
    setCreating(false);
  }

  return (
    <div style={styles.section}>
      <button onClick={() => setCreating((v) => !v)} style={styles.newBtn}>
        <Plus size={16} strokeWidth={2.5} />
        New folder
      </button>

      {creating && (
        <div style={styles.createPanel} className="msg-in">
          <input
            autoFocus
            value={name}
            onChange={(e) => setName(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && submitCreate()}
            placeholder="Folder name"
            style={styles.createInput}
          />
          <div style={styles.domainGrid}>
            {DOMAINS.map((d) => (
              <button
                key={d.id}
                onClick={() => setDomain(d.id)}
                style={{
                  ...styles.domainChip,
                  borderColor: domain === d.id ? d.color : "var(--border-strong)",
                  color: domain === d.id ? d.color : "var(--text-muted)",
                }}
              >
                <span style={{ ...styles.dot, background: d.color }} />
                {d.label}
              </button>
            ))}
          </div>
          <div style={styles.createActions}>
            <button onClick={submitCreate} className="btn-primary" style={{ flex: 1 }}>Create</button>
            <button onClick={() => setCreating(false)} className="btn-ghost">Cancel</button>
          </div>
        </div>
      )}

      <span style={styles.sectionLabel}>Folders</span>

      <div className="folder-list" style={styles.list}>
        {folders.map((f) => {
          const meta = DOMAINS.find((d) => d.id === f.domain) || DOMAINS[3];
          const active = f._id === activeFolderId;
          return (
            <div
              key={f._id}
              style={{ ...styles.item, background: active ? "var(--surface-2)" : "transparent" }}
              onClick={() => onSelect(f._id)}
              className="folder-row"
            >
              <Folder size={15} color={meta.color} style={{ flexShrink: 0 }} />
              <span style={{ ...styles.itemName, color: active ? "var(--text-primary)" : "var(--text-secondary)" }}>
                {f.name}
              </span>
              <button
                onClick={(e) => { e.stopPropagation(); setPendingDelete(f); }}
                style={styles.deleteBtn}
                title="Delete folder"
              >
                <X size={13} />
              </button>
            </div>
          );
        })}
      </div>

      <ConfirmDialog
        open={!!pendingDelete}
        title={`Delete "${pendingDelete?.name}"?`}
        message="This removes every document and chat message inside it too. This can't be undone."
        onConfirm={() => { onDelete(pendingDelete._id); setPendingDelete(null); }}
        onCancel={() => setPendingDelete(null)}
      />
    </div>
  );
}

const styles = {
  section: { padding: "4px 12px 8px", display: "flex", flexDirection: "column", gap: 10 },
  newBtn: {
    display: "flex",
    alignItems: "center",
    gap: 8,
    background: "var(--surface-2)",
    border: "1px solid var(--border-strong)",
    borderRadius: 10,
    padding: "9px 12px",
    fontSize: 14,
    fontWeight: 600,
    color: "var(--text-primary)",
  },
  sectionLabel: {
    fontSize: 11.5,
    fontWeight: 700,
    letterSpacing: "0.04em",
    textTransform: "uppercase",
    color: "var(--text-muted)",
    padding: "4px 4px 0",
  },
  list: { display: "flex", flexDirection: "column", gap: 1, maxHeight: 220, overflowY: "auto" },
  item: {
    display: "flex",
    alignItems: "center",
    gap: 9,
    padding: "7px 8px",
    borderRadius: 8,
    cursor: "pointer",
  },
  dot: { width: 7, height: 7, borderRadius: "50%", flexShrink: 0 },
  itemName: { fontSize: 13.5, fontWeight: 500, flex: 1, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
  deleteBtn: { background: "none", border: "none", color: "var(--text-muted)", padding: "2px", display: "flex" },
  createPanel: {
    background: "var(--surface-2)",
    border: "1px solid var(--border-strong)",
    borderRadius: 12,
    padding: 10,
    display: "flex",
    flexDirection: "column",
    gap: 8,
  },
  createInput: {
    background: "var(--bg)",
    border: "1px solid var(--border-strong)",
    borderRadius: 8,
    padding: "7px 9px",
    color: "var(--text-primary)",
    fontSize: 13.5,
  },
  domainGrid: { display: "grid", gridTemplateColumns: "1fr 1fr", gap: 6 },
  domainChip: {
    display: "flex",
    alignItems: "center",
    gap: 6,
    background: "var(--bg)",
    border: "1px solid",
    borderRadius: 8,
    padding: "6px 8px",
    fontSize: 12.5,
    fontWeight: 500,
  },
  createActions: { display: "flex", gap: 6, marginTop: 2 },
};