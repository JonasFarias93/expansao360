/**
 * @jest-environment jsdom
 */

// Botão "+ Adicionar …" de formsets inline: categoria (tipos) e projeto (subprojetos).

describe("formset_linhas - adicionar linha", () => {
  function montarTela(prefixo, totalForms = 1) {
    document.body.innerHTML = `
      <form>
        <button type="button" id="btn-add" data-formset-add data-formset-prefix="${prefixo}"
                data-formset-container="linhas" data-formset-template="modelo">+ Adicionar</button>
        <input type="hidden" name="${prefixo}-TOTAL_FORMS" value="${totalForms}">
        <div id="linhas">
          <div class="linha"><input name="${prefixo}-0-nome" value="Existente"></div>
        </div>
        <template id="modelo">
          <div class="linha">
            <input name="${prefixo}-__prefix__-nome" id="id_${prefixo}-__prefix__-nome">
          </div>
        </template>
      </form>
    `;
  }

  beforeEach(() => {
    jest.resetModules();
  });

  it.each(["tipos", "subprojetos"])("quando clica (%s) entao cria linha com o proximo indice", (prefixo) => {
    montarTela(prefixo, 1);
    require("../formset_linhas.js");
    window.__cadastro__.initFormsetLinhas();

    document.getElementById("btn-add").click();

    const linhas = document.querySelectorAll("#linhas .linha");
    expect(linhas).toHaveLength(2);
    expect(linhas[1].querySelector(`input[name="${prefixo}-1-nome"]`)).not.toBeNull();
    expect(document.querySelector(`input[name="${prefixo}-TOTAL_FORMS"]`).value).toBe("2");
  });

  it("quando clica duas vezes entao os indices nao se repetem", () => {
    montarTela("tipos", 1);
    require("../formset_linhas.js");
    window.__cadastro__.initFormsetLinhas();

    const botao = document.getElementById("btn-add");
    botao.click();
    botao.click();

    expect(document.querySelector('input[name="tipos-1-nome"]')).not.toBeNull();
    expect(document.querySelector('input[name="tipos-2-nome"]')).not.toBeNull();
    expect(document.querySelector('input[name="tipos-TOTAL_FORMS"]').value).toBe("3");
    expect(document.getElementById("linhas").innerHTML).not.toContain("__prefix__");
  });

  it("quando init roda duas vezes entao um clique adiciona uma linha so", () => {
    montarTela("tipos", 1);
    require("../formset_linhas.js");
    window.__cadastro__.initFormsetLinhas();
    window.__cadastro__.initFormsetLinhas();

    document.getElementById("btn-add").click();

    expect(document.querySelectorAll("#linhas .linha")).toHaveLength(2);
  });
});
