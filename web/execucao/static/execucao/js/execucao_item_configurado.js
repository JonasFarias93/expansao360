/**
 * Usado em:
 * - web/chamados/templates/execucao/chamado_execucao.html
 *
 * Responsabilidade:
 * - Interações e estado de itens configurados na tela de execução (ex: habilitar/desabilitar inputs do item, eventos do item).
 *
 * Pré-requisitos DOM:
 * - (preencher) seletor/atributos que identificam itens e campos.
 *
 * Observações:
 * - Carregado via <script defer> no template de página.
 */



(function () {
  function getCookie(name) {
    const value = `; ${document.cookie}`;
    const parts = value.split(`; ${name}=`);
    if (parts.length === 2) return parts.pop().split(";").shift();
    return null;
  }

  function setLoading(btn, isLoading) {
    if (isLoading) {
      btn.dataset.originalText = btn.textContent;
      btn.disabled = true;
      btn.classList.add("opacity-70", "cursor-not-allowed");
      btn.textContent = "Salvando...";
    } else {
      btn.disabled = btn.getAttribute("aria-disabled") === "true";
      btn.classList.remove("opacity-70", "cursor-not-allowed");
      // Depois do sucesso o rótulo é "Configurado": não volta para o texto original.
      if (btn.dataset.configurado !== "1") {
        btn.textContent = btn.dataset.originalText || btn.textContent;
      }
    }
  }

  function showError(itemId, msg) {
    const el = document.querySelector(`.js-configurar-erro[data-item-id="${itemId}"]`);
    if (!el) return;
    el.textContent = msg;
    el.classList.remove("hidden");
  }

  function clearError(itemId) {
    const el = document.querySelector(`.js-configurar-erro[data-item-id="${itemId}"]`);
    if (!el) return;
    el.textContent = "";
    el.classList.add("hidden");
  }

  function setFaixa(itemId, configurado) {
    const card = document.querySelector(`[data-item-root][data-item-id="${itemId}"]`);
    if (!card) return;
    card.classList.toggle("border-l-emerald-500", configurado);
    card.classList.toggle("border-l-amber-400", !configurado);
  }

  function updateUI(btn, payload) {
    // botão vira o badge verde de status (o card não é pintado)
    btn.dataset.configurado = "1";
    btn.textContent = "✓ Configurado";
    btn.setAttribute("aria-disabled", "true");
    btn.disabled = true;
    btn.className = "js-configurar-item status-configurado";

    const itemId = btn.dataset.itemId;

    // faixa lateral do card: pendente (âmbar) → configurado (verde)
    setFaixa(itemId, true);
    // ADR-077: depois de marcar, o Desfazer fica disponível
    const desfazerBtn = document.querySelector(`[data-desfazer-btn="${itemId}"]`);
    if (desfazerBtn) desfazerBtn.classList.remove("hidden");

    // meta: "Configurado por <usuário> às HH:MM" (sempre como texto)
    const meta = document.querySelector(`.js-configurado-meta[data-item-id="${itemId}"]`);
    if (meta) {
      let as = "";
      if (payload.configurado_em) {
        try {
          const d = new Date(payload.configurado_em);
          const hh = String(d.getHours()).padStart(2, "0");
          const mm = String(d.getMinutes()).padStart(2, "0");
          as = `às ${hh}:${mm}`;
        } catch (e) {
          // fallback sem quebrar
        }
      }
      meta.textContent = "Configurado";
      if (payload.configurado_por) {
        const quem = document.createElement("strong");
        quem.className = "font-semibold text-slate-700";
        quem.textContent = payload.configurado_por;
        meta.append(" por ", quem);
      }
      if (as) meta.append(` ${as}`);
    }
  }

  async function onClick(e) {
    const btn = e.target.closest(".js-configurar-item");
    if (!btn) return;

    const itemId = btn.dataset.itemId;
    const url = btn.dataset.url;

    if (!url || !itemId) return;
    if (btn.disabled) return;

    clearError(itemId);
    setLoading(btn, true);

    try {
      const resp = await fetch(url, {
        method: "POST",
        headers: {
          "X-CSRFToken": getCookie("csrftoken"),
          "X-Requested-With": "XMLHttpRequest",
        },
      });

      const data = await resp.json().catch(() => null);

      if (!resp.ok) {
        // 403 (sessão/permissão) ou outros
        const code = data && data.error ? data.error : "ERRO";
        if (resp.status === 403 && code === "SESSAO_INATIVA") {
          showError(itemId, "Sessão inativa. Abra o chamado para iniciar a sessão.");
        } else if (resp.status === 403) {
          showError(itemId, "Sem permissão para marcar como configurado.");
        } else {
          showError(itemId, "Erro ao marcar configurado. Tente novamente.");
        }
        return;
      }

      if (!data || data.ok !== true) {
        showError(itemId, "Resposta inválida do servidor.");
        return;
      }

      // idempotente: já configurado ou configurou agora -> sempre atualiza UI
      updateUI(btn, data);
    } catch (err) {
      showError(itemId, "Falha de rede. Verifique sua conexão.");
    } finally {
      setLoading(btn, false);
    }
  }

  // =====================================
  // Desfazer (ADR-077): motivo no próprio card, sem caixa de diálogo do navegador
  // =====================================
  function el(attr, itemId) {
    return document.querySelector(`[${attr}="${itemId}"]`);
  }

  function erroDesfazer(itemId, msg) {
    const p = el("data-desfazer-erro", itemId);
    if (!p) return;
    p.textContent = msg || "";
    p.classList.toggle("hidden", !msg);
  }

  function abrirDesfazer(itemId, aberto) {
    const form = el("data-desfazer-form", itemId);
    const btn = el("data-desfazer-btn", itemId);
    if (form) form.classList.toggle("hidden", !aberto);
    if (btn) btn.classList.toggle("hidden", aberto);
    erroDesfazer(itemId, "");
    const motivo = el("data-desfazer-motivo", itemId);
    if (motivo) {
      motivo.value = "";
      if (aberto) motivo.focus();
    }
  }

  function voltarParaPendente(itemId) {
    const btn = document.querySelector(`.js-configurar-item[data-item-id="${itemId}"]`);
    if (btn) {
      btn.dataset.configurado = "0";
      btn.textContent = "✓ Marcar como configurado";
      btn.className = "js-configurar-item btn btn-secondary text-sm px-3 py-1.5";
      btn.removeAttribute("aria-disabled");
      btn.disabled = false;
    }
    const meta = document.querySelector(`.js-configurado-meta[data-item-id="${itemId}"]`);
    if (meta) meta.textContent = "Aguardando validação técnica";
    setFaixa(itemId, false);
    abrirDesfazer(itemId, false);
    const desfazerBtn = el("data-desfazer-btn", itemId);
    if (desfazerBtn) desfazerBtn.classList.add("hidden");
  }

  async function confirmarDesfazer(confirmar) {
    const itemId = confirmar.getAttribute("data-desfazer-confirmar");
    const motivo = (el("data-desfazer-motivo", itemId)?.value || "").trim();
    if (!motivo) {
      erroDesfazer(itemId, "Informe o motivo para desfazer.");
      return;
    }
    const body = new FormData();
    body.append("motivo", motivo);
    confirmar.disabled = true;
    try {
      const resp = await fetch(confirmar.dataset.url, {
        method: "POST",
        headers: {
          "X-CSRFToken": getCookie("csrftoken"),
          "X-Requested-With": "XMLHttpRequest",
        },
        body,
      });
      const data = await resp.json().catch(() => null);
      if (resp.ok && data && data.ok === true) {
        voltarParaPendente(itemId);
        return;
      }
      if (resp.status === 403 && data && data.error === "SESSAO_INATIVA") {
        erroDesfazer(itemId, "Sessão inativa. Abra o chamado para iniciar a sessão.");
      } else if (resp.status === 403) {
        erroDesfazer(itemId, "Sem permissão para desfazer.");
      } else {
        erroDesfazer(itemId, (data && data.erro) || "Erro ao desfazer. Tente novamente.");
      }
    } catch (err) {
      erroDesfazer(itemId, "Falha de rede. Verifique sua conexão.");
    } finally {
      confirmar.disabled = false;
    }
  }

  function onClickDesfazer(e) {
    const abrir = e.target.closest("[data-desfazer-btn]");
    if (abrir) return abrirDesfazer(abrir.getAttribute("data-desfazer-btn"), true);
    const cancelar = e.target.closest("[data-desfazer-cancelar]");
    if (cancelar) return abrirDesfazer(cancelar.getAttribute("data-desfazer-cancelar"), false);
    const confirmar = e.target.closest("[data-desfazer-confirmar]");
    if (confirmar) confirmarDesfazer(confirmar);
  }

  document.addEventListener("click", onClick);
  document.addEventListener("click", onClickDesfazer);
  document.addEventListener("input", (e) => {
    const motivo = e.target.closest && e.target.closest("[data-desfazer-motivo]");
    if (motivo) erroDesfazer(motivo.getAttribute("data-desfazer-motivo"), "");
  });
})();