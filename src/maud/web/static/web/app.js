// Casca das telas: troca de tema e prévia da cor da gestora. Sem dependências.
(function () {
  "use strict";
  const root = document.documentElement;

  // Esqueleto de carregamento: a tela atual dá lugar ao esqueleto até a próxima chegar.
  // Só aparece se demorar mais que 120 ms (tela rápida não pisca).
  let loadingTimer = null;
  function startLoading() {
    clearTimeout(loadingTimer);
    loadingTimer = setTimeout(function () {
      root.classList.add("is-loading");
      const status = document.querySelector("[data-loading-status]");
      if (status) status.textContent = "Carregando…";
    }, 120);
  }
  function stopLoading() {
    clearTimeout(loadingTimer);
    root.classList.remove("is-loading");
  }
  // Voltar/avançar pode trazer a tela do cache já com o esqueleto ligado.
  window.addEventListener("pageshow", stopLoading);
  // Grupos independentes; o grupo da rota atual fica aberto ao navegar.
  document.querySelectorAll("[data-navigation-group]").forEach(function (group) {
    const user = group.closest("[data-navigation-user]").dataset.navigationUser;
    const key = "glina.navigation." + user + "." + group.dataset.navigationGroup;
    try {
      const saved = localStorage.getItem(key);
      if (!group.hasAttribute("data-navigation-active") && saved !== null) {
        group.open = saved === "true";
      }
    } catch (_) { /* O menu nativo continua funcionando sem armazenamento. */ }
    group.addEventListener("toggle", function () {
      try { localStorage.setItem(key, String(group.open)); }
      catch (_) { /* Preferência indisponível neste navegador. */ }
    });
  });
  document.addEventListener("click", function (event) {
    const button = event.target.closest("[data-formset-add]");
    if (!button) return;
    const group = button.closest("[data-registration-formset]");
    const total = group.querySelector('input[name$="-TOTAL_FORMS"]');
    const maximum = group.querySelector('input[name$="-MAX_NUM_FORMS"]');
    const index = Number(total.value);
    if (index >= Number(maximum.value || 100)) return;
    const template = group.querySelector("[data-formset-template]");
    group.querySelector("[data-formset-items]").insertAdjacentHTML(
      "beforeend", template.innerHTML.replaceAll("__prefix__", String(index))
    );
    total.value = index + 1;
  });

  // Precisão é só visual: o servidor mantém todos os Decimals e a API intactos.
  document.addEventListener("change", function (event) {
    const input = event.target.closest("[data-decimal-places]");
    if (!input) return;
    const value = Math.max(0, Math.min(12, Number.parseInt(input.value, 10) || 0));
    document.cookie = "decimal_places=" + value + "; path=/; max-age=31536000; SameSite=Lax";
    location.reload();
  });

  function updateBatchCount() {
    const count = document.querySelectorAll("[data-batch-policy]:checked").length;
    document.querySelectorAll("[data-batch-count], [data-batch-dialog-count]").forEach(function (item) { item.textContent = count; });
  }
  document.addEventListener("change", function (event) {
    if (event.target.matches("[data-batch-select-all]")) {
      document.querySelectorAll("[data-batch-policy]").forEach(function (item) { item.checked = event.target.checked; });
      updateBatchCount();
    } else if (event.target.matches("[data-batch-policy]")) updateBatchCount();
  });
  document.addEventListener("click", function (event) {
    const opener = event.target.closest("[data-batch-open]");
    if (!opener) return;
    const selected = Array.from(document.querySelectorAll("[data-batch-policy]:checked"));
    if (!selected.length) return;
    const form = document.querySelector("[data-batch-form]");
    form.querySelectorAll("[data-batch-policy-hidden]").forEach(function (item) { item.remove(); });
    selected.forEach(function (item) {
      const hidden = document.createElement("input");
      hidden.type = "hidden"; hidden.name = "policy_ids"; hidden.value = item.value;
      hidden.dataset.batchPolicyHidden = ""; form.appendChild(hidden);
    });
    const mode = opener.dataset.batchOpen;
    form.querySelector("[data-batch-mode]").value = mode;
    form.querySelector("[data-batch-start]").hidden = mode !== "REPROCESS";
    form.querySelector("[data-batch-reason]").hidden = mode !== "REPROCESS";
    form.querySelector("[name=start_date]").required = mode === "REPROCESS";
    form.querySelector("[name=reason]").required = mode === "REPROCESS";
    form.querySelector("[data-batch-title]").textContent = mode === "REPROCESS" ? "Reabrir e reprocessar apólices" : mode === "INITIALIZE" ? "Configurar data inicial" : "Processar apólices";
    form.querySelector("[data-batch-target-label]").textContent = mode === "INITIALIZE" ? "Primeiro dia aberto" : mode === "REPROCESS" ? "Deixar aberto em" : "Processar até";
    form.querySelector("[data-batch-help]").textContent = mode === "REPROCESS" ? "Os úteis anteriores serão reconstruídos e a data final ficará aberta para edição." : mode === "INITIALIZE" ? "Somente apólices ainda não iniciadas serão configuradas." : "Cada apólice começará no próprio dia aberto.";
    document.getElementById("processing-batch").showModal();
  });
  if (document.querySelector("[data-processing-poll]")) {
    window.setTimeout(function () { location.reload(); }, 2000);
  }

  // Filtro que se aplica sozinho: select com data-autosubmit envia o formulário ao mudar.
  // Campo vazio não vai para o link (fica "?currency=EUR", não "?currency=EUR&situation=").
  document.addEventListener("change", function (event) {
    const field = event.target.closest("[data-autosubmit]");
    if (!field || !field.form) return;
    for (const other of field.form.elements) {
      if (other.name && other.value === "") other.disabled = true;
    }
    startLoading();
    field.form.submit();
  });

  // Confirmação: botão com data-dialog="id" abre o <dialog id="id">; data-dialog-close fecha.
  document.addEventListener("click", function (event) {
    const opener = event.target.closest("[data-dialog]");
    if (opener) {
      const dialog = document.getElementById(opener.dataset.dialog);
      if (dialog && typeof dialog.showModal === "function") { event.preventDefault(); dialog.showModal(); }
      return;
    }
    const closer = event.target.closest("[data-dialog-close]");
    if (closer) { event.preventDefault(); closer.closest("dialog").close(); }
  });

  // Linhas repetidas (ex.: limites): data-row-add copia o <template data-row-template>; data-row-remove apaga.
  document.addEventListener("click", function (event) {
    const add = event.target.closest("[data-row-add]");
    if (add) {
      const group = add.closest("[data-rows-group]");
      const template = group.querySelector("template[data-row-template]");
      group.querySelector("[data-rows]").appendChild(template.content.cloneNode(true));
      group.querySelectorAll("[data-limit-dimension]").forEach(filterTargets);
      return;
    }
    const remove = event.target.closest("[data-row-remove]");
    if (remove) remove.closest("[data-row]").remove();
  });

  // Alvo do limite: só mostra as opções da dimensão escolhida (o servidor confere de novo).
  function filterTargets(dimension) {
    const select = dimension.closest("[data-row]").querySelector("[data-limit-target]");
    if (!select) return;
    let keep = false;
    select.querySelectorAll("optgroup").forEach(function (group) {
      const match = group.dataset.dimension === dimension.value;
      group.hidden = !match;
      group.disabled = !match;
      if (match && Array.prototype.some.call(group.querySelectorAll("option"), function (o) { return o.selected; })) keep = true;
    });
    if (!keep) {
      const first = select.querySelector('optgroup:not([hidden]) option');
      select.value = first ? first.value : "";
    }
  }
  document.querySelectorAll("[data-limit-dimension]").forEach(filterTargets);
  document.addEventListener("change", function (event) {
    if (event.target.matches("[data-limit-dimension]")) filterTargets(event.target);
  });

  // Tema: cada pessoa escolhe; fica num cookie para o servidor já mandar a página certa.
  document.addEventListener("click", function (event) {
    const button = event.target.closest("[data-theme-toggle]");
    if (!button) return;
    const next = root.dataset.theme === "dark" ? "light" : "dark";
    root.dataset.theme = next;
    document.cookie = "theme=" + next + "; path=/; max-age=31536000; SameSite=Lax";
  });

  // Prévia da cor: mesma regra do domain/brand.py (texto escuro ou branco, o de maior contraste).
  const DARK = "#031011", LIGHT = "#FFFFFF";
  function luminance(hex) {
    const c = [1, 3, 5].map(function (i) { return parseInt(hex.slice(i, i + 2), 16) / 255; })
      .map(function (v) { return v <= 0.04045 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); });
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
  }
  function contrast(a, b) {
    const x = luminance(a), y = luminance(b);
    return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05);
  }
  function normalize(raw) {
    let v = (raw || "").trim().replace(/^#/, "");
    if (/^[0-9a-f]{3}$/i.test(v)) v = v.split("").map(function (d) { return d + d; }).join("");
    return /^[0-9a-f]{6}$/i.test(v) ? "#" + v.toUpperCase() : null;
  }
  function preview(raw, source) {
    const color = normalize(raw);
    if (!color) return;
    root.style.setProperty("--brand", color);
    root.style.setProperty("--on-brand", contrast(color, DARK) >= contrast(color, LIGHT) ? DARK : LIGHT);
    document.querySelectorAll("[data-brand-input]").forEach(function (input) {
      if (input === source) return;
      if (input.type === "radio") input.checked = input.value.toUpperCase() === color;
      else input.value = color;
    });
  }
  document.addEventListener("input", function (event) {
    if (event.target.matches("[data-brand-input]")) preview(event.target.value, event.target);
  });
  document.addEventListener("change", function (event) {
    if (event.target.matches("[data-brand-input]")) preview(event.target.value, event.target);
    if (event.target.matches(".drop input[type=file]")) {
      const label = event.target.closest(".drop").querySelector(".chosen");
      if (label) label.textContent = event.target.files.length ? event.target.files[0].name : "";
    }
  });

  // Link para outra tela deste app (mesma aba, sem tecla de atalho): liga o esqueleto.
  document.addEventListener("click", function (event) {
    if (event.defaultPrevented || event.button !== 0) return;
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    const link = event.target.closest("a[href]");
    if (!link || link.hasAttribute("download") || "noSkeleton" in link.dataset) return;
    if (link.target && link.target !== "_self") return;
    const url = new URL(link.href, location.href);
    if (url.origin !== location.origin || !/^https?:$/.test(url.protocol)) return;
    if (url.pathname === location.pathname && url.search === location.search) return; // âncora
    startLoading();
  });

  // Envio de formulário que troca de tela (o htmx cuida dos dele): liga o esqueleto.
  document.addEventListener("submit", function (event) {
    const form = event.target;
    if (event.defaultPrevented || form.target === "_blank") return;
    if (form.matches("[hx-get], [hx-post], [hx-put], [hx-patch], [hx-delete]")) return;
    startLoading();
  });
})();
