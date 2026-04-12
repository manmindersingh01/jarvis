import React, { useCallback } from "react";
import Head from "next/head";
import dynamic from "next/dynamic";
import { useJarisSocket } from "../renderer/hooks/useJarisSocket";
import Transcript from "../renderer/components/Transcript";
import StatusBar from "../renderer/components/StatusBar";

// Load the orb client-side only (needs WebGL / canvas)
const VoicePoweredOrb = dynamic(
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

      <div className="w-full h-screen flex flex-col bg-[#0a0a0f] overflow-hidden select-none">
        {/* Top drag handle + close button */}
        <div className="drag-handle flex items-center justify-between px-3 py-2 shrink-0">
          <div className="flex items-center gap-2">
            <span className="text-[10px] font-mono tracking-[0.3em] text-[#2a2a4e] uppercase">
              JARIS
            </span>
            {greeting && (
              <span className="text-[9px] font-mono text-[#1a1a2e]">
                {greeting.day} {greeting.time}
              </span>
            )}
          </div>
          <button
            onClick={handleClose}
            className="no-drag w-6 h-6 flex items-center justify-center rounded hover:bg-[#1a1a2e] transition-colors group"
            title="Close"
          >
            <svg
              width="10"
              height="10"
              viewBox="0 0 10 10"
              className="text-[#334] group-hover:text-[#667] transition-colors"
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

        {/* Orb area — 65% of remaining space */}
        <div className="flex-[65] min-h-0 relative">
          <VoicePoweredOrb state={state} />
        </div>

        {/* Divider */}
        <div className="h-px bg-gradient-to-r from-transparent via-[#1a1a2e] to-transparent mx-6" />

        {/* Transcript area — 30% of remaining space */}
        <div className="flex-[30] min-h-0 relative">
          <Transcript conversation={conversation} />
        </div>

        {/* Status bar */}
        <div className="shrink-0 border-t border-[#111119]">
          <StatusBar state={state} connected={connected} />
        </div>
      </div>
    </>
  );
}
