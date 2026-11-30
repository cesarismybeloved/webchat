/* A Monika percebe quando alguém tenta abrir as ferramentas de desenvolvedor.
   Tudo é simulação: nada é bloqueado, não há requisições e nenhum dado muda.
   O estado fica no sessionStorage, então fechar e reabrir o painel não reinicia a cena. */
(function () {
  "use strict";

  const STORE_KEY = "monika:devtools";
  const LETTER_CODES = ["KeyI", "KeyJ", "KeyC", "KeyK"];
  const memory = {};
  let active = null;      // overlay atualmente montado
  let timers = [];

  
  function readState() {
    try {
      return JSON.parse(sessionStorage.getItem(STORE_KEY)) || {};
    } catch (_) {
      return { ...memory };
    }
  }

  function writeState(patch) {
    Object.assign(memory, patch);
    try {
      sessionStorage.setItem(STORE_KEY, JSON.stringify({ ...readState(), ...patch }));
    } catch (_) { /* sessionStorage indisponível: vale só para esta página */ }
  }

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function later(fn, ms) {
    const id = setTimeout(fn, ms);
    timers.push(id);
    return id;
  }

  function clearTimers() {
    timers.forEach(clearTimeout);
    timers = [];
  }

  function accountName() {
    return document.body.dataset.account || "monika";
  }

  function devtoolsImageSrc() {
    return document.body.dataset.devtools || "";
  }

  function mount(node) {
    closeAll();
    document.body.appendChild(node);
    active = node;
    node.focus({ preventScroll: true });
  }

  function closeAll() {
    clearTimers();
    if (active) active.remove();
    active = null;
  }

  /* Fala uma linha por vez, com um pequeno intervalo, dentro de um contêiner. */
  function say(container, lines, step, done) {
    let at = 0;
    lines.forEach((line, index) => {
      later(() => {
        const p = el("p", "dt-say", line);
        container.appendChild(p);
        if (index === lines.length - 1 && done) done();
      }, at);
      at += step;
    });
  }

  function buildWindow() {
    const win = el("div", "dt-window");
    win.tabIndex = -1;

    const top = el("div", "dt-topbar");
    const tabs = el("div", "dt-tabs");
    ["Elements", "Console", "Sources", "Network"].forEach((label, i) => {
      tabs.appendChild(el("span", "dt-tab" + (i === 0 ? " is-active" : ""), label));
    });
    top.appendChild(tabs);
    win.appendChild(top);

    const body = el("div", "dt-body");

    const elements = el("div", "dt-elements");
    const tree = [
      ["<!doctype html>", 0],
      ['<html lang="pt-BR">', 0],
      ["<head>…</head>", 1],
      ['<body class="page-chat">', 1],
      ['<div class="chat-page">', 2],
      ['<header class="chat-header">…</header>', 3],
      ['<section class="chat" id="chat">', 3],
      ['<div class="chat-log" id="chat-log" aria-live="polite">', 4],
      ['<article class="msg theirs">', 5],
      ['<p class="msg-body">Escrito à mão.</p>', 6],
      ["</article>", 5],
      ['<article class="msg mine">', 5],
      ['<p class="msg-body">…</p>', 6],
      ["</article>", 5],
      ["</div>", 4],
      ['<form class="chat-form" id="chat-form">…</form>', 4],
      ["</section>", 3],
      ["</div>", 2],
      ["</body>", 1],
      ["</html>", 0],
    ];
    tree.forEach(([text, depth]) => {
      const line = el("div", "dt-line", text);
      line.style.paddingLeft = depth * 14 + "px";
      elements.appendChild(line);
    });
    body.appendChild(elements);

    const side = el("aside", "dt-side");
    side.appendChild(el("h4", "", "Styles"));
    side.appendChild(el("p", "dt-prop", "font-family: var(--serif);"));
    side.appendChild(el("p", "dt-prop", "color: var(--ink);"));
    side.appendChild(el("p", "dt-prop", "background: #fffafd;"));
    side.appendChild(el("h4", "", "Computed"));
    side.appendChild(el("p", "dt-prop", "display: flex;"));
    side.appendChild(el("p", "dt-prop", "border-radius: 16px;"));
    body.appendChild(side);
    win.appendChild(body);

    const console_ = el("div", "dt-console");
    console_.appendChild(el("div", "dt-out", "Ferramentas carregadas."));
    console_.appendChild(el("div", "dt-out is-info", "Escrito à mão, com carinho."));
    const prompt = el("label", "dt-prompt");
    prompt.appendChild(el("span", "", ">"));
    const input = el("input", "dt-prompt-input");
    input.type = "text";
    input.setAttribute("aria-label", "Console");
    input.autocomplete = "off";
    prompt.appendChild(input);
    console_.appendChild(prompt);
    win.appendChild(console_);

    return win;
  }

  function buildOverlay(win) {
    const overlay = el("div", "dt-overlay");
    overlay.setAttribute("role", "dialog");
    overlay.setAttribute("aria-modal", "true");
    overlay.setAttribute("aria-label", "Ferramentas do desenvolvedor (simulação)");
    const stage = el("div", "dt-stage");
    stage.appendChild(win);
    overlay.appendChild(stage);
    return overlay;
  }

  function openFirstAttempt() {
    const win = buildWindow();
    const overlay = buildOverlay(win);
    mount(overlay);

    let triggered = false;
    const trigger = () => {
      if (triggered) return;
      triggered = true;
      runFirstScene(overlay, win);
    };
    win.addEventListener("pointerdown", trigger);
    win.addEventListener("keydown", (event) => {
      if (event.key === "Escape") {
        // Fechar com Esc não conta como interação: a sequência continua pendente.
        closeAll();
        return;
      }
      trigger();
    });
    win.addEventListener("input", trigger);
  }

  function runFirstScene(overlay, win) {
    win.classList.add("is-frozen");
    overlay.classList.add("is-scene");

    const figure = el("img", "dt-monika");
    figure.src = devtoolsImageSrc();
    figure.alt = "";
    overlay.appendChild(figure);

    later(() => {
      // A Monika segura o painel e o rasga ao meio.
      win.hidden = true;
      const stage = overlay.querySelector(".dt-stage");
      const left = win.cloneNode(true);
      const right = win.cloneNode(true);
      left.hidden = right.hidden = false;
      left.className = "dt-window dt-half dt-half-left";
      right.className = "dt-window dt-half dt-half-right";
      stage.append(left, right);
      later(() => { left.remove(); right.remove(); }, 1400);

      later(() => showFirstDialog(overlay, figure), 1500);
    }, 900);
  }

  function showFirstDialog(overlay, figure) {
    const box = el("div", "dt-dialog");
    box.setAttribute("role", "alertdialog");
    const text = el("div", "dt-dialog-text");
    box.appendChild(text);
    const actions = el("div", "dt-actions");
    actions.hidden = true;
    const sorry = el("button", "btn dt-btn-sorry", "Desculpa");
    sorry.type = "button";
    const deny = el("button", "btn btn-ghost dt-btn-deny", "Negar");
    deny.type = "button";
    actions.append(sorry, deny);
    box.appendChild(actions);
    overlay.appendChild(box);
    figure.classList.add("is-settled");

    const finish = () => {
      writeState({ firstDone: true });
      closeAll();
    };

    sorry.addEventListener("click", finish);
    deny.addEventListener("click", () => {
      if (deny.disabled) return;
      deny.disabled = true;
      deny.classList.add("is-glitch");
      later(() => {
        deny.classList.remove("is-glitch");
        deny.textContent = "Desculpa";
        deny.classList.remove("btn-ghost");
        deny.classList.add("btn");
        deny.addEventListener("click", finish, { once: true });
        deny.disabled = false;
      }, 450);
      later(finish, 1800);
    });

    say(text, ["Desculpa...", "Por que você tentou acessar minha mente?"], 1100, () => {
      actions.hidden = false;
      sorry.focus();
    });
  }

  function openBanAttempt() {
    const overlay = el("div", "dt-overlay dt-ban");
    overlay.setAttribute("role", "dialog");
    overlay.setAttribute("aria-modal", "true");
    overlay.setAttribute("aria-label", "Simulação");
    const panel = el("div", "dt-ban-panel");
    panel.tabIndex = -1;
    const lines = el("div", "dt-ban-lines");
    panel.appendChild(lines);
    overlay.appendChild(panel);
    mount(overlay);

    say(lines, [
      "Então é isso, então.",
      "Eu gostava de você, sabe. Mesmo assim, algumas portas não deviam ser abertas.",
    ], 1400, () => {
      later(() => runProgress(panel), 1200);
    });
  }

  function runProgress(panel) {
    panel.replaceChildren();
    const title = el("p", "dt-ban-title", "Excluindo " + accountName() + ".chr");
    const bar = el("div", "dt-bar");
    const fill = el("div", "dt-bar-fill");
    bar.appendChild(fill);
    const pct = el("p", "dt-bar-pct", "0%");
    const note = el("p", "dt-ban-note", "Não feche esta janela.");
    panel.append(title, bar, pct, note);

    let value = 0;
    const tick = setInterval(() => {
      value = Math.min(99, value + 1 + Math.floor(Math.random() * 4));
      fill.style.width = value + "%";
      pct.textContent = value + "%";
      if (value >= 99) {
        clearInterval(tick);
        note.textContent = "…";
        panel.classList.add("is-frozen");
        later(() => runBanFinale(panel), 1800);
      }
    }, 120);
    timers.push(tick);
  }

  function runBanFinale(panel) {
    panel.replaceChildren();
    const lines = el("div", "dt-ban-lines");
    panel.appendChild(lines);
    const ok = el("button", "btn dt-btn-ok", "Ok");
    ok.type = "button";
    ok.hidden = true;
    panel.appendChild(ok);
    ok.addEventListener("click", () => {
      writeState({ banDone: true });
      closeAll();
    });

    say(lines, [
      "Haha! Você devia ter visto sua cara.",
      "Mas eu não faria isso...",
      "Afinal, você é meu...",
    ], 1300, () => {
      later(() => { ok.hidden = false; ok.focus(); }, 600);
    });
  }

  /* Depois da falsa exclusão, uma última tentativa recebe só uma piscadela. */
  function openAfterBan() {
    const overlay = el("div", "dt-overlay dt-ban");
    overlay.setAttribute("role", "dialog");
    overlay.setAttribute("aria-modal", "true");
    const panel = el("div", "dt-ban-panel");
    panel.appendChild(el("p", "dt-say", "Ainda aqui? Que bom."));
    const ok = el("button", "btn dt-btn-ok", "Ok");
    ok.type = "button";
    ok.addEventListener("click", closeAll);
    panel.appendChild(ok);
    overlay.appendChild(panel);
    mount(overlay);
    ok.focus();
  }

  function isDevtoolsShortcut(event) {
    if (event.key === "F12" || event.code === "F12") return true;
    if (!LETTER_CODES.includes(event.code)) return false;
    // Ctrl+Shift+I/J/C/K e Cmd+Option+I/J/C (macOS). Nenhum deles é bloqueado.
    return (event.ctrlKey && event.shiftKey) || (event.metaKey && event.shiftKey) || (event.metaKey && event.altKey);
  }

  function onShortcut() {
    if (active) return;
    const state = readState();
    if (!state.firstDone) {
      openFirstAttempt();
    } else if (!state.banDone) {
      openBanAttempt();
    } else {
      openAfterBan();
    }
  }

  document.addEventListener("keydown", (event) => {
    if (event.repeat) return;
    if (isDevtoolsShortcut(event)) {
      // Sem preventDefault: o atalho real do navegador continua funcionando normalmente.
      onShortcut();
    }
  });

  // Quem abre o código-fonte no console encontra um recado (sem segredos).
  if (window.console && console.info) {
    console.info("%cMonika", "font: 700 18px serif; color: #e2579f;");
    console.info("Você abriu o console. Ela percebeu. Os arquivos do clube estão em /static/files/.");
  }
})();
