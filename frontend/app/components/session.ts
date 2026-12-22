// Only signal session boundaries. The HttpOnly cookie remains the sole credential.
const changes =
  typeof window !== "undefined" && "BroadcastChannel" in window
    ? new BroadcastChannel("posterai-session")
    : null;

export function resetSession(signedIn: boolean) {
  clearAccountStorage();
  changes?.postMessage(signedIn ? "login" : "logout");
}

function clearAccountStorage() {
  for (const key of [
    "notice",
    "businessNotice",
    "verify-email",
    "verify-email-until",
    "verify-otp",
    "verify-otp-until",
  ]) {
    sessionStorage.removeItem(key);
  }
}

export function leaveWorkspace(path: "/dashboard" | "/login" = "/login") {
  clearAccountStorage();
  // Discard the entire previous React tree and App Router history cache.
  document.body.hidden = true;
  window.location.replace(path);
}

export function watchSession(onFocus: () => void) {
  function changed(event: MessageEvent) {
    leaveWorkspace(event.data === "login" ? "/dashboard" : "/login");
  }
  function hide(event: PageTransitionEvent) {
    if (event.persisted) document.body.hidden = true;
  }
  function restore(event: PageTransitionEvent) {
    if (event.persisted) window.location.reload();
  }
  changes?.addEventListener("message", changed);
  window.addEventListener("focus", onFocus);
  window.addEventListener("pagehide", hide);
  window.addEventListener("pageshow", restore);
  return () => {
    changes?.removeEventListener("message", changed);
    window.removeEventListener("focus", onFocus);
    window.removeEventListener("pagehide", hide);
    window.removeEventListener("pageshow", restore);
  };
}
