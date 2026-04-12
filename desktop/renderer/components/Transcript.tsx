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
        <p className="text-[#334] text-sm text-center italic">
          Waiting for conversation...
        </p>
      </div>
    );
  }

  // Show last 5 turns
  const visible = conversation.slice(-5);
  const totalTurns = conversation.length;

  return (
    <div
      ref={scrollRef}
      className="h-full overflow-y-auto transcript-scroll px-4 py-2 space-y-2"
    >
      {visible.map((turn, i) => {
        // Fade older messages
        const age = visible.length - i;
        const opacity = age <= 1 ? 1.0 : age <= 2 ? 0.8 : age <= 3 ? 0.6 : 0.4;

        return (
          <div
            key={`${turn.timestamp}-${i}`}
            className="transition-opacity duration-500"
            style={{ opacity }}
          >
            {turn.role === "user" ? (
              <div className="flex gap-2">
                <span className="text-[#556] text-xs font-medium shrink-0 mt-0.5">
                  You:
                </span>
                <p className="text-[#889] text-xs leading-relaxed">
                  {turn.text}
                </p>
              </div>
            ) : (
              <div className="flex gap-2">
                <span className="text-[#4fc3f7] text-xs font-medium shrink-0 mt-0.5">
                  JARIS:
                </span>
                <p className="text-[#8ab4c7] text-xs leading-relaxed">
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
