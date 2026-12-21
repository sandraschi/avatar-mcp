// Same-origin: requests go through the Vite dev proxy (/api -> :10793) instead of a
// hard-coded 127.0.0.1, so the app also works when opened under another host name
// (e.g. "goliath" or a Tailscale address) from another device.
export const API_BASE = "";
