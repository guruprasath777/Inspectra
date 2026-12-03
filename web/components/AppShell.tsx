"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { Activity, History, Moon, Package, ScanLine, ScanSearch, Sun, Tags } from "lucide-react";

import { api } from "@/lib/api";
import type { Health } from "@/lib/types";

const NAV = [
  { href: "/", label: "Console", icon: ScanLine },
  { href: "/products", label: "Products", icon: Package },
  { href: "/mark", label: "Mark", icon: Tags },
  { href: "/identify", label: "Identify", icon: ScanSearch },
  { href: "/history", label: "History", icon: History },
] as const;

function ThemeToggle() {
  const [dark, setDark] = useState(false);

  useEffect(() => {
    setDark(document.documentElement.classList.contains("dark"));
  }, []);

  const toggle = useCallback(() => {
    const next = !document.documentElement.classList.contains("dark");
    document.documentElement.classList.toggle("dark", next);
    try {
      localStorage.setItem("inspectra-theme", next ? "dark" : "light");
    } catch {
      /* private mode — the toggle still works for this session */
    }
    setDark(next);
  }, []);

  return (
    <button
      type="button"
      onClick={toggle}
      className="flex h-8 w-8 items-center justify-center rounded-md border border-line text-muted-fg transition-colors duration-200 hover:bg-muted hover:text-fg"
      aria-label={dark ? "Switch to light theme" : "Switch to dark theme"}
      title={dark ? "Light theme" : "Dark theme"}
    >
      {dark ? <Sun className="h-4 w-4" aria-hidden /> : <Moon className="h-4 w-4" aria-hidden />}
    </button>
  );
}

function TierPill({ health, error }: { health: Health | null; error: string | null }) {
  if (error) {
    return (
      <span
        className="flex items-center gap-1.5 rounded-md border border-fail-line bg-fail-bg px-2 py-1 text-xs font-medium text-fail"
        role="status"
      >
        <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-fail" aria-hidden />
        <span className="whitespace-nowrap">API offline</span>
      </span>
    );
  }
  if (!health) {
    return <span className="text-xs text-muted-fg">Checking…</span>;
  }

  const { tier, can_detect } = health.capabilities;
  const tone = can_detect
    ? "border-pass-line bg-pass-bg text-pass"
    : "border-warn-line bg-warn-bg text-warn";
  const label = can_detect ? "Live detection" : "Simulated detection";

  return (
    <span
      className={`flex items-center gap-1.5 rounded-md border px-2 py-1 text-xs font-medium ${tone}`}
      role="status"
      aria-atomic="true"
      title={
        can_detect
          ? "numpy, opencv and ultralytics are installed — detections come from YOLO."
          : `Missing: ${health.capabilities.missing.join(", ")}. Verdict logic is real; detections are invented.`
      }
    >
      <Activity className="h-3 w-3 shrink-0" aria-hidden />
      <span className="whitespace-nowrap">
        Tier {tier}
        <span className="hidden md:inline"> · {label}</span>
      </span>
    </span>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [health, setHealth] = useState<Health | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    const poll = async () => {
      try {
        const next = await api.health();
        if (!cancelled) {
          setHealth(next);
          setError(null);
        }
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : "Unknown error");
      }
    };
    void poll();
    const timer = setInterval(poll, 10_000);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, []);

  const normalized = pathname.replace(/\/+$/, "") || "/";

  return (
    <div className="flex min-h-dvh flex-col">
      <header className="sticky top-0 z-20 border-b border-line bg-card/95 backdrop-blur">
        <div className="mx-auto flex h-14 w-full max-w-[1600px] items-center gap-2 px-3 sm:gap-4 sm:px-4">
          <Link href="/" className="flex items-center gap-2 rounded-md">
            <span className="flex h-7 w-7 items-center justify-center rounded bg-primary text-primary-fg">
              <ScanLine className="h-4 w-4" aria-hidden />
            </span>
            <span className="hidden font-mono text-sm font-semibold tracking-tight sm:inline">INSPECTRA</span>
          </Link>

          <nav className="flex min-w-0 items-center gap-0.5 sm:gap-1" aria-label="Main">
            {NAV.map(({ href, label, icon: Icon }) => {
              const active = normalized === href;
              return (
                <Link
                  key={href}
                  href={href}
                  aria-current={active ? "page" : undefined}
                  title={label}
                  className={`flex min-h-[36px] items-center gap-1.5 rounded-md px-2.5 py-1.5 text-sm transition-colors duration-200 ${
                    active
                      ? "bg-muted font-medium text-fg"
                      : "text-muted-fg hover:bg-muted hover:text-fg"
                  }`}
                >
                  <Icon className="h-4 w-4 shrink-0" aria-hidden />
                  <span className="hidden sm:inline">{label}</span>
                  <span className="sr-only sm:hidden">{label}</span>
                </Link>
              );
            })}
          </nav>

          <div className="ml-auto flex shrink-0 items-center gap-2 sm:gap-3">
            <TierPill health={health} error={error} />
            <ThemeToggle />
          </div>
        </div>
      </header>

      <main className="mx-auto w-full max-w-[1600px] flex-1 px-4 py-4">{children}</main>

      <footer className="border-t border-line px-4 py-3">
        <div className="mx-auto flex max-w-[1600px] flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-fg">
          <span className="font-mono">Inspectra</span>
          {health ? (
            <>
              <span>
                {health.image_count} image{health.image_count === 1 ? "" : "s"} in dataset
              </span>
              <span className="font-mono">{health.images_dir}</span>
            </>
          ) : null}
        </div>
      </footer>
    </div>
  );
}
