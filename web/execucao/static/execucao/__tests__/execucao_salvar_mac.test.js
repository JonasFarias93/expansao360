/**
 * @jest-environment jsdom
 *
 * ADR-076: o salvamento por AJAX envia o MAC dos itens com IP manual e, quando o
 * servidor recusa (400 com `erros`), mostra a mensagem em vez do erro genérico.
 */

function formDataToObject(fd) {
  const obj = {};
  for (const [k, v] of fd.entries()) obj[k] = String(v);
  return obj;
}

async function flush() {
  for (let i = 0; i < 5; i += 1) await Promise.resolve();
}

describe("Salvar execução (AJAX) - MAC do ativo", () => {
  beforeEach(() => {
    jest.resetModules();
    document.body.innerHTML = `
      <div id="execution-root" data-has-session="1" data-can-edit="1" data-can-finalize="0">
        <input name="contabilidade_numero" value="" />
        <input name="nf_saida_numero" value="" />
        <input name="ativo_101" value="ATV-1" />
        <input name="serie_101" value="SN-1" />
        <input name="mac_101" value="aa-bb-cc-dd-ee-ff" />
        <input name="ativo_102" value="ATV-2" />
        <input name="serie_102" value="SN-2" />
        <button id="btn-salvar-execucao" data-url="/fake-url">Salvar execução</button>
        <div id="salvar-status"></div>
        <div id="abrir-para-continuar" class="hidden"></div>
      </div>
    `;
    document.cookie = "csrftoken=TESTTOKEN";
  });

  afterEach(() => {
    jest.resetAllMocks();
  });

  test("quando o item tem campo MAC entao envia mac_<id>; item sem campo nao envia", async () => {
    global.fetch = jest.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({ ok: true, saved_at: "10:10" }),
    });
    require("../js/chamado_salvar_execucao_ajax.js");

    document.getElementById("btn-salvar-execucao").click();
    await flush();

    const payload = formDataToObject(global.fetch.mock.calls[0][1].body);
    expect(payload.mac_101).toBe("aa-bb-cc-dd-ee-ff");
    expect(payload).not.toHaveProperty("mac_102");
  });

  test("quando o servidor recusa o MAC entao mostra a mensagem e mantem o botao ativo", async () => {
    const msg = "o MAC AA:BB:CC:DD:EE:FF já está registrado para o ativo 'ATV-OUTRO'";
    global.fetch = jest.fn().mockResolvedValue({
      ok: false,
      status: 400,
      json: async () => ({ ok: false, erros: [msg] }),
    });
    require("../js/chamado_salvar_execucao_ajax.js");

    const btn = document.getElementById("btn-salvar-execucao");
    btn.click();
    await flush();

    const status = document.getElementById("salvar-status").textContent;
    expect(status).toContain("ATV-OUTRO");
    expect(status).not.toContain("Tente novamente");
    expect(btn.disabled).toBe(false);
    expect(document.getElementById("execution-root").dataset.hasSession).toBe("1");
  });

  test("quando o erro nao traz mensagens entao mantem o aviso generico", async () => {
    global.fetch = jest.fn().mockResolvedValue({
      ok: false,
      status: 403,
      json: async () => ({}),
    });
    require("../js/chamado_salvar_execucao_ajax.js");

    document.getElementById("btn-salvar-execucao").click();
    await flush();

    expect(document.getElementById("salvar-status").textContent).toBe(
      "Erro ao salvar. Tente novamente.",
    );
  });
});
