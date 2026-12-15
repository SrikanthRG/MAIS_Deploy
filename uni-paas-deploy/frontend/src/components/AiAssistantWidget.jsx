/**
 * frontend/src/components/AiAssistantWidget.jsx
 * Ephemeral, Session-Scoped AI Navigation & Live Data Assistant.
 * Floating action button toggling a responsive chat drawer with verified deep links,
 * strict identity injection, and zero-persistence memory.
 */
import React, { useState, useEffect, useRef, useCallback } from "react";
import { useNavigate } from "react-router-dom";
import {
  Bot, X, Send, Trash2, ArrowUpRight, Sparkles,
  AlertTriangle, RefreshCw, MessageSquare
} from "lucide-react";
import { apiRequest } from "../api/client";
import { useAuth } from "../context/AuthContext";

export default function AiAssistantWidget() {
  const { user } = useAuth();
  const navigate = useNavigate();

  const [isOpen, setIsOpen] = useState(false);
  const [messages, setMessages] = useState([]);
  const [inputMsg, setInputMsg] = useState("");
  const [loading, setLoading] = useState(false);
  const [aiMode, setAiMode] = useState("FULL");
  const [isDegraded, setIsDegraded] = useState(false);
  const [isMaintenance, setIsMaintenance] = useState(false);
  const [errorMsg, setErrorMsg] = useState(null);

  const messagesEndRef = useRef(null);
  const currentUserId = user?.id;

  // Strict Session Isolation in React:
  // Purge local messages whenever the authenticated user changes or logs out.
  // NEVER persist chat messages in localStorage or sessionStorage.
  useEffect(() => {
    setMessages([]);
    setInputMsg("");
    setAiMode("FULL");
    setIsDegraded(false);
    setIsMaintenance(false);
    setErrorMsg(null);
  }, [currentUserId]);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  };

  useEffect(() => {
    if (isOpen) {
      scrollToBottom();
    }
  }, [messages, isOpen]);

  // Sync ephemeral conversation history and live AI mode from server on drawer open
  const loadHistory = useCallback(async () => {
    if (!isOpen || !user) return;
    setErrorMsg(null);
    try {
      const [histRes, statusRes] = await Promise.all([
        apiRequest("/api/ai-bot/history"),
        apiRequest("/api/ai-bot/status"),
      ]);
      if (histRes?.messages && Array.isArray(histRes.messages)) {
        setMessages(histRes.messages);
      }
      if (statusRes?.mode) {
        const m = String(statusRes.mode).toUpperCase();
        setAiMode(m);
        setIsDegraded(m === "FULL" && statusRes.ollama_online === false);
      }
    } catch (err) {
      if (err.status === 503 || err.isMaintenance) {
        setIsMaintenance(true);
      }
    }
  }, [isOpen, user]);

  useEffect(() => {
    if (isOpen) {
      loadHistory();
    }
  }, [isOpen, loadHistory]);

  const handleSendMessage = async (e) => {
    e.preventDefault();
    const trimmed = inputMsg.trim();
    if (!trimmed || loading || isMaintenance) return;

    const userMessage = {
      role: "user",
      content: trimmed,
      timestamp: new Date().toISOString(),
    };

    setMessages((prev) => [...prev, userMessage]);
    setInputMsg("");
    setLoading(true);
    setErrorMsg(null);

    try {
      const res = await apiRequest("/api/ai-bot/chat", {
        method: "POST",
        body: { message: trimmed },
      });

      if (res.mode) {
        setAiMode(String(res.mode).toUpperCase());
      }
      setIsDegraded(Boolean(res.degraded));

      const botMessage = {
        role: "assistant",
        content: res.reply || "I am unable to formulate a response at this time.",
        links: res.links || [],
        mode: res.mode || aiMode,
        degraded: res.degraded || false,
        data_card: res.data_card || null,
        timestamp: new Date().toISOString(),
      };

      setMessages((prev) => [...prev, botMessage]);
    } catch (err) {
      if (err.status === 503 || err.isMaintenance) {
        setIsMaintenance(true);
      } else {
        setErrorMsg(err.message || "Failed to communicate with AI Assistant.");
      }
    } finally {
      setLoading(false);
    }
  };

  const handleClearHistory = async () => {
    try {
      await apiRequest("/api/ai-bot/history", { method: "DELETE" });
      setMessages([]);
      setIsDegraded(false);
      setErrorMsg(null);
    } catch (err) {
      setErrorMsg("Failed to purge session conversation.");
    }
  };

  const handleLinkClick = (path) => {
    navigate(path);
    // On small screens, close the chat on navigation
    if (window.innerWidth < 640) {
      setIsOpen(false);
    }
  };

  // Only render for authenticated users
  if (!user) return null;

  const modeBadge =
    aiMode === "LIGHTWEIGHT"
      ? {
          text: "Lightweight Navigation",
          cls: "bg-sky-500/20 text-sky-300 border-sky-500/30",
        }
      : isDegraded
      ? {
          text: "Lightweight Fallback (AI Engine Offline)",
          cls: "bg-amber-500/20 text-amber-300 border-amber-500/30",
        }
      : {
          text: "Full AI Mode",
          cls: "bg-emerald-500/20 text-emerald-300 border-emerald-500/30",
        };

  return (
    <>
      {/* ── FLOATING ACTION BUTTON ─────────────────────────────────────── */}
      <button
        onClick={() => setIsOpen(!isOpen)}
        aria-label="Toggle Campus AI Assistant"
        className="fixed bottom-5 right-5 z-50 w-14 h-14 rounded-2xl bg-indigo-600 hover:bg-indigo-500 text-white shadow-2xl shadow-indigo-600/40 flex items-center justify-center transition-all duration-300 hover:scale-105 active:scale-95 border border-indigo-400/30"
      >
        {isOpen ? (
          <X className="w-6 h-6" />
        ) : (
          <div className="relative">
            <Bot className="w-7 h-7" />
            <span className="absolute -top-1 -right-1 w-3 h-3 bg-emerald-400 rounded-full border-2 border-slate-900 animate-pulse" />
          </div>
        )}
      </button>

      {/* ── CHAT DRAWER CONTAINER ──────────────────────────────────────── */}
      {isOpen && (
        <div className="fixed bottom-22 right-5 z-50 w-96 max-w-[calc(100vw-2rem)] h-[32rem] bg-slate-900/95 border border-slate-800 rounded-2xl shadow-2xl backdrop-blur flex flex-col overflow-hidden animate-fadeIn">
          {/* Header */}
          <div className="p-4 bg-slate-800/80 border-b border-slate-800 flex items-center justify-between gap-2">
            <div className="flex items-center gap-2.5 min-w-0">
              <div className="w-8 h-8 rounded-xl bg-indigo-600/20 text-indigo-400 border border-indigo-500/30 flex items-center justify-center shrink-0">
                <Sparkles className="w-4 h-4 text-indigo-400" />
              </div>
              <div className="min-w-0">
                <h3 className="text-xs font-bold text-white tracking-wide flex flex-wrap items-center gap-1.5">
                  <span>TUKE MAIS Assistant</span>
                  <span className={`text-[9px] px-1.5 py-0.5 rounded border font-semibold ${modeBadge.cls}`}>
                    {modeBadge.text}
                  </span>
                </h3>
                <p className="text-[10px] text-slate-400 truncate">Scoped to {user.full_name?.split(" ")[0] || "User"} &bull; Zero Write</p>
              </div>
            </div>

            <div className="flex items-center gap-1">
              <button
                onClick={handleClearHistory}
                title="Clear Session Conversation"
                className="p-1.5 rounded-lg text-slate-400 hover:text-rose-400 hover:bg-slate-700/50 transition"
              >
                <Trash2 className="w-4 h-4" />
              </button>
              <button
                onClick={() => setIsOpen(false)}
                className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-700/50 transition"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
          </div>

          {/* 503 Maintenance Notice */}
          {isMaintenance ? (
            <div className="flex-1 p-6 flex flex-col items-center justify-center text-center">
              <AlertTriangle className="w-10 h-10 text-amber-400 mb-3" />
              <h4 className="text-sm font-bold text-amber-300 mb-1">AI Assistant Unavailable</h4>
              <p className="text-xs text-slate-400 leading-relaxed max-w-xs">
                AI Assistant is currently in scheduled maintenance mode. Core portal features and manual navigation remain unaffected.
              </p>
            </div>
          ) : (
            <>
              {/* Message List */}
              <div className="flex-1 p-4 overflow-y-auto space-y-3 text-xs">
                {messages.length === 0 ? (
                  <div className="h-full flex flex-col items-center justify-center text-center text-slate-500 p-4">
                    <Bot className="w-10 h-10 text-slate-600 mb-2" />
                    <p className="font-semibold text-slate-400 text-xs">How can I help you navigate MAIS?</p>
                    <p className="text-[11px] text-slate-500 mt-1 max-w-xs">
                      Ask about your attendance, fees, hall ticket status, or request deep links to portal pages.
                    </p>
                    <div className="mt-4 flex flex-wrap gap-1.5 justify-center">
                      {["Where do I pay my fees?", "Show my attendance", "When are my exams?"].map((q) => (
                        <button
                          key={q}
                          onClick={() => setInputMsg(q)}
                          className="px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-indigo-300 border border-slate-700 text-[10px] transition"
                        >
                          {q}
                        </button>
                      ))}
                    </div>
                  </div>
                ) : (
                  messages.map((m, idx) => (
                    <div
                      key={idx}
                      className={`flex flex-col ${m.role === "user" ? "items-end" : "items-start"}`}
                    >
                      <div
                        className={`max-w-[85%] rounded-2xl px-3.5 py-2.5 leading-relaxed ${
                          m.role === "user"
                            ? "bg-indigo-600 text-white rounded-br-none shadow"
                            : "bg-slate-800/80 border border-slate-700/60 text-slate-200 rounded-bl-none shadow"
                        }`}
                      >
                        <p className="whitespace-pre-wrap">{m.content}</p>

                        {/* Verified Deep Links */}
                        {m.links && m.links.length > 0 && (
                          <div className="mt-2.5 pt-2 border-t border-slate-700/60 space-y-1">
                            <span className="text-[10px] font-semibold uppercase tracking-wider text-slate-400 block">
                              Verified Navigation Links:
                            </span>
                            <div className="flex flex-wrap gap-1.5">
                              {m.links.map((link, lIdx) => (
                                <button
                                  key={lIdx}
                                  onClick={() => handleLinkClick(link.path)}
                                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-indigo-500/20 hover:bg-indigo-500/30 text-indigo-300 border border-indigo-500/30 text-[11px] font-semibold transition"
                                >
                                  <span>{link.label || link.title || link.path}</span>
                                  <ArrowUpRight className="w-3 h-3 text-indigo-400" />
                                </button>
                              ))}
                            </div>
                          </div>
                        )}
                      </div>
                      <span className="text-[9px] text-slate-500 mt-0.5 px-1 font-mono">
                        {m.timestamp ? new Date(m.timestamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : ""}
                      </span>
                    </div>
                  ))
                )}

                {loading && (
                  <div className="flex items-center gap-2 text-slate-400 p-2">
                    <RefreshCw className="w-3.5 h-3.5 animate-spin text-indigo-400" />
                    <span className="text-[11px]">Consulting MAIS Knowledge Core...</span>
                  </div>
                )}

                {errorMsg && (
                  <div className="p-2.5 rounded-xl bg-rose-500/10 border border-rose-500/20 text-rose-300 text-[11px]">
                    {errorMsg}
                  </div>
                )}

                <div ref={messagesEndRef} />
              </div>

              {/* Input Form */}
              <form onSubmit={handleSendMessage} className="p-3 bg-slate-800/60 border-t border-slate-800">
                <div className="flex items-center gap-2">
                  <input
                    type="text"
                    maxLength={500}
                    value={inputMsg}
                    onChange={(e) => setInputMsg(e.target.value)}
                    placeholder="Ask a question or request page links..."
                    disabled={loading}
                    className="flex-1 bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white placeholder-slate-500 focus:outline-none focus:ring-1 focus:ring-indigo-500"
                  />
                  <button
                    type="submit"
                    disabled={loading || !inputMsg.trim()}
                    className="p-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 disabled:opacity-40 text-white transition shadow"
                  >
                    <Send className="w-4 h-4" />
                  </button>
                </div>
              </form>
            </>
          )}
        </div>
      )}
    </>
  );
}
