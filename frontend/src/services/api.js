const API = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000/api";
async function request(path, options = {}) {
  const response = await fetch(`${API}${path}`, options);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.detail || "Request failed");
  return data;
}
export const checkHealth = () => request("/health");
export const getDocuments = () => request("/documents");
export const chat = (payload) => request("/chat", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
export const getConversation = (id) => request(`/conversations/${encodeURIComponent(id)}`);
export const saveConversation = (id, payload) => request(`/conversations/${encodeURIComponent(id)}`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
export const uploadDocument = (file) => { const form = new FormData(); form.append("file", file); return request("/documents/upload", { method: "POST", body: form }); };
export const processDocument = (id) => request(`/documents/${id}/pipeline`, { method: "POST" });
export const deleteDocument = (id) => request(`/documents/${id}`, { method: "DELETE" });
export const getDocumentElements = (id) => request(`/documents/${id}/elements`);
