import type { Metadata } from "next";
import "./globals.css";
export const metadata: Metadata = {
  title: "PrivacyAtlas · The global privacy research map",
  description:
    "Explore the institutions, ideas and connections shaping privacy computing. An interactive research atlas built with MapLibre, deck.gl, and H3.",
};
export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
