/** Developer diagnostics — never shown to end users unless enabled. */

let debugPanelOpen = import.meta.env.VITE_SWIFY_DEBUG === "true";

export function isSwifyDebugUi(): boolean {
  return import.meta.env.DEV && debugPanelOpen;
}

export function toggleSwifyDebugUi(): boolean {
  if (!import.meta.env.DEV) return false;
  debugPanelOpen = !debugPanelOpen;
  return debugPanelOpen;
}

export function bindDebugToggleShortcut(): () => void {
  if (!import.meta.env.DEV) return () => undefined;

  function onKeyDown(event: KeyboardEvent) {
    if (!event.metaKey || !event.shiftKey || event.key.toLowerCase() !== "d") return;
    event.preventDefault();
    debugPanelOpen = !debugPanelOpen;
    window.dispatchEvent(new CustomEvent("swify-debug-toggle"));
  }

  window.addEventListener("keydown", onKeyDown);
  return () => window.removeEventListener("keydown", onKeyDown);
}

export function subscribeDebugToggle(listener: () => void): () => void {
  const handler = () => listener();
  window.addEventListener("swify-debug-toggle", handler);
  return () => window.removeEventListener("swify-debug-toggle", handler);
}
