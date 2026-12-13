// Client-side retry and background reachability checks for the PWA offline fallback page.
(() => {
    const retryBtn = document.getElementById("retry-btn");
    const statusEl = document.getElementById("status");
    const rawInterval = document.body?.dataset?.intervalMs ?? "0";
    const intervalMs = Number.parseInt(rawInterval, 10) || 0;
    let checking = false;

    async function checkReachability(manual) {
        if (checking) {
            return;
        }
        checking = true;
        if (manual && statusEl) {
            statusEl.textContent = "Checking connection...";
        }
        try {
            const res = await fetch(window.location.href, {
                method: "GET",
                cache: "no-store",
                credentials: "same-origin",
            });
            if (res.ok || (res.status >= 300 && res.status < 500)) {
                window.location.reload();
                return;
            }
            if (manual && statusEl) {
                statusEl.textContent = "Server still unreachable. Please try again shortly.";
            }
        } catch (_err) {
            if (manual && statusEl) {
                statusEl.textContent = "Still offline. Check your connection and try again.";
            }
        } finally {
            checking = false;
        }
    }

    if (retryBtn) {
        retryBtn.addEventListener("click", () => checkReachability(true));
    }
    window.addEventListener("online", () => checkReachability(false));
    if (intervalMs > 0) {
        window.setInterval(() => checkReachability(false), intervalMs);
    }
})();
