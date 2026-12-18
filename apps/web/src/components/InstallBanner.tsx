import { useEffect, useState } from "react";

import { isStandalone, promptInstall, subscribeInstall } from "../pwa";
import { Icon } from "./Icon";

const DISMISS_KEY = "sketchhelper.install-dismissed.v1";

function wasDismissed(): boolean {
  try {
    return localStorage.getItem(DISMISS_KEY) === "1";
  } catch {
    return false;
  }
}

export function InstallBanner() {
  const [available, setAvailable] = useState(false);
  const [dismissed, setDismissed] = useState(wasDismissed);
  const [installing, setInstalling] = useState(false);

  useEffect(() => subscribeInstall(setAvailable), []);

  if (!available || dismissed || isStandalone()) return null;

  const dismiss = () => {
    setDismissed(true);
    try {
      localStorage.setItem(DISMISS_KEY, "1");
    } catch {
      // storage may be unavailable
    }
  };

  const install = async () => {
    setInstalling(true);
    const outcome = await promptInstall();
    setInstalling(false);
    if (outcome === "accepted") setDismissed(true);
  };

  return (
    <div className="fixed inset-x-3 bottom-3 z-40 sm:inset-x-auto sm:bottom-5 sm:right-5 sm:w-[22rem]">
      <div className="safe-bottom rounded-2xl border border-white/10 bg-ink p-4 text-paper shadow-lift">
        <div className="flex items-start gap-3">
          <span className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-paper/10">
            <Icon name="camera" className="h-4 w-4" />
          </span>
          <div className="min-w-0 flex-1">
            <p className="text-sm font-semibold">Install SketchHelper</p>
            <p className="mt-0.5 text-xs leading-relaxed text-paper/70">
              Full-screen lessons on your phone, one tap from the home screen.
            </p>
            <div className="mt-3 flex items-center gap-2">
              <button
                type="button"
                onClick={() => void install()}
                disabled={installing}
                className="rounded-full bg-paper px-3.5 py-1.5 text-xs font-semibold text-ink transition hover:bg-white disabled:opacity-60"
              >
                {installing ? "Opening…" : "Install app"}
              </button>
              <button
                type="button"
                onClick={dismiss}
                className="rounded-full px-3 py-1.5 text-xs font-medium text-paper/70 transition hover:text-paper"
              >
                Not now
              </button>
            </div>
          </div>
          <button
            type="button"
            onClick={dismiss}
            aria-label="Dismiss install prompt"
            className="-mr-1 -mt-1 rounded-full p-1.5 text-paper/60 transition hover:bg-white/10 hover:text-paper"
          >
            <Icon name="close" className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>
    </div>
  );
}
