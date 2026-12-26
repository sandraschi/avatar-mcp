// Empty in the browser: requests stay same-origin and go through the Vite dev proxy
// (/api -> :10793), so the app also works when opened under another host name
// (e.g. "goliath" or a Tailscale address) from another device.
// The installed app has no proxy; native/build.ps1 sets VITE_API_BASE to its own backend.
export const API_BASE: string = import.meta.env.VITE_API_BASE ?? "";

/** Port the backend listens on, for display. */
export const BACKEND_PORT = API_BASE ? new URL(API_BASE).port : "10793";

/** Installed app only: send every "/api/..." request (three.js loaders included) to the backend. */
export function routeApiCallsToBackend() {
  if (!API_BASE) return;
  const realFetch = window.fetch.bind(window);
  const ownApi = `${window.location.origin}/api/`;
  window.fetch = (input, init) => {
    if (typeof input === "string" && input.startsWith("/api/")) {
      return realFetch(API_BASE + input, init);
    }
    if (input instanceof Request && input.url.startsWith(ownApi)) {
      return realFetch(new Request(API_BASE + input.url.slice(window.location.origin.length), input), init);
    }
    return realFetch(input, init);
  };
}
