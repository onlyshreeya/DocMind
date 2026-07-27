import { useState, useEffect, useCallback } from "react";
import Sidebar from "./components/Sidebar.jsx";
import ChatWindow from "./components/ChatWindow.jsx";

const API_BASE = import.meta.env.VITE_API_BASE || "http://localhost:5000/api";
const FILES_BASE = API_BASE.replace(/\/api\/?$/, ""); // backend origin, for serving uploaded PDFs

export default function App() {
  const [folders, setFolders] = useState([]);
  const [activeFolderId, setActiveFolderId] = useState(null);
  const [documents, setDocuments] = useState([]);
  const [messages, setMessages] = useState([]);
  const [loadingFolders, setLoadingFolders] = useState(true);
  const [folderLoadError, setFolderLoadError] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [asking, setAsking] = useState(false);

  const activeFolder = folders.find((f) => f._id === activeFolderId);

  useEffect(() => {
    (async () => {
      try {
        const res = await fetch(`${API_BASE}/folders`);
        if (!res.ok) throw new Error(`Backend returned ${res.status}`);
        const data = await res.json();
        if (!Array.isArray(data)) throw new Error("Unexpected response shape");
        setFolders(data);
        if (data.length > 0) setActiveFolderId(data[0]._id);
      } catch (err) {
        console.error("Failed to load folders:", err);
        setFolderLoadError(true);
      } finally {
        setLoadingFolders(false);
      }
    })();
  }, []);

  const loadFolderContents = useCallback(async (folderId) => {
    if (!folderId) return;
    try {
      const [docsRes, chatRes] = await Promise.all([
        fetch(`${API_BASE}/documents/${folderId}`),
        fetch(`${API_BASE}/chat/${folderId}`),
      ]);
      setDocuments(await docsRes.json());
      const history = await chatRes.json();
      setMessages(history.map((m) => ({ role: m.role, content: m.content, sources: m.sources, reference: m.reference })));
    } catch (err) {
      console.error("Failed to load folder contents:", err);
    }
  }, []);

  useEffect(() => {
    loadFolderContents(activeFolderId);
  }, [activeFolderId, loadFolderContents]);

  async function handleCreateFolder({ name, domain }) {
    try {
      const res = await fetch(`${API_BASE}/folders`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name, domain }),
      });
      const folder = await res.json();
      setFolders((prev) => [folder, ...prev]);
      setActiveFolderId(folder._id);
      setDocuments([]);
      setMessages([]);
    } catch (err) {
      console.error("Failed to create folder:", err);
      alert("Couldn't create folder — check the backend is running.");
    }
  }

  async function handleDeleteFolder(folderId) {
    try {
      await fetch(`${API_BASE}/folders/${folderId}`, { method: "DELETE" });
      setFolders((prev) => {
        const remaining = prev.filter((f) => f._id !== folderId);
        if (activeFolderId === folderId) {
          setActiveFolderId(remaining[0]?._id || null);
          if (remaining.length === 0) { setDocuments([]); setMessages([]); }
        }
        return remaining;
      });
    } catch (err) {
      console.error("Failed to delete folder:", err);
    }
  }

  async function handleUpload(file) {
    if (!activeFolder) return;
    setUploading(true);
    try {
      const form = new FormData();
      form.append("file", file);
      form.append("domain", activeFolder.domain);
      form.append("folderId", activeFolder._id);

      const res = await fetch(`${API_BASE}/documents/upload`, { method: "POST", body: form });
      if (!res.ok) throw new Error(await res.text());
      const doc = await res.json();
      setDocuments((prev) => [doc, ...prev]);
    } catch (err) {
      console.error("Upload failed:", err);
      alert("Upload failed — check that the backend and ml-service are running.");
    } finally {
      setUploading(false);
    }
  }

  async function handleDeleteDocument(docId) {
    setDocuments((prev) => prev.filter((d) => d._id !== docId));
    try {
      await fetch(`${API_BASE}/documents/${docId}`, { method: "DELETE" });
    } catch (err) {
      console.error("Failed to delete document:", err);
    }
  }

  async function handleAsk(question) {
    if (!activeFolder) return;
    setMessages((prev) => [...prev, { role: "user", content: question }]);
    setAsking(true);
    try {
      const res = await fetch(`${API_BASE}/chat/ask`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ folderId: activeFolder._id, domain: activeFolder.domain, question }),
      });
      if (!res.ok) throw new Error(await res.text());
      const result = await res.json();
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: result.answer, sources: result.sources, reference: result.reference },
      ]);
    } catch (err) {
      console.error("Ask failed:", err);
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: "Something went wrong reaching the ml-service. Check it's running on port 8000." },
      ]);
    } finally {
      setAsking(false);
    }
  }

  if (loadingFolders) {
    return (
      <div className="app-shell" style={styles.centered}>
        <span style={styles.loadingText}>Loading…</span>
      </div>
    );
  }

  if (folderLoadError) {
    return (
      <div className="app-shell" style={styles.centered}>
        <div style={{ textAlign: "center", maxWidth: 360 }}>
          <p style={{ fontSize: 15, fontWeight: 600, marginBottom: 6 }}>Can't reach the backend</p>
          <p style={{ color: "var(--text-muted)", fontSize: 13 }}>
            Make sure the backend server is running on port 5000, then reload this page.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="app-shell">
      <Sidebar
        folders={folders}
        activeFolderId={activeFolderId}
        activeFolder={activeFolder}
        documents={documents}
        uploading={uploading}
        onSelectFolder={setActiveFolderId}
        onCreateFolder={handleCreateFolder}
        onDeleteFolder={handleDeleteFolder}
        onUpload={handleUpload}
        onDeleteDocument={handleDeleteDocument}
      />

      {activeFolder ? (
        <ChatWindow
          folder={activeFolder}
          folders={folders}
          onSelectFolder={setActiveFolderId}
          documents={documents}
          filesBase={FILES_BASE}
          messages={messages}
          onAsk={handleAsk}
          asking={asking}
          onUpload={handleUpload}
          uploading={uploading}
        />
      ) : (
        <div className="main-pane" style={styles.onboarding}>
          <div style={{ textAlign: "center", maxWidth: 380 }}>
            <h1 style={styles.onboardingTitle}>No folders yet</h1>
            <p style={styles.onboardingSub}>
              Create your first folder in the sidebar — pick a domain (Legal, Medical, Academic, or
              General) and it'll shape how DocMind chunks, cites, and answers from what you upload.
            </p>
          </div>
        </div>
      )}
    </div>
  );
}

const styles = {
  centered: { display: "flex", alignItems: "center", justifyContent: "center" },
  loadingText: { color: "var(--text-muted)", fontSize: 13 },
  onboarding: { display: "flex", alignItems: "center", justifyContent: "center" },
  onboardingTitle: { fontSize: 22, fontWeight: 700, margin: "0 0 10px" },
  onboardingSub: { color: "var(--text-muted)", fontSize: 13.5, lineHeight: 1.6 },
};