// Senna's one-line messages in the thread ("I’m running 5 actions for you.", "All done, ..."): plain text like a
// chat reply, no card, no list, no repeated explanation. The boxes above and below say the rest.
import type { ReactNode } from "react";

export function SennaLine({ children }: { children: ReactNode }) {
  return (
    <div className="cmsg cmsg-line" data-did>
      {children}
    </div>
  );
}
