"use client";

import React, { useState, useMemo } from "react";
import { ArticleSummary } from "@/lib/api";
import {
  Sparkles,
  BookOpen,
  Search,
  SlidersHorizontal,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  FolderOpen,
  Trash2,
  Image as ImageIcon,
} from "lucide-react";

interface LeftSidebarProps {
  topic: string;
  setTopic: (topic: string) => void;
  tone: string;
  setTone: (tone: string) => void;
  audience: string;
  setAudience: (audience: string) => void;
  targetLength: string;
  setTargetLength: (length: string) => void;
  isSubmitting: boolean;
  activeRunId: string | null;
  onSubmit: (e: React.FormEvent) => void;
  articles: ArticleSummary[];
  selectedArticleId: number | null;
  onSelectArticle: (id: number) => void;
  onDeleteArticle?: (id: number) => void;
  onOpenVisualLibrary?: () => void;
  onNewTopic?: () => void;
  isCollapsed: boolean;
  onToggleCollapse: () => void;
}

const PRESET_TOPICS = [
  "Autonomous Multi-Agent AI Systems: 2026 Architecture",
  "Quantum Computing Advancements in Post-RSA Cryptography",
  "High-Throughput Event-Driven Microservices in Rust & Go",
  "Zero-Knowledge Proofs in Enterprise Cloud Security",
];

export function LeftSidebar({
  topic,
  setTopic,
  tone,
  setTone,
  audience,
  setAudience,
  targetLength,
  setTargetLength,
  isSubmitting,
  activeRunId,
  onSubmit,
  articles,
  selectedArticleId,
  onSelectArticle,
  onDeleteArticle,
  onOpenVisualLibrary,
  onNewTopic,
  isCollapsed,
  onToggleCollapse,
}: LeftSidebarProps) {
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");

  const filteredArticles = useMemo(() => {
    if (!searchQuery.trim()) return articles;
    const q = searchQuery.toLowerCase();
    return articles.filter(
      (a) =>
        a.topic.toLowerCase().includes(q) ||
        a.tone?.toLowerCase().includes(q) ||
        a.audience?.toLowerCase().includes(q)
    );
  }, [articles, searchQuery]);

  if (isCollapsed) {
    return (
      <div className="hidden lg:flex flex-col items-center gap-4 p-3 bg-surface border border-border rounded-2xl text-muted-foreground hover:text-foreground transition shadow-sm w-14 shrink-0">
        <button
          type="button"
          onClick={onToggleCollapse}
          className="p-1.5 hover:bg-surface-raised rounded-lg text-foreground transition cursor-pointer"
          title="Expand Research Workspace Sidebar"
          aria-label="Expand Research Workspace Sidebar"
        >
          <ChevronRight className="w-5 h-5 text-accent" />
        </button>
        <span className="text-[10px] font-mono uppercase tracking-widest [writing-mode:vertical-rl] rotate-180 text-muted-foreground font-semibold">
          Articles & Controls ({articles.length})
        </span>
      </div>
    );
  }

  return (
    <aside className="w-full lg:w-80 xl:w-88 shrink-0 flex flex-col gap-4 text-foreground lg:max-h-full lg:overflow-y-auto pr-0.5">
      {/* 1. Research Commission Box */}
      <div className="bg-surface border border-border rounded-3xl p-5 md:p-6 shadow-sm premium-shadow">
        <div className="flex items-center justify-between mb-3.5 pb-2.5 border-b border-border">
          <h2 className="text-xs font-bold uppercase tracking-wider text-foreground flex items-center gap-2">
            <Sparkles className="w-4 h-4 text-accent" aria-hidden="true" />
            Commission Research
          </h2>
          <button
            type="button"
            onClick={onToggleCollapse}
            className="hidden lg:block p-1 text-muted-foreground hover:text-foreground rounded-lg hover:bg-surface-raised transition cursor-pointer"
            title="Collapse Sidebar"
            aria-label="Collapse Sidebar"
          >
            <ChevronLeft className="w-4 h-4" />
          </button>
        </div>

        <form onSubmit={onSubmit} className="space-y-3.5">
          <button
            type="button"
            onClick={() => {
              onNewTopic?.();
              requestAnimationFrame(() => {
                const el = document.querySelector<HTMLInputElement>('input[aria-label="Research topic"]');
                el?.focus();
                el?.scrollIntoView({ behavior: "smooth", block: "center" });
              });
            }}
            className="w-full py-2.5 px-3 bg-surface-raised hover:bg-surface border border-border hover:border-accent/50 rounded-xl text-xs font-medium text-foreground transition flex items-center justify-center gap-2 cursor-pointer"
          >
            <Sparkles className="w-3.5 h-3.5 text-accent" />
            <span>New Research Topic</span>
          </button>

          {/* Preset Topics */}
          <div>
            <span className="text-[10px] font-bold text-muted-foreground uppercase tracking-wider block mb-1.5 font-mono">
              Suggested Topics
            </span>
            <div className="flex flex-col gap-1.5">
              {PRESET_TOPICS.map((preset, idx) => (
                <button
                  key={idx}
                  type="button"
                  onClick={() => setTopic(preset)}
                  className="text-left px-2.5 py-1.5 bg-surface-raised/70 hover:bg-accent-soft text-foreground/90 hover:text-accent rounded-lg text-xs truncate transition border border-border hover:border-accent/30 cursor-pointer"
                >
                  {preset}
                </button>
              ))}
            </div>
          </div>

          {/* Tone & Audience Options */}
          <div>
            <button
              type="button"
              onClick={() => setShowAdvanced(!showAdvanced)}
              aria-expanded={showAdvanced}
              className="flex items-center justify-between w-full py-1 text-xs text-muted-foreground hover:text-foreground transition cursor-pointer"
            >
              <span className="flex items-center gap-1.5 font-medium">
                <SlidersHorizontal className="w-3.5 h-3.5 text-accent" aria-hidden="true" />
                Tone & Scope Controls
              </span>
              <ChevronDown
                className={`w-3.5 h-3.5 transition-transform ${showAdvanced ? "rotate-180" : ""}`}
                aria-hidden="true"
              />
            </button>

            {showAdvanced && (
              <div className="pt-3 space-y-2.5 border-t border-border mt-2">
                <div>
                  <label htmlFor="tone-select-box" className="block text-[11px] text-muted-foreground mb-1">
                    Tone of Voice
                  </label>
                  <select
                    id="tone-select-box"
                    value={tone}
                    onChange={(e) => setTone(e.target.value)}
                    className="w-full p-2 bg-surface-raised border border-border rounded-xl text-xs text-foreground focus:outline-none focus:ring-1 focus:ring-accent"
                  >
                    <option>Professional & Authoritative</option>
                    <option>Engaging & Accessible</option>
                    <option>Academic & Rigorous</option>
                    <option>Executive Brief</option>
                  </select>
                </div>

                <div>
                  <label htmlFor="audience-select-box" className="block text-[11px] text-muted-foreground mb-1">
                    Target Audience
                  </label>
                  <select
                    id="audience-select-box"
                    value={audience}
                    onChange={(e) => setAudience(e.target.value)}
                    className="w-full p-2 bg-surface-raised border border-border rounded-xl text-xs text-foreground focus:outline-none focus:ring-1 focus:ring-accent"
                  >
                    <option>Software Engineers & Developers</option>
                    <option>CTOs & Tech Leaders</option>
                    <option>Product Managers</option>
                    <option>General Tech Enthusiasts</option>
                  </select>
                </div>

                <div>
                  <label htmlFor="length-select-box" className="block text-[11px] text-muted-foreground mb-1">
                    Target Depth
                  </label>
                  <select
                    id="length-select-box"
                    value={targetLength}
                    onChange={(e) => setTargetLength(e.target.value)}
                    className="w-full p-2 bg-surface-raised border border-border rounded-xl text-xs text-foreground focus:outline-none focus:ring-1 focus:ring-accent"
                  >
                    <option>Quick Brief (800 - 1,200 words)</option>
                    <option>Standard Blog (1,500 - 2,000 words)</option>
                    <option>Deep Dive (2,500 - 3,500 words)</option>
                  </select>
                </div>
              </div>
            )}
          </div>

          {/* Launch Button */}
          <button
            type="submit"
            disabled={isSubmitting || !!activeRunId || !topic.trim()}
            className="w-full py-2.5 px-4 bg-accent hover:bg-accent-hover disabled:opacity-50 text-accent-foreground font-semibold rounded-xl text-xs transition shadow-sm flex items-center justify-center gap-2 cursor-pointer disabled:cursor-not-allowed"
          >
            <Sparkles className="w-4 h-4" aria-hidden="true" />
            <span>{isSubmitting ? "Dispatching Squad…" : "Launch Research Squad"}</span>
          </button>
        </form>
      </div>

      {/* 2. Visual Library Shortcut Tab */}
      {onOpenVisualLibrary && (
        <button
          type="button"
          onClick={onOpenVisualLibrary}
          className="w-full flex items-center justify-between p-3.5 bg-signal-soft border border-signal/40 rounded-3xl text-xs font-semibold text-signal transition cursor-pointer shadow-sm soft-glow-signal"
        >
          <div className="flex items-center gap-2.5">
            <div className="p-1.5 bg-signal/20 rounded-lg">
              <ImageIcon className="w-4 h-4" />
            </div>
            <span>Visual Evidence Library</span>
          </div>
          <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-signal/15 border border-signal/30">
            Explorer
          </span>
        </button>
      )}

      {/* 3. Articles Library with Search & Filtering */}
      <div className="bg-surface border border-border rounded-3xl p-5 md:p-6 shadow-sm premium-shadow flex-1 flex flex-col min-h-[280px]">
        <div className="flex items-center justify-between mb-3 pb-2.5 border-b border-border">
          <h3 className="text-xs font-bold uppercase tracking-wider text-foreground flex items-center gap-2">
            <BookOpen className="w-3.5 h-3.5 text-accent" aria-hidden="true" />
            Articles Library
            <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-surface-raised text-accent border border-border">
              {articles.length}
            </span>
          </h3>
        </div>

        {/* Search Bar */}
        <div className="relative mb-3">
          <Search className="w-3.5 h-3.5 text-muted-foreground absolute left-3 top-2.5" />
          <input
            type="text"
            placeholder="Search articles & topics…"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full pl-8 pr-3 py-1.5 bg-surface-raised border border-border rounded-xl text-xs text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-accent/40 focus:border-accent transition"
          />
        </div>

        {/* Articles List */}
        <div className="space-y-1.5 overflow-y-auto max-h-[380px] pr-1 flex-1">
          {filteredArticles.map((article) => {
            const isSelected = selectedArticleId === article.id;
            return (
              <div
                key={article.id}
                className={`group flex items-center justify-between p-2.5 rounded-xl transition ${
                  isSelected
                    ? "bg-accent-soft border border-accent/60 text-foreground shadow-sm soft-glow-accent"
                    : "hover:bg-surface-raised text-foreground border border-transparent hover:border-border"
                }`}
              >
                <button
                  type="button"
                  onClick={() => onSelectArticle(article.id)}
                  className="flex-1 text-left cursor-pointer overflow-hidden pr-2"
                >
                  <h4 className={`text-xs font-semibold line-clamp-2 mb-1 leading-snug ${isSelected ? "text-accent" : "text-foreground"}`}>
                    {article.topic}
                  </h4>
                  <div className="flex items-center gap-2 text-[10px] text-muted-foreground font-mono">
                    <span>{article.word_count.toLocaleString()} words</span>
                    <span>•</span>
                    <span>{article.created_at?.split("T")[0] || article.created_at}</span>
                  </div>
                </button>
                {onDeleteArticle && (
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      onDeleteArticle(article.id);
                    }}
                    title="Delete article (free up space)"
                    aria-label={`Delete article: ${article.topic}`}
                    className="opacity-100 sm:opacity-0 sm:group-hover:opacity-100 sm:group-focus-within:opacity-100 focus-visible:opacity-100 p-1.5 hover:bg-red-500/10 text-muted-foreground hover:text-red-500 rounded-lg transition"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                )}
              </div>
            );
          })}

          {filteredArticles.length === 0 && (
            <div className="p-8 text-center text-xs text-muted-foreground italic flex flex-col items-center gap-2">
              <FolderOpen className="w-6 h-6 text-muted-foreground" />
              <span>{searchQuery ? "No matching articles found." : "No articles recorded yet."}</span>
            </div>
          )}
        </div>
      </div>
    </aside>
  );
}
