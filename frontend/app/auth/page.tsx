"use client";

import React, { useState } from "react";
import { SignupSchema } from "@/lib/schemas";
import { apiRequest, setSessionTokens } from "@/lib/api";

export default function AuthPage() {
  const [mode, setMode] = useState<"login" | "signup">("signup");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [dob, setDob] = useState("1998-05-15");
  const [displayName, setDisplayName] = useState("");
  const [gender, setGender] = useState<"MALE" | "FEMALE">("MALE");
  const [intent, setIntent] = useState<"DATING" | "FRIENDSHIP" | "BOTH">("BOTH");
  const [city, setCity] = useState("San Francisco, CA");
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(null);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setStatus(null);
    try {
      if (mode === "signup") {
        const parsed = SignupSchema.parse({
          email,
          password,
          date_of_birth: dob,
          display_name: displayName,
          gender,
          interested_in: gender === "MALE" ? "FEMALE" : "MALE",
          intent,
          city,
          coarse_lat: 37.8,
          coarse_lon: -122.4,
        });
        const res = await apiRequest<{ access_token: string; csrf_token: string }>(
          "/auth/signup",
          { method: "POST", body: JSON.stringify(parsed) }
        );
        setSessionTokens(res.access_token, res.csrf_token);
        setStatus("Account created and 18+ age verified.");
      } else {
        const res = await apiRequest<{ access_token: string; csrf_token: string }>(
          "/auth/login",
          { method: "POST", body: JSON.stringify({ email, password }) }
        );
        setSessionTokens(res.access_token, res.csrf_token);
        setStatus("Logged in.");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication error");
    }
  }

  return (
    <main className="mx-auto max-w-md px-4 py-12">
      <h1 className="text-2xl font-bold text-white">MatchLab (18+)</h1>
      <div className="mt-4 flex gap-2">
        <button
          type="button"
          onClick={() => setMode("signup")}
          className={`rounded-lg px-4 py-2 text-sm font-semibold ${
            mode === "signup" ? "bg-rose-600 text-white" : "bg-slate-800 text-slate-300"
          }`}
        >
          Sign Up
        </button>
        <button
          type="button"
          onClick={() => setMode("login")}
          className={`rounded-lg px-4 py-2 text-sm font-semibold ${
            mode === "login" ? "bg-rose-600 text-white" : "bg-slate-800 text-slate-300"
          }`}
        >
          Log In
        </button>
      </div>

      <form onSubmit={handleSubmit} className="mt-6 space-y-4 rounded-2xl bg-slate-900 p-6">
        {error && <div className="rounded-lg bg-rose-950 p-3 text-xs text-rose-300">{error}</div>}
        {status && <div className="rounded-lg bg-emerald-950 p-3 text-xs text-emerald-300">{status}</div>}
        <input
          type="email"
          required
          placeholder="Email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          className="w-full rounded-lg bg-slate-800 px-3 py-2 text-sm text-white"
        />
        <input
          type="password"
          required
          placeholder="Password (min 10 chars, Argon2id hashed)"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          className="w-full rounded-lg bg-slate-800 px-3 py-2 text-sm text-white"
        />
        {mode === "signup" && (
          <>
            <label className="block text-xs text-slate-400">
              Date of Birth (18+ strictly enforced server-side)
              <input
                type="date"
                required
                value={dob}
                onChange={(e) => setDob(e.target.value)}
                className="mt-1 w-full rounded-lg bg-slate-800 px-3 py-2 text-sm text-white"
              />
            </label>
            <input
              type="text"
              required
              placeholder="Display Name"
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              className="w-full rounded-lg bg-slate-800 px-3 py-2 text-sm text-white"
            />
            <div className="grid grid-cols-2 gap-3">
              <select
                value={gender}
                onChange={(e) => setGender(e.target.value as "MALE" | "FEMALE")}
                className="rounded-lg bg-slate-800 px-3 py-2 text-sm text-white"
              >
                <option value="MALE">Male</option>
                <option value="FEMALE">Female</option>
              </select>
              <select
                value={intent}
                onChange={(e) => setIntent(e.target.value as "DATING" | "FRIENDSHIP" | "BOTH")}
                className="rounded-lg bg-slate-800 px-3 py-2 text-sm text-white"
              >
                <option value="DATING">Dating</option>
                <option value="FRIENDSHIP">Friendship</option>
                <option value="BOTH">Both</option>
              </select>
            </div>
            <input
              type="text"
              required
              placeholder="City (coarse location only)"
              value={city}
              onChange={(e) => setCity(e.target.value)}
              className="w-full rounded-lg bg-slate-800 px-3 py-2 text-sm text-white"
            />
          </>
        )}
        <button
          type="submit"
          className="w-full rounded-xl bg-rose-600 py-2.5 text-sm font-semibold text-white hover:bg-rose-500"
        >
          {mode === "signup" ? "Create 18+ Account" : "Sign In"}
        </button>
      </form>
    </main>
  );
}
