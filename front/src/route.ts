// Tiny client-side routing: the cockpit lives at "/", the demo guide at "/guide" (public, no login).
import { useEffect, useState } from "react";

const CHANGE = "senna:navigate";

export const currentPath = (): string => window.location.pathname.replace(/\/+$/, "") || "/";

/** Go to a path without reloading the page. */
export function navigate(path: string): void {
  if (currentPath() !== path) window.history.pushState({}, "", path);
  window.dispatchEvent(new Event(CHANGE));
  window.scrollTo(0, 0);
}

/** The current path, kept up to date on navigate() and on the browser's back and forward buttons. */
export function usePath(): string {
  const [path, setPath] = useState(currentPath);
  useEffect(() => {
    const on = () => setPath(currentPath());
    window.addEventListener("popstate", on);
    window.addEventListener(CHANGE, on);
    return () => {
      window.removeEventListener("popstate", on);
      window.removeEventListener(CHANGE, on);
    };
  }, []);
  return path;
}
