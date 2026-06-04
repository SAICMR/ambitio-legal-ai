import { useState, useRef, useEffect } from "react";

const API = "http://localhost:8000";

const DRAFT_TYPES = [
  { value: "case_fact_summary", label: "Case Fact Summary" },
  { value: "title_review_summary", label: "Title Review Summary" },
  { value: "notice_summary", label: "Notice Summary" },
  { value: "document_checklist", label: "Document Checklist" },
  { value: "internal_memo", label: "Internal Memo" },
];

const STATUS_COLORS = {
  processing: "#f59e0b",
  success: "#10b981",
  error: "#ef4444",
  idle: "#6b7280",
};

function Badge({ children, color }) {
  return (
    <span style={{
      background: color + "22", color, border: `1px solid ${color}44`,
      borderRadius: 4, padding: "2px 8px", fontSize: 11, fontWeight: 600,
      fontFamily: "monospace", letterSpacing: 0.5,
    }}>{children}</span>
  );
}

function Card({ children, style = {} }) {
  return (
    <div style={{
      background: "#0f1117", border: "1px solid #1e2330",
      borderRadius: 10, padding: 20, ...style
    }}>{children}</div>
  );
}

function Section({ title, children, accent = "#3b82f6" }) {
  return (
    <div style={{ marginBottom: 28 }}>
      <div style={{
        display: "flex", alignItems: "center", gap: 8, marginBottom: 14,
        borderBottom: `2px solid ${accent}`, paddingBottom: 8,
      }}>
        <span style={{ color: accent, fontWeight: 700, fontSize: 13, letterSpacing: 1, textTransform: "uppercase" }}>
          {title}
        </span>
      </div>
      {children}
    </div>
  );
}

function Spinner() {
  return (
    <span style={{
      display: "inline-block", width: 14, height: 14,
      border: "2px solid #ffffff33", borderTopColor: "#3b82f6",
      borderRadius: "50%", animation: "spin 0.8s linear infinite",
    }} />
  );
}

export default function App() {
  const [tab, setTab] = useState("upload");
  const [docs, setDocs] = useState([]);
  const [drafts, setDrafts] = useState([]);
  const [hints, setHints] = useState({});
  const [selectedDoc, setSelectedDoc] = useState(null);
  const [selectedDraft, setSelectedDraft] = useState(null);
  const [draftType, setDraftType] = useState("case_fact_summary");
  const [editText, setEditText] = useState("");
  const [status, setStatus] = useState({ msg: "", type: "idle" });
  const [loading, setLoading] = useState(false);
  const [uploadResult, setUploadResult] = useState(null);
  const fileRef = useRef();

  const setMsg = (msg, type = "idle") => setStatus({ msg, type });

  async function uploadDoc(file) {
    setLoading(true);
    setMsg("Processing document…", "processing");
    const fd = new FormData();
    fd.append("file", file);
    try {
      const r = await fetch(`${API}/documents/upload`, { method: "POST", body: fd });
      const data = await r.json();
      if (!r.ok) throw new Error(data.detail || "Upload failed");
      setUploadResult(data);
      setMsg(`✓ Processed "${data.filename}" — ${data.chunk_count} chunks extracted`, "success");
      loadDocs();
    } catch (e) {
      setMsg("⚠ " + e.message + " (Is the backend running on port 8000?)", "error");
    }
    setLoading(false);
  }

  async function loadDocs() {
    try {
      const r = await fetch(`${API}/documents`);
      const data = await r.json();
      setDocs(data);
    } catch {}
  }

  async function loadDrafts() {
    try {
      const r = await fetch(`${API}/drafts`);
      const data = await r.json();
      setDrafts(data);
    } catch {}
  }

  async function loadHints(dtype) {
    try {
      const r = await fetch(`${API}/improvement/hints?draft_type=${dtype}`);
      const data = await r.json();
      setHints(h => ({ ...h, [dtype]: data.hints }));
    } catch {}
  }

  async function generateDraft() {
    if (!selectedDoc) return setMsg("Select a document first", "error");
    setLoading(true);
    setMsg("Generating grounded draft…", "processing");
    try {
      const r = await fetch(`${API}/drafts/generate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ doc_id: selectedDoc.doc_id, draft_type: draftType }),
      });
      const data = await r.json();
      if (!r.ok) throw new Error(data.detail);
      setSelectedDraft(data);
      setEditText(data.text);
      setMsg(`✓ Draft generated (${data.evidence?.length || 0} evidence passages cited)`, "success");
      loadDrafts();
      setTab("draft");
    } catch (e) {
      setMsg("⚠ " + e.message, "error");
    }
    setLoading(false);
  }

  async function submitEdit() {
    if (!selectedDraft) return;
    setLoading(true);
    setMsg("Analysing edit and extracting improvement signal…", "processing");
    try {
      const r = await fetch(`${API}/drafts/edit`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ draft_id: selectedDraft.draft_id, edited_text: editText }),
      });
      const data = await r.json();
      if (!r.ok) throw new Error(data.detail);
      setMsg(data.status === "learned"
        ? `✓ Learned: "${data.hint}"`
        : "✓ No significant changes detected", "success");
      loadHints(draftType);
    } catch (e) {
      setMsg("⚠ " + e.message, "error");
    }
    setLoading(false);
  }

  useEffect(() => { loadDocs(); loadDrafts(); DRAFT_TYPES.forEach(d => loadHints(d.value)); }, []);

  const tabs = [
    { id: "upload", label: "① Ingest" },
    { id: "draft", label: "② Draft" },
    { id: "edit", label: "③ Improve" },
    { id: "hints", label: "④ Hints" },
  ];

  return (
    <div style={{
      minHeight: "100vh", background: "#080b12", color: "#e2e8f0",
      fontFamily: "'IBM Plex Mono', 'Fira Code', monospace", fontSize: 13,
    }}>
      <style>{`
        @import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600;700&display=swap');
        * { box-sizing: border-box; margin: 0; padding: 0; }
        @keyframes spin { to { transform: rotate(360deg); } }
        @keyframes fadeIn { from { opacity: 0; transform: translateY(6px); } to { opacity: 1; transform: translateY(0); } }
        textarea { resize: vertical; }
        ::-webkit-scrollbar { width: 6px; } ::-webkit-scrollbar-track { background: #0f1117; }
        ::-webkit-scrollbar-thumb { background: #2d3748; border-radius: 3px; }
        select option { background: #1a202c; }
      `}</style>

      {/* Header */}
      <div style={{
        borderBottom: "1px solid #1e2330", padding: "16px 32px",
        display: "flex", alignItems: "center", gap: 16,
        background: "linear-gradient(90deg, #080b12 0%, #0d1220 100%)",
      }}>
        <div style={{
          width: 32, height: 32, background: "linear-gradient(135deg, #3b82f6, #8b5cf6)",
          borderRadius: 6, display: "flex", alignItems: "center", justifyContent: "center",
          fontSize: 16, fontWeight: 700,
        }}>A</div>
        <div>
          <div style={{ fontWeight: 700, fontSize: 15, letterSpacing: 0.5 }}>AMBITIO LEGAL AI</div>
          <div style={{ color: "#4b5563", fontSize: 11 }}>Document Understanding · Grounded Drafting · Improvement from Edits</div>
        </div>
        <div style={{ marginLeft: "auto", display: "flex", gap: 8 }}>
          <Badge color="#3b82f6">RAG Pipeline</Badge>
          <Badge color="#8b5cf6">TF-IDF Retrieval</Badge>
          <Badge color="#10b981">Edit Learning</Badge>
        </div>
      </div>

      <div style={{ display: "flex", height: "calc(100vh - 65px)" }}>
        {/* Sidebar */}
        <div style={{
          width: 220, borderRight: "1px solid #1e2330", padding: 20,
          background: "#0a0d15", display: "flex", flexDirection: "column", gap: 4,
          animation: "fadeIn 0.4s ease",
        }}>
          {tabs.map(t => (
            <button key={t.id} onClick={() => setTab(t.id)} style={{
              background: tab === t.id ? "#1e293b" : "transparent",
              color: tab === t.id ? "#3b82f6" : "#6b7280",
              border: tab === t.id ? "1px solid #3b82f644" : "1px solid transparent",
              borderRadius: 6, padding: "9px 12px", textAlign: "left",
              cursor: "pointer", fontFamily: "inherit", fontSize: 12,
              fontWeight: tab === t.id ? 700 : 400, letterSpacing: 0.5,
              transition: "all 0.15s",
            }}>{t.label}</button>
          ))}

          <div style={{ marginTop: 24, borderTop: "1px solid #1e2330", paddingTop: 16 }}>
            <div style={{ color: "#4b5563", fontSize: 10, marginBottom: 10, letterSpacing: 1 }}>DOCUMENTS</div>
            {docs.length === 0 && <div style={{ color: "#374151", fontSize: 11 }}>No documents yet</div>}
            {docs.map(d => (
              <button key={d.doc_id} onClick={() => { setSelectedDoc(d); setTab("draft"); }} style={{
                width: "100%", background: selectedDoc?.doc_id === d.doc_id ? "#1e293b" : "transparent",
                color: selectedDoc?.doc_id === d.doc_id ? "#60a5fa" : "#6b7280",
                border: "none", borderRadius: 4, padding: "6px 8px",
                textAlign: "left", cursor: "pointer", fontSize: 11, fontFamily: "inherit",
                marginBottom: 2, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap",
              }} title={d.filename}>📄 {d.filename}</button>
            ))}
          </div>
        </div>

        {/* Main content */}
        <div style={{ flex: 1, overflow: "auto", padding: 28, animation: "fadeIn 0.3s ease" }}>

          {/* Status bar */}
          {status.msg && (
            <div style={{
              background: STATUS_COLORS[status.type] + "15",
              border: `1px solid ${STATUS_COLORS[status.type]}44`,
              borderRadius: 6, padding: "8px 14px", marginBottom: 20,
              color: STATUS_COLORS[status.type], fontSize: 12, display: "flex",
              alignItems: "center", gap: 8,
            }}>
              {status.type === "processing" && <Spinner />}
              {status.msg}
            </div>
          )}

          {/* ── UPLOAD TAB ── */}
          {tab === "upload" && (
            <div>
              <Section title="Stage 1 — Document Ingestion & Processing" accent="#3b82f6">
                <Card>
                  <div
                    onClick={() => fileRef.current?.click()}
                    onDragOver={e => e.preventDefault()}
                    onDrop={e => { e.preventDefault(); const f = e.dataTransfer.files[0]; if (f) uploadDoc(f); }}
                    style={{
                      border: "2px dashed #1e2330", borderRadius: 8, padding: 40,
                      textAlign: "center", cursor: "pointer", marginBottom: 16,
                      transition: "border-color 0.2s", color: "#4b5563",
                    }}
                    onMouseEnter={e => e.currentTarget.style.borderColor = "#3b82f6"}
                    onMouseLeave={e => e.currentTarget.style.borderColor = "#1e2330"}
                  >
                    <div style={{ fontSize: 32, marginBottom: 8 }}>📂</div>
                    <div style={{ fontWeight: 600, color: "#94a3b8", marginBottom: 4 }}>Drop a legal document here</div>
                    <div style={{ fontSize: 11 }}>PDF · TXT · MD · PNG · JPG · TIFF</div>
                    {loading && <div style={{ marginTop: 12, display: "flex", justifyContent: "center", gap: 8, alignItems: "center" }}>
                      <Spinner /> <span style={{ color: "#6b7280" }}>Processing…</span>
                    </div>}
                  </div>
                  <input ref={fileRef} type="file" style={{ display: "none" }}
                    accept=".pdf,.txt,.md,.png,.jpg,.jpeg,.tiff"
                    onChange={e => { if (e.target.files[0]) uploadDoc(e.target.files[0]); }} />

                  {uploadResult && (
                    <div style={{ animation: "fadeIn 0.3s ease" }}>
                      <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 12, marginBottom: 16 }}>
                        {[
                          ["doc_id", uploadResult.doc_id],
                          ["pages", uploadResult.page_count],
                          ["chunks", uploadResult.chunk_count],
                        ].map(([k, v]) => (
                          <div key={k} style={{ background: "#060912", borderRadius: 6, padding: 12, border: "1px solid #1e2330" }}>
                            <div style={{ color: "#4b5563", fontSize: 10, marginBottom: 4 }}>{k.toUpperCase()}</div>
                            <div style={{ color: "#3b82f6", fontWeight: 700 }}>{v}</div>
                          </div>
                        ))}
                      </div>

                      {Object.keys(uploadResult.structured_fields || {}).length > 0 && (
                        <div style={{ marginBottom: 16 }}>
                          <div style={{ color: "#4b5563", fontSize: 10, marginBottom: 8, letterSpacing: 1 }}>EXTRACTED FIELDS</div>
                          {Object.entries(uploadResult.structured_fields).map(([k, v]) => (
                            <div key={k} style={{
                              display: "flex", gap: 12, padding: "5px 0",
                              borderBottom: "1px solid #1e2330", fontSize: 12,
                            }}>
                              <span style={{ color: "#6366f1", minWidth: 130 }}>{k}</span>
                              <span style={{ color: "#94a3b8" }}>{Array.isArray(v) ? v.join(", ") : v}</span>
                            </div>
                          ))}
                        </div>
                      )}

                      {uploadResult.quality_warnings?.length > 0 && (
                        <div>
                          <div style={{ color: "#f59e0b", fontSize: 11, marginBottom: 6 }}>⚠ Quality Warnings</div>
                          {uploadResult.quality_warnings.map((w, i) => (
                            <div key={i} style={{ color: "#92400e", fontSize: 11, padding: "3px 0" }}>• {w}</div>
                          ))}
                        </div>
                      )}

                      <div style={{ marginTop: 16 }}>
                        <div style={{ color: "#4b5563", fontSize: 10, marginBottom: 6, letterSpacing: 1 }}>TEXT PREVIEW</div>
                        <div style={{
                          background: "#060912", borderRadius: 6, padding: 12,
                          fontSize: 11, color: "#64748b", lineHeight: 1.7, maxHeight: 120, overflow: "auto",
                          border: "1px solid #1e2330", whiteSpace: "pre-wrap",
                        }}>{uploadResult.text_preview}</div>
                      </div>

                      <button onClick={() => { setSelectedDoc(uploadResult); setTab("draft"); }} style={{
                        marginTop: 16, background: "#1d4ed8", color: "#fff",
                        border: "none", borderRadius: 6, padding: "9px 20px",
                        cursor: "pointer", fontFamily: "inherit", fontSize: 12, fontWeight: 600,
                      }}>Generate Draft →</button>
                    </div>
                  )}
                </Card>
              </Section>
            </div>
          )}

          {/* ── DRAFT TAB ── */}
          {tab === "draft" && (
            <div>
              <Section title="Stage 2+3 — Retrieval & Draft Generation" accent="#8b5cf6">
                <div style={{ display: "flex", gap: 12, marginBottom: 16, flexWrap: "wrap", alignItems: "center" }}>
                  <select value={selectedDoc?.doc_id || ""} onChange={e => {
                    const d = docs.find(x => x.doc_id === e.target.value);
                    setSelectedDoc(d);
                  }} style={{
                    background: "#0f1117", color: "#94a3b8", border: "1px solid #1e2330",
                    borderRadius: 6, padding: "7px 12px", fontFamily: "inherit", fontSize: 12,
                  }}>
                    <option value="">— select document —</option>
                    {docs.map(d => <option key={d.doc_id} value={d.doc_id}>{d.filename}</option>)}
                  </select>

                  <select value={draftType} onChange={e => setDraftType(e.target.value)} style={{
                    background: "#0f1117", color: "#94a3b8", border: "1px solid #1e2330",
                    borderRadius: 6, padding: "7px 12px", fontFamily: "inherit", fontSize: 12,
                  }}>
                    {DRAFT_TYPES.map(d => <option key={d.value} value={d.value}>{d.label}</option>)}
                  </select>

                  <button onClick={generateDraft} disabled={loading || !selectedDoc} style={{
                    background: loading ? "#1e2330" : "linear-gradient(135deg, #4f46e5, #7c3aed)",
                    color: "#fff", border: "none", borderRadius: 6, padding: "8px 18px",
                    cursor: loading ? "not-allowed" : "pointer", fontFamily: "inherit",
                    fontSize: 12, fontWeight: 600, display: "flex", alignItems: "center", gap: 8,
                  }}>
                    {loading ? <><Spinner /> Generating…</> : "⚡ Generate Draft"}
                  </button>
                </div>

                {selectedDraft && (
                  <div style={{ animation: "fadeIn 0.4s ease" }}>
                    <div style={{ display: "flex", gap: 8, marginBottom: 12, alignItems: "center" }}>
                      <Badge color="#8b5cf6">{selectedDraft.title}</Badge>
                      <Badge color="#10b981">{selectedDraft.evidence?.length || 0} evidence passages</Badge>
                      <Badge color="#3b82f6">{selectedDraft.draft_id}</Badge>
                    </div>

                    {selectedDraft.evidence?.length > 0 && (
                      <details style={{ marginBottom: 14 }}>
                        <summary style={{
                          cursor: "pointer", color: "#6b7280", fontSize: 11,
                          padding: "6px 0", userSelect: "none",
                        }}>🔍 View retrieved evidence ({selectedDraft.evidence.length} passages)</summary>
                        <div style={{ marginTop: 8 }}>
                          {selectedDraft.evidence.map((ev, i) => (
                            <div key={i} style={{
                              background: "#060912", border: "1px solid #1e2330",
                              borderRadius: 6, padding: 10, marginBottom: 6,
                            }}>
                              <div style={{ color: "#4b5563", fontSize: 10, marginBottom: 4 }}>
                                chunk: {ev.chunk_id} | page: {ev.page} | score: {ev.score}
                              </div>
                              <div style={{ color: "#64748b", fontSize: 11, lineHeight: 1.6 }}>{ev.text.substring(0, 200)}…</div>
                            </div>
                          ))}
                        </div>
                      </details>
                    )}

                    <Card>
                      <div style={{
                        whiteSpace: "pre-wrap", lineHeight: 1.8, color: "#cbd5e1",
                        fontSize: 12, maxHeight: 420, overflow: "auto",
                      }}>{selectedDraft.text}</div>
                    </Card>

                    <button onClick={() => setTab("edit")} style={{
                      marginTop: 12, background: "#065f46", color: "#10b981",
                      border: "1px solid #10b98144", borderRadius: 6,
                      padding: "8px 18px", cursor: "pointer", fontFamily: "inherit", fontSize: 12, fontWeight: 600,
                    }}>Edit & Submit Feedback →</button>
                  </div>
                )}
              </Section>
            </div>
          )}

          {/* ── EDIT TAB ── */}
          {tab === "edit" && (
            <div>
              <Section title="Stage 4 — Operator Edit & Improvement Loop" accent="#10b981">
                {!selectedDraft ? (
                  <Card><div style={{ color: "#4b5563" }}>Generate a draft first (Stage 2+3)</div></Card>
                ) : (
                  <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16 }}>
                    <div>
                      <div style={{ color: "#4b5563", fontSize: 10, marginBottom: 8, letterSpacing: 1 }}>ORIGINAL DRAFT</div>
                      <div style={{
                        background: "#060912", border: "1px solid #1e2330", borderRadius: 8,
                        padding: 14, fontSize: 11, color: "#4b5563", lineHeight: 1.8,
                        height: 380, overflow: "auto", whiteSpace: "pre-wrap",
                      }}>{selectedDraft?.text}</div>
                    </div>
                    <div>
                      <div style={{ color: "#10b981", fontSize: 10, marginBottom: 8, letterSpacing: 1 }}>YOUR EDITED VERSION</div>
                      <textarea
                        value={editText}
                        onChange={e => setEditText(e.target.value)}
                        style={{
                          width: "100%", height: 380, background: "#060912",
                          border: "1px solid #10b98144", borderRadius: 8,
                          padding: 14, fontSize: 11, color: "#94a3b8",
                          fontFamily: "inherit", lineHeight: 1.8,
                          outline: "none",
                        }}
                      />
                    </div>
                  </div>
                )}
                {selectedDraft && (
                  <div style={{ marginTop: 12, display: "flex", gap: 10, alignItems: "center" }}>
                    <button onClick={submitEdit} disabled={loading} style={{
                      background: loading ? "#1e2330" : "#065f46",
                      color: "#10b981", border: "1px solid #10b98144",
                      borderRadius: 6, padding: "9px 20px", cursor: loading ? "not-allowed" : "pointer",
                      fontFamily: "inherit", fontSize: 12, fontWeight: 600,
                      display: "flex", alignItems: "center", gap: 8,
                    }}>
                      {loading ? <><Spinner /> Analysing…</> : "✓ Submit Edit & Learn"}
                    </button>
                    <span style={{ color: "#374151", fontSize: 11 }}>
                      Claude will analyse what changed and extract a reusable style hint
                    </span>
                  </div>
                )}
              </Section>
            </div>
          )}

          {/* ── HINTS TAB ── */}
          {tab === "hints" && (
            <div>
              <Section title="Learned Improvement Hints" accent="#f59e0b">
                <p style={{ color: "#4b5563", fontSize: 12, marginBottom: 20, lineHeight: 1.7 }}>
                  These hints are extracted from operator edits and injected into future prompts for each draft type.
                  They represent the system's accumulated knowledge about operator preferences.
                </p>
                {DRAFT_TYPES.map(dt => {
                  const typeHints = hints[dt.value] || [];
                  return (
                    <Card key={dt.value} style={{ marginBottom: 14 }}>
                      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 12 }}>
                        <span style={{ color: "#f59e0b", fontWeight: 600, fontSize: 12 }}>{dt.label}</span>
                        <Badge color={typeHints.length > 0 ? "#10b981" : "#4b5563"}>
                          {typeHints.length} hint{typeHints.length !== 1 ? "s" : ""}
                        </Badge>
                      </div>
                      {typeHints.length === 0 ? (
                        <div style={{ color: "#374151", fontSize: 11 }}>No hints yet — edit a {dt.label} draft to begin learning</div>
                      ) : (
                        typeHints.map((h, i) => (
                          <div key={i} style={{
                            background: "#060912", borderLeft: "3px solid #f59e0b",
                            borderRadius: "0 6px 6px 0", padding: "8px 12px",
                            marginBottom: 6, fontSize: 11, color: "#94a3b8", lineHeight: 1.6,
                          }}>💡 {h}</div>
                        ))
                      )}
                    </Card>
                  );
                })}
              </Section>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
