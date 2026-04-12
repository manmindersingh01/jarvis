import React, { useEffect, useRef } from "react";

interface ConversationTurn {
  role: "user" | "jaris";
  text: string;
  timestamp: number;
}

interface Props {
  conversation: ConversationTurn[];
}

export default function Transcript({ conversation }: Props) {
  const scrollRef = useRef<HTMLDivElement>(null);

  // Auto-scroll to bottom on new messages
  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [conversation]);

  if (conversation.length === 0) {
    return (
      <div className="h-full flex items-center justify-center px-4">
        <p className="text-[#4fc3f7]/30 text-xs text-center italic font-mono">
          Awaiting input...
        </p>
      </div>
    );
  }

  // Show last 5 turns
  const visible = conversation.slice(-5);

  return (
    <div
      ref={scrollRef}
      className="h-full overflow-y-auto transcript-scroll px-3 py-2 space-y-1.5"
    >
      {visible.map((turn, i) => {
        // Fade older messages
        const age = visible.length - i;
        const opacity = age <= 1 ? 1.0 : age <= 2 ? 0.75 : age <= 3 ? 0.5 : 0.3;

        return (
          <div
            key={`${turn.timestamp}-${i}`}
            className="transition-opacity duration-500"
            style={{ opacity }}
          >
            {turn.role === "user" ? (
              <div className="flex gap-2">
                <span className="text-[#4fc3f7]/50 text-[10px] font-mono shrink-0 mt-0.5">
                  YOU
                </span>
                <p className="text-white/60 text-[11px] leading-relaxed font-light">
                  {turn.text}
                </p>
              </div>
            ) : (
              <div className="flex gap-2">
                <span className="text-[#4fc3f7] text-[10px] font-mono shrink-0 mt-0.5">
                  JARIS
                </span>
                <p className="text-[#4fc3f7]/80 text-[11px] leading-relaxed font-light">
                  {turn.text}
                </p>
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
