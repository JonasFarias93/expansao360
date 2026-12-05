/**
 * @jest-environment jsdom
 */

// Tela "Editar categoria": botão "+ Adicionar tipo" cria uma nova linha do formset de tipos.

describe("categorias_formset - adicionar tipo", () => {
  function montarTela(totalForms = 1) {
    document.body.innerHTML = `
      <form>
        <button type="button" id="btn-add-tipo" data-formset-prefix="tipos">+ Adicionar tipo</button>
        <input type="hidden" name="tipos-TOTAL_FORMS" value="${totalForms}">
        <div id="tipos-container">
          <div class="tipo-row"><input name="tipos-0-nome" value="PDV"></div>
        </div>
        <template id="tipo-empty-form-template">
          <div class="tipo-row">
            <input name="tipos-__prefix__-nome" id="id_tipos-__prefix__-nome">
            <input name="tipos-__prefix__-chave_item_rede">
          </div>
        </template>
      </form>
    `;
  }

  beforeEach(() => {
    jest.resetModules();
  });

  it("quando clica em adicionar tipo entao cria linha com o proximo indice", () => {
    montarTela(1);
    require("../categorias_formset.js");
    window.__cadastro__.initCategoriasFormset();

    document.getElementById("btn-add-tipo").click();

    const linhas = document.querySelectorAll("#tipos-container .tipo-row");
    expect(linhas).toHaveLength(2);
    expect(linhas[1].querySelector('input[name="tipos-1-nome"]')).not.toBeNull();
    expect(linhas[1].querySelector('input[name="tipos-1-chave_item_rede"]')).not.toBeNull();
    expect(document.querySelector('input[name="tipos-TOTAL_FORMS"]').value).toBe("2");
  });

  it("quando clica duas vezes entao os indices nao se repetem", () => {
    montarTela(1);
    require("../categorias_formset.js");
    window.__cadastro__.initCategoriasFormset();

    const botao = document.getElementById("btn-add-tipo");
    botao.click();
    botao.click();

    expect(document.querySelector('input[name="tipos-1-nome"]')).not.toBeNull();
    expect(document.querySelector('input[name="tipos-2-nome"]')).not.toBeNull();
    expect(document.querySelector('input[name="tipos-TOTAL_FORMS"]').value).toBe("3");
    expect(document.getElementById("tipos-container").innerHTML).not.toContain("__prefix__");
  });

  it("quando init roda duas vezes entao um clique adiciona uma linha so", () => {
    montarTela(1);
    require("../categorias_formset.js");
    window.__cadastro__.initCategoriasFormset();
    window.__cadastro__.initCategoriasFormset();

    document.getElementById("btn-add-tipo").click();

    expect(document.querySelectorAll("#tipos-container .tipo-row")).toHaveLength(2);
  });
});
