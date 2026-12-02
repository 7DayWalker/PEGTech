import {
  createContext,
  useCallback,
  useContext,
  useLayoutEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { useLocation } from "react-router-dom";

export type Theme = "dark" | "light";

const STORAGE_KEY = "pegtech-theme";

type ThemeContextValue = {
  /** The theme currently applied to this route (admin screens are always dark). */
  theme: Theme;
  /** The visitor's saved preference. */
  preference: Theme;
  /** Whether the route intentionally locks itself to the dark theme. */
  isThemeLocked: boolean;
  setTheme: (theme: Theme) => void;
  toggleTheme: () => void;
};

const ThemeContext = createContext<ThemeContextValue | undefined>(undefined);

function readPreference(): Theme {
  try {
    return window.localStorage.getItem(STORAGE_KEY) === "light" ? "light" : "dark";
  } catch {
    return "dark";
  }
}

function savePreference(theme: Theme) {
  try {
    window.localStorage.setItem(STORAGE_KEY, theme);
  } catch {
    // Keep the in-memory toggle usable if storage is unavailable or blocked.
  }
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  const { pathname } = useLocation();
  const [preference, setPreference] = useState<Theme>(readPreference);
  const isThemeLocked = pathname === "/admin" || pathname.startsWith("/admin/");
  const theme: Theme = isThemeLocked ? "dark" : preference;

  useLayoutEffect(() => {
    const root = document.documentElement;
    root.dataset.theme = theme;
    root.classList.toggle("dark", theme === "dark");
    root.style.colorScheme = theme;
  }, [theme]);

  const setTheme = useCallback((nextTheme: Theme) => {
    setPreference(nextTheme);
    savePreference(nextTheme);
  }, []);

  const toggleTheme = useCallback(() => {
    setTheme(preference === "dark" ? "light" : "dark");
  }, [preference, setTheme]);

  const value = useMemo(
    () => ({ theme, preference, isThemeLocked, setTheme, toggleTheme }),
    [theme, preference, isThemeLocked, setTheme, toggleTheme],
  );

  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export function useTheme() {
  const context = useContext(ThemeContext);
  if (!context) throw new Error("useTheme must be used within ThemeProvider");
  return context;
}
