// web/chamados/static/chamados/js/avulso_tipos.js
// Chamado avulso — "Adicionar item": o Tipo depende do Equipamento.
// - sem equipamento: Tipo vazio e desabilitado;
// - ao trocar o equipamento: limpa o Tipo e carrega só os tipos dele
//   (endpoint de tipos por equipamento: tipos disponíveis da categoria);
// - se a consulta falhar: Tipo vazio e desabilitado.
// O servidor também recusa combinação inválida.
(function () {
  const PLACEHOLDER = "Selecione...";

  function limpar(tipoSelect) {
    tipoSelect.innerHTML = "";
    const opt = document.createElement("option");
    opt.value = "";
    opt.textContent = PLACEHOLDER;
    tipoSelect.appendChild(opt);
    tipoSelect.value = "";
    tipoSelect.disabled = true;
  }

  function preencher(tipoSelect, tipos) {
    limpar(tipoSelect);
    for (const tipo of tipos) {
      const opt = document.createElement("option");
      opt.value = String(tipo.id);
      opt.textContent = String(tipo.nome ?? "");
      tipoSelect.appendChild(opt);
    }
    tipoSelect.disabled = tipos.length === 0;
  }

  function initAvulsoTipos() {
    const equipSelect = document.getElementById("avulso-equipamento");
    const tipoSelect = document.getElementById("avulso-tipo");
    if (!equipSelect || !tipoSelect) return;
    if (equipSelect.dataset.avulsoTiposBound === "1") return;
    equipSelect.dataset.avulsoTiposBound = "1";

    const tiposUrl = equipSelect.dataset.tiposUrl;
    let consultaAtual = 0;

    async function carregar() {
      const consulta = ++consultaAtual;
      const equipamentoId = equipSelect.value;
      limpar(tipoSelect);
      if (!equipamentoId || !tiposUrl) return;

      try {
        const url = `${tiposUrl}?equipamento_id=${encodeURIComponent(equipamentoId)}`;
        const resp = await fetch(url, { headers: { "X-Requested-With": "XMLHttpRequest" } });
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
        const tipos = await resp.json();
        // resposta de um equipamento anterior chegou depois: ignora
        if (consulta !== consultaAtual) return;
        preencher(tipoSelect, Array.isArray(tipos) ? tipos : []);
      } catch (e) {
        if (consulta === consultaAtual) limpar(tipoSelect);
      }
    }

    equipSelect.addEventListener("change", carregar);
    // equipamento já escolhido (ex.: voltar no navegador): carrega a lista dele
    if (equipSelect.value) carregar();
  }

  window.__chamados__ = window.__chamados__ || {};
  window.__chamados__.initAvulsoTipos = initAvulsoTipos;

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initAvulsoTipos);
  } else {
    initAvulsoTipos();
  }
})();
