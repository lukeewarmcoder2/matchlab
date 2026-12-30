"use client";

import React, { useState } from "react";
import { QuestionnaireSchema } from "@/lib/schemas";
import { apiRequest } from "@/lib/api";

const TAGS_60 = [
  { id: 1, label: "Tennis", category: "SPORTS" },
  { id: 2, label: "Distance Running", category: "SPORTS" },
  { id: 3, label: "Rock Climbing & Bouldering", category: "SPORTS" },
  { id: 4, label: "Swimming", category: "SPORTS" },
  { id: 5, label: "Yoga & Pilates", category: "SPORTS" },
  { id: 6, label: "Road & Gravel Cycling", category: "SPORTS" },
  { id: 7, label: "Basketball", category: "SPORTS" },
  { id: 8, label: "Martial Arts & Kickboxing", category: "SPORTS" },
  { id: 9, label: "Indie & Alternative Rock", category: "MUSIC" },
  { id: 10, label: "Jazz & Neo-Soul", category: "MUSIC" },
  { id: 11, label: "Classical & Orchestra", category: "MUSIC" },
  { id: 12, label: "Electronic & House", category: "MUSIC" },
  { id: 13, label: "Live Concerts & Festivals", category: "MUSIC" },
  { id: 14, label: "Vinyl Record Collecting", category: "MUSIC" },
  { id: 15, label: "Playing Guitar / Piano", category: "MUSIC" },
  { id: 16, label: "Hip-Hop & R&B", category: "MUSIC" },
  { id: 17, label: "AI & Machine Learning", category: "TECH" },
  { id: 18, label: "Open-Source Software", category: "TECH" },
  { id: 19, label: "Robotics & Hardware Tinkering", category: "TECH" },
  { id: 20, label: "Cybersecurity & Privacy", category: "TECH" },
  { id: 21, label: "UX & Product Design", category: "TECH" },
  { id: 22, label: "Data Science & Visualization", category: "TECH" },
  { id: 23, label: "Startups & Venture Building", category: "TECH" },
  { id: 24, label: "Film & Street Photography", category: "ARTS" },
  { id: 25, label: "Painting & Illustration", category: "ARTS" },
  { id: 26, label: "Pottery & Ceramics", category: "ARTS" },
  { id: 27, label: "Arthouse & Indie Cinema", category: "ARTS" },
  { id: 28, label: "Theater & Stand-up Comedy", category: "ARTS" },
  { id: 29, label: "Poetry & Creative Writing", category: "ARTS" },
  { id: 30, label: "Architecture & Design Museums", category: "ARTS" },
  { id: 31, label: "Salsa & Contemporary Dance", category: "ARTS" },
  { id: 32, label: "Alpine Hiking & Trekking", category: "OUTDOORS" },
  { id: 33, label: "Backcountry Camping", category: "OUTDOORS" },
  { id: 34, label: "Kayaking & Paddleboarding", category: "OUTDOORS" },
  { id: 35, label: "Astronomy & Stargazing", category: "OUTDOORS" },
  { id: 36, label: "Surfing & Ocean Sports", category: "OUTDOORS" },
  { id: 37, label: "Skiing & Snowboarding", category: "OUTDOORS" },
  { id: 38, label: "Botanical Gardens & Birding", category: "OUTDOORS" },
  { id: 39, label: "Specialty Coffee & Espresso", category: "FOOD" },
  { id: 40, label: "Artisan Baking & Pastry", category: "FOOD" },
  { id: 41, label: "Home Cooking & Fermentation", category: "FOOD" },
  { id: 42, label: "Global Street Food Crawl", category: "FOOD" },
  { id: 43, label: "Natural Wine & Craft Cocktails", category: "FOOD" },
  { id: 44, label: "Plant-Based Gastronomy", category: "FOOD" },
  { id: 45, label: "Ramen & Regional Asian Cuisine", category: "FOOD" },
  { id: 46, label: "Farmers Markets & Foraging", category: "FOOD" },
  { id: 47, label: "Strategy Board Games", category: "GAMING" },
  { id: 48, label: "D&D & Tabletop RPGs", category: "GAMING" },
  { id: 49, label: "Chess & Abstract Strategy", category: "GAMING" },
  { id: 50, label: "Story-Driven Indie Games", category: "GAMING" },
  { id: 51, label: "Co-op PC & Console Gaming", category: "GAMING" },
  { id: 52, label: "Retro Arcade & Pinball", category: "GAMING" },
  { id: 53, label: "Pub Trivia & Puzzle Hunts", category: "GAMING" },
  { id: 54, label: "Sci-Fi & Non-Fiction Reading", category: "LIFESTYLE" },
  { id: 55, label: "Language Learning & Exchange", category: "LIFESTYLE" },
  { id: 56, label: "Community Volunteering", category: "LIFESTYLE" },
  { id: 57, label: "Slow Travel & Road Trips", category: "LIFESTYLE" },
  { id: 58, label: "Mindfulness & Breathwork", category: "LIFESTYLE" },
  { id: 59, label: "Dog Fostering & Animal Welfare", category: "LIFESTYLE" },
  { id: 60, label: "Philosophy & Deep Conversations", category: "LIFESTYLE" },
];

const BIG_FIVE_QUESTIONS = [
  "O1: I enjoy exploring abstract ideas and new artistic perspectives.",
  "O2: I seek out unfamiliar cultures, cuisines, and travel experiences.",
  "O3: I love philosophical discussions and theoretical questions.",
  "O4: I prefer creative variety over predictable routines.",
  "C1: I keep my commitments, schedule, and living space organized.",
  "C2: I plan ahead for long-term career and personal goals.",
  "C3: I pay close attention to details and follow through on tasks.",
  "C4: I prefer finishing work before relaxing.",
  "E1: I feel energized after spending time at social gatherings.",
  "E2: I initiate conversations easily with new people.",
  "E3: I enjoy being at the center of group activities.",
  "E4: I prefer active, bustling environments over quiet solitude.",
  "A1: I prioritize empathy and harmony when resolving disagreements.",
  "A2: I go out of my way to support friends and partners.",
  "A3: I assume good intentions in others until proven otherwise.",
  "A4: I value kindness and cooperation over competition.",
  "N1: I often worry about things that might go wrong.",
  "N2: I feel stressed easily when plans change unexpectedly.",
  "N3: I experience strong mood shifts during challenging weeks.",
  "N4: I replay difficult conversations in my head.",
];

export default function QuestionnairePage() {
  const [hobbies, setHobbies] = useState<Record<number, number>>({ 1: 3, 17: 3, 39: 2 });
  const [activities, setActivities] = useState<Record<number, number>>({ 13: 3, 32: 2, 47: 3 });
  const [likert, setLikert] = useState<number[]>([
    4, 5, 4, 4, 4, 4, 4, 4, 3, 4, 3, 3, 5, 4, 4, 5, 2, 2, 2, 2,
  ]);
  const [values, setValues] = useState({
    family_goals: 0.8,
    ambition: 0.85,
    religion_importance: 0.3,
    diet: 0.6,
    smoking: 0.0,
    drinking: 0.3,
    social_energy: 0.65,
    weekend_style: 0.7,
    financial_style: 0.8,
  });
  const [minAge, setMinAge] = useState(22);
  const [maxAge, setMaxAge] = useState(36);
  const [maxDistanceKm, setMaxDistanceKm] = useState(50);
  const [minHeight, setMinHeight] = useState<string>("");
  const [maxHeight, setMaxHeight] = useState<string>("");
  const [smokingDealbreaker, setSmokingDealbreaker] = useState(true);
  const [familyDealbreaker, setFamilyDealbreaker] = useState(false);
  const [saved, setSaved] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  function cycleTag(kind: "HOBBY" | "ACTIVITY", tagId: number) {
    const setter = kind === "HOBBY" ? setHobbies : setActivities;
    setter((prev) => {
      const next = { ...prev };
      const cur = next[tagId] ?? 0;
      if (cur >= 3) {
        delete next[tagId];
      } else {
        next[tagId] = cur + 1;
      }
      return next;
    });
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSaved(null);
    try {
      const dealbreakers: Record<string, number> = {};
      if (smokingDealbreaker) dealbreakers.smoking = 0.2;
      if (familyDealbreaker) dealbreakers.family_goals = 0.35;

      const payload = QuestionnaireSchema.parse({
        hobbies: Object.entries(hobbies).map(([k, v]) => ({
          tag_id: Number(k),
          importance: v,
        })),
        activities: Object.entries(activities).map(([k, v]) => ({
          tag_id: Number(k),
          importance: v,
        })),
        big_five_likert: likert,
        values,
        preferences: {
          min_age: minAge,
          max_age: maxAge,
          max_distance_km: maxDistanceKm,
          min_height_cm: minHeight ? Number(minHeight) : null,
          max_height_cm: maxHeight ? Number(maxHeight) : null,
          dealbreakers,
        },
      });
      await apiRequest("/questionnaire", {
        method: "PUT",
        body: JSON.stringify(payload),
      });
      setSaved("Questionnaire saved and Redis top-N match cache invalidated.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Validation error");
    }
  }

  return (
    <main className="mx-auto max-w-4xl px-4 py-10">
      <h1 className="text-2xl font-bold text-white">Compatibility Questionnaire (60 Tags + 20-Item Big Five)</h1>
      <p className="mt-1 text-sm text-slate-400">
        30% Hobbies (directional coverage) • 25% Big Five (20 Likert items) • 25% Values & Dealbreakers • 20% Activities
      </p>
      <form onSubmit={handleSubmit} className="mt-6 space-y-6 rounded-2xl bg-slate-900 p-6">
        {error && <div className="rounded-lg bg-rose-950 p-3 text-xs text-rose-300">{error}</div>}
        {saved && <div className="rounded-lg bg-emerald-950 p-3 text-xs text-emerald-300">{saved}</div>}

        <div>
          <h2 className="text-sm font-bold text-white">1. Hobbies (60 Curated Tags — Click to cycle ★1..★3)</h2>
          <div className="mt-2 flex flex-wrap gap-1.5">
            {TAGS_60.map((t) => {
              const imp = hobbies[t.id] ?? 0;
              return (
                <button
                  key={`h-${t.id}`}
                  type="button"
                  onClick={() => cycleTag("HOBBY", t.id)}
                  className={`rounded-lg px-2.5 py-1 text-xs ${
                    imp > 0 ? "bg-rose-600 text-white" : "bg-slate-800 text-slate-300"
                  }`}
                >
                  {t.label} {imp > 0 ? `★${imp}` : ""}
                </button>
              );
            })}
          </div>
        </div>

        <div>
          <h2 className="text-sm font-bold text-white">2. Things I Love to Do (60 Curated Tags — Separate Weight)</h2>
          <div className="mt-2 flex flex-wrap gap-1.5">
            {TAGS_60.map((t) => {
              const imp = activities[t.id] ?? 0;
              return (
                <button
                  key={`a-${t.id}`}
                  type="button"
                  onClick={() => cycleTag("ACTIVITY", t.id)}
                  className={`rounded-lg px-2.5 py-1 text-xs ${
                    imp > 0 ? "bg-amber-600 text-white" : "bg-slate-800 text-slate-300"
                  }`}
                >
                  {t.label} {imp > 0 ? `★${imp}` : ""}
                </button>
              );
            })}
          </div>
        </div>

        <div>
          <h2 className="text-sm font-bold text-white">3. 20-Item Big Five Inventory (Likert 1–5)</h2>
          <div className="mt-2 grid grid-cols-1 gap-2 sm:grid-cols-2">
            {BIG_FIVE_QUESTIONS.map((qText, idx) => (
              <div key={qText} className="rounded-lg bg-slate-800/70 p-2.5 text-xs">
                <div className="text-slate-200">{qText}</div>
                <div className="mt-1.5 flex gap-1.5">
                  {[1, 2, 3, 4, 5].map((score) => (
                    <button
                      key={score}
                      type="button"
                      onClick={() =>
                        setLikert((prev) => prev.map((v, i) => (i === idx ? score : v)))
                      }
                      className={`h-6 w-8 rounded text-xs font-bold ${
                        likert[idx] === score
                          ? "bg-indigo-600 text-white"
                          : "bg-slate-700 text-slate-300"
                      }`}
                    >
                      {score}
                    </button>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>

        <div>
          <h2 className="text-sm font-bold text-white">4. Values & Lifestyle (9 Dimensions)</h2>
          <div className="mt-2 grid grid-cols-1 gap-3 sm:grid-cols-3">
            {(Object.keys(values) as Array<keyof typeof values>).map((vk) => (
              <label key={vk} className="block rounded-lg bg-slate-800/70 p-2.5 text-xs text-slate-200">
                {vk.replace("_", " ")}: {Math.round(values[vk] * 100)}%
                <input
                  type="range"
                  min={0}
                  max={100}
                  value={Math.round(values[vk] * 100)}
                  onChange={(e) =>
                    setValues((prev) => ({ ...prev, [vk]: Number(e.target.value) / 100 }))
                  }
                  className="mt-1 w-full"
                />
              </label>
            ))}
          </div>
        </div>

        <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
          <label className="text-xs text-slate-300">
            Min Age
            <input
              type="number"
              min={18}
              max={99}
              value={minAge}
              onChange={(e) => setMinAge(Number(e.target.value))}
              className="mt-1 w-full rounded bg-slate-800 px-2 py-1.5 text-white"
            />
          </label>
          <label className="text-xs text-slate-300">
            Max Age
            <input
              type="number"
              min={18}
              max={99}
              value={maxAge}
              onChange={(e) => setMaxAge(Number(e.target.value))}
              className="mt-1 w-full rounded bg-slate-800 px-2 py-1.5 text-white"
            />
          </label>
          <label className="text-xs text-slate-300">
            Max Radius (km)
            <input
              type="number"
              min={1}
              max={20000}
              value={maxDistanceKm}
              onChange={(e) => setMaxDistanceKm(Number(e.target.value))}
              className="mt-1 w-full rounded bg-slate-800 px-2 py-1.5 text-white"
            />
          </label>
          <label className="text-xs text-slate-300">
            Min Height (5cm bucket, opt-in only)
            <input
              type="number"
              step={5}
              min={100}
              max={250}
              placeholder="e.g. 160"
              value={minHeight}
              onChange={(e) => setMinHeight(e.target.value)}
              className="mt-1 w-full rounded bg-slate-800 px-2 py-1.5 text-white"
            />
          </label>
          <label className="text-xs text-slate-300">
            Max Height (5cm bucket, opt-in only)
            <input
              type="number"
              step={5}
              min={100}
              max={250}
              placeholder="e.g. 190"
              value={maxHeight}
              onChange={(e) => setMaxHeight(e.target.value)}
              className="mt-1 w-full rounded bg-slate-800 px-2 py-1.5 text-white"
            />
          </label>
        </div>

        <div className="flex flex-wrap gap-4">
          <label className="flex items-center gap-2 text-xs text-slate-300">
            <input
              type="checkbox"
              checked={smokingDealbreaker}
              onChange={(e) => setSmokingDealbreaker(e.target.checked)}
            />
            Dealbreaker: Smoking habits difference &gt; 20%
          </label>
          <label className="flex items-center gap-2 text-xs text-slate-300">
            <input
              type="checkbox"
              checked={familyDealbreaker}
              onChange={(e) => setFamilyDealbreaker(e.target.checked)}
            />
            Dealbreaker: Family goals difference &gt; 35%
          </label>
        </div>

        <button
          type="submit"
          className="rounded-xl bg-rose-600 px-6 py-2.5 text-sm font-semibold text-white hover:bg-rose-500"
        >
          Save Questionnaire & Recompute Matches
        </button>
      </form>
    </main>
  );
}
