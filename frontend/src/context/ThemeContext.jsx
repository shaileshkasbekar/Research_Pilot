import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";

/**
 * Theme preference: "light" | "dark" | "system" (follows the operating system).
 * ResearchPilot is dark-first: with no saved choice the dark theme is used.
 * The resolved theme is applied as class="dark" on <html>; all colors then switch
 * through the CSS variables in theme-dark.css. index.html applies the stored
 * preference before React loads, so there is no flash of the wrong theme.
 */
const STORAGE_KEY = "researchpilot_theme";
const ThemeContext = createContext(null);
const media = () => window.matchMedia("(prefers-color-scheme: dark)");

function readPreference() {
  const stored = localStorage.getItem(STORAGE_KEY);
  return stored === "light" || stored === "system" ? stored : "dark";
}

export function ThemeProvider({ children }) {
  const [preference, setPreference] = useState(readPreference);
  const [systemDark, setSystemDark] = useState(() => media().matches);

  useEffect(() => {
    const mq = media();
    const onChange = (e) => setSystemDark(e.matches);
    mq.addEventListener("change", onChange);
    return () => mq.removeEventListener("change", onChange);
  }, []);

  const resolved = preference === "system" ? (systemDark ? "dark" : "light") : preference;

  useEffect(() => {
    document.documentElement.classList.toggle("dark", resolved === "dark");
    document.querySelector('meta[name="theme-color"]')?.setAttribute("content", resolved === "dark" ? "#0b1020" : "#f8fafc");
  }, [resolved]);

  const choose = useCallback((value) => {
    setPreference(value);
    localStorage.setItem(STORAGE_KEY, value);
  }, []);

  const value = useMemo(
    () => ({ preference, resolved, setPreference: choose, toggle: () => choose(resolved === "dark" ? "light" : "dark") }),
    [preference, resolved, choose],
  );
  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

// eslint-disable-next-line react-refresh/only-export-components
export function useTheme() {
  const ctx = useContext(ThemeContext);
  if (!ctx) throw new Error("useTheme must be used inside <ThemeProvider>");
  return ctx;
}
