/* Cadastro em duas etapas: dados da conta, depois os termos.
   Sem JavaScript, as duas etapas aparecem juntas e o servidor valida tudo. */
(function () {
  "use strict";
  const form = document.getElementById("register-form");
  const username = document.getElementById("username");
  const password = document.getElementById("password");
  const errorList = document.getElementById("form-errors");
  const ruleLength = document.getElementById("rule-length");
  const ruleSpecial = document.getElementById("rule-special");
  const continueBtn = document.getElementById("continue-btn");
  const backBtn = document.getElementById("back-btn");
  const acceptBox = document.getElementById("accept-terms");
  const acceptBtn = document.getElementById("accept-btn");

  const USERNAME_RE = /^[A-Za-z0-9_.-]{3,24}$/;

  form.classList.add("js");

  function hasSpecial(text) {
    return Array.from(text).some((ch) => !/[\p{L}\p{N}\s]/u.test(ch));
  }

  function updateRules() {
    ruleLength.classList.toggle("ok", password.value.length >= 6);
    ruleSpecial.classList.toggle("ok", hasSpecial(password.value));
  }

  function problems() {
    const found = [];
    const name = username.value.trim();
    if (!USERNAME_RE.test(name)) {
      found.push("O nome de usuário deve ter de 3 a 24 caracteres: letras, números, ponto, hífen ou sublinhado.");
    } else if (name.toLowerCase() === "monika") {
      found.push("Esse nome é reservado. Escolha outro.");
    }
    if (password.value.length < 6) found.push("A senha precisa ter pelo menos 6 caracteres.");
    if (!hasSpecial(password.value)) found.push("A senha precisa ter pelo menos um caractere especial (por exemplo ! @ # $ ?).");
    return found;
  }

  function showErrors(found) {
    errorList.replaceChildren(...found.map((text) => {
      const item = document.createElement("li");
      item.textContent = text;
      return item;
    }));
    errorList.hidden = found.length === 0;
  }

  function showStep(terms) {
    form.classList.toggle("show-terms", terms);
    if (terms) {
      acceptBox.focus();
    } else {
      username.focus();
    }
  }

  function syncAccept() {
    acceptBtn.disabled = !acceptBox.checked;
  }

  password.addEventListener("input", updateRules);
  acceptBox.addEventListener("change", syncAccept);

  continueBtn.addEventListener("click", () => {
    const found = problems();
    if (found.length) {
      showErrors(found);
      return;
    }
    showErrors([]);
    showStep(true);
  });

  backBtn.addEventListener("click", () => {
    showErrors([]);
    showStep(false);
  });

  form.addEventListener("submit", (event) => {
    const inTerms = form.classList.contains("show-terms");
    if (!inTerms) {
      // Enter no campo de senha cai aqui: leva para os termos, não envia ainda.
      event.preventDefault();
      continueBtn.click();
      return;
    }
    if (!acceptBox.checked) {
      event.preventDefault();
      showErrors(["Leia os Termos e marque a caixa para concluir o cadastro."]);
    }
  });

  updateRules();
  syncAccept();
  if (form.dataset.start === "terms") showStep(true);
})();
