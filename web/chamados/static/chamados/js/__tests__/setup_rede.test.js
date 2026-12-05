/**
 * @jest-environment jsdom
 */

// Setup do Chamado (ADR-075): o Nº preenche IP/máscara/gateway/hostname; trocar a
// segmentação recalcula; o mesmo Nº não pode ser usado em dois itens da mesma chave.

const DADOS = {
  1: {
    chave: "PDV",
    numeros: { SEGMENTADO: [1, 2, 3], NAO_SEGMENTADO: [1, 2] },
    configs: {
      SEGMENTADO: {
        1: { ip: "10.1.1.1", mascara: "255.255.255.128", gateway: "10.1.1.126", hostname: "PDV01" },
        2: { ip: "10.1.1.2", mascara: "255.255.255.128", gateway: "10.1.1.126", hostname: "PDV02" },
        3: { ip: "10.1.1.3", mascara: "255.255.255.128", gateway: "10.1.1.126", hostname: "PDV03" },
      },
      NAO_SEGMENTADO: {
        1: { ip: "10.1.1.101", mascara: "255.255.255.0", gateway: "10.1.1.1", hostname: "PDV01" },
        2: { ip: "10.1.1.102", mascara: "255.255.255.0", gateway: "10.1.1.1", hostname: "PDV02" },
      },
    },
  },
  2: { chave: "PDV", numeros: { SEGMENTADO: [1, 2, 3], NAO_SEGMENTADO: [1, 2] }, configs: { SEGMENTADO: {}, NAO_SEGMENTADO: {} } },
  3: {
    chave: "GER",
    numeros: { SEGMENTADO: [1], NAO_SEGMENTADO: [] },
    configs: { SEGMENTADO: { 1: { ip: "10.1.1.130", mascara: "255.255.255.224", gateway: "10.1.1.158", hostname: "GER01" } }, NAO_SEGMENTADO: {} },
  },
};

function item(id, opcoes) {
  return `
    <div data-rede-item="${id}" data-chave="${DADOS[id].chave}">
      <select name="numero_logico_${id}" data-numero-rede>
        <option value="">Selecione...</option>
        ${opcoes.map((n) => `<option value="${n}">${n}</option>`).join("")}
      </select>
      <input data-campo-rede="ip"><input data-campo-rede="mascara">
      <input data-campo-rede="gateway"><input data-campo-rede="hostname">
    </div>`;
}

function montar({ escolhivel }) {
  const seg = escolhivel
    ? `<div data-segmentacao-efetiva="SEGMENTADO"><select id="segmentacao-rede" name="segmentacao_rede">
         <option value="">Selecione...</option><option value="SEGMENTADO" selected>Segmentada</option>
         <option value="NAO_SEGMENTADO">Não segmentada</option></select></div>`
    : `<div data-segmentacao-efetiva="SEGMENTADO"></div>`;
  document.body.innerHTML = `
    ${seg}
    ${item(1, [1, 2, 3])}${item(2, [1, 2, 3])}${item(3, [1])}
    <script type="application/json" id="rede-itens">${JSON.stringify(DADOS)}</script>`;
  jest.resetModules();
  require("../setup_rede.js");
  window.__chamados__.initSetupRede();
}

const sel = (id) => document.querySelector(`[data-rede-item="${id}"] [data-numero-rede]`);
const campo = (id, c) => document.querySelector(`[data-rede-item="${id}"] [data-campo-rede="${c}"]`).value;
function escolher(el, valor) {
  el.value = valor;
  el.dispatchEvent(new Event("change", { bubbles: true }));
}
const opcoes = (id) => [...sel(id).options].map((o) => o.value).filter(Boolean);

describe("setup_rede", () => {
  it("quando escolhe o numero entao preenche ip, mascara, gateway e hostname", () => {
    montar({ escolhivel: false });

    escolher(sel(1), "3");

    expect([campo(1, "ip"), campo(1, "mascara"), campo(1, "gateway"), campo(1, "hostname")]).toEqual([
      "10.1.1.3", "255.255.255.128", "10.1.1.126", "PDV03",
    ]);
  });

  it("quando volta para sem numero entao limpa os campos", () => {
    montar({ escolhivel: false });
    escolher(sel(1), "3");

    escolher(sel(1), "");

    expect(campo(1, "ip")).toBe("");
    expect(campo(1, "hostname")).toBe("");
  });

  it("quando um item usa um numero entao outro item da mesma chave nao pode usar", () => {
    montar({ escolhivel: false });

    escolher(sel(1), "2");

    const opt2 = [...sel(2).options].find((o) => o.value === "2");
    expect(opt2.disabled).toBe(true);
    const opt1 = [...sel(2).options].find((o) => o.value === "1");
    expect(opt1.disabled).toBe(false);
  });

  it("quando o item tem um unico numero possivel entao ja vem escolhido e preenchido", () => {
    montar({ escolhivel: false });

    expect(sel(3).value).toBe("1");
    expect(campo(3, "hostname")).toBe("GER01");
  });

  it("quando troca a segmentacao entao recalcula os itens na hora", () => {
    montar({ escolhivel: true });
    escolher(sel(1), "2");

    escolher(document.getElementById("segmentacao-rede"), "NAO_SEGMENTADO");

    expect([campo(1, "ip"), campo(1, "mascara"), campo(1, "gateway")]).toEqual(["10.1.1.102", "255.255.255.0", "10.1.1.1"]);
    expect(opcoes(1)).toEqual(["1", "2"]);
  });

  it("quando o numero escolhido nao existe na nova segmentacao entao fica sem numero", () => {
    montar({ escolhivel: true });
    escolher(sel(1), "3");

    escolher(document.getElementById("segmentacao-rede"), "NAO_SEGMENTADO");

    expect(sel(1).value).toBe("");
    expect(campo(1, "ip")).toBe("");
  });

  it("quando a segmentacao fica sem escolha entao numero fica desabilitado", () => {
    montar({ escolhivel: true });

    escolher(document.getElementById("segmentacao-rede"), "");

    expect(sel(1).disabled).toBe(true);
    expect(campo(1, "ip")).toBe("");
  });
});
