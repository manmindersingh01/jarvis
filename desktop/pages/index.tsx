import React, { useCallback } from "react";
import Head from "next/head";
import dynamic from "next/dynamic";
import { useJarisSocket } from "../renderer/hooks/useJarisSocket";
import Transcript from "../renderer/components/Transcript";
import StatusBar from "../renderer/components/StatusBar";

// Load particles client-side only (needs canvas)
const JarvisParticles = dynamic(
  () => import("../renderer/components/VoicePoweredOrb"),
  { ssr: false }
);

export default function Home() {
  const { state, connected, greeting, conversation } = useJarisSocket();

  const handleClose = useCallback(() => {
    if (typeof window !== "undefined") {
      window.close();
    }
  }, []);

  return (
    <>
      <Head>
        <title>JARIS</title>
      </Head>

      <div className="w-full h-screen flex flex-col bg-black/30 overflow-hidden select-none">
        {/* Top drag handle — subtle gradient so user can see where to grab */}
        <div
          className="drag-handle flex items-center justify-between px-3 py-2 shrink-0"
          style={{ background: "linear-gradient(to bottom, rgba(0,10,30,0.5), transparent)" }}
        >
          <div className="flex items-center gap-2">
            <span className="text-[10px] font-mono tracking-[0.3em] uppercase" style={{ color: "rgba(79,195,247,0.6)" }}>
              JARIS
            </span>
            {greeting && (
              <span className="text-[9px] font-mono" style={{ color: "rgba(79,195,247,0.35)" }}>
                {greeting.day} {greeting.time}
              </span>
            )}
          </div>
          {/* Close button — always visible */}
          <button
            onClick={handleClose}
            className="no-drag flex items-center justify-center rounded-full hover:bg-white/10 transition-colors duration-200"
            style={{ width: 20, height: 20 }}
            title="Close"
          >
            <svg
              width="10"
              height="10"
              viewBox="0 0 10 10"
              className="text-white hover:text-[#4fc3f7] transition-colors"
            >
              <line
                x1="1"
                y1="1"
                x2="9"
                y2="9"
                stroke="currentColor"
                strokeWidth="1.5"
                strokeLinecap="round"
              />
              <line
                x1="9"
                y1="1"
                x2="1"
                y2="9"
                stroke="currentColor"
                strokeWidth="1.5"
                strokeLinecap="round"
              />
            </svg>
          </button>
        </div>

        {/* Particle area — draggable, fills most of the window */}
        <div className="drag-handle flex-[70] min-h-0 relative">
          <JarvisParticles state={state} />
        </div>

        {/* Transcript area — semi-transparent dark bg at the bottom */}
        <div
          className="no-drag flex-[25] min-h-0 relative mx-3 mb-1 rounded-lg overflow-hidden backdrop-blur-sm border-t"
          style={{ background: "rgba(0, 10, 30, 0.7)", borderColor: "rgba(79,195,247,0.2)" }}
        >
          <Transcript conversation={conversation} />
        </div>

        {/* Status bar — very bottom */}
        <div className="no-drag shrink-0">
          <StatusBar state={state} connected={connected} />
        </div>
      </div>
    </>
  );
}
