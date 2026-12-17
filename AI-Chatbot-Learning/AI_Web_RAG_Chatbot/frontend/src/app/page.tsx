"use client";

import React, { useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  AlertCircle,
  Bot,
  Check,
  CheckCircle2,
  Copy,
  Database,
  FileCode2,
  FileSpreadsheet,
  FileText,
  Globe,
  Image as ImageIcon,
  Link2,
  MessageSquare,
  Mic,
  MicOff,
  PanelLeft,
  Plus,
  Presentation,
  Send,
  ShieldCheck,
  Sparkles,
  Trash2,
  Upload,
} from "lucide-react";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8001/api";
const ACCEPTED_FILES =
  ".pdf,.docx,.pptx,.xlsx,.xls,.csv,.txt,.md,.json,.html,.htm,.png,.jpg,.jpeg,.webp";

interface SourceItem {
  title: string;
  url?: string;
  source_type: string;
  score?: number;
}

interface Message {
  id?: number;
  role: "user" | "assistant";
  content: string;
  sources?: SourceItem[];
}

interface SessionItem {
  id: string;
  title: string;
  created_at?: string;
}

interface DocItem {
  id: string;
  filename: string;
  source_type: string;
  chunk_count: number;
}

interface SpeechRecognitionAlternativeLike {
  transcript: string;
}

interface SpeechRecognitionResultLike {
  isFinal: boolean;
  0: SpeechRecognitionAlternativeLike;
}

interface SpeechRecognitionEventLike {
  results: ArrayLike<SpeechRecognitionResultLike>;
}

interface SpeechRecognitionErrorEventLike {
  error: string;
}

interface SpeechRecognitionInstance {
  continuous: boolean;
  interimResults: boolean;
  lang: string;
  onresult: ((event: SpeechRecognitionEventLike) => void) | null;
  onerror: ((event: SpeechRecognitionErrorEventLike) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
}

type SpeechRecognitionCtor = new () => SpeechRecognitionInstance;

function generateSessionId(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0;
    const v = c === "x" ? r : (r & 0x3) | 0x8;
    return v.toString(16);
  });
}

async function copyTextToClipboard(text: string): Promise<boolean> {
  try {
    if (typeof navigator !== "undefined" && navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
      return true;
    }
    const textarea = document.createElement("textarea");
    textarea.value = text;
    textarea.style.position = "fixed";
    textarea.style.opacity = "0";
    document.body.appendChild(textarea);
    textarea.select();
    const ok = document.execCommand("copy");
    document.body.removeChild(textarea);
    return ok;
  } catch {
    return false;
  }
}

function getSourceIcon(sourceType: string) {
  const type = sourceType.toLowerCase();
  if (["png", "jpg", "jpeg", "webp"].includes(type)) {
    return <ImageIcon className="w-3.5 h-3.5 text-pink-400 shrink-0" />;
  }
  if (["xlsx", "xls", "csv"].includes(type)) {
    return <FileSpreadsheet className="w-3.5 h-3.5 text-emerald-400 shrink-0" />;
  }
  if (type === "pptx") {
    return <Presentation className="w-3.5 h-3.5 text-amber-400 shrink-0" />;
  }
  if (["json", "html", "htm"].includes(type)) {
    return <FileCode2 className="w-3.5 h-3.5 text-sky-400 shrink-0" />;
  }
  if (type === "url") {
    return <Globe className="w-3.5 h-3.5 text-indigo-400 shrink-0" />;
  }
  return <FileText className="w-3.5 h-3.5 text-indigo-300 shrink-0" />;
}

const STARTER_PROMPTS = [
  "Summarize the key points from my uploaded files",
  "What data or figures are shown in the uploaded image?",
  "List the important highlights and action items",
];

export default function Home() {
  const [sessions, setSessions] = useState<SessionItem[]>([]);
  const [currentSessionId, setCurrentSessionId] = useState<string>("");
  const [messages, setMessages] = useState<Message[]>([]);
  const [documents, setDocuments] = useState<DocItem[]>([]);
  const [modelName, setModelName] = useState<string>("gemini-flash-lite-latest");

  const [query, setQuery] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [loadingStatus, setLoadingStatus] = useState("Searching & verifying relevant documents...");
  const [copiedIdx, setCopiedIdx] = useState<number | null>(null);
  const [isSidebarOpen, setIsSidebarOpen] = useState(true);

  const [urlInput, setUrlInput] = useState("");
  const [isIngesting, setIsIngesting] = useState(false);
  const [ingestFeedback, setIngestFeedback] = useState<{ type: "ok" | "error" | "info"; text: string } | null>(null);

  const [isListening, setIsListening] = useState(false);
  const [voiceLang, setVoiceLang] = useState<"en-IN" | "hi-IN">("en-IN");
  const [voiceError, setVoiceError] = useState<string>("");

  const messagesEndRef = useRef<HTMLDivElement | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const activeSessionIdRef = useRef<string>("");
  const copyTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const recognitionRef = useRef<SpeechRecognitionInstance | null>(null);
  const voiceBaseTextRef = useRef<string>("");

  useEffect(() => {
    const initialId = generateSessionId();
    activeSessionIdRef.current = initialId;
    setCurrentSessionId(initialId);
    fetchSessions();
    fetchDocuments();
    fetchHealth();

    return () => {
      if (copyTimerRef.current) clearTimeout(copyTimerRef.current);
      recognitionRef.current?.stop();
    };
  }, []);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, isLoading, loadingStatus]);

  async function fetchHealth() {
    try {
      const res = await fetch(`${API_BASE}/health`);
      if (!res.ok) return;
      const data = await res.json().catch(() => ({}));
      if (data.model) setModelName(data.model);
    } catch {
      // Keep default model label if health check is unreachable
    }
  }

  async function fetchSessions() {
    try {
      const res = await fetch(`${API_BASE}/sessions`);
      if (!res.ok) return;
      const data = await res.json().catch(() => ({}));
      setSessions(data.sessions || []);
    } catch (err) {
      console.error("Failed to fetch sessions:", err);
    }
  }

  async function fetchDocuments() {
    try {
      const res = await fetch(`${API_BASE}/documents`);
      if (!res.ok) return;
      const data = await res.json().catch(() => ({}));
      setDocuments(data.documents || []);
    } catch (err) {
      console.error("Failed to fetch documents:", err);
    }
  }

  async function loadSession(sessionId: string) {
    activeSessionIdRef.current = sessionId;
    setCurrentSessionId(sessionId);
    try {
      const res = await fetch(`${API_BASE}/sessions/${sessionId}/messages`);
      if (!res.ok) throw new Error("Failed to load messages");
      const data = await res.json().catch(() => ({}));
      if (activeSessionIdRef.current === sessionId) {
        setMessages(data.messages || []);
      }
    } catch (err) {
      console.error("Failed to load messages:", err);
    }
  }

  async function handleDeleteSession(e: React.MouseEvent, sessionId: string) {
    e.stopPropagation();
    try {
      const res = await fetch(`${API_BASE}/sessions/${sessionId}`, { method: "DELETE" });
      if (!res.ok) throw new Error("Failed to delete session");
      if (sessionId === activeSessionIdRef.current) startNewChat();
      fetchSessions();
    } catch (err) {
      console.error("Failed to delete session:", err);
    }
  }

  function startNewChat() {
    const newId = generateSessionId();
    activeSessionIdRef.current = newId;
    setCurrentSessionId(newId);
    setMessages([]);
  }

  async function handleCopy(text: string, idx: number) {
    const copied = await copyTextToClipboard(text);
    if (!copied) return;
    setCopiedIdx(idx);
    if (copyTimerRef.current) clearTimeout(copyTimerRef.current);
    copyTimerRef.current = setTimeout(() => setCopiedIdx(null), 1500);
  }

  async function handleFileUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;

    setIsIngesting(true);
    setIngestFeedback({ type: "info", text: `Processing ${file.name}...` });
    const formData = new FormData();
    formData.append("file", file);

    try {
      const res = await fetch(`${API_BASE}/documents/upload`, {
        method: "POST",
        body: formData,
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || "Upload failed");
      setIngestFeedback({
        type: "ok",
        text: `Indexed ${file.name} (${data.document.chunk_count} chunks)`,
      });
      fetchDocuments();
    } catch (err: unknown) {
      setIngestFeedback({
        type: "error",
        text: err instanceof Error ? err.message : "Upload failed",
      });
    } finally {
      setIsIngesting(false);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  }

  async function handleUrlIngest(e: React.FormEvent) {
    e.preventDefault();
    if (!urlInput.trim()) return;

    setIsIngesting(true);
    setIngestFeedback({ type: "info", text: "Scraping & indexing URL..." });
    try {
      const res = await fetch(`${API_BASE}/documents/url`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url: urlInput.trim() }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || "URL ingestion failed");
      setIngestFeedback({
        type: "ok",
        text: `Indexed URL (${data.document.chunk_count} chunks)`,
      });
      setUrlInput("");
      fetchDocuments();
    } catch (err: unknown) {
      setIngestFeedback({
        type: "error",
        text: err instanceof Error ? err.message : "URL failed",
      });
    } finally {
      setIsIngesting(false);
    }
  }

  async function handleDeleteDoc(docId: string) {
    try {
      const res = await fetch(`${API_BASE}/documents/${docId}`, { method: "DELETE" });
      if (!res.ok) throw new Error("Failed to delete document");
      fetchDocuments();
    } catch (err) {
      console.error("Failed to delete document:", err);
      setIngestFeedback({ type: "error", text: "Could not delete document." });
    }
  }

  function toggleVoiceInput() {
    setVoiceError("");
    if (isListening) {
      recognitionRef.current?.stop();
      setIsListening(false);
      return;
    }

    const win = window as unknown as {
      SpeechRecognition?: SpeechRecognitionCtor;
      webkitSpeechRecognition?: SpeechRecognitionCtor;
    };
    const SpeechRecognitionAPI = win.SpeechRecognition || win.webkitSpeechRecognition;

    if (!SpeechRecognitionAPI) {
      setVoiceError("Voice input is supported in Chrome or Edge on localhost/HTTPS.");
      return;
    }

    try {
      const recognition = new SpeechRecognitionAPI();
      recognition.continuous = false;
      recognition.interimResults = true;
      recognition.lang = voiceLang;

      voiceBaseTextRef.current = query.trim();

      recognition.onresult = (event: SpeechRecognitionEventLike) => {
        let transcript = "";
        for (let i = 0; i < event.results.length; i++) {
          transcript += event.results[i][0]?.transcript || "";
        }
        const prefix = voiceBaseTextRef.current ? `${voiceBaseTextRef.current} ` : "";
        setQuery(`${prefix}${transcript}`.trimStart());
      };

      recognition.onerror = (event: SpeechRecognitionErrorEventLike) => {
        if (event.error === "not-allowed" || event.error === "service-not-allowed") {
          setVoiceError("Microphone permission denied. Allow mic access in browser settings.");
        } else if (event.error !== "aborted") {
          setVoiceError(`Voice error: ${event.error}`);
        }
        setIsListening(false);
      };

      recognition.onend = () => {
        setIsListening(false);
      };

      recognitionRef.current = recognition;
      setIsListening(true);
      recognition.start();
    } catch {
      setIsListening(false);
      setVoiceError("Could not start voice recognition.");
    }
  }

  async function submitQuery(textToSend: string) {
    if (!textToSend.trim() || isLoading) return;

    if (isListening) {
      recognitionRef.current?.stop();
      setIsListening(false);
    }

    const userText = textToSend.trim();
    const targetSessionId = activeSessionIdRef.current || generateSessionId();
    if (!activeSessionIdRef.current) {
      activeSessionIdRef.current = targetSessionId;
      setCurrentSessionId(targetSessionId);
    }

    setQuery("");
    setVoiceError("");
    setMessages((prev) => [...prev, { role: "user", content: userText }]);
    setIsLoading(true);
    setLoadingStatus("Searching & verifying relevant documents...");

    try {
      const res = await fetch(`${API_BASE}/chat/stream`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          query: userText,
          session_id: targetSessionId,
        }),
      });
      if (!res.ok || !res.body) {
        const errBody = await res.json().catch(() => ({}));
        throw new Error(errBody.detail || "Chat request failed");
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      let receivedMessage = false;

      const processEventBlock = (block: string) => {
        if (!block.trim()) return;
        let eventName = "message";
        const dataLines: string[] = [];

        for (const line of block.split(/\r?\n/)) {
          if (line.startsWith("event:")) {
            eventName = line.slice(6).trim();
          } else if (line.startsWith("data:")) {
            dataLines.push(line.slice(5).trimStart());
          }
        }

        const rawData = dataLines.join("\n");
        if (!rawData || eventName === "done" || rawData === "[DONE]") return;

        const parsed = JSON.parse(rawData);
        if (eventName === "status" && parsed.step) {
          if (activeSessionIdRef.current === targetSessionId) {
            setLoadingStatus(parsed.step);
          }
        } else if (eventName === "error") {
          throw new Error(parsed.detail || "Chat request failed");
        } else if (eventName === "message") {
          receivedMessage = true;
          if (activeSessionIdRef.current === targetSessionId) {
            setMessages((prev) => [
              ...prev,
              { role: "assistant", content: parsed.answer, sources: parsed.sources || [] },
            ]);
          }
          fetchSessions();
        }
      };

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const blocks = buffer.split(/\r?\n\r?\n/);
        buffer = blocks.pop() ?? "";
        for (const block of blocks) {
          processEventBlock(block);
        }
      }
      buffer += decoder.decode();
      if (buffer.trim()) {
        processEventBlock(buffer);
      }

      if (!receivedMessage) {
        throw new Error("Stream ended without a response.");
      }
    } catch (err: unknown) {
      if (activeSessionIdRef.current === targetSessionId) {
        setMessages((prev) => [
          ...prev,
          {
            role: "assistant",
            content: `Error: ${err instanceof Error ? err.message : "Something went wrong"}`,
          },
        ]);
      }
    } finally {
      setIsLoading(false);
    }
  }

  function handleSendMessage(e: React.FormEvent) {
    e.preventDefault();
    submitQuery(query);
  }

  return (
    <div className="flex h-screen bg-[#07090e] text-zinc-100 font-sans overflow-hidden relative">
      {/* Subtle Ambient Background Glow */}
      <div className="pointer-events-none fixed inset-0 overflow-hidden">
        <div className="absolute -top-40 left-1/3 w-[520px] h-[520px] rounded-full bg-indigo-600/10 blur-[130px]" />
        <div className="absolute -bottom-40 right-1/4 w-[420px] h-[420px] rounded-full bg-emerald-600/8 blur-[130px]" />
      </div>

      {/* Collapsible Sidebar */}
      <aside
        className={`relative z-10 bg-zinc-950/85 backdrop-blur-xl overflow-hidden transition-all duration-300 ease-in-out shrink-0 ${
          isSidebarOpen
            ? "w-80 border-r border-white/[0.08] opacity-100"
            : "w-0 border-r-0 opacity-0 pointer-events-none"
        }`}
      >
        <div className="w-80 h-full flex flex-col justify-between p-4 overflow-y-auto hover-scrollbar">
          <div className="space-y-5">
            {/* Brand + New Chat */}
            <div>
              <div className="flex items-center justify-between mb-4">
                <div className="flex items-center gap-2.5">
                  <div className="w-8 h-8 rounded-xl bg-gradient-to-br from-indigo-500 to-violet-600 flex items-center justify-center shadow-lg shadow-indigo-500/25">
                    <Database className="w-4 h-4 text-white" />
                  </div>
                  <div>
                    <h1 className="text-sm font-bold tracking-tight text-white leading-none">
                      DocuMind RAG
                    </h1>
                    <p className="text-[10px] text-zinc-400 mt-0.5">
                      Strict Knowledge Base
                    </p>
                  </div>
                </div>
                <span className="text-[10px] font-medium px-2 py-0.5 rounded-full bg-emerald-500/10 text-emerald-300 border border-emerald-500/25">
                  Docs Only
                </span>
              </div>

              <button
                onClick={startNewChat}
                className="w-full py-2.5 px-3.5 rounded-xl bg-gradient-to-r from-indigo-600 to-violet-600 hover:from-indigo-500 hover:to-violet-500 text-xs font-semibold text-white flex items-center justify-center gap-2 shadow-md shadow-indigo-600/20 transition cursor-pointer"
              >
                <Plus className="w-4 h-4" />
                New Chat
              </button>
            </div>

            {/* Knowledge Base Section */}
            <div className="space-y-3 border-t border-white/[0.08] pt-4">
              <div className="flex items-center justify-between">
                <h2 className="text-[11px] font-semibold uppercase tracking-wider text-zinc-400">
                  Knowledge Base
                </h2>
                <span className="text-[10px] text-zinc-500">{documents.length} files</span>
              </div>

              <div>
                <input
                  ref={fileInputRef}
                  type="file"
                  accept={ACCEPTED_FILES}
                  onChange={handleFileUpload}
                  className="hidden"
                />
                <button
                  onClick={() => fileInputRef.current?.click()}
                  disabled={isIngesting}
                  className="w-full py-2.5 px-3 rounded-xl bg-white/[0.04] hover:bg-white/[0.08] border border-dashed border-white/15 hover:border-indigo-400/50 text-xs font-medium text-zinc-200 transition cursor-pointer disabled:opacity-50 flex flex-col items-center gap-1"
                >
                  <span className="inline-flex items-center gap-1.5">
                    <Upload className="w-3.5 h-3.5 text-indigo-400" />
                    {isIngesting ? "Indexing file..." : "Upload Document or Image"}
                  </span>
                  <span className="text-[10px] text-zinc-500">
                    PDF, DOCX, PPTX, Excel, PNG/JPG, TXT
                  </span>
                </button>
              </div>

              <form onSubmit={handleUrlIngest} className="flex gap-1.5">
                <div className="relative flex-1">
                  <Link2 className="w-3.5 h-3.5 text-zinc-500 absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
                  <input
                    type="url"
                    placeholder="https://example.com/page"
                    value={urlInput}
                    onChange={(e) => setUrlInput(e.target.value)}
                    className="w-full bg-white/[0.04] border border-white/10 rounded-xl pl-8 pr-2.5 py-2 text-xs text-zinc-100 placeholder-zinc-500 focus:outline-none focus:border-indigo-500/70 transition"
                  />
                </div>
                <button
                  type="submit"
                  disabled={isIngesting || !urlInput.trim()}
                  className="px-3 py-2 rounded-xl bg-white/[0.07] hover:bg-white/[0.12] border border-white/10 text-xs font-medium text-zinc-200 transition cursor-pointer disabled:opacity-40"
                >
                  Add
                </button>
              </form>

              {ingestFeedback && (
                <div
                  className={`flex items-start gap-1.5 px-2.5 py-2 rounded-lg text-[11px] border ${
                    ingestFeedback.type === "ok"
                      ? "bg-emerald-500/10 border-emerald-500/25 text-emerald-300"
                      : ingestFeedback.type === "error"
                        ? "bg-rose-500/10 border-rose-500/25 text-rose-300"
                        : "bg-indigo-500/10 border-indigo-500/25 text-indigo-300"
                  }`}
                >
                  {ingestFeedback.type === "ok" ? (
                    <CheckCircle2 className="w-3.5 h-3.5 shrink-0 mt-0.5" />
                  ) : ingestFeedback.type === "error" ? (
                    <AlertCircle className="w-3.5 h-3.5 shrink-0 mt-0.5" />
                  ) : (
                    <Sparkles className="w-3.5 h-3.5 shrink-0 mt-0.5 animate-pulse" />
                  )}
                  <span className="break-words leading-snug">{ingestFeedback.text}</span>
                </div>
              )}

              {documents.length > 0 && (
                <div className="space-y-1.5 max-h-44 overflow-y-auto hover-scrollbar pr-1">
                  {documents.map((doc) => (
                    <div
                      key={doc.id}
                      className="group flex items-center justify-between bg-white/[0.03] hover:bg-white/[0.06] border border-white/[0.05] px-2.5 py-2 rounded-xl text-xs transition"
                    >
                      <div className="flex items-center gap-2 min-w-0 pr-2">
                        {getSourceIcon(doc.source_type)}
                        <div className="min-w-0">
                          <p className="truncate text-zinc-200 font-medium">{doc.filename}</p>
                          <p className="text-[10px] text-zinc-500">
                            {doc.source_type.toUpperCase()} · {doc.chunk_count} chunks
                          </p>
                        </div>
                      </div>
                      <button
                        onClick={() => handleDeleteDoc(doc.id)}
                        title="Delete file"
                        className="opacity-60 group-hover:opacity-100 text-zinc-400 hover:text-rose-400 p-1 rounded-md transition cursor-pointer"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Recent Chats */}
            <div className="space-y-2 border-t border-white/[0.08] pt-4">
              <h2 className="text-[11px] font-semibold uppercase tracking-wider text-zinc-400">
                Recent Chats
              </h2>
              {sessions.length === 0 ? (
                <p className="text-xs text-zinc-500">No chat history yet.</p>
              ) : (
                <div className="space-y-1 max-h-48 overflow-y-auto hover-scrollbar pr-1">
                  {sessions.map((s) => (
                    <div
                      key={s.id}
                      onClick={() => loadSession(s.id)}
                      className={`group flex items-center justify-between px-2.5 py-2 rounded-xl text-xs cursor-pointer transition ${
                        s.id === currentSessionId
                          ? "bg-indigo-500/15 text-white border border-indigo-500/30"
                          : "text-zinc-400 hover:bg-white/[0.05] hover:text-zinc-200 border border-transparent"
                      }`}
                    >
                      <div className="flex items-center gap-2 min-w-0 pr-2">
                        <MessageSquare className="w-3.5 h-3.5 shrink-0 opacity-70" />
                        <span className="truncate">{s.title}</span>
                      </div>
                      <button
                        onClick={(e) => handleDeleteSession(e, s.id)}
                        title="Delete chat"
                        className="opacity-0 group-hover:opacity-100 text-zinc-400 hover:text-rose-400 p-0.5 rounded transition cursor-pointer"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          <div className="text-[11px] text-zinc-500 border-t border-white/[0.08] pt-3 mt-4 space-y-1">
            <div>
              Model: <span className="text-zinc-300 font-medium">{modelName}</span>
            </div>
            <div className="text-[10px] text-zinc-500">
              Strict Grounded Mode • Zero External Guessing
            </div>
          </div>
        </div>
      </aside>

      {/* Main Chat Area */}
      <main className="relative z-10 flex-1 flex flex-col min-w-0">
        <header className="h-14 border-b border-white/[0.08] bg-zinc-950/60 backdrop-blur-md px-4 sm:px-6 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setIsSidebarOpen((prev) => !prev)}
              title={isSidebarOpen ? "Hide sidebar" : "Show sidebar"}
              className="p-2 rounded-xl bg-white/[0.04] hover:bg-white/[0.08] border border-white/[0.08] text-zinc-300 hover:text-white transition cursor-pointer"
            >
              <PanelLeft className="w-4 h-4" />
            </button>
            <div className="text-sm font-semibold text-zinc-100 tracking-tight">
              Document &amp; Visual RAG Assistant
            </div>
          </div>

          <div className="inline-flex items-center gap-2 text-[11px] font-medium text-emerald-300 bg-emerald-500/10 border border-emerald-500/25 px-3 py-1 rounded-full">
            <ShieldCheck className="w-3.5 h-3.5 text-emerald-400" />
            <span className="hidden sm:inline">Pure Document RAG • Strictly Grounded</span>
            <span className="sm:hidden">Strict RAG</span>
          </div>
        </header>

        {/* Scrollable Chat Messages */}
        <div className="flex-1 overflow-y-auto hover-scrollbar p-4 sm:p-6 space-y-6">
          {messages.length === 0 ? (
            <div className="h-full flex flex-col items-center justify-center text-center max-w-xl mx-auto space-y-5 px-4">
              <div className="w-14 h-14 rounded-2xl bg-gradient-to-br from-indigo-500/25 to-violet-600/25 border border-indigo-400/30 flex items-center justify-center text-indigo-300 shadow-lg shadow-indigo-500/10">
                <Sparkles className="w-7 h-7" />
              </div>

              <div className="space-y-2">
                <h2 className="text-xl sm:text-2xl font-bold tracking-tight text-white">
                  Ask strictly from your Documents &amp; Images
                </h2>
                <p className="text-xs sm:text-sm text-zinc-400 leading-relaxed">
                  Upload PDFs (including scanned pages), Word, PowerPoint, Excel, CSV, HTML,
                  or Images, or index a webpage URL. Answers are grounded strictly in your uploaded
                  knowledge base — unrelated external questions are refused.
                </p>
              </div>

              <div className="flex flex-wrap justify-center gap-2 pt-1">
                {STARTER_PROMPTS.map((sample) => (
                  <button
                    key={sample}
                    type="button"
                    onClick={() => submitQuery(sample)}
                    className="text-xs px-3.5 py-2 rounded-xl bg-white/[0.04] hover:bg-indigo-500/15 border border-white/[0.08] hover:border-indigo-400/40 text-zinc-300 hover:text-white transition cursor-pointer"
                  >
                    {sample}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <div className="max-w-4xl mx-auto space-y-5">
              {messages.map((msg, idx) => (
                <div
                  key={idx}
                  className={`flex gap-3 ${msg.role === "user" ? "justify-end" : "justify-start"}`}
                >
                  {msg.role === "assistant" && (
                    <div className="w-8 h-8 rounded-xl bg-indigo-500/15 border border-indigo-500/30 flex items-center justify-center text-indigo-300 shrink-0 mt-1">
                      <Bot className="w-4 h-4" />
                    </div>
                  )}

                  <div
                    className={`max-w-2xl sm:max-w-3xl rounded-2xl px-4 py-3.5 text-sm leading-relaxed ${
                      msg.role === "user"
                        ? "bg-gradient-to-br from-indigo-600 to-violet-600 text-white shadow-md shadow-indigo-600/20"
                        : "bg-zinc-900/75 backdrop-blur-sm border border-white/[0.08] text-zinc-200 shadow-sm"
                    }`}
                  >
                    {msg.role === "user" ? (
                      <div className="whitespace-pre-wrap">{msg.content}</div>
                    ) : (
                      <div className="space-y-2">
                        <ReactMarkdown
                          remarkPlugins={[remarkGfm]}
                          components={{
                            p: ({ children }) => (
                              <p className="mb-2 last:mb-0 leading-relaxed">{children}</p>
                            ),
                            ul: ({ children }) => (
                              <ul className="list-disc pl-5 space-y-1 mb-2">{children}</ul>
                            ),
                            ol: ({ children }) => (
                              <ol className="list-decimal pl-5 space-y-1 mb-2">{children}</ol>
                            ),
                            li: ({ children }) => <li className="text-zinc-200">{children}</li>,
                            strong: ({ children }) => (
                              <strong className="font-semibold text-white">{children}</strong>
                            ),
                            table: ({ children }) => (
                              <div className="overflow-x-auto hover-scrollbar my-2 rounded-lg border border-white/10">
                                <table className="w-full text-xs text-left border-collapse">
                                  {children}
                                </table>
                              </div>
                            ),
                            th: ({ children }) => (
                              <th className="bg-white/[0.06] px-3 py-1.5 font-semibold text-zinc-200 border-b border-white/10">
                                {children}
                              </th>
                            ),
                            td: ({ children }) => (
                              <td className="px-3 py-1.5 border-b border-white/[0.05] text-zinc-300">
                                {children}
                              </td>
                            ),
                            a: ({ href, children }) => (
                              <a
                                href={href}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="text-indigo-400 underline hover:text-indigo-300"
                              >
                                {children}
                              </a>
                            ),
                            code: ({ children }) => (
                              <code className="bg-zinc-800/90 text-emerald-300 px-1.5 py-0.5 rounded text-xs font-mono">
                                {children}
                              </code>
                            ),
                            pre: ({ children }) => (
                              <pre className="bg-zinc-950 border border-white/10 p-3 rounded-xl overflow-x-auto hover-scrollbar text-xs my-2">
                                {children}
                              </pre>
                            ),
                          }}
                        >
                          {msg.content}
                        </ReactMarkdown>

                        <div className="flex justify-end pt-1">
                          <button
                            onClick={() => handleCopy(msg.content, idx)}
                            className="inline-flex items-center gap-1 text-[11px] text-zinc-500 hover:text-zinc-200 transition cursor-pointer"
                          >
                            {copiedIdx === idx ? (
                              <>
                                <Check className="w-3 h-3 text-emerald-400" />
                                <span className="text-emerald-400">Copied</span>
                              </>
                            ) : (
                              <>
                                <Copy className="w-3 h-3" />
                                <span>Copy</span>
                              </>
                            )}
                          </button>
                        </div>
                      </div>
                    )}

                    {msg.sources && msg.sources.length > 0 && (
                      <div className="mt-3 pt-2.5 border-t border-white/[0.08] flex flex-wrap gap-1.5">
                        {msg.sources.map((src, sIdx) =>
                          src.url ? (
                            <a
                              key={sIdx}
                              href={src.url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="inline-flex items-center gap-1.5 text-[11px] px-2.5 py-1 rounded-lg bg-white/[0.04] hover:bg-white/[0.08] text-indigo-300 border border-white/10 max-w-xs"
                            >
                              {getSourceIcon(src.source_type)}
                              <span className="truncate">{src.title}</span>
                            </a>
                          ) : (
                            <span
                              key={sIdx}
                              className="inline-flex items-center gap-1.5 text-[11px] px-2.5 py-1 rounded-lg bg-white/[0.04] text-zinc-200 border border-white/10 max-w-xs"
                            >
                              {getSourceIcon(src.source_type)}
                              <span className="truncate">{src.title}</span>
                            </span>
                          )
                        )}
                      </div>
                    )}
                  </div>
                </div>
              ))}

              {isLoading && (
                <div className="flex gap-3 justify-start">
                  <div className="w-8 h-8 rounded-xl bg-indigo-500/15 border border-indigo-500/30 flex items-center justify-center text-indigo-300 shrink-0">
                    <Bot className="w-4 h-4 animate-pulse" />
                  </div>
                  <div className="bg-zinc-900/75 border border-white/[0.08] rounded-2xl px-4 py-3 text-xs text-zinc-300 flex items-center gap-2">
                    <span className="w-2 h-2 rounded-full bg-indigo-400 animate-ping" />
                    <span>{loadingStatus}</span>
                  </div>
                </div>
              )}

              <div ref={messagesEndRef} />
            </div>
          )}
        </div>

        {/* Input Form with Voice/Mic Support */}
        <form
          onSubmit={handleSendMessage}
          className="p-4 border-t border-white/[0.08] bg-zinc-950/70 backdrop-blur-md"
        >
          <div className="max-w-4xl mx-auto space-y-2">
            {voiceError && (
              <div className="text-[11px] text-amber-300 bg-amber-500/10 border border-amber-500/25 px-3 py-1.5 rounded-lg">
                {voiceError}
              </div>
            )}

            <div className="flex items-center gap-2 bg-zinc-900/90 border border-white/10 focus-within:border-indigo-500/70 rounded-2xl p-1.5 shadow-lg shadow-black/20 transition">
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder={
                  isListening
                    ? "Listening... speak your question"
                    : "Ask a question from your uploaded documents, images, or URLs..."
                }
                className="flex-1 bg-transparent px-3 py-2 text-sm text-white placeholder-zinc-500 focus:outline-none min-w-0"
              />

              {/* Voice Language Selector (EN / HI) */}
              <button
                type="button"
                onClick={() => setVoiceLang((prev) => (prev === "en-IN" ? "hi-IN" : "en-IN"))}
                title="Switch voice recognition language (English / Hindi)"
                className="px-2 py-1.5 rounded-lg bg-white/[0.04] hover:bg-white/[0.09] text-[10px] font-semibold text-zinc-400 hover:text-zinc-200 border border-white/[0.06] transition cursor-pointer shrink-0"
              >
                {voiceLang === "en-IN" ? "EN" : "HI"}
              </button>

              {/* Microphone Button */}
              <button
                type="button"
                onClick={toggleVoiceInput}
                title={isListening ? "Stop voice input" : "Speak your query"}
                className={`p-2.5 rounded-xl border transition cursor-pointer shrink-0 ${
                  isListening
                    ? "bg-rose-500/20 border-rose-500/50 text-rose-300 animate-pulse shadow-md shadow-rose-500/20"
                    : "bg-white/[0.04] hover:bg-white/[0.09] border-white/[0.08] text-zinc-300 hover:text-white"
                }`}
              >
                {isListening ? <MicOff className="w-4 h-4" /> : <Mic className="w-4 h-4" />}
              </button>

              {/* Send Button */}
              <button
                type="submit"
                disabled={isLoading || !query.trim()}
                className="px-4 py-2.5 rounded-xl bg-gradient-to-r from-indigo-600 to-violet-600 hover:from-indigo-500 hover:to-violet-500 text-xs font-semibold text-white transition cursor-pointer disabled:opacity-40 inline-flex items-center gap-1.5 shrink-0 shadow-md shadow-indigo-600/20"
              >
                <Send className="w-3.5 h-3.5" />
                <span className="hidden sm:inline">Send</span>
              </button>
            </div>
          </div>
        </form>
      </main>
    </div>
  );
}
