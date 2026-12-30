"use client";

import React, { useState } from "react";
import { apiRequest, clearSessionTokens } from "@/lib/api";

export default function SettingsPage() {
  const [exportJson, setExportJson] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(null);

  async function handleExport() {
    const data = await apiRequest<Record<string, unknown>>("/account/export");
    setExportJson(JSON.stringify(data, null, 2));
  }

  async function handleDeleteAccount() {
    await apiRequest("/account?immediate_hard_delete=true", { method: "DELETE" });
    clearSessionTokens();
    setStatus("Account and all PII permanently deleted.");
  }

  return (
    <main className="mx-auto max-w-2xl px-4 py-10 space-y-6">
      <h1 className="text-2xl font-bold text-white">Privacy, Safety & GDPR Controls</h1>
      {status && <div className="rounded-xl bg-rose-950 p-4 text-sm text-rose-200">{status}</div>}
      <div className="rounded-2xl border border-slate-800 bg-slate-900 p-6 space-y-4">
        <h2 className="text-lg font-semibold text-white">Data Portability & Right to Erasure</h2>
        <div className="flex gap-3">
          <button
            type="button"
            onClick={handleExport}
            className="rounded-xl bg-slate-800 px-4 py-2 text-sm font-semibold text-white hover:bg-slate-700"
          >
            Export My Data (JSON)
          </button>
          <button
            type="button"
            onClick={handleDeleteAccount}
            className="rounded-xl bg-rose-700 px-4 py-2 text-sm font-semibold text-white hover:bg-rose-600"
          >
            Hard Delete Account & PII
          </button>
        </div>
        {exportJson && (
          <pre className="mt-4 overflow-x-auto rounded-xl bg-slate-950 p-4 text-xs text-emerald-300">
            {exportJson}
          </pre>
        )}
      </div>
    </main>
  );
}
