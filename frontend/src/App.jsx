import { useEffect, useMemo, useRef, useState } from "react";
import { AlertCircle, BrainCircuit, Bot, CheckCircle2, ChevronDown, FileText, GraduationCap, Library, LoaderCircle, Menu, MessageSquare, PanelLeftClose, PanelLeftOpen, Plus, Scale, Search, Send, Settings, Sparkles, Trash2, UserRound, X } from "lucide-react";
import { chat, checkHealth, deleteDocument, getConversation, getDocumentElements, getDocuments, processDocument, saveConversation, uploadDocument } from "./services/api";

const modes = { Legal: [Scale, "Contracts, agreements, clauses and obligations"], Academic: [GraduationCap, "Research papers, methods and findings"], General: [Sparkles, "Summaries, tables and cross-document questions"] };
const storageKey = "docmind.conversations.v1";
const stages = ["CSM", "Hybrid Retrieval", "EACG", "CBA", "CDCR", "Agno"];
const freshChat = (mode = "General", documentIds = []) => ({ id: crypto.randomUUID(), title: "New conversation", mode, documentIds, messages: [], updatedAt: Date.now() });
const readThreads = () => { try { return JSON.parse(localStorage.getItem(storageKey) || "[]").map((thread) => ({ ...thread, documentIds: thread.documentIds || (thread.documentId ? [thread.documentId] : []) })); } catch { return []; } };
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const documentReady = (doc) => ["processed", "needs_ocr", "needs_review", "indexed"].includes(doc?.status);

export default function App() {
  const [threads, setThreads] = useState(readThreads);
  const [activeId, setActiveId] = useState(() => readThreads()[0]?.id || "");
  const [onboarding, setOnboarding] = useState(true);
  const [docs, setDocs] = useState([]);
  const [mode, setMode] = useState("General");
  const [documentIds, setDocumentIds] = useState([]);
  const [landingMode, setLandingMode] = useState("General");
  const [landingDocIds, setLandingDocIds] = useState([]);
  const [draft, setDraft] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [online, setOnline] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const [mobile, setMobile] = useState(false);
  const [library, setLibrary] = useState(false);
  const [filter, setFilter] = useState("");
  const [queryProgress, setQueryProgress] = useState([]);
  const [evidence, setEvidence] = useState(null);
  const [evidenceElements, setEvidenceElements] = useState([]);
  const [showSettings, setShowSettings] = useState(false);
  const input = useRef(null), scroll = useRef(null), file = useRef(null), landingFile = useRef(null);
  const active = threads.find((thread) => thread.id === activeId);
  const messages = active?.messages || [];
  const visibleDocs = useMemo(() => docs.filter((doc) => (doc.filename || "").toLowerCase().includes(filter.toLowerCase())), [docs, filter]);

  useEffect(() => { localStorage.setItem(storageKey, JSON.stringify(threads)); }, [threads]);
  useEffect(() => {
    if (!active) return;
    setMode(active.mode || "General");
    setDocumentIds(active.documentIds || []);
    setQueryProgress([]);
    let current = true;
    getConversation(active.id).then(({ conversation }) => {
      if (!current || !conversation) return;
      const savedIds = conversation.document_ids || [];
      setMode(conversation.mode || active.mode || "General");
      setDocumentIds(savedIds);
      setThreads((items) => items.map((item) => item.id === active.id ? { ...item, mode: conversation.mode || item.mode, documentIds: savedIds } : item));
    }).catch(() => saveConversation(active.id, { mode: active.mode || "General", document_ids: active.documentIds || [] }).catch(() => {}));
    return () => { current = false; };
  }, [activeId]);
  useEffect(() => { scroll.current?.scrollTo({ top: scroll.current.scrollHeight, behavior: "smooth" }); }, [messages, loading]);
  const refresh = async () => { try { const data = await getDocuments(); setDocs(data.documents || []); setOnline(true); return data.documents || []; } catch { setOnline(false); return []; } };
  useEffect(() => { checkHealth().then(() => setOnline(true)).catch(() => setOnline(false)); refresh(); }, []);
  useEffect(() => {
    if (!loading || !activeId) return undefined;
    let alive = true;
    const poll = async () => { try { const data = await getConversation(activeId); if (alive) setQueryProgress(data.conversation?.query_progress || []); } catch { /* Conversation may not be saved until the request starts. */ } };
    poll(); const timer = window.setInterval(poll, 800);
    return () => { alive = false; window.clearInterval(timer); };
  }, [loading, activeId]);

  const patchThread = (id, patch) => setThreads((items) => items.map((item) => item.id === id ? { ...item, ...patch, updatedAt: Date.now() } : item));
  const persistScope = async (id, selectedMode, selectedIds) => { try { await saveConversation(id, { mode: selectedMode, document_ids: selectedIds }); } catch (err) { setError(`Could not save conversation settings: ${err.message}`); } };
  function newChat() {
    const thread = freshChat(); setThreads((items) => [thread, ...items]); setActiveId(thread.id); setOnboarding(false); setMode(thread.mode); setDocumentIds([]); setDraft(""); setError(""); setMobile(false); persistScope(thread.id, thread.mode, []); requestAnimationFrame(() => input.current?.focus());
  }
  function startAnalysis() {
    if (!landingDocIds.length) { setError("Select at least one processed document to begin."); return; }
    const thread = freshChat(landingMode, landingDocIds); setThreads((items) => [thread, ...items]); setActiveId(thread.id); setMode(landingMode); setDocumentIds(landingDocIds); setOnboarding(false); setError(""); setMobile(false); persistScope(thread.id, landingMode, landingDocIds);
  }
  function chooseMode(nextMode) {
    setMode(nextMode); if (active) { patchThread(active.id, { mode: nextMode }); persistScope(active.id, nextMode, documentIds); }
  }
  function toggleDocument(id) {
    const next = documentIds.includes(id) ? documentIds.filter((item) => item !== id) : [...documentIds, id];
    setDocumentIds(next); if (active) { patchThread(active.id, { documentIds: next }); persistScope(active.id, mode, next); }
  }
  async function send(event) {
    event?.preventDefault(); const query = draft.trim(); if (!query || loading) return;
    let thread = active;
    if (!thread) { thread = freshChat(mode, documentIds); setThreads((items) => [thread, ...items]); setActiveId(thread.id); setOnboarding(false); }
    const prior = thread.messages || [];
    const userMessage = { id: crypto.randomUUID(), role: "user", content: query, createdAt: Date.now() };
    const title = prior.length ? thread.title : query.slice(0, 48);
    patchThread(thread.id, { title, mode, documentIds, messages: [...prior, userMessage] });
    setDraft(""); setError(""); setLoading(true); setQueryProgress([]);
    await persistScope(thread.id, mode, documentIds);
    try {
      const response = await chat({ query, conversation_id: thread.id, document_ids: documentIds, token_budget: 1200, candidate_count: 20, mode });
      let progress = [];
      try { progress = (await getConversation(thread.id)).conversation?.query_progress || []; } catch { /* The answer still includes the complete API diagnostics. */ }
      const result = response.result || {};
      const answer = { id: crypto.randomUUID(), role: "assistant", content: result.answer || "DocMind returned no answer.", sources: Array.isArray(result.sources) ? result.sources : [], evidenceCount: result.evidence_count ?? 0, conflictCount: result.conflict_count ?? 0, progress, diagnostics: result.diagnostics || {}, createdAt: Date.now() };
      setThreads((items) => items.map((item) => item.id === thread.id ? { ...item, messages: [...item.messages, answer], updatedAt: Date.now() } : item));
      setQueryProgress(progress);
    } catch (err) {
      const text = err.message || "Could not reach DocMind."; setError(text);
      setThreads((items) => items.map((item) => item.id === thread.id ? { ...item, messages: [...item.messages, { id: crypto.randomUUID(), role: "error", content: text, failedQuery: query, createdAt: Date.now() }] } : item));
    } finally { setLoading(false); }
  }
  async function refreshWhileProcessing(promise) {
    let settled = false; promise.then(() => { settled = true; }, () => { settled = true; });
    while (!settled) { await refresh(); await sleep(900); }
    const result = await promise; await refresh(); return result;
  }
  async function addFiles(fileList, fromLanding = false) {
    const files = Array.from(fileList || []); if (!files.length) return;
    setUploading(true); setError("");
    try {
      const added = [];
      for (const selected of files) {
        const result = await uploadDocument(selected); const doc = result.document; setDocs((items) => [doc, ...items.filter((item) => item.id !== doc.id)]);
        const processPromise = processDocument(doc.id); const processed = await refreshWhileProcessing(processPromise);
        if (documentReady({ status: processed.result?.status })) added.push(doc.id);
        else setError(`${selected.name} could not be indexed (${processed.result?.status || "processing failed"}). Check its document status for details.`);
      }
      if (fromLanding) setLandingDocIds((ids) => [...new Set([...ids, ...added])]);
      else if (active) { const next = [...new Set([...documentIds, ...added])]; setDocumentIds(next); patchThread(active.id, { documentIds: next }); await persistScope(active.id, mode, next); }
    } catch (err) { setError("Upload or processing failed: " + err.message); await refresh(); }
    finally { setUploading(false); if (file.current) file.current.value = ""; if (landingFile.current) landingFile.current.value = ""; }
  }
  async function removeFile(doc) {
    if (!window.confirm(`Delete ${doc.filename} and its processed data?`)) return;
    try {
      await deleteDocument(doc.id); setDocs((items) => items.filter((item) => item.id !== doc.id));
      setDocumentIds((ids) => ids.filter((id) => id !== doc.id)); setLandingDocIds((ids) => ids.filter((id) => id !== doc.id));
      setThreads((items) => items.map((thread) => ({ ...thread, documentIds: (thread.documentIds || []).filter((id) => id !== doc.id) })));
      if (active) persistScope(active.id, mode, documentIds.filter((id) => id !== doc.id));
    } catch (err) { setError(err.message); }
  }
  async function openEvidence(source) {
    setEvidence(source); setEvidenceElements([]);
    if (!source.document_id) return;
    try {
      const data = await getDocumentElements(source.document_id);
      const elements = Array.isArray(data.elements) ? data.elements : [];
      const page = source.page_number;
      const citedIds = new Set(Array.isArray(source.element_ids) ? source.element_ids.map(String) : []);
      const matching = elements.filter((item) => (page == null || Number(item.page_number || item.metadata?.page_number || item.metadata?.page) === Number(page)) && (!citedIds.size || citedIds.has(String(item.element_id || item.id))));
      setEvidenceElements(matching.length ? matching : [{ text: "No extracted text was returned for this citation page." }]);
    } catch (err) { setEvidenceElements([{ text: `Original extracted evidence is unavailable: ${err.message}` }]); }
  }
  const selectedNames = documentIds.map((id) => docs.find((doc) => doc.id === id)?.filename).filter(Boolean);
  const ModeIcon = modes[mode][0];
  const StageTimeline = ({ items = queryProgress }) => <div className="stage-timeline">{stages.map((stage) => { const item = items.find((part) => part.stage === stage); return <div className="stage-row" key={stage}><span className={`stage-indicator stage-${item?.status || "pending"}`}>{item?.status === "completed" ? <CheckCircle2 size={13}/> : item?.status === "running" ? <LoaderCircle className="spin" size={13}/> : item?.status === "failed" ? <AlertCircle size={13}/> : <i/>}</span><span>{stage}</span><small>{item?.duration_seconds != null ? `${(item.duration_seconds * 1000).toFixed(0)} ms` : item?.status || "waiting"}</small></div>; })}</div>;
  const renderModePicker = (selected, onSelect) => <div className="mode-picker">{Object.entries(modes).map(([name, [Icon, description]]) => <button type="button" title={description} key={name} onClick={() => onSelect(name)} className={`mode-card ${selected === name ? "mode-card-selected" : ""}`}><span><Icon size={17}/></span><b>{name}</b><small>{description}</small></button>)}</div>;

  return <div className="app-shell">
    {mobile && <button className="mobile-scrim" onClick={() => setMobile(false)} aria-label="Close sidebar"/>}
    <aside className={`sidebar ${collapsed ? "sidebar-collapsed" : ""} ${mobile ? "sidebar-mobile-open" : ""}`}>
      <div className="brand-row"><div className="brand-mark"><BrainCircuit size={20}/></div>{!collapsed && <><b className="brand-name">DocMind</b><button className="icon-button collapse-button" onClick={() => setCollapsed(true)} title="Collapse sidebar"><PanelLeftClose size={17}/></button></>}</div>
      {collapsed && <button className="icon-button expand-button" onClick={() => setCollapsed(false)} title="Expand sidebar"><PanelLeftOpen size={18}/></button>}
      <button className="new-chat" onClick={() => { setOnboarding(true); setActiveId(""); setLandingMode("General"); setLandingDocIds([]); setError(""); setMobile(false); }}><Plus size={17}/>{!collapsed && "New analysis"}</button>
      {!collapsed && <><div className="section-label">RECENT CONVERSATIONS</div><div className="history-list">{threads.slice().sort((a, b) => b.updatedAt - a.updatedAt).map((thread) => <button key={thread.id} className={`history-item ${thread.id === activeId && !onboarding ? "history-active" : ""}`} onClick={() => { setOnboarding(false); setActiveId(thread.id); setMobile(false); }}><MessageSquare size={15}/><span>{thread.title}</span></button>)}{!threads.length && <p className="side-empty">Your conversations will appear here.</p>}</div><div className="side-spacer"/><button className="side-link" onClick={() => setLibrary(!library)}><Library size={17}/>Documents <span className="side-count">{docs.length}</span></button><button className="side-link" onClick={() => setShowSettings(true)}><Settings size={17}/>Settings</button><div className="sidebar-foot"><i className={`status-dot ${online ? "is-online" : ""}`}/>{online ? "Backend connected" : "Backend unavailable"}</div></>}
    </aside>
    <main className="main-pane">
      <header className="topbar"><div className="topbar-left"><button className="icon-button mobile-menu" onClick={() => setMobile(true)}><Menu size={19}/></button><div><div className="breadcrumb">Workspace <span>/</span> {onboarding ? "New analysis" : active?.title || "New conversation"}</div><div className="top-title">Document intelligence</div></div></div><div className="topbar-actions"><span className={`connection-pill ${online ? "connected" : ""}`}><i/>{online ? "Connected" : "Offline"}</span><button className="icon-button mobile-library" onClick={() => setLibrary(true)}><Library size={18}/></button></div></header>
      {onboarding ? (uploading ? <div className="processing-screen"><div className="welcome-icon"><LoaderCircle className="spin" size={23}/></div><div className="eyebrow">DOCUMENT PREPARATION</div><h1>Preparing your<br/><em>document evidence.</em></h1><p>DocMind is extracting content, segmenting it and building searchable evidence. These statuses come from the document pipeline.</p><div className="processing-document-list">{docs.filter((doc) => doc.status === "processing" || doc.status === "uploaded" || doc.status === "failed").map((doc) => <div className="processing-document" key={doc.id}><div className="processing-document-head"><FileText size={16}/><b>{doc.filename}</b><span>{doc.status}</span></div><div className="processing-stages">{doc.processing_stages?.map((item) => <span className={`processing-stage processing-${item.status}`} key={item.stage}><i/>{item.stage.replaceAll("_", " ")}{item.error ? ` · ${item.error}` : ""}</span>) || <span className="processing-stage">Waiting for pipeline status</span>}</div>{doc.processing_error && <div className="processing-error"><AlertCircle size={13}/>{doc.processing_error}</div>}</div>)}</div><p className="processing-footnote">CSM, CBA and CDCR run for each query in the chat workspace.</p></div> : <div className="onboarding-scroll"><section className="onboarding-hero"><div className="welcome-icon"><BrainCircuit size={25}/></div><div className="eyebrow">CONTEXT-AWARE DOCUMENT INTELLIGENCE</div><h1>Your documents.<br/><em>One intelligent conversation.</em></h1><p>Bring your documents together. Understand connections, uncover contradictions and ask questions across everything you upload.</p></section>
        <section className="onboarding-card"><div className="onboarding-card-head"><div><span className="step-kicker">01 · BUILD YOUR LIBRARY</span><h2>Add documents</h2><p>Upload PDF, DOCX or TXT files, or choose processed documents from your library.</p></div><span className="doc-count-pill">{landingDocIds.length} selected</span></div>
          <button className="drop-zone" onClick={() => landingFile.current?.click()} onDragOver={(e) => { e.preventDefault(); e.currentTarget.classList.add("drop-zone-active"); }} onDragLeave={(e) => e.currentTarget.classList.remove("drop-zone-active")} onDrop={(e) => { e.preventDefault(); e.currentTarget.classList.remove("drop-zone-active"); addFiles(e.dataTransfer.files, true); }} disabled={uploading}><span className="drop-icon">{uploading ? <LoaderCircle className="spin" size={20}/> : <Plus size={20}/>}</span><b>{uploading ? "Processing your documents…" : "Drop files here or choose to upload"}</b><small>PDF, DOCX and TXT · processing stages update as they run</small><input ref={landingFile} type="file" accept=".pdf,.docx,.txt" multiple hidden onChange={(e) => addFiles(e.target.files, true)}/></button>
          {docs.length > 0 && <div className="landing-doc-list">{docs.map((doc) => <div className="landing-doc" key={doc.id}><button type="button" disabled={!documentReady(doc)} className={`doc-check ${landingDocIds.includes(doc.id) ? "doc-check-on" : ""}`} onClick={() => setLandingDocIds((ids) => ids.includes(doc.id) ? ids.filter((id) => id !== doc.id) : [...ids, doc.id])} aria-label={`Select ${doc.filename}`}><span/></button><FileText size={16}/><div className="landing-doc-main"><b>{doc.filename}</b><small className={`status-tag status-${(doc.status || "uploaded").toLowerCase()}`}>{(doc.status || "uploaded").replaceAll("_", " ")}</small>{doc.processing_stages?.length > 0 && <div className="processing-stages">{doc.processing_stages.map((item) => <span className={`processing-stage processing-${item.status}`} key={item.stage}><i/>{item.stage.replaceAll("_", " ")}</span>)}</div>}</div><button className="icon-button delete-doc" onClick={() => removeFile(doc)} title="Delete"><Trash2 size={14}/></button></div>)}</div>}
        </section>
        <section className="onboarding-card mode-card-section"><span className="step-kicker">02 · SET THE LENS</span><h2>Choose an intelligence mode</h2><p>The mode guides answer framing. Retrieval stays grounded in the same DocMind evidence pipeline.</p>{renderModePicker(landingMode, setLandingMode)}</section>
        {error && <div className="inline-error"><AlertCircle size={15}/>{error}<button onClick={() => setError("")}><X size={14}/></button></div>}
        <div className="start-row"><span>Selected files are scoped to this conversation.</span><button className="start-button" onClick={startAnalysis} disabled={!landingDocIds.length || !online}>Analyse documents <Send size={15}/></button></div>
        {threads.length > 0 && <button className="resume-link" onClick={() => { setOnboarding(false); setActiveId(threads[0].id); }}>Return to a recent conversation →</button>}
      </div>) : <div className="workspace"><section className="chat-column">
        <div className="chat-toolbar"><div className="mode-control"><span className="mode-label">MODE</span><div className="mode-options">{Object.entries(modes).map(([name, [Icon, hint]]) => <button key={name} title={hint} className={`mode-option ${mode === name ? "mode-selected" : ""}`} onClick={() => chooseMode(name)}><Icon size={15}/>{name}</button>)}</div></div><button className="scope-button" onClick={() => setLibrary(true)}><FileText size={14}/><span>{documentIds.length ? `${documentIds.length} selected` : "Select documents"}</span><ChevronDown size={13}/></button></div>
        {documentIds.length > 0 && <div className="attachment-strip">{documentIds.map((id) => <span className="attachment-chip" key={id}><FileText size={12}/>{docs.find((doc) => doc.id === id)?.filename || "Attached document"}<button onClick={() => toggleDocument(id)} aria-label="Remove attachment"><X size={12}/></button></span>)}<button className="add-attachment" onClick={() => setLibrary(true)}><Plus size={12}/>Attach</button></div>}
        <div className="message-scroll" ref={scroll}>
          {!messages.length ? <div className="welcome-wrap"><div className="welcome-icon"><BrainCircuit size={25}/></div><div className="eyebrow">{documentIds.length ? "YOUR CONVERSATION IS READY" : "SELECT DOCUMENTS TO BEGIN"}</div><h1>{documentIds.length ? <>Your evidence is<br/><em>ready to explore.</em></> : <>Choose a source<br/><em>to get started.</em></>}</h1><p>{documentIds.length ? "You’re all set. Your documents are ready. Ask away—explore concepts, compare files, uncover connections, and investigate conflicting information with answers grounded in your sources." : "Use the document library to attach one or more processed files to this conversation."}</p><div className="prompt-cards">{[["Summarize a document", "Give me a concise summary of the selected documents."], ["Compare evidence", "What information differs across the selected documents?"], ["Find key details", "What are the important dates and obligations?"]].map(([title, text]) => <button className="prompt-card" key={title} onClick={() => { setDraft(text); input.current?.focus(); }}><b>{title}</b><small>{text}</small><i>↗</i></button>)}</div></div> : <div className="messages-list">{messages.map((message) => <article className={`message message-${message.role}`} key={message.id}><div className={`avatar ${message.role === "assistant" ? "assistant-avatar" : message.role === "user" ? "user-avatar" : "error-avatar"}`}>{message.role === "assistant" ? <Bot size={17}/> : message.role === "user" ? <UserRound size={16}/> : <AlertCircle size={16}/>}</div><div className="message-body"><div className="message-meta">{message.role === "assistant" ? "DocMind" : message.role === "user" ? "You" : "Could not send"}<span>{new Date(message.createdAt).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })}</span></div><div className="message-content">{message.content}</div>{message.role === "error" && <button className="retry-button" onClick={() => { patchThread(activeId, { messages: messages.filter((item) => item.id !== message.id) }); setDraft(message.failedQuery); }}>Retry</button>}{message.role === "assistant" && <><div className="source-box"><div className="source-heading"><span>Sources</span><span>{message.sources.length}</span></div>{message.sources.length > 0 && <div className="source-list">{message.sources.map((source, index) => <button className="source-item source-button" onClick={() => openEvidence(source)} key={`${source.document_id}-${source.page_number}-${index}`}><FileText size={14}/><span>{source.source_filename || "Document"}</span>{source.page_number != null && <small>p. {source.page_number}</small>}</button>)}</div>}{!message.sources.length && <small className="no-sources">No source passages were available for this answer.</small>}</div><div className="answer-foot"><span>{message.evidenceCount} evidence {message.evidenceCount === 1 ? "passage" : "passages"}</span>{message.conflictCount > 0 && <span className="conflict-badge"><AlertCircle size={13}/>{message.conflictCount} {message.conflictCount === 1 ? "conflict" : "conflicts"} detected</span>}</div><details className="diagnostics"><summary>Query stages and timings</summary><StageTimeline items={message.progress || []}/><div className="timing-list">{Object.entries(message.diagnostics?.timings_seconds || {}).map(([name, seconds]) => <div key={name}><span>{name.replaceAll("_", " ")}</span><small>{(Number(seconds) * 1000).toFixed(0)} ms</small></div>)}</div></details></>}</div></article>)}{loading && <article className="message"><div className="avatar assistant-avatar"><Bot size={17}/></div><div className="message-body"><div className="message-meta">DocMind</div><div className="typing"><i/><i/><i/><span>Working through your selected evidence…</span></div><StageTimeline/></div></article>}</div>}
        </div>
        <div className="composer-area">{error && <div className="inline-error"><AlertCircle size={15}/>{error}<button onClick={() => setError("")}><X size={14}/></button></div>}<form className="composer" onSubmit={send}><textarea ref={input} value={draft} onChange={(e) => setDraft(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } }} placeholder={online ? "Ask a question about your selected documents…" : "Start the backend to ask a question…"} rows={1} disabled={!online || loading}/><div className="composer-tools"><div className="composer-context"><ModeIcon size={14}/><span>{mode}</span><span>·</span><span>{selectedNames.length ? selectedNames.join(", ") : "No documents selected"}</span></div><button className="send-button" type="submit" disabled={!draft.trim() || loading || !online} aria-label="Send"><Send size={16}/></button></div></form><div className="composer-note">Answers use the selected documents and cite available source pages.</div></div>
      </section>{library && <aside className="library-panel"><div className="library-header"><div><b>Conversation documents</b><small>{documentIds.length} selected · {docs.length} in library</small></div><button className="icon-button" onClick={() => setLibrary(false)}><X size={18}/></button></div><button className="upload-button" disabled={uploading} onClick={() => file.current?.click()}>{uploading ? <LoaderCircle className="spin" size={16}/> : <Plus size={16}/>} {uploading ? "Uploading and processing" : "Upload a document"}</button><input ref={file} type="file" accept=".pdf,.docx,.txt" multiple hidden onChange={(event) => addFiles(event.target.files)}/><div className="doc-search"><Search size={15}/><input value={filter} onChange={(event) => setFilter(event.target.value)} placeholder="Search library"/></div><div className="library-list">{visibleDocs.map((doc) => <div className="library-doc" key={doc.id}><button disabled={!documentReady(doc)} className={`doc-check ${documentIds.includes(doc.id) ? "doc-check-on" : ""}`} onClick={() => toggleDocument(doc.id)} aria-label={`Scope to ${doc.filename}`}><span/></button><div className="doc-file-icon"><FileText size={16}/></div><div className="library-doc-info"><b>{doc.filename}</b><small><span className={`status-tag status-${(doc.status || "uploaded").replace(/[^a-z]/gi, "").toLowerCase()}`}>{(doc.status || "uploaded").replaceAll("_", " ")}</span> · {doc.file_type?.toUpperCase()}</small>{doc.processing_stages?.filter((stage) => stage.status === "running" || stage.status === "failed").map((stage) => <small className="stage-note" key={stage.stage}>{stage.stage.replaceAll("_", " ")}: {stage.status}</small>)}</div><button className="icon-button delete-doc" onClick={() => removeFile(doc)} title="Delete"><Trash2 size={14}/></button></div>)}{!visibleDocs.length && <div className="library-empty">{filter ? "No matching documents" : "No documents yet"}</div>}</div><div className="library-tip"><CheckCircle2 size={15}/>Only checked, processed documents are searched in this conversation.</div></aside>}</div>}
    </main>
    {showSettings && <div className="evidence-overlay" onMouseDown={(event) => { if (event.target === event.currentTarget) setShowSettings(false); }}><section className="evidence-dialog settings-dialog"><header><div><span className="step-kicker">WORKSPACE</span><h2>Settings</h2></div><button className="icon-button" onClick={() => setShowSettings(false)}><X size={18}/></button></header><div className="settings-content"><b>Conversation privacy</b><p>Each conversation searches only its selected documents. Attach a file explicitly to share it with another conversation.</p><b>Answer modes</b><p>Legal, Academic and General settings belong to the current conversation and guide answer framing over the same DocMind research pipeline.</p><b>Backend connection</b><p><span className={`status-dot ${online ? "is-online" : ""}`}/>{online ? "Connected to DocMind API" : "DocMind API is unavailable"}</p></div></section></div>}
    {evidence && <div className="evidence-overlay" onMouseDown={(event) => { if (event.target === event.currentTarget) setEvidence(null); }}><section className="evidence-dialog"><header><div><span className="step-kicker">CITED SOURCE</span><h2>{evidence.source_filename || "Document"}{evidence.page_number != null && <small> · page {evidence.page_number}</small>}</h2></div><button className="icon-button" onClick={() => setEvidence(null)}><X size={18}/></button></header><div className="evidence-text">{evidenceElements.length ? evidenceElements.map((item, index) => <p key={item.element_id || index}>{item.text || item.content || item.chunk_text || JSON.stringify(item)}</p>) : <p>Loading the extracted source content…</p>}</div></section></div>}
  </div>;
}
