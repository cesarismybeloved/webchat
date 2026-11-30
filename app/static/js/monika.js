/* Painel da conta Monika: lista de conversas à esquerda, conversa aberta à direita. */
(function () {
  "use strict";
  const { api, el, formatShort, ChatView } = window.Monika;
  const SHORTCUT_TARGETS = "input, textarea, [contenteditable]";
  const LIST_POLL_MS = 5000;

  const layout = document.getElementById("inbox-layout");
  const list = document.getElementById("conv-list");
  const search = document.getElementById("inbox-search");
  const emptyPane = document.getElementById("conversation-empty");
  const openPane = document.getElementById("conversation-open");
  const peerName = document.getElementById("peer-name");
  const backButton = document.getElementById("back-btn");
  const baseTitle = document.title;

  let conversations = [];
  let activeId = null;
  let view = null;

  function render() {
    const term = search.value.trim().toLowerCase();
    const visible = conversations.filter((c) => c.username.toLowerCase().includes(term));
    const frag = document.createDocumentFragment();

    const withMessages = visible.filter((c) => c.last_id !== null);
    const without = visible.filter((c) => c.last_id === null);

    withMessages.forEach((c) => frag.appendChild(renderItem(c)));
    if (without.length) {
      frag.appendChild(el("li", "conv-section", "ainda sem conversa"));
      without.forEach((c) => frag.appendChild(renderItem(c)));
    }
    if (!visible.length) {
      frag.appendChild(el("li", "conv-none", conversations.length ? "Ninguém com esse nome." : "Nenhum usuário cadastrado ainda."));
    }
    list.replaceChildren(frag);
  }

  function renderItem(c) {
    const item = el("li");
    const classes = ["conv-item"];
    if (c.unread) classes.push("has-unread");
    if (c.last_id === null) classes.push("no-messages");
    if (c.user_id === activeId) classes.push("is-active");
    const button = el("button", classes.join(" "));
    button.type = "button";

    const top = el("div", "conv-top");
    top.appendChild(el("span", "conv-name", c.username));
    top.appendChild(el("span", "conv-time", formatShort(c.last_at)));
    const bottom = el("div", "conv-bottom");
    let preview = "Escrever a primeira mensagem";
    if (c.last_id !== null) preview = (c.last_from_user ? "" : "Você: ") + c.preview;
    bottom.appendChild(el("span", "conv-preview", preview));
    if (c.unread) bottom.appendChild(el("span", "badge", String(c.unread)));
    button.append(top, bottom);

    button.addEventListener("click", () => openConversation(c));
    item.appendChild(button);
    return item;
  }

  function openConversation(c) {
    if (view) view.stop();
    activeId = c.user_id;
    peerName.textContent = c.username;
    emptyPane.hidden = true;
    openPane.hidden = false;
    layout.classList.add("show-chat");
    view = new ChatView({
      messagesUrl: "/api/monika/conversations/" + c.user_id + "/messages",
      imagesUrl: "/api/monika/conversations/" + c.user_id + "/images",
      peerName: c.username,
    });
    view.start();
    render();
  }

  function closeConversation() {
    if (view) view.stop();
    view = null;
    activeId = null;
    openPane.hidden = true;
    emptyPane.hidden = false;
    layout.classList.remove("show-chat");
    refresh();
  }

  async function refresh() {
    if (document.hidden) return;
    try {
      const data = await api("/api/monika/conversations");
      conversations = data.conversations;
      document.title = (data.unread_total ? "(" + data.unread_total + ") " : "") + baseTitle;
      render();
    } catch (_) { /* tenta de novo no próximo ciclo */ }
  }

  function visibleItems() {
    return Array.from(list.querySelectorAll(".conv-item"));
  }

  function moveFocus(step) {
    const items = visibleItems();
    if (!items.length) return;
    const current = items.indexOf(document.activeElement);
    const next = current === -1 ? (step > 0 ? 0 : items.length - 1)
      : Math.min(items.length - 1, Math.max(0, current + step));
    items[next].focus();
    items[next].scrollIntoView({ block: "nearest" });
  }

  /* Teclado: setas navegam pela lista, Enter abre, Esc volta, / vai para a busca.
     Atalhos não disparam enquanto alguém digita num campo de texto. */
  document.addEventListener("keydown", (event) => {
    if (event.defaultPrevented || event.altKey || event.ctrlKey || event.metaKey) return;
    const typing = event.target.matches && event.target.matches(SHORTCUT_TARGETS);
    if (event.key === "Escape" && view && !typing) {
      event.preventDefault();
      closeConversation();
      return;
    }
    if (event.key === "/" && !typing) {
      event.preventDefault();
      search.focus();
      return;
    }
    if (typing || layout.classList.contains("show-chat")) return;
    if (event.key === "ArrowDown") { event.preventDefault(); moveFocus(1); }
    if (event.key === "ArrowUp") { event.preventDefault(); moveFocus(-1); }
  });

  search.addEventListener("input", render);
  backButton.addEventListener("click", closeConversation);
  document.addEventListener("visibilitychange", refresh);

  (function loop() {
    refresh().finally(() => setTimeout(loop, LIST_POLL_MS));
  })();
})();
