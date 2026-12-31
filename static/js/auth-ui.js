(function initAuthUi() {
    // Password visibility toggles (shared across login and signup forms)
    document.querySelectorAll('[data-password-toggle]').forEach((btn) => {
        const targetId = btn.getAttribute('data-password-toggle');
        const input = targetId ? document.getElementById(targetId) : null;
        if (!input) return;

        btn.addEventListener('click', () => {
            const reveal = input.type === 'password';
            input.type = reveal ? 'text' : 'password';
            btn.setAttribute('aria-pressed', reveal ? 'true' : 'false');
            btn.setAttribute('aria-label', reveal ? 'Hide password' : 'Show password');
            const icon = btn.querySelector('i');
            if (icon) {
                icon.className = reveal ? 'bi bi-eye-slash' : 'bi bi-eye';
            }
        });
    });

    // Floating preview card tabs inside auth showcase panel
    document.querySelectorAll('.sd-preview-widget').forEach((widget) => {
        const tabs = widget.querySelectorAll('.sd-preview-tab');
        const copyEl = widget.querySelector('[data-preview-copy]');
        const chipsWrap = widget.querySelector('[data-preview-chips]');

        tabs.forEach((tab) => {
            tab.addEventListener('click', () => {
                tabs.forEach((item) => {
                    item.classList.remove('active');
                    item.setAttribute('aria-selected', 'false');
                });
                tab.classList.add('active');
                tab.setAttribute('aria-selected', 'true');

                if (copyEl && tab.dataset.copy) {
                    copyEl.textContent = tab.dataset.copy;
                }
                if (chipsWrap && tab.dataset.chips) {
                    const labels = tab.dataset.chips.split('|').filter(Boolean);
                    chipsWrap.replaceChildren();
                    labels.forEach((label, idx) => {
                        const chip = document.createElement('span');
                        chip.className = 'sd-preview-chip' + (idx === 0 ? ' active' : '');
                        chip.textContent = label.trim();
                        chipsWrap.appendChild(chip);
                    });
                }
            });
        });
    });

    // English Green particle halftone waveform canvas
    const canvases = document.querySelectorAll('.sd-particle-canvas');
    if (!canvases.length) return;

    const reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const palette = ['#102820', '#1b4332', '#2d6a4f', '#40916c'];

    canvases.forEach((canvas) => {
        const ctx = canvas.getContext('2d');
        if (!ctx) return;

        let width = 0;
        let height = 0;
        let dots = [];
        let rafId = null;

        function buildGrid() {
            const rect = canvas.parentElement ? canvas.parentElement.getBoundingClientRect() : null;
            width = Math.max(300, Math.round(rect ? rect.width : 520));
            height = Math.max(360, Math.round(rect ? rect.height : 600));

            const dpr = Math.min(window.devicePixelRatio || 1, 2);
            canvas.width = width * dpr;
            canvas.height = height * dpr;
            canvas.style.width = width + 'px';
            canvas.style.height = height + 'px';
            ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

            dots = [];
            const spacing = 10;
            const cx = width * 0.5;
            const cy = height * 0.48;

            for (let y = 12; y < height - 12; y += spacing) {
                for (let x = 12; x < width - 12; x += spacing) {
                    const dx = (x - cx) / (width * 0.48);
                    const dy = (y - cy) / (height * 0.46);
                    const radial = Math.sqrt(dx * dx + dy * dy);

                    // Cross-axis English Green particle density burst
                    const horizArm = Math.exp(-Math.pow((y - cy) / (height * 0.13), 2)) * Math.exp(-Math.pow(dx, 2) * 0.7);
                    const vertArm = Math.exp(-Math.pow((x - cx) / (width * 0.16), 2)) * Math.exp(-Math.pow(dy, 2) * 0.85);
                    const burst = Math.max(horizArm, vertArm, Math.max(0, 0.85 - radial) * 0.45);

                    if (burst < 0.08) continue;

                    const colorIdx = burst > 0.72 ? 0 : burst > 0.45 ? 1 : burst > 0.24 ? 2 : 3;
                    dots.push({
                        x,
                        y,
                        baseR: 0.9 + burst * 2.55,
                        alpha: 0.12 + burst * 0.82,
                        phase: x * 0.035 + y * 0.028,
                        color: palette[colorIdx],
                    });
                }
            }
        }

        function draw(timeMs) {
            ctx.clearRect(0, 0, width, height);
            const t = (timeMs || 0) * 0.0014;

            for (let i = 0; i < dots.length; i++) {
                const d = dots[i];
                const wave = reduceMotion ? 0 : Math.sin(t + d.phase) * 0.28;
                const radius = Math.max(0.5, d.baseR + wave);
                ctx.globalAlpha = Math.min(0.95, Math.max(0.08, d.alpha + wave * 0.18));
                ctx.fillStyle = d.color;
                ctx.beginPath();
                ctx.arc(d.x, d.y, radius, 0, Math.PI * 2);
                ctx.fill();
            }
            ctx.globalAlpha = 1;

            if (!reduceMotion) {
                rafId = window.requestAnimationFrame(draw);
            }
        }

        buildGrid();
        draw(0);

        let resizeTimer = null;
        window.addEventListener('resize', () => {
            window.clearTimeout(resizeTimer);
            resizeTimer = window.setTimeout(() => {
                if (rafId) window.cancelAnimationFrame(rafId);
                buildGrid();
                draw(performance.now());
            }, 120);
        });
    });
})();
