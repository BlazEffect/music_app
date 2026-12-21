(() => {
    "use strict";

    const COUNT_URL = "/notifications/unread-count/";
    const REFRESH_INTERVAL = 60000;

    let updatingCount = false;

    function csrfToken() {
        return document.querySelector(
            "#csrf-store input[name='csrfmiddlewaretoken']"
        )?.value || "";
    }

    function showError(message) {
        if (window.musicUI?.showToast) {
            window.musicUI.showToast(message, "error");
        } else {
            console.error(message);
        }
    }

    async function refreshUnreadCount() {
        const badge = document.getElementById(
            "notifications-badge"
        );

        if (!badge || updatingCount) return;

        updatingCount = true;

        try {
            const response = await fetch(COUNT_URL, {
                credentials: "same-origin",
                headers: {
                    "Accept": "application/json",
                },
            });

            if (!response.ok || response.redirected) {
                return;
            }

            const data = await response.json();
            const count = data.unread_count;

            badge.hidden = count === 0;
            badge.textContent = count > 99 ? "99+" : String(count);

            badge.setAttribute(
                "aria-label",
                `Непрочитанных уведомлений: ${count}`
            );
        } catch (error) {
            console.warn(
                "Не удалось обновить уведомления:",
                error
            );
        } finally {
            updatingCount = false;
        }
    }

    async function post(url) {
        const response = await fetch(url, {
            method: "POST",
            credentials: "same-origin",
            headers: {
                "X-CSRFToken": csrfToken(),
                "Accept": "application/json",
            },
        });

        if (!response.ok || response.redirected) {
            throw new Error(
                "Не удалось сохранить состояние уведомления."
            );
        }

        return response.json();
    }

    async function markOneRead(button) {
        if (button.disabled) return;

        button.disabled = true;

        try {
            await post(button.dataset.url);

            const item = button.closest(
                "[data-notification-id]"
            );

            item?.classList.remove("is-unread");
            button.remove();

            await refreshUnreadCount();
        } catch (error) {
            showError(error.message);

            if (button.isConnected) {
                button.disabled = false;
            }
        }
    }

    async function markAllRead(button) {
        if (button.disabled) return;

        button.disabled = true;

        try {
            await post(button.dataset.url);

            document.querySelectorAll(
                ".notification-item.is-unread"
            ).forEach(item => {
                item.classList.remove("is-unread");
            });

            document.querySelectorAll(
                ".js-notification-read"
            ).forEach(element => {
                element.remove();
            });

            await refreshUnreadCount();
        } catch (error) {
            showError(error.message);
        } finally {
            if (button.isConnected) {
                button.disabled = false;
            }
        }
    }


    async function refreshNotificationsPage() {
        await refreshUnreadCount();

        const url = window.location.pathname + window.location.search;

        if (window.musicNavigate) {
            await window.musicNavigate(url);
        } else {
            window.location.reload();
        }
    }

    async function deleteOneNotification(button) {
        if (button.disabled) return;

        button.disabled = true;

        try {
            await post(button.dataset.url);
            await refreshNotificationsPage();
        } catch (error) {
            showError(error.message);

            if (button.isConnected) {
                button.disabled = false;
            }
        }
    }

    async function deleteAllNotifications(button) {
        if (button.disabled) return;

        const confirmed = window.confirm(
            "Удалить все уведомления? Это действие нельзя отменить."
        );

        if (!confirmed) return;

        button.disabled = true;

        try {
            await post(button.dataset.url);
            await refreshNotificationsPage();
        } catch (error) {
            showError(error.message);

            if (button.isConnected) {
                button.disabled = false;
            }
        }
    }

    document.addEventListener("click", event => {
        const deleteButton = event.target.closest(
            ".js-notification-delete"
        );

        if (deleteButton) {
            event.preventDefault();
            deleteOneNotification(deleteButton);
            return;
        }

        const deleteAllButton = event.target.closest(
            "#notifications-delete-all"
        );

        if (deleteAllButton) {
            event.preventDefault();
            deleteAllNotifications(deleteAllButton);
            return;
        }

        const readButton = event.target.closest(
            ".js-notification-read"
        );

        if (readButton) {
            event.preventDefault();
            markOneRead(readButton);
            return;
        }

        const readAllButton = event.target.closest(
            "#notifications-read-all"
        );

        if (readAllButton) {
            event.preventDefault();
            markAllRead(readAllButton);
        }
    });

    document.addEventListener(
        "music:page-loaded",
        refreshUnreadCount
    );

    document.addEventListener(
        "visibilitychange",
        () => {
            if (!document.hidden) {
                refreshUnreadCount();
            }
        }
    );

    // Poll only while the page is visible.
    setInterval(() => {
        if (!document.hidden) {
            refreshUnreadCount();
        }
    }, REFRESH_INTERVAL);

    refreshUnreadCount();

    // Other scripts can request a badge refresh.
    window.musicNotifications = {
        refreshUnreadCount,
    };
})();
