import React from "react";
import ReactDOM from "react-dom/client";

import { CommandWindow } from "./windows/CommandWindow";
import { LegalPage } from "./components/marketing/LegalPage";
import { MarketingWindow } from "./windows/MarketingWindow";
import { OverlayWindow } from "./windows/OverlayWindow";
import { bindActivationShortcut } from "./platform/activation";
import { isDesktop } from "./platform/tauri";
import "./styles/tokens.css";
import "./styles/tokens-marketing.css";
import "./styles/depth.css";
import "./styles/tailwind.css";

/**
 * Both windows load this bundle and pick their view from the URL. `?window=overlay`
 * is the guidance surface; `?window=command` is the command bar; `?window=marketing`
 * is the light marketing preview (browser dev).
 *
 * In a browser there is one page, so both views mount together and the command bar is
 * always visible — enough to develop the UI without the desktop shell.
 */

const role = new URLSearchParams(window.location.search).get("window");
const path = window.location.pathname.replace(/\/+$/, "") || "/";

const root = ReactDOM.createRoot(document.getElementById("root")!);

if (path === "/privacy" || path === "/terms") {
  root.render(
    <React.StrictMode>
      <LegalPage page={path === "/privacy" ? "privacy" : "terms"} />
    </React.StrictMode>,
  );
} else if (role === "marketing") {
  root.render(
    <React.StrictMode>
      <MarketingWindow />
    </React.StrictMode>,
  );
} else if (role === "command") {
  root.render(
    <React.StrictMode>
      <CommandWindow />
    </React.StrictMode>,
  );
} else if (role === "overlay") {
  // Only the overlay registers the shortcut: it outlives the command window, and a
  // second registration of the same accelerator fails.
  const activation = bindActivationShortcut().then(
    () => null,
    (error: unknown) => {
      console.error("activation shortcut failed", error);
      return (
        "I couldn't claim ⌘⇧Space, so there's no way to open me. " +
        "Quit anything else using that shortcut, then reopen Swify."
      );
    },
  );
  root.render(
    <React.StrictMode>
      <OverlayWindow activation={activation} />
    </React.StrictMode>,
  );
} else if (!isDesktop()) {
  root.render(
    <React.StrictMode>
      <div className="dev-shell">
        <OverlayWindow />
        <CommandWindow />
      </div>
    </React.StrictMode>,
  );
} else {
  root.render(<OverlayWindow />);
}
