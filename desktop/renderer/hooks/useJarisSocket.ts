import { useState, useEffect, useRef, useCallback } from "react";

export type JarisState = "idle" | "listening" | "processing" | "speaking";

interface Greeting {
  time_of_day: string;
  time: string;
  day: string;
}

interface ConversationTurn {
  role: "user" | "jaris";
  text: string;
  timestamp: number;
}

interface JarisSocketData {
  state: JarisState;
  connected: boolean;
  greeting: Greeting | null;
  conversation: ConversationTurn[];
}

const WS_URL = "ws://localhost:8765";
const RECONNECT_DELAY = 3000;
const MAX_CONVERSATION_TURNS = 10;

export function useJarisSocket(): JarisSocketData {
  const [state, setState] = useState<JarisState>("idle");
  const [connected, setConnected] = useState(false);
  const [greeting, setGreeting] = useState<Greeting | null>(null);
  const [conversation, setConversation] = useState<ConversationTurn[]>([]);
  const wsRef = useRef<WebSocket | null>(null);
  const reconnectTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const addTurn = useCallback(
    (role: "user" | "jaris", text: string) => {
      setConversation((prev) => {
        const next = [...prev, { role, text, timestamp: Date.now() }];
        // Keep only the last N turns
        if (next.length > MAX_CONVERSATION_TURNS) {
          return next.slice(-MAX_CONVERSATION_TURNS);
        }
        return next;
      });
    },
    []
  );

  const connect = useCallback(() => {
    if (wsRef.current?.readyState === WebSocket.OPEN) return;

    try {
      const ws = new WebSocket(WS_URL);

      ws.onopen = () => {
        setConnected(true);
      };

      ws.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data);

          switch (data.type) {
            case "state":
              setState(data.state as JarisState);
              break;
            case "user_text":
              addTurn("user", data.text);
              break;
            case "jaris_text":
              addTurn("jaris", data.text);
              break;
            case "greeting":
              setGreeting({
                time_of_day: data.time_of_day,
                time: data.time,
                day: data.day,
              });
              break;
          }
        } catch {
          // Ignore malformed messages
        }
      };

      ws.onclose = () => {
        setConnected(false);
        wsRef.current = null;
        // Auto-reconnect
        reconnectTimer.current = setTimeout(connect, RECONNECT_DELAY);
      };

      ws.onerror = () => {
        ws.close();
      };

      wsRef.current = ws;
    } catch {
      // Connection failed, will retry
      reconnectTimer.current = setTimeout(connect, RECONNECT_DELAY);
    }
  }, [addTurn]);

  useEffect(() => {
    connect();

    return () => {
      if (reconnectTimer.current) {
        clearTimeout(reconnectTimer.current);
      }
      if (wsRef.current) {
        wsRef.current.close();
      }
    };
  }, [connect]);

  return { state, connected, greeting, conversation };
}
