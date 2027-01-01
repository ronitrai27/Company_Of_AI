// The browser's own speech to text. Our server hears nothing and pays nothing. Chrome and Edge do the work at Google
// and Microsoft, Safari at Apple; Firefox has none, and then there is no mic.
import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { toast } from "sonner";
import { useVoice } from "@/modules/voice/store";

// TypeScript does not know these yet
export type Heard = {
  results: ArrayLike<ArrayLike<{ transcript: string }> & { isFinal: boolean }>;
  /** the first one that is new or changed */
  resultIndex: number;
};
export type Recognition = {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  maxAlternatives: number;
  onresult: ((e: Heard) => void) | null;
  onerror: ((e: { error: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
  abort: () => void;
};
type Maker = new () => Recognition;

export const speechMaker = () => {
  const w = window as { SpeechRecognition?: Maker } & {
    webkitSpeechRecognition?: Maker;
  };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition;
};

const WHY: Record<string, string> = {
  "not-allowed": "Allow the microphone for this page in your browser first.",
  "service-not-allowed": "This browser doesn't allow speech to text.",
  "audio-capture": "No microphone found.",
  network: "The browser's speech to text can't be reached. Type it instead.",
};

/** `onText` gets everything heard since `start`, again and again while you speak. */
export function useSpeech(onText: (heard: string) => void) {
  const can = useSyncExternalStore(
    () => () => {},
    () => speechMaker() !== undefined,
    () => false,
  );
  const [listening, setListening] = useState(false);
  const now = useRef<Recognition | null>(null);

  /** Nothing that is still on its way arrives after this. */
  const drop = () => {
    const mic = now.current;
    now.current = null;
    if (mic) {
      mic.onresult = mic.onerror = mic.onend = null;
      mic.abort();
      useVoice.setState({ dictating: false });
    }
    setListening(false);
  };

  const start = () => {
    const Mic = speechMaker();
    if (!Mic || now.current) return;
    const mic = new Mic();
    now.current = mic;
    useVoice.setState({ dictating: true });
    mic.lang = navigator.language;
    mic.continuous = true;
    mic.interimResults = true;
    mic.onresult = ({ results }) =>
      onText(
        Array.from(results, (r) => r[0].transcript.trim())
          .filter(Boolean)
          .join(" "),
      );
    mic.onerror = ({ error }) => {
      if (WHY[error]) toast.error(WHY[error]);
    };
    mic.onend = () => {
      now.current = null;
      useVoice.setState({ dictating: false });
      setListening(false);
    };
    try {
      mic.start();
      setListening(true);
    } catch {
      drop();
    }
  };

  // Leaving turns the microphone off
  useEffect(
    () => () => {
      now.current?.abort();
    },
    [],
  );

  return { can, listening, start, stop: () => now.current?.stop(), drop };
}
