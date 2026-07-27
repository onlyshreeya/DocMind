import { useState, useRef, useEffect } from "react";
import ReactMarkdown from "react-markdown";
import { Plus, ArrowUp, ChevronDown, FileText, Sparkles, Check, X, ExternalLink } from "lucide-react";
import { DOMAIN_MAP, DOMAINS, EMPTY_COPY } from "../domains.js";

export default function ChatWindow({
  folder, folders, onSelectFolder, documents, filesBase,
  messages, onAsk, asking, onUpload, uploading,
}) {
  const [input, setInput] = useState("");
  const [pendingFile, setPendingFile] = useState(null);
  const [dropdownOpen, setDropdownOpen] = useState(false);
  const scrollRef = useRef(null);
  const textareaRef = useRef(null);
  const fileInputRef = useRef(null);
  const dropdownRef = useRef(null);
  const meta = DOMAIN_MAP[folder.domain] || DOMAIN_MAP.general;
  const copy = EMPTY_COPY[folder.domain] || EMPTY_COPY.general;
  const hasMessages = messages.length > 0 || asking;

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
  }, [messages, asking]);

  useEffect(() => {
    function handleClickOutside(e) {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target)) setDropdownOpen(false);
    }
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  function autoGrow(el) {
    el.style.height = "auto";
    el.style.height = Math.min(el.scrollHeight, 200) + "px";
  }

  function submit() {
    const q = input.trim();
    if (asking) return;
    if (!q && !pendingFile) return;

    if (pendingFile) {
      onUpload(pendingFile.file);
      setPendingFile(null);
    }
    if (q) {
      onAsk(q);
      setInput("");
      if (textareaRef.current) textareaRef.current.style.height = "auto";
    }
  }

  function handleFilePick(file) {
    if (!file) return;
    setPendingFile({ name: file.name, file });
  }

  function referenceLink(reference) {
    if (!reference) return null;
    const doc = documents.find((d) => d.filename === reference.source_document);
    if (!doc?.fileUrl) return null;
    return `${filesBase}${encodeURI(doc.fileUrl)}#page=${reference.page}`;
  }

  const composer = (
    <div className="composer">
      {pendingFile && (
        <div className="attachment-card">
          <div className="attachment-icon" style={{ background: meta.color }}>
            <FileText size={16} />
          </div>
          <div className="attachment-meta">
            <span className="attachment-name">{pendingFile.name}</span>
            <span className="attachment-sub">Ready to add</span>
          </div>
          <button className="attachment-remove" onClick={() => setPendingFile(null)} title="Remove">
            <X size={13} />
          </button>
        </div>
      )}
      <textarea
        ref={textareaRef}
        className="composer-textarea"
        rows={1}
        value={input}
        onChange={(e) => { setInput(e.target.value); autoGrow(e.target); }}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); submit(); }
        }}
        placeholder={`Ask a question about ${folder.name}…`}
      />
      <div className="composer-toolbar">
        <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
          <button
            className="icon-btn"
            onClick={() => fileInputRef.current?.click()}
            title="Attach a file to add to this folder"
          >
            <Plus size={16} />
          </button>
          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf,.docx,.txt,.csv"
            style={{ display: "none" }}
            onChange={(e) => { handleFilePick(e.target.files[0]); e.target.value = ""; }}
          />

          <div className="pill-dropdown-wrap" ref={dropdownRef}>
            <button className="domain-pill" onClick={() => setDropdownOpen((v) => !v)} title="Switch folder">
              <span style={{ width: 6, height: 6, borderRadius: "50%", background: meta.color }} />
              {folder.name}
              <ChevronDown size={12} />
            </button>

            {dropdownOpen && (
              <div className="pill-dropdown-menu">
                {folders.map((f) => {
                  const fMeta = DOMAINS.find((d) => d.id === f.domain) || DOMAINS[3];
                  const isActive = f._id === folder._id;
                  return (
                    <button
                      key={f._id}
                      className={`pill-dropdown-item${isActive ? " active" : ""}`}
                      onClick={() => { onSelectFolder(f._id); setDropdownOpen(false); }}
                    >
                      <span style={{ width: 6, height: 6, borderRadius: "50%", background: fMeta.color, flexShrink: 0 }} />
                      <span style={{ flex: 1, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                        {f.name}
                      </span>
                      {isActive && <Check size={13} />}
                    </button>
                  );
                })}
              </div>
            )}
          </div>
        </div>
        <button className="send-btn" onClick={submit} disabled={asking || (!input.trim() && !pendingFile)}>
          <ArrowUp size={16} strokeWidth={2.5} />
        </button>
      </div>
    </div>
  );

  if (!hasMessages) {
    return (
      <div className="main-pane" style={styles.heroWrap}>
        <div style={styles.heroInner}>
          <div className="hero-greeting">
            <Sparkles size={26} color={meta.color} />
            {copy.title}
          </div>
          {composer}
          <p style={styles.heroSub}>{copy.sub}</p>
        </div>
      </div>
    );
  }

  return (
    <div className="main-pane">
      <div className="chat-header" style={styles.header}>
        <span style={styles.folderName}>{folder.name}</span>
        <span style={{ ...styles.badge, color: meta.color, background: `${meta.color}1F` }}>{meta.label}</span>
      </div>

      <div ref={scrollRef} className="chat-scroll" style={styles.scroll}>
        {messages.map((m, i) => {
          const link = m.role === "assistant" ? referenceLink(m.reference) : null;
          return (
            <div
              key={i}
              className="msg-in"
              style={{ display: "flex", justifyContent: m.role === "user" ? "flex-end" : "flex-start" }}
            >
              <div style={m.role === "user" ? styles.userBubble : styles.assistantBlock}>
                {m.role === "user" ? (
                  <p style={{ margin: 0, whiteSpace: "pre-wrap" }}>{m.content}</p>
                ) : (
                  <div className="markdown-body">
                    <ReactMarkdown>{m.content}</ReactMarkdown>
                  </div>
                )}

                {link && (
                  <a href={link} target="_blank" rel="noopener noreferrer" className="reference-link">
                    <ExternalLink size={13} />
                    View page {m.reference.page} in {m.reference.source_document}
                  </a>
                )}
              </div>
            </div>
          );
        })}

        {asking && (
          <div style={{ display: "flex", justifyContent: "flex-start" }} className="msg-in">
            <div style={styles.assistantBlock}>
              <span className="typing-dot"></span>
              <span className="typing-dot"></span>
              <span className="typing-dot"></span>
            </div>
          </div>
        )}
      </div>

      <div className="input-row" style={styles.inputRow}>{composer}</div>
    </div>
  );
}

const styles = {
  header: {
    display: "flex",
    alignItems: "center",
    gap: 10,
    padding: "16px 32px",
    borderBottom: "1px solid var(--border)",
    flexShrink: 0,
  },
  folderName: { fontSize: 15, fontWeight: 700 },
  badge: {
    fontSize: 11.5,
    fontWeight: 700,
    padding: "2px 9px",
    borderRadius: 999,
    textTransform: "uppercase",
    letterSpacing: "0.03em",
  },
  scroll: { flex: 1, overflowY: "auto", padding: "28px 32px", display: "flex", flexDirection: "column", gap: 18 },
  heroWrap: { display: "flex", alignItems: "center", justifyContent: "center", padding: "24px" },
  heroInner: { width: "100%", maxWidth: 640 },
  heroSub: { textAlign: "center", color: "var(--text-muted)", fontSize: 13.5, marginTop: 16, fontWeight: 500 },
  userBubble: {
    background: "var(--accent)",
    color: "#fff",
    padding: "10px 14px",
    borderRadius: "16px 16px 4px 16px",
    maxWidth: "62%",
    fontSize: 15,
    fontWeight: 400,
  },
  assistantBlock: { maxWidth: "80%", fontSize: 15, fontWeight: 400, color: "var(--text-primary)" },
  inputRow: { padding: "16px 32px 24px", flexShrink: 0 },
};