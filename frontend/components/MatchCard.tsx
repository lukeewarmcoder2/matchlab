"use client";

import React from "react";

export interface MatchCardProps {
  candidate: {
    user_id: string;
    display_name: string;
    age: number;
    gender: "MALE" | "FEMALE";
    intent: "DATING" | "FRIENDSHIP" | "BOTH";
    city: string;
    bio: string;
    photo_verified: boolean;
    height_cm?: number | null;
    weight_kg?: number | null;
    share_height_weight: boolean;
  };
  compatibility: {
    final_score: number;
    score_a_to_b: number;
    score_b_to_a: number;
    hobbies_score: number;
    activities_score: number;
    personality_score: number;
    values_score: number;
    shared_hobbies: string[];
    shared_activities: string[];
    why_you_match: string;
  };
  onLike: (userId: string) => void;
  onPass: (userId: string) => void;
  onReport: (userId: string) => void;
}

export function MatchCard({
  candidate,
  compatibility,
  onLike,
  onPass,
  onReport,
}: MatchCardProps) {
  return (
    <article className="rounded-2xl border border-slate-800 bg-slate-900/90 p-6 shadow-xl">
      <div className="flex items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <h3 className="text-xl font-bold text-white">
              {candidate.display_name}, {candidate.age}
            </h3>
            {candidate.photo_verified && (
              <span className="rounded-full bg-emerald-500/20 px-2.5 py-0.5 text-xs font-medium text-emerald-300">
                Photo Verified
              </span>
            )}
          </div>
          <p className="text-sm text-slate-400">
            {candidate.city} • Intent: {candidate.intent}
          </p>
          {candidate.share_height_weight &&
            (candidate.height_cm || candidate.weight_kg) && (
              <p className="mt-1 text-xs text-slate-500">
                Opt-in Shared Metrics:{" "}
                {candidate.height_cm ? `${candidate.height_cm} cm` : ""}{" "}
                {candidate.weight_kg ? `• ${candidate.weight_kg} kg` : ""}
              </p>
            )}
        </div>
        <div className="text-right">
          <div className="inline-flex items-center rounded-xl bg-rose-500/20 px-3 py-1.5 text-lg font-extrabold text-rose-300">
            {compatibility.final_score.toFixed(1)}% Match
          </div>
          <p className="mt-1 text-xs text-slate-400">
            You→Them {compatibility.score_a_to_b.toFixed(0)}% • Them→You{" "}
            {compatibility.score_b_to_a.toFixed(0)}%
          </p>
        </div>
      </div>

      <p className="mt-4 text-sm leading-relaxed text-slate-200">{candidate.bio}</p>

      <div className="mt-4 rounded-xl bg-indigo-950/50 border border-indigo-800/50 p-3 text-xs text-indigo-200">
        <strong className="font-semibold text-indigo-300">Why you match: </strong>
        {compatibility.why_you_match}
      </div>

      <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
        {[
          { label: "Hobbies (30%)", val: compatibility.hobbies_score },
          { label: "Personality (25%)", val: compatibility.personality_score },
          { label: "Values (25%)", val: compatibility.values_score },
          { label: "Activities (20%)", val: compatibility.activities_score },
        ].map((item) => (
          <div key={item.label} className="rounded-lg bg-slate-800/80 p-2.5">
            <div className="text-xs text-slate-400">{item.label}</div>
            <div className="mt-1 text-sm font-bold text-white">{item.val.toFixed(0)}%</div>
            <div className="mt-1 h-1.5 w-full rounded-full bg-slate-700">
              <div
                className="h-1.5 rounded-full bg-rose-500"
                style={{ width: `${Math.min(100, item.val)}%` }}
              />
            </div>
          </div>
        ))}
      </div>

      <div className="mt-4 flex flex-wrap gap-1.5">
        {compatibility.shared_hobbies.map((tag) => (
          <span
            key={`h-${tag}`}
            className="rounded-full bg-rose-500/15 px-2.5 py-0.5 text-xs text-rose-200"
          >
            {tag}
          </span>
        ))}
        {compatibility.shared_activities.map((tag) => (
          <span
            key={`a-${tag}`}
            className="rounded-full bg-amber-500/15 px-2.5 py-0.5 text-xs text-amber-200"
          >
            {tag}
          </span>
        ))}
      </div>

      <div className="mt-6 flex items-center justify-between border-t border-slate-800 pt-4">
        <button
          type="button"
          onClick={() => onReport(candidate.user_id)}
          className="text-xs text-slate-400 hover:text-rose-400"
        >
          Block / Report Profile
        </button>
        <div className="flex gap-3">
          <button
            type="button"
            onClick={() => onPass(candidate.user_id)}
            className="rounded-xl border border-slate-700 px-4 py-2 text-sm font-semibold text-slate-300 hover:bg-slate-800"
          >
            Pass
          </button>
          <button
            type="button"
            onClick={() => onLike(candidate.user_id)}
            className="rounded-xl bg-rose-600 px-5 py-2 text-sm font-semibold text-white hover:bg-rose-500"
          >
            Like
          </button>
        </div>
      </div>
    </article>
  );
}
