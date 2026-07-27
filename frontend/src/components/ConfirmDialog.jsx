import { AlertTriangle } from "lucide-react";

export default function ConfirmDialog({ open, title, message, confirmLabel = "Delete", onConfirm, onCancel }) {
  if (!open) return null;
  return (
    <div style={styles.overlay} onClick={onCancel}>
      <div style={styles.card} onClick={(e) => e.stopPropagation()} className="msg-in">
        <div style={styles.iconWrap}>
          <AlertTriangle size={17} color="#C1706A" />
        </div>
        <h2 style={styles.title}>{title}</h2>
        {message && <p style={styles.message}>{message}</p>}
        <div style={styles.actions}>
          <button className="btn-ghost" onClick={onCancel}>Cancel</button>
          <button style={styles.dangerBtn} onClick={onConfirm}>{confirmLabel}</button>
        </div>
      </div>
    </div>
  );
}

const styles = {
  overlay: {
    position: "fixed",
    inset: 0,
    background: "rgba(0,0,0,0.55)",
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
    zIndex: 100,
  },
  card: {
    background: "var(--surface)",
    border: "1px solid var(--border-strong)",
    borderRadius: 14,
    padding: 22,
    width: 320,
    boxShadow: "0 20px 50px rgba(0,0,0,0.4)",
  },
  iconWrap: {
    width: 36,
    height: 36,
    borderRadius: 10,
    background: "var(--surface-2)",
    border: "1px solid var(--border-strong)",
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
    marginBottom: 14,
  },
  title: { fontSize: 16.5, fontWeight: 700, margin: "0 0 6px", color: "var(--text-primary)" },
  message: { fontSize: 13.5, fontWeight: 500, color: "var(--text-secondary)", lineHeight: 1.5, margin: "0 0 18px" },
  actions: { display: "flex", justifyContent: "flex-end", gap: 8 },
  dangerBtn: {
    background: "#C1706A",
    color: "#fff",
    border: "none",
    borderRadius: 6,
    padding: "7px 14px",
    fontSize: 13.5,
    fontWeight: 700,
  },
};