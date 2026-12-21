(() => {
    "use strict";

    const audio = document.getElementById("audio-element");
    if (!audio || !window.musicPlayer) return;

    if (audio.dataset.userAuthenticated !== "true") {
        return;
    }

    const START_URL = "/listening/start/";
    const REPORT_INTERVAL = 10;

    let active = null;

    function csrfToken() {
        return document.querySelector(
            "#csrf-store input[name='csrfmiddlewaretoken']"
        )?.value || "";
    }

    async function post(url, data) {
        const response = await fetch(url, {
            method: "POST",
            credentials: "same-origin",
            headers: {
                "X-CSRFToken": csrfToken(),
                "Content-Type": "application/x-www-form-urlencoded",
            },
            body: new URLSearchParams(data),
        });

        if (!response.ok) {
            throw new Error(`HTTP ${response.status}`);
        }

        return response.json();
    }

    function getTrack() {
        return window.musicPlayer.getCurrentTrack();
    }

    function startSession() {
        const track = getTrack();

        if (!track?.id || active) return;

        const session = {
            trackId: String(track.id),
            sessionId: null,
            total: 0,
            lastTime: audio.currentTime,
            lastSent: 0,
            reportPending: false,
            pending: Promise.resolve(),
            startPromise: null,
        };

        active = session;

        session.startPromise = post(START_URL, {
            track_id: session.trackId,
        }).then(data => {
            session.sessionId = data.session_id;
        }).catch(error => {
            console.warn(
                "История прослушивания недоступна:",
                error
            );
        });
    }

    function accumulateTime(session) {
        const now = audio.currentTime;
        const delta = now - session.lastTime;

        if (
            !audio.paused &&
            !audio.seeking &&
            delta > 0 &&
            delta <= 2
        ) {
            session.total += delta;
        }

        session.lastTime = now;
    }

    function sendProgress(session, ended = false, force = false) {
        if (!session) return;

        const seconds = Math.floor(session.total);

        if (
            !force &&
            (session.reportPending || seconds - session.lastSent < REPORT_INTERVAL)
        ) {
            return;
        }

        const payload = {
            listened_seconds: String(seconds),
            position: String(
                Math.floor(audio.currentTime)
            ),
            ended: ended ? "1" : "0",
        };

        session.reportPending = true;
        session.pending = session.pending.then(async () => {
            await session.startPromise;

            if (!session.sessionId) return;

            const response = await post(
                `/listening/${session.sessionId}/report/`,
                payload
            );

            session.lastSent = Math.max(
                session.lastSent,
                response.listened_seconds
            );
        }).catch(error => {
            console.warn(
                "Не удалось сохранить прогресс:",
                error
            );
        });
        const pending = session.pending;
        pending.then(() => {
            if (session.pending === pending) session.reportPending = false;
        });
    }

    audio.addEventListener("play", () => {
        if (!active) {
            startSession();
        }

        if (active) {
            active.lastTime = audio.currentTime;
        }
    });

    audio.addEventListener("timeupdate", () => {
        if (!active) return;

        accumulateTime(active);
        sendProgress(active);
    });

    audio.addEventListener("seeking", () => {
        if (active) {
            active.lastTime = audio.currentTime;
        }
    });

    audio.addEventListener("seeked", () => {
        if (active) {
            active.lastTime = audio.currentTime;
        }
    });

    audio.addEventListener("pause", () => {
        if (!active) return;

        sendProgress(active, false, true);
    });

    audio.addEventListener("ended", () => {
        if (!active) return;

        const session = active;

        // Capture the final position before player.js
        // switches to the next track.
        sendProgress(session, true, true);
        active = null;
    }, {capture: true});

    document.addEventListener("music:track-change", () => {
        if (active) {
            sendProgress(active, false, true);
        }

        active = null;
    });

    document.addEventListener("visibilitychange", () => {
        if (document.visibilityState === "hidden" && active) {
            sendProgress(active, false, true);
        }
    });

    window.addEventListener("pagehide", () => {
        if (!active?.sessionId) return;

        const data = new FormData();
        data.set("csrfmiddlewaretoken", csrfToken());
        data.set(
            "listened_seconds",
            String(Math.floor(active.total))
        );
        data.set(
            "position",
            String(Math.floor(audio.currentTime))
        );
        data.set("ended", "0");

        navigator.sendBeacon(
            `/listening/${active.sessionId}/report/`,
            data
        );
    });
})();
