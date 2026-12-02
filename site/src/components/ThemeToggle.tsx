/** Accessible light/dark mode toggle, shared by the navigation and sign-in screen. */
import { Moon, Sun } from "lucide-react";
import { useTheme } from "../lib/ThemeContext";

type ThemeToggleProps = {
  /** Render the current action as a text-labelled menu row instead of an icon-only control. */
  showLabel?: boolean;
  className?: string;
};

export function ThemeToggle({ showLabel = false, className = "" }: ThemeToggleProps) {
  const { theme, toggleTheme } = useTheme();
  const nextTheme = theme === "dark" ? "light" : "dark";
  const Icon = nextTheme === "light" ? Sun : Moon;

  return (
    <button
      type="button"
      onClick={toggleTheme}
      className={`theme-toggle ${showLabel ? "theme-toggle--label" : ""} ${className}`.trim()}
      aria-label={`Switch to ${nextTheme} mode`}
      aria-pressed={theme === "light"}
      title={`Switch to ${nextTheme} mode`}
    >
      <Icon size={18} aria-hidden="true" />
      {showLabel && <span>{nextTheme === "light" ? "Light mode" : "Dark mode"}</span>}
    </button>
  );
}
