import { createContext, use, useCallback, useMemo, useRef, useState, type ReactNode } from "react";

import type { Tone } from "../app/labels";
import { Button, cx } from "./ui";

interface Message {
  text: string;
  tone: Tone;
}

const ToastContext = createContext<(text: string, tone?: Tone) => void>(() => undefined);

/** Short confirmation of an action, announced politely. */
export const useToast = () => use(ToastContext);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [message, setMessage] = useState<Message | null>(null);
  const timer = useRef(0);
  const show = useCallback((text: string, tone: Tone = "success") => {
    window.clearTimeout(timer.current);
    setMessage({ text, tone });
    timer.current = window.setTimeout(() => setMessage(null), 7000);
  }, []);
  const sign = { success: "✓", warning: "△", error: "×", info: "◇", neutral: "–" };
  return (
    <ToastContext value={show}>
      {children}
      <div className="toast-region" role="status" aria-live="polite">
        {useMemo(
          () =>
            message && (
              <div className={cx("toast", `tone-${message.tone}`)}>
                <span aria-hidden="true">{sign[message.tone]}</span>
                <p>{message.text}</p>
                <Button
                  variant="quiet"
                  aria-label="Fermer ce message"
                  onClick={() => setMessage(null)}
                >
                  ×
                </Button>
              </div>
            ),
          // eslint-disable-next-line react-hooks/exhaustive-deps
          [message],
        )}
      </div>
    </ToastContext>
  );
}
