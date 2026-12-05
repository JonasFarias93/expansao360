// web/cadastro/static/cadastro/js/categorias_formset.js
// Tela "Editar categoria": "+ Adicionar tipo" cria uma nova linha do formset de tipos
// a partir do <template id="tipo-empty-form-template"> (empty_form do Django).
(function () {
  function initCategoriasFormset() {
    const addBtn = document.getElementById("btn-add-tipo");
    const container = document.getElementById("tipos-container");
    const template = document.getElementById("tipo-empty-form-template");
    if (!addBtn || !container || !template) return;

    // evita duplicar o listener se init rodar mais de uma vez
    if (addBtn.dataset.categoriasFormsetBound === "1") return;
    addBtn.dataset.categoriasFormsetBound = "1";

    const prefix = addBtn.dataset.formsetPrefix || "form";
    const totalFormsInput = document.querySelector(`input[name="${prefix}-TOTAL_FORMS"]`);
    if (!totalFormsInput) return;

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

  window.__cadastro__ = window.__cadastro__ || {};
  window.__cadastro__.initCategoriasFormset = initCategoriasFormset;

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initCategoriasFormset);
  } else {
    initCategoriasFormset();
  }
})();
