// web/chamados/static/chamados/js/setup_rede.js
// Setup do Chamado (ADR-075) — antecipa na tela o que o servidor calcula ao salvar:
// - escolher o Nº preenche IP, máscara, gateway e hostname (só leitura);
// - trocar a segmentação (loja Padrão) refaz as opções de Nº e recalcula os itens;
// - o mesmo Nº não pode ser escolhido em dois itens da mesma chave;
// - item com um único Nº possível já vem escolhido.
// Dados por item em <script id="rede-itens"> (json_script). O servidor ignora o que vier
// dos campos calculados e recalcula tudo; aqui é só conveniência.
(function () {
  const CAMPOS = ["ip", "mascara", "gateway", "hostname"];

  function lerDados() {
    const el = document.getElementById("rede-itens");
    if (!el) return {};
    try {
      return JSON.parse(el.textContent || "{}") || {};
    } catch (e) {
      return {};
    }
  }

  function initSetupRede() {
    const dados = lerDados();
    const itens = [...document.querySelectorAll("[data-rede-item]")];
    if (!itens.length) return;

    const segSelect = document.getElementById("segmentacao-rede");
    const segFixa = (document.querySelector("[data-segmentacao-efetiva]") || {}).dataset?.segmentacaoEfetiva || "";
    const segAtual = () => (segSelect ? segSelect.value : segFixa);

    const numeroSelect = (el) => el.querySelector("[data-numero-rede]");
    const dadosDo = (el) => dados[el.dataset.redeItem] || { numeros: {}, configs: {} };

    function preencher(el) {
      const cfg = (dadosDo(el).configs[segAtual()] || {})[numeroSelect(el).value] || {};
      for (const campo of CAMPOS) {
        const input = el.querySelector(`[data-campo-rede="${campo}"]`);
        if (input) input.value = cfg[campo] || "";
      }
    }

    function refazerOpcoes(el) {
      const select = numeroSelect(el);
      const numeros = (dadosDo(el).numeros[segAtual()] || []).map(String);
      const atual = select.value;
      select.innerHTML = "";
      const vazio = document.createElement("option");
      vazio.value = "";
      vazio.textContent = numeros.length ? "Selecione..." : "—";
      select.appendChild(vazio);
      for (const n of numeros) {
        const opt = document.createElement("option");
        opt.value = n;
        opt.textContent = n;
        select.appendChild(opt);
      }
      select.value = numeros.includes(atual) ? atual : "";
      select.disabled = numeros.length === 0;
    }

    function escolherUnico(el) {
      const select = numeroSelect(el);
      const numeros = dadosDo(el).numeros[segAtual()] || [];
      if (!select.value && numeros.length === 1) select.value = String(numeros[0]);
    }

    function bloquearRepetidos() {
      const porChave = {};
      for (const el of itens) {
        const chave = el.dataset.chave || "";
        (porChave[chave] = porChave[chave] || []).push(el);
      }
      for (const grupo of Object.values(porChave)) {
        for (const el of grupo) {
          const usadosPorOutros = new Set(
            grupo.filter((o) => o !== el).map((o) => numeroSelect(o).value).filter(Boolean),
          );
          for (const opt of numeroSelect(el).options) {
            opt.disabled = Boolean(opt.value) && usadosPorOutros.has(opt.value);
          }
        }
      }
    }

    function atualizarTudo({ refazer }) {
      for (const el of itens) {
        if (refazer) refazerOpcoes(el);
        escolherUnico(el);
        preencher(el);
      }
      bloquearRepetidos();
    }

    for (const el of itens) {
      const select = numeroSelect(el);
      if (!select || select.dataset.setupRedeBound === "1") continue;
      select.dataset.setupRedeBound = "1";
      select.addEventListener("change", () => {
        preencher(el);
        bloquearRepetidos();
      });
    }
    if (segSelect && segSelect.dataset.setupRedeBound !== "1") {
      segSelect.dataset.setupRedeBound = "1";
      segSelect.addEventListener("change", () => atualizarTudo({ refazer: true }));
    }

    // carga inicial: as opções já vêm do servidor; só completa o único e bloqueia repetidos
    for (const el of itens) {
      const antes = numeroSelect(el).value;
      escolherUnico(el);
      if (numeroSelect(el).value !== antes) preencher(el);
    }
    bloquearRepetidos();
  }

  window.__chamados__ = window.__chamados__ || {};
  window.__chamados__.initSetupRede = initSetupRede;

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initSetupRede);
  } else {
    initSetupRede();
  }
})();
