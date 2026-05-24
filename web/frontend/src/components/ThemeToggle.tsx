import { useEffect, useState } from "react";

export function ThemeToggle() {
  const [dark, setDark] = useState(() => document.documentElement.classList.contains("dark"));

  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
    localStorage.setItem("theme", dark ? "dark" : "light");
  }, [dark]);

  useEffect(() => {
    const stored = localStorage.getItem("theme");
    if (stored === "dark") setDark(true);
    if (stored === "light") setDark(false);
  }, []);

  return (
    <button type="button" className="btn-ghost w-full" onClick={() => setDark((value) => !value)}>
      {dark ? "Light mode" : "Dark mode"}
    </button>
  );
}
