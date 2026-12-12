'use strict';

const $ = (id) => document.getElementById(id);
const STORE_KEY = 'dota2helper-settings';

// ================= ЧАСТИЦЫ НА CANVAS =================
(function () {
    const canvas = $('particles');
    if (!canvas) return;

    const ctx = canvas.getContext('2d');
    let particles = [];
    let rafId = null;

    function resize() {
        canvas.width = window.innerWidth;
        canvas.height = window.innerHeight;
    }

    function accent() {
        return getComputedStyle(document.documentElement)
            .getPropertyValue('--accent')
            .trim() || '#8b5cf6';
    }

    function spawn(count) {
        for (let i = 0; i < count && particles.length < 60; i++) {
            particles.push({
                x: Math.random() * canvas.width,
                y: Math.random() * canvas.height,
                vx: (Math.random() - 0.5) * 0.55,
                vy: (Math.random() - 0.5) * 0.55,
                r: Math.random() * 2 + 0.7,
                a: Math.random() * 0.38 + 0.12
            });
        }
    }

    function frame() {
        rafId = requestAnimationFrame(frame);
        ctx.clearRect(0, 0, canvas.width, canvas.height);
        spawn(1);

        ctx.fillStyle = accent();

        for (const p of particles) {
            p.x += p.vx;
            p.y += p.vy;

            if (p.x < 0) p.x = canvas.width;
            if (p.x > canvas.width) p.x = 0;
            if (p.y < 0) p.y = canvas.height;
            if (p.y > canvas.height) p.y = 0;

            ctx.globalAlpha = p.a;
            ctx.beginPath();
            ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
            ctx.fill();
        }

        ctx.globalAlpha = 1;
    }

    function start() {
        if (rafId === null) {
            rafId = requestAnimationFrame(frame);
        }
    }

    function stop() {
        if (rafId !== null) {
            cancelAnimationFrame(rafId);
            rafId = null;
        }

        ctx.clearRect(0, 0, canvas.width, canvas.height);
        particles = [];
    }

    window.addEventListener('resize', resize);
    resize();

    const animSelect = $('anim-select');

    if (animSelect) {
        animSelect.addEventListener('change', function () {
            if (this.value === 'none') {
                stop();
            } else {
                start();
            }
        });

        if (animSelect.value === 'none') {
            stop();
        } else {
            start();
        }
    }
})();

// ================= СОХРАНЕНИЕ НАСТРОЕК =================
function loadSettings() {
    try {
        return JSON.parse(localStorage.getItem(STORE_KEY)) || {};
    } catch (error) {
        return {};
    }
}

function saveSettings(settings) {
    try {
        localStorage.setItem(STORE_KEY, JSON.stringify(settings));
    } catch (error) {
        // localStorage может быть недоступен.
    }
}

function readUI() {
    return {
        hero: $('hero-select').value,
        bind: $('bind-input').value,
        level: $('level-slider').value,
        farmEnabled: $('farm-toggle').checked,
        mantaEnabled: $('manta-toggle').checked,
        mantaKey: $('manta-key').value || 'C',
        theme: $('theme-select').value,
        accent: $('accent-color').value,
        opacity: $('opacity-slider').value,
        glow: $('glow-toggle').checked,
        anim: $('anim-select').value
    };
}

function syncVisuals() {
    document.documentElement.setAttribute(
        'data-theme',
        $('theme-select').value
    );

    const accent = $('accent-color').value;
    document.documentElement.style.setProperty('--accent', accent);
    document.documentElement.style.setProperty('--accent-glow', `${accent}66`);

    const opacity = Number($('opacity-slider').value) / 100;
    document.documentElement.style.setProperty(
        '--panel-bg',
        `rgba(25, 25, 43, ${Math.max(0.25, opacity * 0.78)})`
    );

    document.body.classList.toggle(
        'glow-active',
        $('glow-toggle').checked
    );

    $('level-val').textContent = $('level-slider').value;

    $('manta-row').style.display =
        $('hero-select').value === 'Terrorblade' ? 'flex' : 'none';
}

function applySettingsToUI(settings) {
    const set = (id, value) => {
        const element = $(id);

        if (!element || value === undefined || value === null) return;

        if (element.type === 'checkbox') {
            element.checked = Boolean(value);
        } else {
            element.value = value;
        }
    };

    set('hero-select', settings.hero);
    set('bind-input', settings.bind);
    set('level-slider', settings.level);
    set('farm-toggle', settings.farmEnabled);
    set('manta-toggle', settings.mantaEnabled);
    set('manta-key', settings.mantaKey);
    set('theme-select', settings.theme);
    set('accent-color', settings.accent);
    set('opacity-slider', settings.opacity);
    set('glow-toggle', settings.glow);
    set('anim-select', settings.anim);

    syncVisuals();

    // Применяем режим анимации после загрузки сохранённых настроек.
    $('anim-select').dispatchEvent(new Event('change'));
}

// ================= ЗАПИСЬ БИНДА =================
function setupBindCapture() {
    const bindInput = $('bind-input');
    const bindRow = bindInput.closest('.bind-row');
    const hint = $('bind-hint');

    const supportedKeys = {
        ' ': 'space',
        Enter: 'enter',
        Escape: 'esc',
        Tab: 'tab',
        ArrowUp: 'up',
        ArrowDown: 'down',
        ArrowLeft: 'left',
        ArrowRight: 'right',
        Backspace: 'backspace',
        Delete: 'delete'
    };

    function setListening(listening) {
        bindRow.classList.toggle('is-listening', listening);
        hint.classList.toggle('is-listening', listening);

        hint.textContent = listening
            ? 'Ожидаю клавишу… нажмите нужную кнопку'
            : 'Нажмите на поле, затем нажмите нужную клавишу';
    }

    bindInput.addEventListener('focus', function () {
        setListening(true);
        bindInput.placeholder = 'Ожидаю клавишу…';
    });

    bindInput.addEventListener('blur', function () {
        setListening(false);
        bindInput.placeholder = 'Нажмите для записи';
    });

    bindInput.addEventListener('keydown', function (event) {
        event.preventDefault();
        event.stopPropagation();

        const key = event.key;
        let value = '';

        if (Object.prototype.hasOwnProperty.call(supportedKeys, key)) {
            value = supportedKeys[key];
        } else if (/^[a-z0-9]$/i.test(key)) {
            value = key.toLowerCase();
        } else if (/^F([1-9]|1[0-2])$/.test(key)) {
            value = key.toLowerCase();
        }

        if (!value) {
            hint.textContent = 'Эта клавиша не поддерживается. Попробуйте букву, цифру, Enter или F1–F12.';
            hint.classList.add('is-listening');
            return;
        }

        bindInput.value = value;
        hint.textContent = `Бинд записан: ${value.toUpperCase()}`;
        hint.classList.remove('is-listening');
        bindRow.classList.remove('is-listening');
        bindInput.blur();
    });
}

// ================= ОБРАБОТЧИКИ =================
window.addEventListener('DOMContentLoaded', function () {
    [
        'theme-select',
        'accent-color',
        'opacity-slider',
        'glow-toggle',
        'level-slider',
        'hero-select'
    ].forEach((id) => {
        const element = $(id);
        if (!element) return;

        element.addEventListener(
            id === 'accent-color' || id === 'opacity-slider' || id === 'level-slider'
                ? 'input'
                : 'change',
            syncVisuals
        );
    });

    setupBindCapture();
    applySettingsToUI(loadSettings());
});

// ================= СВЯЗЬ С PYTHON =================
function applySettings() {
    const settings = readUI();
    saveSettings(settings);

    const status = $('status-text');
    let applied = false;

    if (
        window.pywebview &&
        window.pywebview.api &&
        typeof window.pywebview.api.update_settings === 'function'
    ) {
        try {
            window.pywebview.api.update_settings(
                settings.hero,
                settings.bind,
                settings.level,
                settings.farmEnabled,
                settings.mantaEnabled,
                settings.mantaKey
            );
            applied = true;
        } catch (error) {
            applied = false;
        }
    }

    status.textContent = applied
        ? 'Настройки применены!'
        : 'Сохранено локально — Python-бэкенд не подключён';

    window.setTimeout(function () {
        status.textContent = 'Готово';
    }, 2500);
}

function closeApp() {
    if (window.pywebview?.api?.close_app) {
        window.pywebview.api.close_app();
    }
}

function minimizeApp() {
    if (window.pywebview?.api?.minimize_app) {
        window.pywebview.api.minimize_app();
    }
}

function hideApp() {
    if (window.pywebview?.api?.hide_app) {
        window.pywebview.api.hide_app();
    }
}
// ================= ЭКРАНЫ И АВТО-РАЗМЕР ОКНА =================
const SCREENS = {
    home:     { id: 'screen-home',     width: 320, footer: false },
    farm:     { id: 'screen-farm',     width: 440, footer: true },
    settings: { id: 'screen-settings', width: 440, footer: true }
};

let currentWidth = SCREENS.home.width;

function showScreen(name) {
    const cfg = SCREENS[name];
    if (!cfg) return;

    Object.values(SCREENS).forEach(function (s) {
        $(s.id).hidden = (s.id !== cfg.id);
    });

    $('footer').hidden = !cfg.footer;
    $('settings-panel').scrollTop = 0;

    currentWidth = cfg.width;
    fitWindow();
}

function fitWindow(tries) {
    tries = tries || 0;
    const api = window.pywebview && window.pywebview.api;

    // мост подключается чуть позже загрузки страницы — ждём его
    if (!api || !api.resize_window) {
        if (tries < 40) {
            window.setTimeout(function () { fitWindow(tries + 1); }, 50);
        }
        return;
    }

    const titlebar = $('drag-region').offsetHeight;
    const inner = $('panel-inner').offsetHeight;
    const panelStyle = getComputedStyle($('settings-panel'));
    const panelPad = parseFloat(panelStyle.paddingTop) + parseFloat(panelStyle.paddingBottom);
    const bodyPad = parseFloat(getComputedStyle(document.body).paddingTop) * 2;

    let height = Math.ceil(titlebar + inner + panelPad + bodyPad + 2);
    height = Math.min(height, window.screen.availHeight - 20);

    api.resize_window(currentWidth, height);
}

window.addEventListener('DOMContentLoaded', function () {
    // у Terrorblade появляется строка Манты — окно должно подрасти
    $('hero-select').addEventListener('change', function () {
        window.setTimeout(fitWindow, 0);
    });

    showScreen('home');
});