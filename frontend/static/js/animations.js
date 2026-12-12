
document.addEventListener("DOMContentLoaded", () => {

    // Check accessibility preference
    const calm = window.matchMedia(
        "(prefers-reduced-motion: reduce)"
    ).matches;

    // =====================================
    // 1. STAGGERED ANIMATIONS
    // =====================================

    [
        "nav li",
        ".nav li",
        ".stat",
        ".stats > *",
        ".card",
        ".table tbody tr"
    ].forEach(selector => {

        document.querySelectorAll(selector).forEach((el, i) => {
            el.style.setProperty("--i", Math.min(i, 12));
        });

    });

    // =====================================
    // 2. DASHBOARD NUMBER COUNT-UP
    // =====================================

    if (!calm) {

        document.querySelectorAll(
            ".stat .value, .stats .value"
        ).forEach(el => {

            const original = el.textContent.trim();

            const match = original.match(
                /^(\D*)(\d[\d,]*(\.\d+)?)(\D*)$/
            );

            if (!match) return;

            const target = parseFloat(
                match[2].replace(/,/g, "")
            );

            if (!target) return;

            const start = performance.now();

            function step(now) {

                const progress = Math.min(
                    (now - start) / 1200,
                    1
                );

                if (progress < 1) {

                    el.textContent =
                        match[1] +
                        Math.floor(target * progress).toLocaleString("en-US") +
                        match[4];

                    requestAnimationFrame(step);

                } else {

                    el.textContent = original;

                }
            }

            requestAnimationFrame(step);

        });

    }

    // =====================================
    // 3. BUTTON RIPPLE EFFECT
    // =====================================

    document.addEventListener("click", e => {

        const button = e.target.closest(".btn");

        if (!button || calm) return;

        const box = button.getBoundingClientRect();

        const size = Math.max(box.width, box.height);

        const circle = document.createElement("span");

        circle.className = "ripple";

        circle.style.width = size + "px";
        circle.style.height = size + "px";

        circle.style.left =
            e.clientX - box.left - size / 2 + "px";

        circle.style.top =
            e.clientY - box.top - size / 2 + "px";

        button.appendChild(circle);

        setTimeout(() => circle.remove(), 600);

    });

    // =====================================
    // 4. FORM LOADING & INPUT SHAKE
    // =====================================

    document.addEventListener("submit", e => {

        const form = e.target;

        const submitButton = e.submitter;

        setTimeout(() => {

            if (e.defaultPrevented) {

                form.querySelectorAll(
                    ".input:invalid"
                ).forEach(input => {

                    const field =
                        input.closest(".field") || input;

                    field.classList.remove("shake");

                    void field.offsetWidth;

                    field.classList.add("shake");

                });

            } else if (submitButton) {

                submitButton.classList.add("is-loading");

            }

        }, 0);

    });

    // Remove loading state when returning to page
    window.addEventListener("pageshow", () => {

        document.querySelectorAll(
            ".is-loading"
        ).forEach(button => {

            button.classList.remove("is-loading");

        });

    });

    // =====================================
    // 5. LOGIN PAGE FLOATING BUBBLES
    // =====================================

    const isLoginPage =
        document.querySelector('input[type="password"]') &&
        !document.querySelector(".sidebar") &&
        !document.querySelector("nav");

    if (!calm && isLoginPage) {

        for (let i = 0; i < 15; i++) {

            const bubble = document.createElement("span");

            const size = 20 + Math.random() * 70;

            bubble.className = "bubble";

            bubble.style.width = size + "px";
            bubble.style.height = size + "px";

            bubble.style.left =
                Math.random() * 95 + "%";

            bubble.style.animationDuration =
                8 + Math.random() * 10 + "s";

            bubble.style.animationDelay =
                -Math.random() * 10 + "s";

            document.body.appendChild(bubble);

        }

    }

});
