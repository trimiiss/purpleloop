import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "PurpleLoop",
  description: "An attack-and-defend lab for AI agents.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en">
      <body className="bg-zinc-950 text-zinc-100 antialiased">{children}</body>
    </html>
  );
}
