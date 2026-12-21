(() => {
    "use strict";

    const audio = document.getElementById("audio-element");
    if (!audio) return;

    const $ = (id) => document.getElementById(id);

    const elements = {
        title: $("player-title"),
        artist: $("player-artist"),
        coverImage: $("player-cover-image"),
        coverPlaceholder: $("player-cover-placeholder"),
        toggle: $("player-toggle"),
        previous: $("player-prev"),
        next: $("player-next"),
        shuffle: $("player-shuffle"),
        repeat: $("player-repeat"),
        seek: $("player-seek"),
        volume: $("player-volume"),
        currentTime: $("player-current-time"),
        duration: $("player-duration"),
        queueToggle: $("player-queue-toggle"),
        queuePanel: $("player-queue-panel"),
        queueList: $("player-queue-list"),
        queueHeading: $("player-queue-heading"),
    };

    const STORAGE_KEY = "music-service-player-v1";

    let queue = [];
    let currentIndex = -1;
    let shuffleEnabled = false;
    let shuffleHistory = [];
    let repeatMode = "off";
    let restoredTime = 0;
    let restorePositionPending = false;

    const repeatModes = ["off", "all", "one"];

    function formatTime(seconds) {
        if (!Number.isFinite(seconds) || seconds < 0) {
            return "0:00";
        }

        const minutes = Math.floor(seconds / 60);
        const remaining = Math.floor(seconds % 60);

        return `${minutes}:${String(remaining).padStart(2, "0")}`;
    }

    function currentTrack() {
        return queue[currentIndex] || null;
    }

    function saveState() {
        try {
            sessionStorage.setItem(
                STORAGE_KEY,
                JSON.stringify({
                    queue,
                    currentIndex,
                    shuffleEnabled,
                    shuffleHistory,
                    repeatMode,
                    volume: audio.volume,
                    currentTime: restorePositionPending ? restoredTime : audio.currentTime,
                })
            );
        } catch (error) {
            console.warn("Не удалось сохранить плеер", error);
        }
    }

    function restoreState() {
        try {
            const raw = sessionStorage.getItem(STORAGE_KEY);
            if (!raw) return;

            const saved = JSON.parse(raw);

            if (Array.isArray(saved.queue)) {
                queue = saved.queue.filter(
                    track => track && track.audioUrl
                );
            }

            if (Number.isInteger(saved.currentIndex)) {
                currentIndex = saved.currentIndex;
            }

            if (currentIndex < 0 || currentIndex >= queue.length) {
                currentIndex = -1;
            }

            shuffleEnabled = saved.shuffleEnabled === true;
            if (shuffleEnabled && currentIndex >= 0) {
                const history = saved.shuffleHistory;
                if (Array.isArray(history) &&
                    history.includes(currentIndex) &&
                    new Set(history).size === history.length &&
                    history.every(index => Number.isInteger(index) && index >= 0 && index < queue.length)) {
                    shuffleHistory = history;
                } else {
                    shuffleHistory = [currentIndex];
                }
            }

            if (repeatModes.includes(saved.repeatMode)) {
                repeatMode = saved.repeatMode;
            }

            if (typeof saved.volume === "number") {
                audio.volume = Math.min(
                    1,
                    Math.max(0, saved.volume)
                );
            }

            if (
                typeof saved.currentTime === "number" &&
                Number.isFinite(saved.currentTime)
            ) {
                restoredTime = Math.max(0, saved.currentTime);
            }
        } catch (error) {
            console.warn("Не удалось восстановить плеер", error);
        }
    }

    function trackFromButton(button) {
        return {
            id: button.dataset.trackId,
            title: button.dataset.title || "Без названия",
            artist: button.dataset.artist?.trim() || "Неизвестный исполнитель",
            audioUrl: button.dataset.audioUrl,
            coverUrl: button.dataset.coverUrl?.trim() || "",
        };
    }

    function nextShuffledIndex() {
        const historyPosition = shuffleHistory.indexOf(currentIndex);
        if (historyPosition >= 0 && historyPosition + 1 < shuffleHistory.length) {
            return shuffleHistory[historyPosition + 1];
        }

        const played = new Set(shuffleHistory);
        let candidates = [...queue.keys()].filter(index => !played.has(index));

        if (!candidates.length && repeatMode === "all") {
            shuffleHistory = [];
            candidates = [...queue.keys()].filter(index => queue.length === 1 || index !== currentIndex);
        }

        return candidates[Math.floor(Math.random() * candidates.length)] ?? -1;
    }

    function renderQueue() {
        elements.queueList.replaceChildren();

        elements.queueHeading.textContent = shuffleEnabled
            ? "Треки для случайного воспроизведения"
            : "Очередь воспроизведения";

        for (const index of queue.keys()) {
            const track = queue[index];
            const item = document.createElement("li");
            const button = document.createElement("button");

            button.type = "button";
            button.textContent = `${track.title} — ${track.artist}`;
            button.dataset.queueIndex = String(index);

            if (index === currentIndex) {
                button.classList.add("is-current");
                button.setAttribute("aria-current", "true");
            }

            item.appendChild(button);
            elements.queueList.appendChild(item);
        }
    }

    function render() {
        const track = currentTrack();

        elements.title.textContent = track
            ? track.title
            : "Ничего не играет";

        elements.artist.textContent = track
            ? track.artist
            : "Выберите композицию";

        const coverUrl = track?.coverUrl;
        elements.coverImage.hidden = !coverUrl;
        elements.coverPlaceholder.toggleAttribute("hidden", Boolean(coverUrl));
        if (coverUrl && elements.coverImage.getAttribute("src") !== coverUrl) {
            elements.coverImage.src = coverUrl;
        }

        elements.toggle.classList.toggle("is-playing", !audio.paused);
        elements.toggle.setAttribute(
            "aria-label",
            audio.paused ? "Воспроизвести" : "Пауза"
        );

        elements.shuffle.classList.toggle(
            "is-active",
            shuffleEnabled
        );

        elements.shuffle.setAttribute(
            "aria-pressed",
            String(shuffleEnabled)
        );

        elements.repeat.classList.toggle("is-repeat-one", repeatMode === "one");

        elements.repeat.classList.toggle(
            "is-active",
            repeatMode !== "off"
        );

        const repeatLabel = {
            off: "Повтор выключен",
            all: "Повтор всей очереди",
            one: "Повтор одного трека",
        }[repeatMode];
        elements.repeat.title = repeatLabel;
        elements.repeat.setAttribute("aria-label", repeatLabel);

        elements.repeat.setAttribute(
            "aria-pressed",
            String(repeatMode !== "off")
        );

        elements.volume.value = String(audio.volume);

        renderQueue();
        updateProgress();
    }

    function updateProgress() {
        const duration = Number.isFinite(audio.duration)
            ? audio.duration
            : 0;

        elements.currentTime.textContent =
            formatTime(audio.currentTime);

        elements.duration.textContent = formatTime(duration);

        elements.seek.disabled = duration <= 0;
        elements.seek.max = String(duration || 100);
        elements.seek.value = String(
            duration ? Math.min(audio.currentTime, duration) : 0
        );
    }

    async function startPlayback() {
        if (!currentTrack()) return;

        try {
            await audio.play();
        } catch (error) {
            console.warn("Воспроизведение не началось", error);
        }

        render();
    }

    function loadTrack(index, shouldPlay = true) {
        if (index < 0 || index >= queue.length) return;

        document.dispatchEvent(
            new CustomEvent("music:track-change")
        );

        restorePositionPending = false;
        currentIndex = index;
        if (shuffleEnabled && !shuffleHistory.includes(index)) shuffleHistory.push(index);

        const track = currentTrack();

        audio.pause();
        audio.src = track.audioUrl;
        audio.load();

        render();
        saveState();

        if (shouldPlay) {
            startPlayback();
        }
    }

    function togglePlayback() {
        if (!currentTrack()) {
            playFromButton();
            return;
        }

        if (audio.paused) {
            startPlayback();
        } else {
            audio.pause();
        }
    }

    function nextTrack(fromEnded = false) {
        if (!queue.length) return;

        let nextIndex = currentIndex + 1;
        if (shuffleEnabled) {
            nextIndex = nextShuffledIndex();
        } else if (nextIndex === queue.length && repeatMode === "all") {
            nextIndex = 0;
        }

        if (nextIndex >= 0 && nextIndex < queue.length) {
            loadTrack(nextIndex);
            return;
        }

        if (fromEnded) {
            audio.pause();
            render();
            saveState();
        }
    }

    function previousTrack() {
        if (!queue.length) return;

        if (audio.currentTime > 3) {
            audio.currentTime = 0;
            return;
        }

        const position = shuffleEnabled ? shuffleHistory.indexOf(currentIndex) : currentIndex;
        if (position > 0) {
            loadTrack(shuffleEnabled ? shuffleHistory[position - 1] : position - 1);
        } else {
            audio.currentTime = 0;
        }
    }

    function playFromButton(button = null) {
        const buttons = [
            ...document.querySelectorAll(
                "#page-content .js-play-track"
            )
        ].filter(
            element => (
                element.dataset.trackId &&
                element.dataset.audioUrl
            )
        );

        if (!buttons.length || (button && !buttons.includes(button))) return;

        if (button?.hasAttribute("data-play-in-current-queue")) {
            const track = trackFromButton(button);
            const existingIndex = currentTrack()?.id === track.id
                ? currentIndex
                : queue.findIndex(item => item.id === track.id);
            const selectedIndex = existingIndex < 0 ? queue.length : existingIndex;

            queue[selectedIndex] = track;
            loadTrack(selectedIndex);
            return;
        }

        const tracks = new Map();
        for (const element of buttons) {
            const track = trackFromButton(element);
            const key = element.dataset.playlistItemId ? element : track.id;
            if (!tracks.has(key) || element === button) tracks.set(key, track);
        }
        queue = [...tracks.values()];
        const selectedTrack = button
            ? tracks.get(button.dataset.playlistItemId ? button : button.dataset.trackId)
            : null;
        const selectedIndex = queue.indexOf(selectedTrack);

        shuffleHistory = [];
        const firstIndex = shuffleEnabled && selectedIndex < 0
            ? Math.floor(Math.random() * queue.length)
            : Math.max(0, selectedIndex);
        loadTrack(firstIndex);
    }

    // Global event delegation: works after HTML replacement.
    document.addEventListener("click", (event) => {
        const playButton = event.target.closest(".js-play-track");

        if (playButton) {
            event.preventDefault();
            playFromButton(playButton);
            return;
        }

        const queueButton = event.target.closest(
            "[data-queue-index]"
        );

        if (queueButton) {
            const index = Number(queueButton.dataset.queueIndex);
            loadTrack(index);
        }
    });

    elements.toggle.addEventListener("click", togglePlayback);
    elements.next.addEventListener("click", () => nextTrack());
    elements.previous.addEventListener("click", previousTrack);

    elements.shuffle.addEventListener("click", () => {
        shuffleEnabled = !shuffleEnabled;
        shuffleHistory = shuffleEnabled && currentIndex >= 0 ? [currentIndex] : [];
        render();
        saveState();
    });

    elements.repeat.addEventListener("click", () => {
        const index = repeatModes.indexOf(repeatMode);
        repeatMode = repeatModes[(index + 1) % repeatModes.length];

        render();
        saveState();
    });

    elements.volume.addEventListener("input", (event) => {
        audio.volume = Number(event.target.value);
        saveState();
    });

    elements.seek.addEventListener("input", (event) => {
        if (Number.isFinite(audio.duration)) {
            audio.currentTime = Number(event.target.value);
        }
    });

    elements.queueToggle.addEventListener("click", () => {
        const expanded =
            elements.queueToggle.getAttribute("aria-expanded") === "true";

        elements.queueToggle.setAttribute(
            "aria-expanded",
            String(!expanded)
        );

        elements.queuePanel.hidden = expanded;
    });

    audio.addEventListener("ended", () => {
        if (repeatMode === "one") {
            audio.currentTime = 0;
            startPlayback();
        } else {
            nextTrack(true);
        }
    });

    audio.addEventListener("timeupdate", () => {
        updateProgress();
    });

    audio.addEventListener("durationchange", updateProgress);
    audio.addEventListener("seeked", saveState);

    audio.addEventListener("loadedmetadata", () => {
        if (restorePositionPending) {
            const duration = Number.isFinite(audio.duration)
                ? audio.duration
                : restoredTime;

            audio.currentTime = Math.min(
                restoredTime,
                duration
            );

            restorePositionPending = false;
        }

        updateProgress();
    });

    audio.addEventListener("play", render);
    audio.addEventListener("pause", render);
    audio.addEventListener("volumechange", () => {
        elements.volume.value = String(audio.volume);
    });

    audio.addEventListener("error", () => {
        console.error(
            "Ошибка загрузки аудио:",
            audio.error
        );

        elements.title.textContent = (
            "Не удалось воспроизвести композицию"
        );

        elements.toggle.classList.remove("is-playing");

        elements.toggle.setAttribute(
            "aria-label",
            "Повторить воспроизведение"
        );
    });

    // Save position periodically, not on every timeupdate.
    let lastSave = 0;

    audio.addEventListener("emptied", () => {
        lastSave = 0;
        updateProgress();
    });

    audio.addEventListener("timeupdate", () => {
        if (audio.currentTime - lastSave >= 5 ||
            audio.currentTime < lastSave) {
            lastSave = audio.currentTime;
            saveState();
        }
    });

    document.addEventListener("visibilitychange", () => {
        if (document.visibilityState === "hidden") {
            saveState();
        }
    });

    window.addEventListener("pagehide", saveState);

    restoreState();

    if (currentTrack()) {
        restorePositionPending = true;
        audio.src = currentTrack().audioUrl;
        audio.load();
    }

    render();

    window.musicPlayer = {
        playFromButton,
        togglePlayback,
        nextTrack,
        previousTrack,
        getCurrentTrack: () => currentTrack(),
    };
})();
