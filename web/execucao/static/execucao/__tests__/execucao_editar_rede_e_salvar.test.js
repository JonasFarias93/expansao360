/**
 * @jest-environment jsdom
 *
 * - Editar rede: entrar em edição troca "Editar" por Salvar/Cancelar; Cancelar restaura o valor;
 *   IP inválido não é enviado (aviso no card).
 * - Salvar execução: durante o envio mostra spinner + "Salvando…", mantém a largura do botão e
 *   marca aria-busy; depois do sucesso mostra "Execução salva às HH:MM".
 */

async function flush() {
  for (let i = 0; i < 6; i += 1) await Promise.resolve();
}

describe("Editar rede (IP)", () => {
  beforeEach(() => {
    jest.resetModules();
    document.body.innerHTML = `
      <form id="form-itens">
        <div data-item-root="1" data-item-id="5">
          <button type="button" data-ip-edit-btn="5">Editar</button>
          <div data-ip-read="5"><code>10.0.0.10</code></div>
          <div class="hidden" data-ip-edit="5">
            <input name="ip_5" value="10.0.0.10" data-ip-input="5" />
            <p class="hidden" data-ip-erro="5"></p>
            <button type="button" data-ip-cancel-btn="5">Cancelar</button>
            <button type="submit" data-ip-salvar-btn="5">Salvar</button>
          </div>
          <input type="hidden" name="ip_5" value="10.0.0.10" data-ip-hidden="5" />
        </div>
      </form>
    `;
    require("../js/execucao_detalhe.js");
  });

  const $ = (sel) => document.querySelector(sel);

  test("quando entra em edicao entao o Editar some e aparecem Salvar e Cancelar", () => {
    $("[data-ip-edit-btn]").click();

    expect($("[data-ip-edit-btn]").classList.contains("hidden")).toBe(true);
    expect($("[data-ip-edit]").classList.contains("hidden")).toBe(false);
    expect($("[data-ip-read]").classList.contains("hidden")).toBe(true);
  });

  test("quando cancela entao restaura o valor e volta o Editar", () => {
    $("[data-ip-edit-btn]").click();
    $("[data-ip-input]").value = "10.0.0.99";
    $("[data-ip-cancel-btn]").click();

    expect($("[data-ip-input]").value).toBe("10.0.0.10");
    expect($("[data-ip-edit-btn]").classList.contains("hidden")).toBe(false);
    expect($("[data-ip-edit]").classList.contains("hidden")).toBe(true);
  });

  test("quando o IP e invalido entao nao envia e mostra o aviso", () => {
    $("[data-ip-edit-btn]").click();
    $("[data-ip-input]").value = "10.0.0.300";
    const submit = jest.fn((e) => e.preventDefault());
    document.getElementById("form-itens").addEventListener("submit", submit);

    $("[data-ip-salvar-btn]").click();

    expect(submit).not.toHaveBeenCalled();
    const erro = $("[data-ip-erro]");
    expect(erro.classList.contains("hidden")).toBe(false);
    expect(erro.textContent).toContain("IP inválido");
  });

  test("quando o IP e valido entao envia o formulario", () => {
    $("[data-ip-edit-btn]").click();
    $("[data-ip-input]").value = "10.0.0.11";
    const submit = jest.fn((e) => e.preventDefault());
    document.getElementById("form-itens").addEventListener("submit", submit);

    $("[data-ip-salvar-btn]").click();

    expect(submit).toHaveBeenCalledTimes(1);
  });
});

describe("Salvar execução — estados do botão", () => {
  beforeEach(() => {
    jest.resetModules();
    document.body.innerHTML = `
      <div id="execution-root" data-has-session="1" data-can-edit="1" data-can-finalize="0">
        <button id="btn-salvar-execucao" data-url="/salvar">Salvar execução</button>
        <span id="salvar-status"></span>
        <div id="abrir-para-continuar" class="hidden"></div>
      </div>
    `;
    document.cookie = "csrftoken=T";
  });

  afterEach(() => jest.resetAllMocks());

  test("quando envia entao mostra spinner, Salvando e aria-busy, mantendo a largura", async () => {
    let responder;
    global.fetch = jest.fn(
      () =>
        new Promise((r) => {
          responder = r;
        }),
    );
    require("../js/chamado_salvar_execucao_ajax.js");
    const b = document.getElementById("btn-salvar-execucao");
    Object.defineProperty(b, "offsetWidth", { configurable: true, value: 168 });

    b.click();

    expect(b.disabled).toBe(true);
    expect(b.getAttribute("aria-busy")).toBe("true");
    expect(b.querySelector(".spinner")).not.toBeNull();
    expect(b.textContent).toContain("Salvando…");
    expect(b.style.minWidth).toBe("168px");

    responder({ ok: true, status: 200, json: async () => ({ ok: true, saved_at: "16:40" }) });
    await flush();

    expect(b.getAttribute("aria-busy")).toBe("false");
    expect(b.querySelector(".spinner")).toBeNull();
    const status = document.getElementById("salvar-status");
    expect(status.textContent).toBe("Execução salva às 16:40");
    expect(status.dataset.tipo).toBe("sucesso");
  });

  test("quando falha entao volta ao estado normal e marca o aviso como erro", async () => {
    global.fetch = jest.fn().mockResolvedValue({ ok: false, status: 403, json: async () => ({}) });
    require("../js/chamado_salvar_execucao_ajax.js");
    const b = document.getElementById("btn-salvar-execucao");

    b.click();
    await flush();

    expect(b.disabled).toBe(false);
    expect(b.getAttribute("aria-busy")).toBe("false");
    expect(b.textContent.trim()).toBe("Salvar execução");
    expect(document.getElementById("salvar-status").dataset.tipo).toBe("erro");
  });
});

describe("Abrir para continuar — não pode ser travado pelo bloqueio sem sessão", () => {
  test("quando a sessão termina entao o botão Abrir para continuar segue habilitado", async () => {
    jest.resetModules();
    document.body.innerHTML = `
      <div id="execution-root" data-has-session="1" data-can-edit="1" data-can-finalize="0">
        <input name="ativo_1" value="" />
        <button id="btn-salvar-execucao" data-url="/salvar">Salvar execução</button>
        <span id="salvar-status"></span>
        <div id="abrir-para-continuar" class="hidden" data-skip-readonly>
          <form><button id="btn-abrir-para-continuar" type="submit">Abrir para continuar</button></form>
        </div>
      </div>
    `;
    document.cookie = "csrftoken=T";
    global.fetch = jest
      .fn()
      .mockResolvedValue({ ok: true, status: 200, json: async () => ({ ok: true, saved_at: "10:00" }) });
    require("../js/execution_state.js");
    require("../js/chamado_salvar_execucao_ajax.js");

    document.getElementById("btn-salvar-execucao").click();
    await flush();

    expect(document.getElementById("execution-root").dataset.hasSession).toBe("0");
    expect(document.getElementById("abrir-para-continuar").classList.contains("hidden")).toBe(false);
    expect(document.getElementById("btn-abrir-para-continuar").disabled).toBe(false);
  });
});
