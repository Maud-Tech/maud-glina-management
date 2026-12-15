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

  // Busca universal de ativos, compartilhada pelo filtro e pelo formulário de boletas.
  function assetMeta(asset) {
    const identifiers = (asset.identifiers || []).slice(0, 2).map(function (item) { return item.value; });
    return [asset.ticker, ...identifiers, asset.currency, asset.maturity_date ? "venc. " + asset.maturity_date : null].filter(Boolean).join(" · ");
  }
  function addAssetChip(root, asset) {
    if (root.querySelector('[data-selected-asset="' + asset.id + '"]')) return;
    const hidden = document.createElement("input");
    hidden.type = "hidden"; hidden.name = "asset"; hidden.value = asset.id;
    hidden.dataset.selectedAsset = asset.id; root.appendChild(hidden);
    const chip = document.createElement("button");
    chip.type = "button"; chip.className = "asset-chip"; chip.dataset.removeAsset = asset.id;
    chip.append(asset.short_name + " ");
    const close = document.createElement("span"); close.setAttribute("aria-hidden", "true"); close.textContent = "×";
    chip.appendChild(close); root.querySelector("[data-asset-chips]").appendChild(chip);
  }
  function selectAsset(root, asset, initial) {
    const form = root.closest("[data-ticket-form]");
    if (form && form.dataset.familyLock && form.dataset.familyLock !== asset.family && !initial) {
      const search = root.querySelector("[data-asset-search]");
      search.setCustomValidity("Para mudar a família do ativo, exclua a boleta e crie outra.");
      search.reportValidity(); return;
    }
    if (root.dataset.multiple === "true") addAssetChip(root, asset);
    else {
      const select = document.getElementById(root.dataset.targetSelect);
      if (select) {
        if (!Array.from(select.options).some(function (option) { return option.value === asset.id; })) {
          select.add(new Option(asset.short_name + " · " + asset.name, asset.id));
        }
        select.value = asset.id;
      }
      const summary = form && form.querySelector("[data-selected-asset-summary]");
      if (summary) {
        summary.hidden = false;
        summary.querySelector("[data-selected-asset-name]").textContent = asset.short_name + " · " + asset.name;
        summary.querySelector("[data-selected-asset-meta]").textContent = asset.family_label + " · " + assetMeta(asset);
      }
      root.dispatchEvent(new CustomEvent("asset-selected", { bubbles: true, detail: { asset: asset, initial: initial } }));
    }
    const search = root.querySelector("[data-asset-search]");
    search.value = ""; search.setCustomValidity("");
    root.querySelector("[data-asset-results]").hidden = true;
  }
  function renderAssetResults(root, assets) {
    const results = root.querySelector("[data-asset-results]");
    results.replaceChildren();
    assets.forEach(function (asset) {
      const button = document.createElement("button"); button.type = "button"; button.className = "asset-result";
      const main = document.createElement("span"); const name = document.createElement("strong");
      name.textContent = asset.short_name + " · " + asset.name; const meta = document.createElement("small");
      meta.textContent = assetMeta(asset); main.append(name, meta);
      const family = document.createElement("span"); family.textContent = asset.family_label;
      button.append(main, family); button.addEventListener("click", function () { selectAsset(root, asset, false); });
      results.appendChild(button);
    });
    if (!assets.length) { const empty = document.createElement("div"); empty.className = "msg"; empty.textContent = "Nenhum ativo encontrado."; results.appendChild(empty); }
    results.hidden = false;
  }
  document.querySelectorAll("[data-asset-autocomplete]").forEach(function (autocomplete) {
    const input = autocomplete.querySelector("[data-asset-search]");
    const searchUrl = autocomplete.dataset.searchUrl || autocomplete.closest("[data-ticket-form]")?.dataset.searchUrl;
    let timer = null; let controller = null;
    function load(parameters, initial) {
      if (!searchUrl) return;
      if (controller) controller.abort(); controller = new AbortController();
      fetch(searchUrl + "?" + parameters, { signal: controller.signal, headers: { "X-Requested-With": "XMLHttpRequest" } })
        .then(function (response) { return response.ok ? response.json() : Promise.reject(); })
        .then(function (payload) {
          if (initial && payload.results.length) selectAsset(autocomplete, payload.results[0], true);
          else renderAssetResults(autocomplete, payload.results);
        }).catch(function (error) { if (error && error.name !== "AbortError") renderAssetResults(autocomplete, []); });
    }
    input.addEventListener("input", function () {
      input.setCustomValidity(""); clearTimeout(timer);
      if (input.value.trim().length < 2) { autocomplete.querySelector("[data-asset-results]").hidden = true; return; }
      timer = setTimeout(function () { load("q=" + encodeURIComponent(input.value.trim()), false); }, 180);
    });
    const target = autocomplete.dataset.targetSelect && document.getElementById(autocomplete.dataset.targetSelect);
    if (target && target.value) load("id=" + encodeURIComponent(target.value), true);
  });
  document.addEventListener("click", function (event) {
    const remove = event.target.closest("[data-remove-asset]");
    if (remove) {
      const root = remove.closest("[data-asset-autocomplete]");
      root.querySelector('[data-selected-asset="' + remove.dataset.removeAsset + '"]')?.remove(); remove.remove();
    }
  });

  // Formulário adaptativo: calcula o terceiro valor e monta as pernas sem expor sua estrutura.
  const ticketForm = document.querySelector("[data-ticket-form]");
  if (ticketForm) {
    const type = ticketForm.querySelector("[data-ticket-type]");
    const quantity = document.getElementById("id_leg_1_quantity");
    const unitPrice = document.getElementById("id_leg_1_unit_price");
    const financial = document.getElementById("id_leg_1_financial_amount");
    const account = document.getElementById("id_leg_1_account");
    const settlementAccount = document.getElementById("id_leg_2_account");
    const settlementDate = document.getElementById("id_settlement_date");
    const quotationField = ticketForm.querySelector("[data-quotation-field]");
    const selectedSummary = ticketForm.querySelector("[data-selected-asset-summary]");
    let selectedAsset = null; let lastEdited = [];
    function parseDecimal(raw) {
      let value = String(raw || "").trim().replace(/\s/g, "");
      if (value.includes(",")) value = value.replace(/\./g, "").replace(",", ".");
      const parsed = Number(value); return Number.isFinite(parsed) ? Math.abs(parsed) : null;
    }
    function formatDecimal(value, places) { return value.toFixed(places); }
    function updateSummary() {
      ticketForm.querySelector("[data-summary-asset]").textContent = selectedAsset ? selectedAsset.short_name : "—";
      const labels = { BUY: "Compra", SELL: "Venda", TRANSFER: "Transferência", CONTRIBUTION: "Aporte", REDEMPTION: "Resgate" };
      const amount = financial && financial.value ? " · " + selectedAsset?.currency + " " + financial.value : "";
      ticketForm.querySelector("[data-summary-movement]").textContent = (labels[type.value] || "—") + amount;
      ticketForm.querySelector("[data-summary-settlement]").textContent = settlementDate?.value || "—";
    }
    function updateAvailability() {
      const target = ticketForm.querySelector("[data-available-position]"); target.textContent = "";
      if (type.value !== "SELL" || !selectedAsset || !account.value || !ticketForm.dataset.positionUrl) return;
      const params = new URLSearchParams({ account: account.value, asset: selectedAsset.id });
      fetch(ticketForm.dataset.positionUrl + "?" + params.toString())
        .then(function (response) { return response.ok ? response.json() : Promise.reject(); })
        .then(function (payload) { target.textContent = "Disponível em " + (payload.position_date || "posição ainda não processada") + ": " + payload.quantity; })
        .catch(function () { target.textContent = "Não foi possível consultar a posição disponível."; });
    }
    function applyMode() {
      ticketForm.querySelectorAll("[data-ticket-type-option]").forEach(function (button) { button.classList.toggle("selected", button.dataset.ticketTypeOption === type.value); });
      const transfer = type.value === "TRANSFER"; const openFund = Boolean(selectedAsset?.is_open_ended_fund);
      quotationField.hidden = !(openFund && !transfer);
      ticketForm.querySelector('[data-value-field="unit_price"]').hidden = transfer || openFund;
      ticketForm.querySelector('[data-value-field="financial_amount"]').hidden = transfer;
      ticketForm.querySelector("[data-settlement-account]").hidden = !transfer;
      ticketForm.querySelector("[data-trade-values-help]").textContent = openFund ? "Em fundo aberto, quantidade e PU podem permanecer pendentes até a cotização." : transfer ? "A quantidade será retirada da conta de origem e creditada na conta de destino." : "Informe quaisquer dois valores entre Quantidade, PU e Financeiro; o terceiro será calculado. O servidor confere novamente ao salvar.";
      ticketForm.querySelector("[data-primary-account-label]").textContent = transfer ? "Conta de origem" : "Conta";
      ticketForm.querySelector("[data-settlement-account-label]").textContent = "Conta de destino";
      if (!transfer) settlementAccount.value = account.value;
      updateAvailability(); updateSummary();
    }
    function calculateFromTwo(changed) {
      if (!selectedAsset || selectedAsset.is_open_ended_fund || !["BUY", "SELL"].includes(type.value)) return;
      lastEdited = lastEdited.filter(function (item) { return item !== changed; }); lastEdited.push(changed);
      if (lastEdited.length > 2) lastEdited.shift(); if (lastEdited.length < 2) return;
      const fields = { quantity: quantity, unit_price: unitPrice, financial_amount: financial };
      const targetName = ["quantity", "unit_price", "financial_amount"].find(function (name) { return !lastEdited.includes(name); });
      const q = parseDecimal(quantity.value), p = parseDecimal(unitPrice.value), f = parseDecimal(financial.value); let result = null;
      if (targetName === "financial_amount" && q !== null && p !== null) result = q * p;
      if (targetName === "unit_price" && q && f !== null) result = f / q;
      if (targetName === "quantity" && p && f !== null) result = f / p;
      if (result === null || !Number.isFinite(result)) return;
      fields[targetName].value = formatDecimal(result, targetName === "financial_amount" ? 2 : 12);
      ticketForm.querySelectorAll("[data-calculation-message]").forEach(function (message) { message.textContent = ""; message.classList.remove("calculated"); });
      const message = ticketForm.querySelector('[data-calculation-message="' + targetName + '"]'); message.textContent = "Calculado automaticamente"; message.classList.add("calculated");
      updateSummary();
    }
    ticketForm.querySelectorAll("[data-ticket-type-option]").forEach(function (button) { button.addEventListener("click", function () { type.value = button.dataset.ticketTypeOption; applyMode(); }); });
    ticketForm.addEventListener("asset-selected", function (event) {
      selectedAsset = event.detail.asset;
      if (!event.detail.initial) {
        [quantity, unitPrice, financial, document.getElementById("id_quotation_date")].forEach(function (field) { if (field) field.value = ""; }); lastEdited = [];
      }
      applyMode();
    });
    ticketForm.querySelector("[data-change-asset]")?.addEventListener("click", function () {
      document.getElementById("id_leg_1_asset").value = ""; selectedAsset = null; selectedSummary.hidden = true;
      const search = ticketForm.querySelector("[data-asset-search]"); search.value = ""; search.focus();
      [quantity, unitPrice, financial].forEach(function (field) { field.value = ""; }); applyMode();
    });
    [[quantity, "quantity"], [unitPrice, "unit_price"], [financial, "financial_amount"]].forEach(function (entry) { entry[0].addEventListener("input", function () { calculateFromTwo(entry[1]); updateSummary(); }); });
    account.addEventListener("change", function () { if (type.value !== "TRANSFER") settlementAccount.value = account.value; updateAvailability(); }); settlementDate?.addEventListener("change", updateSummary);
    if (!type.value) type.value = "BUY"; applyMode();
  }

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
