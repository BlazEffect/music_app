(() => {
    "use strict";

    function csrfToken() {
        return document.querySelector(
            "#csrf-store input[name='csrfmiddlewaretoken']"
        )?.value || "";
    }

    function showError(message) {
        if (window.musicUI) {
            window.musicUI.showToast(message, "error");
        } else {
            window.alert(message);
        }
    }

    async function sendForm(form) {
        const submitButton = form.querySelector(
            "button[type='submit']"
        );

        if (submitButton) {
            submitButton.disabled = true;
        }

        try {
            const response = await fetch(form.action, {
                method: "POST",
                credentials: "same-origin",
                headers: {
                    "X-CSRFToken": csrfToken(),
                    "X-Requested-With": "XMLHttpRequest",
                },
                body: new FormData(form),
            });

            const contentType =
                response.headers.get("content-type") || "";

            if (!contentType.includes("application/json")) {
                throw new Error(
                    "Сервер вернул неожиданный ответ."
                );
            }

            const data = await response.json();

            if (!response.ok || !data.success) {
                if (data.errors) {
                    const errors = Object.values(data.errors)
                        .flat()
                        .map(error => error.message)
                        .join("\n");

                    throw new Error(errors);
                }

                throw new Error(
                    data.error || "Не удалось выполнить действие."
                );
            }

            window.musicUI?.showToast(
                "Изменения сохранены",
                "success"
            );

            if (data.url) {
                const target = new URL(
                    data.url,
                    window.location.href
                );

                if (window.musicNavigate) {
                    window.musicNavigate(target.href, {
                        push: target.href !== window.location.href,
                    });
                } else {
                    window.location.assign(target.href);
                }
            }

        } catch (error) {
            showError(error.message);
        } finally {
            if (submitButton && submitButton.isConnected) {
                submitButton.disabled = false;
            }
        }
    }

    const pendingFavorites = new Set();
    const changedFavoriteButtons = new WeakSet();

    function updateFavoriteButton(button, isFavorite) {
        button.classList.toggle("is-favorite", isFavorite);

        button.setAttribute(
            "aria-pressed",
            String(isFavorite)
        );

        button.setAttribute(
            "aria-label",
            isFavorite
                ? "Удалить из избранного"
                : "Добавить в избранное"
        );
    }

    function initializeFavorites() {
        const buttons = [
            ...document.querySelectorAll(
                "#page-content .js-favorite-toggle"
            )
        ];

        if (!buttons.length) return;

        const ids = [
            ...new Set(
                buttons.map(button => button.dataset.trackId)
            )
        ];

        for (let offset = 0; offset < ids.length; offset += 100) {
            loadFavoriteStatus(ids.slice(offset, offset + 100), buttons);
        }
    }

    async function loadFavoriteStatus(ids, buttons) {
        const requestedIds = new Set(ids);
        const requestedButtons = buttons.filter(button =>
            requestedIds.has(button.dataset.trackId) &&
            !pendingFavorites.has(button.dataset.trackId)
        );

        try {
            const url = new URL(
                "/favorites/status/",
                window.location.origin
            );

            url.searchParams.set("ids", ids.join(","));

            const response = await fetch(url, {
                credentials: "same-origin",
            });

            if (!response.ok) return;

            const data = await response.json();
            const favoriteIds = new Set(
                data.ids.map(String)
            );

            requestedButtons.forEach(button => {
                if (button.isConnected && !changedFavoriteButtons.has(button)) {
                    updateFavoriteButton(button, favoriteIds.has(button.dataset.trackId));
                }
            });
        } catch (error) {
            console.warn(
                "Не удалось загрузить избранное",
                error
            );
        }
    }

    document.addEventListener("submit", event => {
        const form = event.target.closest(
            "form[data-ajax-form]"
        );

        if (!form) return;

        event.preventDefault();

        const confirmation = form.dataset.confirm;

        if (
            confirmation &&
            !window.confirm(confirmation)
        ) {
            return;
        }

        sendForm(form);
    });

    document.addEventListener("click", async event => {
        const button = event.target.closest(
            ".js-favorite-toggle"
        );

        if (!button) return;

        event.preventDefault();

        const trackId = button.dataset.trackId;
        if (button.disabled || pendingFavorites.has(trackId)) return;
        pendingFavorites.add(trackId);
        button.disabled = true;

        try {
            const response = await fetch(
                button.dataset.favoriteUrl,
                {
                    method: "POST",
                    credentials: "same-origin",
                    headers: {
                        "X-CSRFToken": csrfToken(),
                        "X-Requested-With": "XMLHttpRequest",
                    },
                }
            );

            const data = await response.json();

            if (!response.ok) {
                throw new Error(
                    data.error || "Ошибка избранного."
                );
            }

            document.querySelectorAll(
                `.js-favorite-toggle[data-track-id="${data.track_id}"]`
            ).forEach(matchingButton => {
                changedFavoriteButtons.add(matchingButton);
                updateFavoriteButton(matchingButton, data.is_favorite);
            });
            window.musicUI?.showToast(
                data.is_favorite
                    ? "Композиция добавлена в избранное"
                    : "Композиция удалена из избранного",
                "success"
            );

        } catch (error) {
            showError(error.message);
        } finally {
            pendingFavorites.delete(trackId);
            button.disabled = false;
        }
    });

    // Initial page and subsequent partial navigation.
    initializeFavorites();

    document.addEventListener(
        "music:page-loaded",
        initializeFavorites
    );
})();
