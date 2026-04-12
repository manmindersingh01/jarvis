import React from "react";
import type { JarisState } from "../hooks/useJarisSocket";
import { cn } from "../lib/utils";

interface Props {
  state: JarisState;
  connected: boolean;
}

const STATE_LABELS: Record<JarisState, string> = {
  idle: "IDLE",
  listening: "LISTENING",
  processing: "PROCESSING",
  speaking: "SPEAKING",
};

export default function StatusBar({ state, connected }: Props) {
  return (
    <div className="flex items-center justify-between px-4 py-1.5">
      <div className="flex items-center gap-2">
        {/* State indicator dot with JARVIS blue glow */}
        <div
          className={cn(
            "w-2 h-2 rounded-full transition-all duration-500",
            state === "idle" ? "bg-[#4fc3f7]/50" : "bg-[#4fc3f7]",
            state !== "idle" && "animate-pulse-dot"
          )}
          style={
            state !== "idle"
              ? { boxShadow: "0 0 8px 3px rgba(79, 195, 247, 0.7)" }
              : { boxShadow: "0 0 4px 1px rgba(79, 195, 247, 0.3)" }
          }
        />
        <span
          className={cn(
            "text-[10px] font-mono tracking-widest transition-colors duration-500",
            state === "idle" ? "text-[#4fc3f7]/60" : "text-[#4fc3f7]"
          )}
        >
          {STATE_LABELS[state]}
        </span>
      </div>

      {/* Connection status */}
      <div className="flex items-center gap-1.5">
        <div
          className={cn(
            "w-1.5 h-1.5 rounded-full",
            connected ? "bg-green-400" : "bg-red-500"
          )}
          style={
            connected
              ? { boxShadow: "0 0 6px 2px rgba(74, 222, 128, 0.6)" }
              : { boxShadow: "0 0 6px 2px rgba(239, 68, 68, 0.6)" }
          }
        />
        <span className={cn(
          "text-[10px] font-mono",
          connected ? "text-green-400" : "text-red-400"
        )}>
          {connected ? "LINK" : "NO LINK"}
        </span>
      </div>
    </div>
  );
}
