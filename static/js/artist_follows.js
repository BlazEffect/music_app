
(() => {
    "use strict";

    function getCsrfToken() {
        return document.querySelector(
            "#csrf-store input[name='csrfmiddlewaretoken']"
        )?.value || "";
    }

    function showMessage(message, type = "success") {
        if (window.musicUI?.showToast) {
            window.musicUI.showToast(message, type);
        } else if (type === "error") {
            window.alert(message);
        }
    }

    function updateButton(button, following) {
        button.dataset.following = String(following);

        button.setAttribute(
            "aria-pressed",
            String(following)
        );

        button.classList.toggle(
            "is-following",
            following
        );

        button.querySelector("[data-follow-label]").textContent = following
            ? "Вы подписаны"
            : "Подписаться";
    }

    document.addEventListener("click", async event => {
        const button = event.target.closest(
            ".js-artist-follow"
        );

        if (!button) return;

        event.preventDefault();

        if (button.disabled) return;

        const currentlyFollowing = (
            button.dataset.following === "true"
        );

        const url = currentlyFollowing
            ? button.dataset.unfollowUrl
            : button.dataset.followUrl;

        button.disabled = true;

        try {
            const response = await fetch(url, {
                method: "POST",
                credentials: "same-origin",
                headers: {
                    "X-CSRFToken": getCsrfToken(),
                    "X-Requested-With": "XMLHttpRequest",
                },
            });

            if (response.redirected) {
                throw new Error(
                    "Сессия авторизации изменилась. Обновите страницу."
                );
            }

            const contentType = (
                response.headers.get("content-type") || ""
            );

            if (!contentType.includes("application/json")) {
                throw new Error(
                    "Сервер вернул неожиданный ответ."
                );
            }

            const data = await response.json();

            if (!response.ok || !data.success) {
                throw new Error(
                    data.error || "Не удалось изменить подписку."
                );
            }

            if (!button.isConnected) return;

            updateButton(
                button,
                data.following
            );

            const countElement = document.getElementById(
                "artist-followers-count"
            );

            if (countElement) {
                countElement.textContent = (
                    `Подписчиков: ${data.followers_count}`
                );
            }

            showMessage(
                data.following
                    ? "Вы подписались на исполнителя"
                    : "Подписка отменена"
            );

        } catch (error) {
            console.error("Ошибка подписки:", error);

            showMessage(
                error.message,
                "error"
            );
        } finally {
            if (button.isConnected) {
                button.disabled = false;
            }
        }
    });
})();
