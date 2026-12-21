(() => {
    "use strict";

    function csrfToken() {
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

    async function performAction(button, restore) {
        if (button.disabled) return;

        button.disabled = true;

        try {
            const response = await fetch(button.dataset.url, {
                method: "POST",
                credentials: "same-origin",
                headers: {
                    "X-CSRFToken": csrfToken(),
                    "X-Requested-With": "XMLHttpRequest",
                },
            });

            if (response.redirected) {
                throw new Error(
                    "Пожалуйста, войдите в аккаунт повторно."
                );
            }

            const contentType = (
                response.headers.get("content-type") || ""
            );

            if (!contentType.includes("application/json")) {
                throw new Error("Неожиданный ответ сервера.");
            }

            const data = await response.json();

            if (!response.ok || !data.success) {
                throw new Error(
                    data.error || "Не удалось сохранить изменение."
                );
            }

            const container = restore
                ? button.closest("[data-dismissed-track]")
                : button.closest("[data-recommendation-track]");

            container?.remove();

            showMessage(
                restore
                    ? "Композиция снова может появляться в рекомендациях"
                    : "Композиция скрыта из рекомендаций"
            );

        } catch (error) {
            console.error("Ошибка рекомендаций:", error);
            showMessage(error.message, "error");
        } finally {
            if (button.isConnected) {
                button.disabled = false;
            }
        }
    }

    document.addEventListener("click", event => {
        const dismissButton = event.target.closest(
            ".js-dismiss-recommendation"
        );

        if (dismissButton) {
            event.preventDefault();
            performAction(dismissButton, false);
            return;
        }

        const restoreButton = event.target.closest(
            ".js-restore-recommendation"
        );

        if (restoreButton) {
            event.preventDefault();
            performAction(restoreButton, true);
        }
    });
})();
