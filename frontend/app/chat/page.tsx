"use client";

import React, { useState } from "react";
import { apiRequest } from "@/lib/api";

export default function ChatPage() {
  const [matchId, setMatchId] = useState("");
  const [messages, setMessages] = useState<Array<{ id: string; sender_id: string; content: string }>>([]);
  const [draft, setDraft] = useState("");

  async function sendMessage(e: React.FormEvent) {
    e.preventDefault();
    if (!draft.trim() || !matchId) return;
    const msg = await apiRequest<{ id: string; sender_id: string; content: string }>(
      `/chat/${matchId}/messages`,
      {
        method: "POST",
        body: JSON.stringify({ content: draft }),
      }
    );
    setMessages((prev) => [...prev, msg]);
    setDraft("");
  }

  return (
    <main className="mx-auto max-w-2xl px-4 py-10">
      <div className="rounded-xl border border-amber-800/50 bg-amber-950/30 p-3 text-xs text-amber-200">
        <strong>Dating Safety Tip:</strong> Keep conversations on MatchLab until you feel comfortable, meet in public spaces first, and never share financial information.
      </div>
      <div className="mt-4 flex gap-2">
        <input
          type="text"
          placeholder="Match UUID"
          value={matchId}
          onChange={(e) => setMatchId(e.target.value)}
          className="flex-1 rounded-lg bg-slate-800 px-3 py-2 text-sm text-white"
        />
      </div>
      <div className="mt-4 h-80 overflow-y-auto rounded-2xl border border-slate-800 bg-slate-900 p-4 space-y-2">
        {messages.map((m) => (
          <div key={m.id} className="rounded-xl bg-slate-800 p-3 text-sm text-slate-100">
            {m.content}
          </div>
        ))}
      </div>
      <form onSubmit={sendMessage} className="mt-4 flex gap-2">
        <input
          type="text"
          maxLength={2000}
          placeholder="Write a text-only message..."
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          className="flex-1 rounded-xl bg-slate-800 px-4 py-2.5 text-sm text-white"
        />
        <button
          type="submit"
          className="rounded-xl bg-rose-600 px-5 py-2.5 text-sm font-semibold text-white"
        >
          Send
        </button>
      </form>
    </main>
  );
}
