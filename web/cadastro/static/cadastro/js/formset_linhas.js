// web/cadastro/static/cadastro/js/formset_linhas.js
// Botão "+ Adicionar …" de formsets inline (categoria → tipos, projeto → subprojetos).
// O botão declara onde agir:
//   data-formset-add               marca o botão
//   data-formset-prefix="tipos"    prefixo do formset (TOTAL_FORMS)
//   data-formset-container="id"    onde as linhas ficam
//   data-formset-template="id"     <template> com o empty_form (__prefix__)
(function () {
  function bindBotao(addBtn) {
    if (addBtn.dataset.formsetBound === "1") return;

    const prefix = addBtn.dataset.formsetPrefix || "form";
    const container = document.getElementById(addBtn.dataset.formsetContainer || "");
    const template = document.getElementById(addBtn.dataset.formsetTemplate || "");
    const totalFormsInput = document.querySelector(`input[name="${prefix}-TOTAL_FORMS"]`);
    if (!container || !template || !totalFormsInput) return;

    addBtn.dataset.formsetBound = "1";
    addBtn.addEventListener("click", () => {
      const index = parseInt(totalFormsInput.value, 10) || 0;
      const html = template.innerHTML.replaceAll("__prefix__", String(index));

      const wrapper = document.createElement("div");
      wrapper.innerHTML = html.trim();
      const row = wrapper.firstElementChild;
      if (!row) return;

      container.appendChild(row);
      totalFormsInput.value = String(index + 1);

      const primeiroCampo = row.querySelector("input[type=text], input:not([type])");
      if (primeiroCampo) primeiroCampo.focus();
    });
  }

  function initFormsetLinhas() {
    document.querySelectorAll("[data-formset-add]").forEach(bindBotao);
  }

  window.__cadastro__ = window.__cadastro__ || {};
  window.__cadastro__.initFormsetLinhas = initFormsetLinhas;

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initFormsetLinhas);
  } else {
    initFormsetLinhas();
  }
})();
