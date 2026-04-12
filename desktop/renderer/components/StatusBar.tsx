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

const STATE_COLORS: Record<JarisState, string> = {
  idle: "bg-[#334]",
  listening: "bg-green-500",
  processing: "bg-blue-500",
  speaking: "bg-cyan-400",
};

const STATE_TEXT_COLORS: Record<JarisState, string> = {
  idle: "text-[#445]",
  listening: "text-green-400",
  processing: "text-blue-400",
  speaking: "text-cyan-300",
};

export default function StatusBar({ state, connected }: Props) {
  return (
    <div className="flex items-center justify-between px-4 py-2">
      <div className="flex items-center gap-2">
        {/* State indicator dot */}
        <div
          className={cn(
            "w-2 h-2 rounded-full transition-colors duration-500",
            STATE_COLORS[state],
            state !== "idle" && "animate-pulse-dot"
          )}
        />
        <span
          className={cn(
            "text-[10px] font-mono tracking-widest transition-colors duration-500",
            STATE_TEXT_COLORS[state]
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
            connected ? "bg-green-600" : "bg-red-800"
          )}
        />
        <span className="text-[9px] font-mono text-[#334]">
          {connected ? "CONNECTED" : "DISCONNECTED"}
        </span>
      </div>
    </div>
  );
}
