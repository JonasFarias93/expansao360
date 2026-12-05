/**
 * @jest-environment jsdom
 */

// Chamado avulso — "Adicionar item": Tipo depende do Equipamento.

describe("avulso_tipos - tipo por equipamento", () => {
  let fetchMock;

  function montarTela() {
    document.body.innerHTML = `
      <select id="avulso-equipamento" data-tipos-url="/cadastro/ajax/tipos-por-equipamento/">
        <option value="">Selecione...</option>
        <option value="1">Micro</option>
        <option value="2">Monitor</option>
      </select>
      <select id="avulso-tipo" disabled>
        <option value="">Selecione...</option>
      </select>
    `;
  }

  const tiposPorEquipamento = {
    1: [{ id: 10, nome: "PDV" }, { id: 11, nome: "TC" }],
    2: [{ id: 20, nome: "LCD" }, { id: 21, nome: "Touch" }],
  };

  async function escolherEquipamento(valor) {
    const equip = document.getElementById("avulso-equipamento");
    equip.value = valor;
    equip.dispatchEvent(new Event("change", { bubbles: true }));
    await new Promise((r) => setTimeout(r, 0));
  }

  function opcoesTipo() {
    return [...document.getElementById("avulso-tipo").options].map((o) => o.textContent);
  }

  beforeEach(() => {
    jest.resetModules();
    montarTela();
    fetchMock = jest.fn((url) => {
      const id = new URL(url, "http://x").searchParams.get("equipamento_id");
      return Promise.resolve({ ok: true, json: () => Promise.resolve(tiposPorEquipamento[id] || []) });
    });
    global.fetch = fetchMock;
    require("../avulso_tipos.js");
    window.__chamados__.initAvulsoTipos();
  });

  it("quando escolhe equipamento entao lista so os tipos dele e habilita", async () => {
    await escolherEquipamento("2");

    expect(opcoesTipo()).toEqual(["Selecione...", "LCD", "Touch"]);
    expect(document.getElementById("avulso-tipo").disabled).toBe(false);
    expect(fetchMock).toHaveBeenCalledWith(
      "/cadastro/ajax/tipos-por-equipamento/?equipamento_id=2",
      expect.anything(),
    );
  });

  it("quando troca o equipamento entao limpa o tipo escolhido", async () => {
    await escolherEquipamento("1");
    document.getElementById("avulso-tipo").value = "10";

    await escolherEquipamento("2");

    expect(document.getElementById("avulso-tipo").value).toBe("");
    expect(opcoesTipo()).not.toContain("PDV");
  });

  it("quando volta para sem equipamento entao tipo fica vazio e desabilitado", async () => {
    await escolherEquipamento("1");

    await escolherEquipamento("");

    expect(opcoesTipo()).toEqual(["Selecione..."]);
    expect(document.getElementById("avulso-tipo").disabled).toBe(true);
  });

  it("quando a consulta falha entao tipo fica vazio e desabilitado", async () => {
    global.fetch = jest.fn(() => Promise.resolve({ ok: false, json: () => Promise.resolve([]) }));

    await escolherEquipamento("1");

    expect(opcoesTipo()).toEqual(["Selecione..."]);
    expect(document.getElementById("avulso-tipo").disabled).toBe(true);
  });

  it("quando respostas chegam fora de ordem entao vale a do ultimo equipamento", async () => {
    let liberarMicro;
    global.fetch = jest.fn((url) => {
      const id = new URL(url, "http://x").searchParams.get("equipamento_id");
      if (id === "1") {
        return new Promise((r) => { liberarMicro = () => r({ ok: true, json: () => Promise.resolve(tiposPorEquipamento[1]) }); });
      }
      return Promise.resolve({ ok: true, json: () => Promise.resolve(tiposPorEquipamento[2]) });
    });

    await escolherEquipamento("1");
    await escolherEquipamento("2");
    liberarMicro();
    await new Promise((r) => setTimeout(r, 0));

    expect(opcoesTipo()).toEqual(["Selecione...", "LCD", "Touch"]);
  });
});
