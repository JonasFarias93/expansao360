/**
 * Usado em:
 * - web/chamados/templates/execucao/chamado_execucao.html (rodapé do card de item)
 *
 * Responsabilidade (ADR-077):
 * - Um botão só por item, com dois estados:
 *   - Pendente  (.btn-configurar, aria-pressed=false): clique marca como configurado no servidor.
 *   - Configurado (.btn-configurado, aria-pressed=true, data-configurado="1"): no hover/foco o
 *     CSS troca o rótulo para "↺ Desfazer"; o clique abre o motivo no próprio card.
 * - Desfazer exige motivo; confirmar volta o item a pendente.
 *
 * Pré-requisitos DOM:
 * - .js-configurar-item[data-item-id][data-url]   botão de estado
 * - .js-configurado-meta / .js-configurar-erro      autoria e erro do item
 * - [data-desfazer-form|motivo|cancelar|confirmar|erro="<id>"]  motivo do desfazer
 * - [data-item-root][data-item-id]                  card (faixa lateral verde/âmbar)
 */

(function () {
  // os ouvintes ficam no document: registra uma vez só, mesmo se o script for carregado de novo
  if (window.__execucaoItemConfiguradoAtivo) return;
  window.__execucaoItemConfiguradoAtivo = true;

  const ROTULO_PENDENTE = "✓ Marcar como configurado";
  const CLASSE_PENDENTE = "js-configurar-item btn-configurar";
  const CLASSE_CONFIGURADO = "js-configurar-item btn-configurado";

  function getCookie(name) {
    const value = `; ${document.cookie}`;
    const parts = value.split(`; ${name}=`);
    if (parts.length === 2) return parts.pop().split(";").shift();
    return null;
  }

  function el(attr, itemId) {
    return document.querySelector(`[${attr}="${itemId}"]`);
  }

  function botao(itemId) {
    return document.querySelector(`.js-configurar-item[data-item-id="${itemId}"]`);
  }

  function showError(itemId, msg) {
    const e = document.querySelector(`.js-configurar-erro[data-item-id="${itemId}"]`);
    if (!e) return;
    e.textContent = msg || "";
    e.classList.toggle("hidden", !msg);
  }

  function setFaixa(itemId, configurado) {
    const card = document.querySelector(`[data-item-root][data-item-id="${itemId}"]`);
    if (!card) return;
    card.classList.toggle("border-l-emerald-500", configurado);
    card.classList.toggle("border-l-amber-400", !configurado);
  }

  function setMeta(itemId, partes) {
    const meta = document.querySelector(`.js-configurado-meta[data-item-id="${itemId}"]`);
    if (!meta) return;
    meta.textContent = "";
    meta.append(...partes);
  }

  // ---------- estados do botão ----------

  function estadoConfigurado(btn) {
    btn.dataset.configurado = "1";
    btn.className = CLASSE_CONFIGURADO;
    btn.disabled = false;
    btn.removeAttribute("aria-disabled");
    btn.setAttribute("aria-pressed", "true");
    btn.setAttribute("aria-expanded", "false");
    btn.title = "Clique para desfazer a configuração";
    const ativo = document.createElement("span");
    ativo.className = "rotulo-ativo";
    ativo.textContent = "✓ Configurado";
    const desfazer = document.createElement("span");
    desfazer.className = "rotulo-desfazer";
    desfazer.textContent = "↺ Desfazer";
    btn.replaceChildren(ativo, desfazer);
  }

  function estadoPendente(btn) {
    btn.dataset.configurado = "0";
    btn.className = CLASSE_PENDENTE;
    btn.disabled = false;
    btn.removeAttribute("aria-disabled");
    btn.removeAttribute("aria-expanded");
    btn.removeAttribute("title");
    btn.setAttribute("aria-pressed", "false");
    btn.textContent = ROTULO_PENDENTE;
  }

  // ---------- marcar ----------

  function autoria(payload) {
    let hora = "";
    if (payload.configurado_em) {
      const d = new Date(payload.configurado_em);
      if (!Number.isNaN(d.getTime())) {
        hora = `às ${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
      }
    }
    const partes = ["Configurado"];
    if (payload.configurado_por) {
      const quem = document.createElement("strong");
      quem.className = "font-semibold text-slate-700";
      quem.textContent = payload.configurado_por; // sempre texto
      partes.push(" por ", quem);
    }
    if (hora) partes.push(` ${hora}`);
    return partes;
  }

  async function marcar(btn) {
    const itemId = btn.dataset.itemId;
    const url = btn.dataset.url;
    if (!url || !itemId) return;

    showError(itemId, "");
    const rotulo = btn.textContent;
    btn.disabled = true;
    btn.setAttribute("aria-busy", "true");
    btn.textContent = "Salvando…";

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
        const code = data && data.error ? data.error : "ERRO";
        if (resp.status === 403 && code === "SESSAO_INATIVA") {
          showError(itemId, "Sessão inativa. Abra o chamado para iniciar a sessão.");
        } else if (resp.status === 403) {
          showError(itemId, "Sem permissão para marcar como configurado.");
        } else {
          showError(itemId, "Erro ao marcar configurado. Tente novamente.");
        }
        btn.textContent = rotulo;
        btn.disabled = false;
        return;
      }
      if (!data || data.ok !== true) {
        showError(itemId, "Resposta inválida do servidor.");
        btn.textContent = rotulo;
        btn.disabled = false;
        return;
      }

      // idempotente: já configurado ou configurou agora -> sempre atualiza a UI
      estadoConfigurado(btn);
      setFaixa(itemId, true);
      setMeta(itemId, autoria(data));
    } catch (err) {
      showError(itemId, "Falha de rede. Verifique sua conexão.");
      btn.textContent = rotulo;
      btn.disabled = false;
    } finally {
      btn.setAttribute("aria-busy", "false");
    }
  }

  // ---------- desfazer (motivo no próprio card) ----------

  function erroDesfazer(itemId, msg) {
    const p = el("data-desfazer-erro", itemId);
    if (!p) return;
    p.textContent = msg || "";
    p.classList.toggle("hidden", !msg);
  }

  function abrirDesfazer(itemId, aberto) {
    const form = el("data-desfazer-form", itemId);
    if (form) form.classList.toggle("hidden", !aberto);
    const btn = botao(itemId);
    if (btn) btn.setAttribute("aria-expanded", aberto ? "true" : "false");
    erroDesfazer(itemId, "");
    const motivo = el("data-desfazer-motivo", itemId);
    if (motivo) {
      motivo.value = "";
      if (aberto) motivo.focus();
    }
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
        abrirDesfazer(itemId, false);
        const btn = botao(itemId);
        if (btn) estadoPendente(btn);
        setFaixa(itemId, false);
        setMeta(itemId, ["Marcação desfeita. Aguardando validação técnica"]);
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

  // ---------- eventos ----------

  document.addEventListener("click", (e) => {
    const btn = e.target.closest(".js-configurar-item");
    if (btn) {
      if (btn.disabled) return;
      const itemId = btn.dataset.itemId;
      if (btn.dataset.configurado === "1") {
        // estado Configurado: o clique é o "Desfazer" (abre/fecha o motivo)
        const aberto = btn.getAttribute("aria-expanded") === "true";
        abrirDesfazer(itemId, !aberto);
        return;
      }
      marcar(btn);
      return;
    }
    const cancelar = e.target.closest("[data-desfazer-cancelar]");
    if (cancelar) return abrirDesfazer(cancelar.getAttribute("data-desfazer-cancelar"), false);
    const confirmar = e.target.closest("[data-desfazer-confirmar]");
    if (confirmar) confirmarDesfazer(confirmar);
  });

  document.addEventListener("input", (e) => {
    const motivo = e.target.closest && e.target.closest("[data-desfazer-motivo]");
    if (motivo) erroDesfazer(motivo.getAttribute("data-desfazer-motivo"), "");
  });
})();
