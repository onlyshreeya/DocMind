export const DOMAINS = [
  { id: "legal", label: "Legal", color: "#C1706A" },
  { id: "medical", label: "Medical", color: "#5B9AA0" },
  { id: "academic", label: "Academic", color: "#D9A544" },
  { id: "general", label: "General", color: "#9C9890" },
];

export const DOMAIN_MAP = Object.fromEntries(DOMAINS.map((d) => [d.id, d]));

export const EMPTY_COPY = {
  legal: { title: "Ask your case file", sub: "Every answer cites the exact clause or section — nothing inferred." },
  medical: { title: "Ask your references", sub: "Dosages and findings are quoted exactly as written — never estimated." },
  academic: { title: "Ask your papers", sub: "Answers are attributed paper-by-paper, not blended into one voice." },
  general: { title: "Ask your documents", sub: "Every answer here is grounded in what you uploaded — nothing else." },
};