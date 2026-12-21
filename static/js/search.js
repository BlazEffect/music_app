(() => {
    "use strict";

    const SUGGESTIONS_URL = "/search/suggestions/";
    const DELAY = 250;

    let timer = null;
    let controller = null;
    let requestVersion = 0;

    function getElements() {
        return {
            input: document.getElementById("music-search-input"),
            container: document.getElementById(
                "music-search-suggestions"
            ),
        };
    }

    function hideSuggestions() {
        const {input, container} = getElements();

        if (!input || !container) return;

        container.hidden = true;
        container.replaceChildren();

        input.setAttribute("aria-expanded", "false");
    }

    function renderSuggestions(items) {
        const {input, container} = getElements();

        if (!input || !container) return;

        container.replaceChildren();

        if (!items.length) {
            hideSuggestions();
            return;
        }

        const fragment = document.createDocumentFragment();

        items.forEach((item, index) => {
            const link = document.createElement("a");

            link.className = "music-search-suggestion";
            link.href = item.url;
            link.id = `music-search-option-${index}`;
            link.setAttribute("role", "option");

            const icon = document.createElement("span");
            icon.className = "music-search-suggestion-icon";
            icon.setAttribute("aria-hidden", "true");

            const iconName = {
                track: "music",
                album: "library",
                artist: "artists",
            }[item.type] || "music";
            const svgNamespace = "http://www.w3.org/2000/svg";
            const svg = document.createElementNS(svgNamespace, "svg");
            svg.setAttribute("class", "ui-icon");
            svg.setAttribute("focusable", "false");
            const use = document.createElementNS(svgNamespace, "use");
            use.setAttribute("href", document.body.dataset.iconSprite + "#" + iconName);
            svg.append(use);
            icon.append(svg);

            const info = document.createElement("span");
            info.className = "music-search-suggestion-info";

            const title = document.createElement("strong");
            title.textContent = item.label;

            const subtitle = document.createElement("small");
            subtitle.textContent = item.subtitle;

            info.append(title, subtitle);
            link.append(icon, info);

            fragment.append(link);
        });

        container.append(fragment);
        container.hidden = false;

        input.setAttribute("aria-expanded", "true");
    }

    async function loadSuggestions(query) {
        const version = ++requestVersion;

        controller?.abort();
        controller = new AbortController();

        try {
            const url = new URL(
                SUGGESTIONS_URL,
                window.location.origin
            );

            url.searchParams.set("q", query);

            const response = await fetch(url, {
                credentials: "same-origin",
                signal: controller.signal,
                headers: {
                    "Accept": "application/json",
                },
            });

            if (!response.ok) {
                throw new Error(`HTTP ${response.status}`);
            }

            const data = await response.json();

            if (version !== requestVersion) return;

            const {input} = getElements();

            if (!input || input.value.trim() !== query) {
                return;
            }

            renderSuggestions(data.results || []);

        } catch (error) {
            if (error.name !== "AbortError") {
                console.warn("Ошибка подсказок:", error);

                if (version === requestVersion) {
                    hideSuggestions();
                }
            }
        }
    }

    document.addEventListener("input", event => {
        if (event.target.id !== "music-search-input") {
            return;
        }

        const query = event.target.value.trim();

        clearTimeout(timer);
        controller?.abort();
        requestVersion++;

        if (query.length < 2) {
            hideSuggestions();
            return;
        }

        timer = setTimeout(() => {
            loadSuggestions(query);
        }, DELAY);
    });

    document.addEventListener("keydown", event => {
        if (event.key !== "Escape") return;

        const {input} = getElements();

        if (
            document.activeElement === input ||
            document.activeElement.closest?.(
                ".music-search-suggestions"
            )
        ) {
            hideSuggestions();
        }
    });

    document.addEventListener("click", event => {
        const wrapper = event.target.closest(
            ".music-search-input-wrapper"
        );

        if (!wrapper) {
            hideSuggestions();
        }
    });

    document.addEventListener("submit", event => {
        if (event.target.matches(".music-search-form")) {
            clearTimeout(timer);
            controller?.abort();
            hideSuggestions();
        }
    });

    document.addEventListener("music:page-loaded", () => {
        clearTimeout(timer);
        controller?.abort();
        requestVersion++;
    });
})();
