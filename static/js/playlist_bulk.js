(() => {
    "use strict";

    const SEARCH_DELAY = 300;
    const MAX_SELECTED = 100;

    let searchTimer = null;
    let searchController = null;
    let searchVersion = 0;

    const selected = new Map();

    function csrfToken() {
        return document.querySelector(
            "#csrf-store input[name='csrfmiddlewaretoken']"
        )?.value || "";
    }

    function editor() {
        return document.querySelector(
            "[data-playlist-bulk-editor]"
        );
    }

    function showMessage(message, type = "success") {
        if (window.musicUI?.showToast) {
            window.musicUI.showToast(message, type);
        } else if (type === "error") {
            window.alert(message);
        }
    }

    function resetSearch() {
        clearTimeout(searchTimer);
        searchController?.abort();
        searchVersion++;
    }

    function resetSelection() {
        selected.clear();
    }

    function renderSelection() {
        const root = editor();
        if (!root) return;

        const count = root.querySelector(
            "[data-bulk-selected-count]"
        );
        const list = root.querySelector(
            "[data-bulk-selected-items]"
        );
        const addButton = root.querySelector(
            "[data-bulk-add-button]"
        );

        count.textContent = String(selected.size);
        addButton.disabled = selected.size === 0;

        list.replaceChildren();

        for (const track of selected.values()) {
            const item = document.createElement("div");
            item.className = "playlist-bulk-selected-item";

            const label = document.createElement("span");
            label.textContent = (
                `${track.title} — ${track.artists}`
            );

            const remove = document.createElement("button");
            remove.type = "button";
            remove.textContent = "Убрать";
            remove.dataset.removeTrackId = String(track.id);

            item.append(label, remove);
            list.append(item);
        }
    }

    function renderSearchResults(tracks) {
        const root = editor();
        if (!root) return;

        const container = root.querySelector(
            "[data-bulk-search-results]"
        );

        container.replaceChildren();

        if (!tracks.length) {
            container.textContent = "Ничего не найдено.";
            return;
        }

        for (const track of tracks) {
            const row = document.createElement("div");
            row.className = "playlist-bulk-result";

            const info = document.createElement("div");

            const title = document.createElement("strong");
            title.textContent = track.title;

            const artists = document.createElement("small");
            artists.textContent = track.artists;

            info.append(title, artists);

            const button = document.createElement("button");
            button.type = "button";
            button.dataset.selectTrackId = String(track.id);

            button.textContent = selected.has(track.id)
                ? "Выбрано"
                : "Выбрать";

            button.disabled = selected.has(track.id);

            row.append(info, button);
            container.append(row);
        }

        root._searchResults = tracks;
    }

    async function searchTracks(query) {
        const root = editor();
        if (!root || query.length < 2) return;

        const version = ++searchVersion;

        searchController?.abort();
        searchController = new AbortController();

        const url = new URL(
            root.dataset.searchUrl,
            window.location.origin
        );

        url.searchParams.set("q", query);

        try {
            const response = await fetch(url, {
                credentials: "same-origin",
                signal: searchController.signal,
            });

            if (!response.ok) {
                throw new Error("Не удалось выполнить поиск.");
            }

            const data = await response.json();

            if (version !== searchVersion) return;
            if (!root.isConnected) return;

            renderSearchResults(data.results || []);
        } catch (error) {
            if (error.name !== "AbortError") {
                showMessage(error.message, "error");
            }
        }
    }

    async function postForm(url, data) {
        const response = await fetch(url, {
            method: "POST",
            credentials: "same-origin",
            headers: {
                "X-CSRFToken": csrfToken(),
                "X-Requested-With": "XMLHttpRequest",
                "Accept": "application/json",
            },
            body: data,
        });

        if (response.redirected) {
            throw new Error(
                "Необходимо войти в аккаунт повторно."
            );
        }

        const contentType = (
            response.headers.get("content-type") || ""
        );

        if (!contentType.includes("application/json")) {
            throw new Error("Неожиданный ответ сервера.");
        }

        const result = await response.json();

        if (!response.ok || !result.success) {
            throw new Error(
                result.errors?.join(" ") ||
                "Не удалось выполнить операцию."
            );
        }

        return result;
    }

    function navigate(url) {
        if (window.musicNavigate) {
            return window.musicNavigate(url);
        }

        window.location.assign(url);
    }

    document.addEventListener("input", event => {
        if (!event.target.matches("[data-bulk-search-input]")) {
            return;
        }

        const query = event.target.value.trim();

        resetSearch();

        if (query.length < 2) {
            const root = editor();

            root?.querySelector(
                "[data-bulk-search-results]"
            )?.replaceChildren();

            return;
        }

        searchTimer = setTimeout(() => {
            searchTracks(query);
        }, SEARCH_DELAY);
    });

    document.addEventListener("click", async event => {
        const selectButton = event.target.closest(
            "[data-select-track-id]"
        );

        if (selectButton) {
            const root = editor();
            const id = Number(selectButton.dataset.selectTrackId);

            const track = root?._searchResults?.find(
                item => item.id === id
            );

            if (!track || selected.has(id)) return;

            if (selected.size >= MAX_SELECTED) {
                showMessage(
                    "Можно выбрать не более 100 композиций.",
                    "error"
                );
                return;
            }

            selected.set(id, track);
            selectButton.disabled = true;
            selectButton.textContent = "Выбрано";

            renderSelection();
            return;
        }

        const removeButton = event.target.closest(
            "[data-remove-track-id]"
        );

        if (removeButton) {
            const id = Number(
                removeButton.dataset.removeTrackId
            );

            selected.delete(id);
            renderSelection();

            const button = editor()?.querySelector(
                `[data-select-track-id="${id}"]`
            );

            if (button) {
                button.disabled = false;
                button.textContent = "Выбрать";
            }

            return;
        }

        const addButton = event.target.closest(
            "[data-bulk-add-button]"
        );

        if (addButton) {
            if (!selected.size || addButton.disabled) return;

            const root = editor();
            if (!root) return;

            addButton.disabled = true;

            try {
                const data = new FormData();

                for (const id of selected.keys()) {
                    data.append("track_ids", String(id));
                }

                const result = await postForm(
                    root.dataset.addUrl,
                    data
                );

                resetSelection();

                showMessage(
                    `Добавлено композиций: ${result.added_count}`
                );

                navigate(result.url);

            } catch (error) {
                showMessage(error.message, "error");

                if (addButton.isConnected) {
                    addButton.disabled = false;
                }
            }

            return;
        }

        const importButton = event.target.closest(
            ".js-import-collection"
        );

        if (importButton) {
            if (importButton.disabled) return;

            importButton.disabled = true;

            try {
                const result = await postForm(
                    importButton.dataset.url,
                    new FormData()
                );

                showMessage("Плейлист создан.");
                navigate(result.url);

            } catch (error) {
                showMessage(error.message, "error");

                if (importButton.isConnected) {
                    importButton.disabled = false;
                }
            }
        }
    });

    document.addEventListener("music:page-loaded", () => {
        resetSearch();
        resetSelection();
    });
})();
