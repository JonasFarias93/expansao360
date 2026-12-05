/**
 * @jest-environment jsdom
 *
 * Finalizar chamado: a tela mostra o motivo real da recusa (sessão, permissão ou pendências),
 * sempre como texto, e nunca uma caixa vazia.
 */

async function flush() {
  for (let i = 0; i < 6; i += 1) await Promise.resolve();
}

function montar() {
  document.body.innerHTML = `
    <button id="btn-finalizar-chamado" data-url="/fin">Finalizar chamado</button>
    <div id="finalizar-feedback" class="hidden"></div>
  `;
  document.cookie = "csrftoken=T";
}

const feedback = () => document.getElementById("finalizar-feedback");
const btn = () => document.getElementById("btn-finalizar-chamado");

describe("Finalizar chamado — feedback", () => {
  beforeEach(() => {
    jest.resetModules();
    montar();
  });
  afterEach(() => jest.resetAllMocks());

  test("quando a sessão terminou entao explica e orienta a abrir de novo", async () => {
    global.fetch = jest.fn().mockResolvedValue({
      ok: false,
      status: 403,
      json: async () => ({ ok: false, error: "SEM_SESSAO" }),
    });
    require("../js/execucao_finalizar.js");

    btn().click();
    await flush();

    expect(feedback().classList.contains("hidden")).toBe(false);
    expect(feedback().textContent).toContain("sessão");
    expect(feedback().textContent).toContain("Abrir");
    expect(btn().disabled).toBe(false);
  });

  test("quando falta permissão entao diz que não tem permissão", async () => {
    global.fetch = jest.fn().mockResolvedValue({ ok: false, status: 403, json: async () => ({}) });
    require("../js/execucao_finalizar.js");

    btn().click();
    await flush();

    expect(feedback().textContent).toContain("permissão");
  });

  test("quando há pendências entao lista cada uma como texto", async () => {
    global.fetch = jest.fn().mockResolvedValue({
      ok: false,
      status: 400,
      json: async () => ({
        ok: false,
        pendencias: {
          fiscais: [{ message: "NF ausente" }],
          coleta: [{ message: "<b>Coleta</b> pendente" }],
          itens: [{ item_id: 3, equipamento: "Cabo USB", message: "Item não configurado" }],
        },
      }),
    });
    require("../js/execucao_finalizar.js");

    btn().click();
    await flush();

    const itens = feedback().querySelectorAll("li");
    expect(itens.length).toBe(3);
    expect(feedback().textContent).toContain("Fiscal: NF ausente");
    expect(feedback().textContent).toContain("Cabo USB (item 3): Item não configurado");
    expect(feedback().querySelector("b")).toBeNull(); // mensagem do servidor como texto
  });

  test("quando a resposta não é JSON entao mostra erro genérico", async () => {
    global.fetch = jest.fn().mockResolvedValue({
      ok: false,
      status: 500,
      json: async () => {
        throw new Error("html");
      },
    });
    require("../js/execucao_finalizar.js");

    btn().click();
    await flush();

    expect(feedback().textContent).toContain("Erro");
    expect(btn().textContent).toBe("Finalizar chamado");
  });
});
