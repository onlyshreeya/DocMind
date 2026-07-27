import FolderList from "./FolderList.jsx";
import DocumentSidebar from "./DocumentSidebar.jsx";

export default function Sidebar({
  folders,
  activeFolderId,
  activeFolder,
  documents,
  uploading,
  onSelectFolder,
  onCreateFolder,
  onDeleteFolder,
  onUpload,
  onDeleteDocument,
}) {
  return (
    <aside className="sidebar">
      <div style={styles.brand}>
        <div style={styles.brandMark}>D</div>
        <span style={styles.brandName}>DocMind</span>
      </div>

      <FolderList
        folders={folders}
        activeFolderId={activeFolderId}
        onSelect={onSelectFolder}
        onCreate={onCreateFolder}
        onDelete={onDeleteFolder}
      />

      <div style={styles.divider} />

      {activeFolder ? (
        <DocumentSidebar
          folderName={activeFolder.name}
          documents={documents}
          onUpload={onUpload}
          onDelete={onDeleteDocument}
          uploading={uploading}
        />
      ) : (
        <p style={styles.noFolder}>Select or create a folder to add documents.</p>
      )}
    </aside>
  );
}

const styles = {
  brand: { display: "flex", alignItems: "center", gap: 8, padding: "16px 16px 8px" },
  brandMark: {
    width: 26,
    height: 26,
    borderRadius: 7,
    background: "var(--accent)",
    color: "#fff",
    fontSize: 13,
    fontWeight: 700,
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
  },
  brandName: { fontSize: 15, fontWeight: 600 },
  divider: { height: 1, background: "var(--border)", margin: "6px 12px" },
  noFolder: { padding: "12px 16px", color: "var(--text-muted)", fontSize: 12.5, lineHeight: 1.6 },
};
