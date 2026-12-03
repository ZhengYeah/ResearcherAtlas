"use client";
import dynamic from "next/dynamic";
const Atlas = dynamic(() => import("../components/Atlas"), {
  ssr: false,
  loading: () => (
    <main className="boot-screen">
      <div className="boot-orbit" />
      <h1>PrivacyAtlas</h1>
      <p>Charting the privacy research landscape</p>
    </main>
  ),
});
export default function Home() {
  return <Atlas />;
}
