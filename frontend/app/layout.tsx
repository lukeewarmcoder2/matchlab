import React from "react";

export const metadata = {
  title: "MatchLab — 18+ Science-Backed Dating & Friendship Compatibility",
  description: "Mutual compatibility matching powered by Big Five traits, values, and weighted interests.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-slate-950 text-slate-100 antialiased">
        {children}
      </body>
    </html>
  );
}
