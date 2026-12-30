"use client";

import React, { useState } from "react";
import { ProfileUpdateSchema } from "@/lib/schemas";
import { apiRequest } from "@/lib/api";

export default function OnboardingPage() {
  const [displayName, setDisplayName] = useState("");
  const [gender, setGender] = useState<"MALE" | "FEMALE">("FEMALE");
  const [interestedIn, setInterestedIn] = useState<"MALE" | "FEMALE" | "BOTH">("MALE");
  const [intent, setIntent] = useState<"DATING" | "FRIENDSHIP" | "BOTH">("BOTH");
  const [city, setCity] = useState("San Francisco, CA");
  const [bio, setBio] = useState("");
  const [heightCm, setHeightCm] = useState<string>("");
  const [weightKg, setWeightKg] = useState<string>("");
  const [shareMetrics, setShareMetrics] = useState(false);
  const [savedMsg, setSavedMsg] = useState<string | null>(null);

  async function saveProfile(e: React.FormEvent) {
    e.preventDefault();
    const parsed = ProfileUpdateSchema.parse({
      display_name: displayName,
      gender,
      interested_in: interestedIn,
      intent,
      city,
      coarse_lat: 37.8,
      coarse_lon: -122.4,
      bio,
      is_hidden: false,
      height_cm: heightCm ? Number(heightCm) : null,
      weight_kg: weightKg ? Number(weightKg) : null,
      share_height_weight: shareMetrics,
    });
    await apiRequest("/profile", {
      method: "PUT",
      body: JSON.stringify(parsed),
    });
    setSavedMsg("Profile saved with coarse geohash and privacy settings.");
  }

  return (
    <main className="mx-auto max-w-2xl px-4 py-10">
      <h1 className="text-2xl font-bold text-white">Profile & Onboarding Wizard</h1>
      <p className="mt-1 text-sm text-slate-400">
        Up to 6 photos (EXIF/GPS stripped server-side). Height and weight are private by default and never affect your compatibility score.
      </p>
      <form onSubmit={saveProfile} className="mt-6 space-y-4 rounded-2xl bg-slate-900 p-6">
        {savedMsg && <div className="rounded-lg bg-emerald-950 p-3 text-xs text-emerald-300">{savedMsg}</div>}
        <input
          type="text"
          placeholder="Display Name"
          value={displayName}
          onChange={(e) => setDisplayName(e.target.value)}
          className="w-full rounded-lg bg-slate-800 px-3 py-2 text-sm text-white"
        />
        <div className="grid grid-cols-3 gap-3">
          <select
            value={gender}
            onChange={(e) => {
              const g = e.target.value as "MALE" | "FEMALE";
              setGender(g);
              setInterestedIn(g === "MALE" ? "FEMALE" : "MALE");
            }}
            className="rounded-lg bg-slate-800 px-3 py-2 text-sm text-white"
          >
            <option value="FEMALE">Female</option>
            <option value="MALE">Male</option>
          </select>
          <select
            value={interestedIn}
            onChange={(e) => setInterestedIn(e.target.value as "MALE" | "FEMALE" | "BOTH")}
            className="rounded-lg bg-slate-800 px-3 py-2 text-sm text-white"
          >
            <option value="MALE">Interested in Men</option>
            <option value="FEMALE">Interested in Women</option>
            <option value="BOTH">Interested in Both</option>
          </select>
          <select
            value={intent}
            onChange={(e) => setIntent(e.target.value as "DATING" | "FRIENDSHIP" | "BOTH")}
            className="rounded-lg bg-slate-800 px-3 py-2 text-sm text-white"
          >
            <option value="DATING">Dating</option>
            <option value="FRIENDSHIP">Friendship</option>
            <option value="BOTH">Dating & Friendship</option>
          </select>
        </div>
        <textarea
          maxLength={500}
          rows={4}
          placeholder="Bio (max 500 characters)"
          value={bio}
          onChange={(e) => setBio(e.target.value)}
          className="w-full rounded-lg bg-slate-800 p-3 text-sm text-white"
        />
        <div className="grid grid-cols-2 gap-3">
          <input
            type="number"
            min={100}
            max={250}
            placeholder="Optional Height (cm) - Private"
            value={heightCm}
            onChange={(e) => setHeightCm(e.target.value)}
            className="rounded-lg bg-slate-800 px-3 py-2 text-sm text-white"
          />
          <input
            type="number"
            min={30}
            max={300}
            placeholder="Optional Weight (kg) - Private"
            value={weightKg}
            onChange={(e) => setWeightKg(e.target.value)}
            className="rounded-lg bg-slate-800 px-3 py-2 text-sm text-white"
          />
        </div>
        <label className="flex items-center gap-2 text-xs text-slate-300">
          <input
            type="checkbox"
            checked={shareMetrics}
            onChange={(e) => setShareMetrics(e.target.checked)}
          />
          Publicly show my height and weight on my profile card (off by default)
        </label>
        <button
          type="submit"
          className="rounded-xl bg-rose-600 px-6 py-2.5 text-sm font-semibold text-white hover:bg-rose-500"
        >
          Save Profile
        </button>
      </form>
    </main>
  );
}
