(() => {
    "use strict";

    const sidebar = document.getElementById("sidebar");
    const toggle = document.getElementById("sidebar-toggle");
    const toastContainer = document.getElementById("toast-container");

    function closeSidebar() {
        document.body.classList.remove("sidebar-open");

        toggle?.setAttribute("aria-expanded", "false");
    }

    function toggleSidebar() {
        const isOpen = document.body.classList.toggle(
            "sidebar-open"
        );

        toggle?.setAttribute(
            "aria-expanded",
            String(isOpen)
        );
    }

    toggle?.addEventListener("click", toggleSidebar);

    document.addEventListener("keydown", event => {
        if (
            event.key === "Escape" &&
            document.body.classList.contains("sidebar-open")
        ) {
            closeSidebar();
            toggle?.focus();
        }
    });

    document.addEventListener("click", event => {
        if (!document.body.classList.contains("sidebar-open")) {
            return;
        }

        if (
            !sidebar?.contains(event.target) &&
            !toggle?.contains(event.target)
        ) {
            closeSidebar();
        }
    });

    function updateActiveNavigation() {
        const pathname = window.location.pathname;

        document.querySelectorAll(
            ".sidebar-nav a"
        ).forEach(link => {
            const url = new URL(link.href);

            let active = url.pathname === pathname;

            if (url.pathname === "/music/" && pathname.startsWith("/tracks/")) {
                active = true;
            }

            if (url.pathname === "/artists/" && pathname.startsWith("/artists/")) {
                active = true;
            }

            if (url.pathname === "/playlists/" && pathname.startsWith("/playlists/")) {
                active = true;
            }

            if (url.pathname === "/studio/" && pathname.startsWith("/studio/")) {
                active = true;
            }

            if (url.pathname === "/history/" && pathname.startsWith("/history/")) {
                active = true;
            }

            if (url.pathname === "/following/" && pathname === "/following/") {
                active = true;
            }

            link.classList.toggle("is-active", active);

            if (active) {
                link.setAttribute("aria-current", "page");
            } else {
                link.removeAttribute("aria-current");
            }
        });
    }

    function showToast(message, type = "success") {
        if (!toastContainer) return;

        const toast = document.createElement("div");
        toast.className = `toast toast-${type}`;
        toast.textContent = message;
        toast.setAttribute("role", type === "error" ? "alert" : "status");

        toastContainer.appendChild(toast);

        setTimeout(() => {
            toast.remove();
        }, 4000);
    }

    document.addEventListener("music:page-loaded", () => {
        updateActiveNavigation();
        closeSidebar();
    });

    updateActiveNavigation();

    window.musicUI = {
        showToast,
        closeSidebar,
    };
})();
