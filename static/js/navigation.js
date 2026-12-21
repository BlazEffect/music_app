(() => {
    "use strict";

    const CONTENT_SELECTOR = "#page-content";

    let controller = null;
    let navigationNumber = 0;

    const excludedPrefixes = ["/admin/", "/accounts/",];

    function canNavigate(url) {
        if (url.origin !== window.location.origin) {
            return false;
        }

        return !excludedPrefixes.some(prefix => url.pathname.startsWith(prefix));
    }

    async function navigate(url, options = {}) {
        const {push = true} = options;
        const navigationId = ++navigationNumber;

        const progress = document.getElementById("navigation-progress");

        if (progress) {
            progress.hidden = false;
        }

        if (controller) {
            controller.abort();
        }

        controller = new AbortController();

        const target = document.querySelector(CONTENT_SELECTOR);

        if (!target) {
            window.location.assign(url);
            return;
        }

        try {
            const response = await fetch(url, {
                method: "GET", credentials: "same-origin", headers: {
                    "X-Requested-With": "XMLHttpRequest",
                }, signal: controller.signal, redirect: "follow",
            });

            if (!response.ok) {
                throw new Error(`Ошибка HTTP ${response.status}`);
            }

            const contentType = response.headers.get("content-type") || "";

            if (!contentType.includes("text/html")) {
                throw new Error("Ожидался HTML-ответ");
            }

            const html = await response.text();

            if (navigationId !== navigationNumber) {
                return;
            }

            const parsed = new DOMParser().parseFromString(html, "text/html");

            const newContent = parsed.querySelector(CONTENT_SELECTOR);

            if (!newContent) {
                throw new Error("В ответе отсутствует #page-content");
            }

            const finalUrl = new URL(response.url);

            if (!canNavigate(finalUrl)) {
                window.location.assign(finalUrl.href);
                return;
            }

            // Keep player and audio element untouched.
            target.replaceChildren(...Array.from(newContent.childNodes));

            target.setAttribute("tabindex", "-1");
            target.focus({preventScroll: true});

            document.title = parsed.title;

            if (push) {
                window.history.pushState({partialNavigation: true}, "", finalUrl.href);
            }

            window.scrollTo(0, 0);

            document.dispatchEvent(new CustomEvent("music:page-loaded", {
                detail: {
                    url: finalUrl.href,
                },
            }));

        } catch (error) {
            if (error.name === "AbortError") {
                return;
            }

            console.error("Ошибка навигации:", error);

            // Graceful fallback to normal browser navigation.
            window.location.assign(url);
        } finally {
            if (navigationId === navigationNumber && progress) {
                progress.hidden = true;
            }
        }
    }

    document.addEventListener("click", (event) => {
        if (event.defaultPrevented) return;

        if (event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) {
            return;
        }

        const link = event.target.closest("a[href]");

        if (!link) return;

        if (link.hasAttribute("download") || (link.target && link.target !== "_self") || link.dataset.noPartial !== undefined) {
            return;
        }

        const url = new URL(link.href);

        if (url.href === window.location.href) {
            return;
        }

        if (!["http:", "https:"].includes(url.protocol)) {
            return;
        }

        if (!canNavigate(url)) {
            return;
        }

        if (url.pathname === window.location.pathname && url.search === window.location.search && url.hash) {
            return;
        }

        event.preventDefault();
        navigate(url.href);
    });

    document.addEventListener("submit", (event) => {
        const form = event.target;

        if (!(form instanceof HTMLFormElement)) {
            return;
        }

        if (form.dataset.noPartial !== undefined) {
            return;
        }

        if (form.method.toUpperCase() !== "GET") {
            return;
        }

        if (form.enctype === "multipart/form-data") {
            return;
        }

        const action = form.action || window.location.href;
        const url = new URL(action);

        if (!canNavigate(url)) {
            return;
        }

        event.preventDefault();

        const data = new FormData(form, event.submitter);
        const params = new URLSearchParams();

        for (const [key, value] of data.entries()) {
            if (typeof value === "string") {
                params.append(key, value);
            }
        }

        url.search = params.toString();

        navigate(url.href);
    });

    window.addEventListener("popstate", () => {
        navigate(window.location.href, {
            push: false,
        });
    });

    window.musicNavigate = navigate;
})();
