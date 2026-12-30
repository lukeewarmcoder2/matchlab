"use client";

import React, { useEffect, useState } from "react";
import { MatchCard, MatchCardProps } from "@/components/MatchCard";
import { apiRequest } from "@/lib/api";

export default function MatchesFeedPage() {
  const [items, setItems] = useState<Array<Pick<MatchCardProps, "candidate" | "compatibility">>>([]);
  const [mutualBanner, setMutualBanner] = useState<string | null>(null);

  useEffect(() => {
    apiRequest<{ items: Array<Pick<MatchCardProps, "candidate" | "compatibility">> }>("/matches")
      .then((res) => setItems(res.items))
      .catch(() => {});
  }, []);

  async function handleSwipe(targetUserId: string, action: "LIKE" | "PASS") {
    const res = await apiRequest<{ is_mutual_match: boolean; match_id?: string }>("/swipes", {
      method: "POST",
      body: JSON.stringify({ target_user_id: targetUserId, action }),
    });
    if (res.is_mutual_match) {
      setMutualBanner(`It's a Mutual Match! Chat unlocked (#${res.match_id}).`);
    }
    setItems((prev) => prev.filter((x) => x.candidate.user_id !== targetUserId));
  }

  async function handleReport(targetUserId: string) {
    await apiRequest("/reports", {
      method: "POST",
      body: JSON.stringify({
        reported_user_id: targetUserId,
        reason: "Inappropriate profile content",
        details: "Submitted from match feed safety control",
      }),
    });
    setItems((prev) => prev.filter((x) => x.candidate.user_id !== targetUserId));
  }

  return (
    <main className="mx-auto max-w-3xl px-4 py-10 space-y-6">
      <header className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-white">Ranked Compatibility Feed</h1>
          <p className="text-sm text-slate-400">
            Mutual geometric mean score: √(score(A→B) × score(B→A))
          </p>
        </div>
      </header>
      {mutualBanner && (
        <div className="rounded-xl bg-emerald-950 border border-emerald-700 p-4 text-sm text-emerald-200">
          {mutualBanner}
        </div>
      )}
      <div className="space-y-4">
        {items.map((item) => (
          <MatchCard
            key={item.candidate.user_id}
            candidate={item.candidate}
            compatibility={item.compatibility}
            onLike={(id) => handleSwipe(id, "LIKE")}
            onPass={(id) => handleSwipe(id, "PASS")}
            onReport={handleReport}
          />
        ))}
      </div>
    </main>
  );
}
