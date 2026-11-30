/* Utilitários compartilhados e a visão de conversa usada pela Monika e pelo usuário.
   Todo texto vindo do servidor entra na página com textContent, nunca como HTML. */
(function () {
  "use strict";

  const POLL_MS = 3000;
  const NEAR_BOTTOM_PX = 90;
  const MAX_UPLOAD_BYTES = 3 * 1024 * 1024;
  const IMAGE_TYPES = ["image/png", "image/jpeg", "image/webp", "image/gif"];
  const UPLOAD_LINES = [
    "Levando a carta até o clube…",
    "Arquivando a foto na pasta do clube…",
    "Quase lá, só mais uma página…",
  ];

  class ApiError extends Error {
    constructor(message, status) {
      super(message);
      this.status = status;
    }
  }

  function csrfToken() {
    const meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.content : "";
  }

  async function api(url, options) {
    const opts = options || {};
    const headers = { Accept: "application/json", "X-CSRF-Token": csrfToken() };
    // FormData define o próprio Content-Type (multipart); JSON precisa do cabeçalho.
    if (typeof opts.body === "string") headers["Content-Type"] = "application/json";
    let response;
    try {
      response = await fetch(url, { credentials: "same-origin", ...opts, headers });
    } catch (_) {
      throw new ApiError("Sem conexão com o servidor.", 0);
    }
    let data = null;
    try { data = await response.json(); } catch (_) { /* resposta sem corpo JSON */ }
    if (response.status === 401) {
      window.location.href = "/login";
      throw new ApiError("Sessão encerrada.", 401);
    }
    if (!response.ok) {
      throw new ApiError((data && data.error) || "Algo deu errado.", response.status);
    }
    return data;
  }

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function parseDate(iso) {
    return iso ? new Date(iso) : null;
  }

  function formatTime(iso) {
    const date = parseDate(iso);
    return date ? date.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" }) : "";
  }

  function dayKey(iso) {
    const date = parseDate(iso);
    return date ? date.toLocaleDateString("sv-SE") : "";
  }

  function formatDay(iso) {
    const date = parseDate(iso);
    const today = new Date();
    const yesterday = new Date(today.getTime() - 86400000);
    if (dayKey(iso) === today.toLocaleDateString("sv-SE")) return "hoje";
    if (dayKey(iso) === yesterday.toLocaleDateString("sv-SE")) return "ontem";
    return date.toLocaleDateString("pt-BR", { day: "numeric", month: "long", year: "numeric" });
  }

  function formatShort(iso) {
    if (!iso) return "";
    return dayKey(iso) === new Date().toLocaleDateString("sv-SE")
      ? formatTime(iso)
      : parseDate(iso).toLocaleDateString("pt-BR", { day: "2-digit", month: "2-digit" });
  }

  function randomLine(lines) {
    return lines[Math.floor(Math.random() * lines.length)];
  }

  /* Visualizador ampliado. Usa o <dialog> nativo: Esc e o botão Fechar já funcionam. */
  const lightbox = {
    dialog: null,
    image: null,
    init() {
      this.dialog = document.getElementById("lightbox");
      this.image = document.getElementById("lightbox-img");
      if (!this.dialog) return;
      this.dialog.addEventListener("click", (event) => {
        if (event.target === this.dialog) this.dialog.close();
      });
      this.dialog.addEventListener("close", () => { this.image.removeAttribute("src"); });
    },
    open(src, alt) {
      if (!this.dialog) return;
      this.image.src = src;
      this.image.alt = alt || "";
      this.dialog.showModal();
    },
  };

  class ChatView {
    /**
     * @param {object} options
     * @param {string} options.messagesUrl  endpoint de mensagens (GET lista, POST envia)
     * @param {string} options.imagesUrl    endpoint de envio de imagens (POST multipart)
     * @param {string} options.peerName     nome mostrado nas mensagens recebidas
     */
    constructor(options) {
      this.url = options.messagesUrl;
      this.imagesUrl = options.imagesUrl;
      this.peerName = options.peerName;
      this.log = document.getElementById("chat-log");
      this.form = document.getElementById("chat-form");
      this.input = document.getElementById("chat-input");
      this.counter = document.getElementById("char-count");
      this.errorBox = document.getElementById("chat-error");
      this.submit = document.getElementById("send-btn");
      this.attachBtn = document.getElementById("attach-btn");
      this.fileInput = document.getElementById("file-input");
      this.tray = document.getElementById("attach-tray");
      this.preview = document.getElementById("attach-preview");
      this.previewBtn = document.getElementById("attach-preview-btn");
      this.status = document.getElementById("attach-status");
      this.removeBtn = document.getElementById("attach-remove");
      this.max = parseInt(this.input.getAttribute("maxlength"), 10) || 2000;

      this.messages = [];
      this.readUpTo = 0;
      this.hasMore = false;
      this.newIds = new Set();
      this.dividerBefore = null;
      this.firstLoad = true;
      this.stopped = false;
      this.timer = null;
      this.sending = false;
      this.pending = null;   // imagem escolhida, ainda não enviada: { file, dataUrl }

      this.onSubmit = (event) => { event.preventDefault(); this.send(); };
      this.onKey = (event) => {
        if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
          event.preventDefault();
          this.form.requestSubmit();
        }
      };
      this.onInput = () => this.updateCounter();
      this.onVisible = () => { if (!document.hidden) this.pollNow(); };
      this.onAttach = () => this.fileInput.click();
      this.onFile = () => this.chooseFile(this.fileInput.files[0]);
      this.onRemove = () => this.clearPending();
      this.onPreviewClick = () => { if (this.pending) lightbox.open(this.pending.dataUrl, "Pré-visualização"); };

      this.form.addEventListener("submit", this.onSubmit);
      this.input.addEventListener("keydown", this.onKey);
      this.input.addEventListener("input", this.onInput);
      this.attachBtn.addEventListener("click", this.onAttach);
      this.fileInput.addEventListener("change", this.onFile);
      this.removeBtn.addEventListener("click", this.onRemove);
      this.previewBtn.addEventListener("click", this.onPreviewClick);
      document.addEventListener("visibilitychange", this.onVisible);
    }

    start() {
      this.input.value = "";
      this.updateCounter();
      this.render();
      this.pollNow();
    }

    stop() {
      this.stopped = true;
      clearTimeout(this.timer);
      this.clearPending();
      this.form.removeEventListener("submit", this.onSubmit);
      this.input.removeEventListener("keydown", this.onKey);
      this.input.removeEventListener("input", this.onInput);
      this.attachBtn.removeEventListener("click", this.onAttach);
      this.fileInput.removeEventListener("change", this.onFile);
      this.removeBtn.removeEventListener("click", this.onRemove);
      this.previewBtn.removeEventListener("click", this.onPreviewClick);
      document.removeEventListener("visibilitychange", this.onVisible);
    }

    updateCounter() {
      const length = this.input.value.length;
      this.counter.textContent = length + "/" + this.max;
      this.counter.classList.toggle("is-near", length > this.max * 0.9);
    }

    showError(message) {
      this.errorBox.textContent = message || "";
      this.errorBox.hidden = !message;
    }

    /* Escolha de arquivo: checagens rápidas no navegador. O servidor refaz todas. */
    chooseFile(file) {
      this.fileInput.value = "";
      if (!file) return;
      if (!IMAGE_TYPES.includes(file.type)) {
        this.showError("Use uma imagem PNG, JPEG, WebP ou GIF.");
        return;
      }
      if (file.size > MAX_UPLOAD_BYTES) {
        this.showError("Essa imagem é grande demais (máximo de 3 MB).");
        return;
      }
      const reader = new FileReader();
      reader.onload = () => {
        this.pending = { file, dataUrl: reader.result };
        this.preview.src = reader.result;
        this.status.textContent = "Pronta para enviar";
        this.tray.hidden = false;
        this.tray.classList.remove("is-loading");
        this.showError("");
        this.input.focus();
      };
      reader.onerror = () => this.showError("Não foi possível abrir a imagem.");
      reader.readAsDataURL(file);
    }

    clearPending() {
      this.pending = null;
      this.preview.removeAttribute("src");
      this.tray.hidden = true;
      this.tray.classList.remove("is-loading");
    }

    lastId() {
      return this.messages.length ? this.messages[this.messages.length - 1].id : 0;
    }

    pollNow() {
      clearTimeout(this.timer);
      this.poll();
    }

    async poll() {
      if (this.stopped) return;
      if (document.hidden) { this.schedule(); return; }
      try {
        const query = this.firstLoad ? "" : "?after=" + this.lastId();
        const data = await api(this.url + query);
        if (this.stopped) return;
        this.showError("");
        this.apply(data, "append");
      } catch (error) {
        if (!this.stopped) this.showError(error.message);
      }
      this.schedule();
    }

    schedule() {
      if (this.stopped) return;
      clearTimeout(this.timer);
      this.timer = setTimeout(() => this.poll(), POLL_MS);
    }

    apply(data, mode) {
      const known = new Set(this.messages.map((m) => m.id));
      const fresh = data.messages.filter((m) => !known.has(m.id));
      const pointerChanged = data.peer_read_up_to !== this.readUpTo;
      this.readUpTo = data.peer_read_up_to;

      if (this.firstLoad) {
        this.hasMore = data.has_more;
        const firstUnread = fresh.find((m) => m.unread);
        this.dividerBefore = firstUnread ? firstUnread.id : null;
      } else if (mode === "prepend") {
        this.hasMore = data.has_more;
      }
      if (!fresh.length && !pointerChanged && !this.firstLoad) return;

      const stickToBottom = this.firstLoad || this.nearBottom() || fresh.some((m) => m.mine);
      const heightBefore = this.log.scrollHeight;

      if (!this.firstLoad && mode === "append") fresh.forEach((m) => this.newIds.add(m.id));
      this.firstLoad = false;
      this.messages = this.messages.concat(fresh).sort((a, b) => a.id - b.id);
      this.render();

      if (mode === "prepend") {
        this.log.scrollTop += this.log.scrollHeight - heightBefore;
      } else if (stickToBottom) {
        this.scrollToBottom();
      }
    }

    nearBottom() {
      return this.log.scrollHeight - this.log.scrollTop - this.log.clientHeight < NEAR_BOTTOM_PX;
    }

    scrollToBottom() {
      this.log.scrollTop = this.log.scrollHeight;
    }

    async loadOlder(button) {
      if (!this.messages.length) return;
      button.disabled = true;
      try {
        const data = await api(this.url + "?before=" + this.messages[0].id);
        const known = new Set(this.messages.map((m) => m.id));
        data.messages = data.messages.filter((m) => !known.has(m.id));
        this.apply(data, "prepend");
      } catch (error) {
        this.showError(error.message);
        button.disabled = false;
      }
    }

    render() {
      const frag = document.createDocumentFragment();

      if (this.hasMore) {
        const older = el("button", "btn btn-ghost older-btn", "Carregar mensagens anteriores");
        older.type = "button";
        older.addEventListener("click", () => this.loadOlder(older));
        frag.appendChild(older);
      }
      if (!this.messages.length && !this.firstLoad) {
        frag.appendChild(el("p", "chat-empty", "Nenhuma mensagem ainda. Escreva a primeira."));
      }

      let currentDay = null;
      for (const message of this.messages) {
        const day = dayKey(message.created_at);
        if (day !== currentDay) {
          currentDay = day;
          frag.appendChild(el("div", "day-sep", formatDay(message.created_at)));
        }
        if (message.id === this.dividerBefore) {
          frag.appendChild(el("div", "new-divider", "mensagens novas"));
        }
        frag.appendChild(this.renderMessage(message));
      }
      this.log.replaceChildren(frag);
    }

    renderMessage(message) {
      const classes = ["msg", message.mine ? "mine" : "theirs"];
      if (message.unread) classes.push("is-unread");
      if (message.corrupted) classes.push("is-corrupted");
      if (message.image) classes.push("has-image");
      if (!this.newIds.has(message.id)) classes.push("is-settled");
      const node = el("article", classes.join(" "));

      if (!message.mine) node.appendChild(el("p", "msg-name", this.peerName));
      if (message.image) node.appendChild(this.renderImage(message.image.url));
      if (message.text) node.appendChild(el("p", "msg-body", message.text));

      const meta = el("p", "msg-meta");
      meta.appendChild(el("time", "", formatTime(message.created_at)));
      if (message.mine) {
        const read = message.id <= this.readUpTo;
        meta.appendChild(el("span", "msg-status" + (read ? " is-read" : ""), read ? "Lida" : "Enviada"));
      } else if (message.unread) {
        meta.appendChild(el("span", "msg-status is-read", "Nova"));
      }
      node.appendChild(meta);
      return node;
    }

    renderImage(url) {
      const button = el("button", "msg-image");
      button.type = "button";
      const img = el("img");
      img.src = url;
      img.alt = "Imagem enviada na conversa";
      img.loading = "lazy";
      img.addEventListener("error", () => {
        button.disabled = true;
        button.replaceChildren(el("span", "msg-image-missing", "Imagem indisponível"));
      });
      button.appendChild(img);
      button.addEventListener("click", () => lightbox.open(url, "Imagem enviada na conversa"));
      return button;
    }

    setBusy(busy) {
      this.sending = busy;
      this.submit.disabled = busy;
      this.attachBtn.disabled = busy;
      this.tray.classList.toggle("is-loading", busy);
      this.submit.textContent = busy ? "Enviando…" : "Enviar";
      if (busy) this.status.textContent = randomLine(UPLOAD_LINES);
    }

    async send() {
      if (this.sending) return;
      const text = this.input.value.trim();
      if (!text && !this.pending) return;
      this.setBusy(true);
      try {
        const data = this.pending
          ? await this.uploadPending(text)
          : await api(this.url, { method: "POST", body: JSON.stringify({ text }) });
        this.input.value = "";
        this.updateCounter();
        this.clearPending();
        this.showError("");
        this.apply({ messages: [data.message], peer_read_up_to: this.readUpTo }, "append");
      } catch (error) {
        this.showError(error.message);
        if (this.pending) {
          this.status.textContent = "Pronta para enviar";
        }
      } finally {
        this.setBusy(false);
        this.input.focus();
      }
    }

    uploadPending(caption) {
      const body = new FormData();
      body.append("image", this.pending.file);
      if (caption) body.append("text", caption);
      return api(this.imagesUrl, { method: "POST", body });
    }
  }

  window.Monika = { api, ApiError, el, formatShort, ChatView, lightbox, POLL_MS };
  document.addEventListener("DOMContentLoaded", () => lightbox.init());
})();
