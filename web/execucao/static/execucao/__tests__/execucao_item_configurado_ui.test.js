/**
 * @jest-environment jsdom
 *
 * Botão de configuração do item — um botão só, dois estados (ADR-077):
 * - Pendente: "✓ Marcar como configurado" (aria-pressed=false). Clique marca no servidor.
 * - Configurado: "✓ Configurado" (aria-pressed=true); no hover/foco mostra "↺ Desfazer".
 *   Clique abre o motivo no próprio card (desfazer exige motivo); confirmar volta a pendente.
 */

async function flush() {
  for (let i = 0; i < 6; i += 1) await Promise.resolve();
}

const OK_MARCAR = {
  ok: true,
  status: 200,
  json: async () => ({
    ok: true,
    configurado_por: "<b>jonas</b>",
    configurado_em: "2026-12-05T16:24:00",
  }),
};
const OK_DESFAZER = {
  ok: true,
  status: 200,
  json: async () => ({ ok: true, item_id: 7, status: "AGUARDANDO" }),
};

function montar({ configurado = false } = {}) {
  document.body.innerHTML = `
    <article data-item-root="1" data-item-id="7"
      class="border-l-4 ${configurado ? "border-l-emerald-500" : "border-l-amber-400"}">
      <footer>
        <button type="button"
          class="js-configurar-item ${configurado ? "btn-configurado" : "btn-configurar"}"
          data-url="/cfg/7" data-item-id="7"
          ${configurado ? 'data-configurado="1" aria-pressed="true"' : 'aria-pressed="false"'}>
          ${configurado ? "✓ Configurado" : "✓ Marcar como configurado"}
        </button>
        <span class="js-configurado-meta" data-item-id="7">Aguardando validação técnica</span>
        <span class="js-configurar-erro hidden" data-item-id="7"></span>
        <div class="hidden" data-desfazer-form="7">
          <input data-desfazer-motivo="7" />
          <button type="button" data-desfazer-cancelar="7">Cancelar</button>
          <button type="button" data-desfazer-confirmar="7" data-url="/desfazer/7">Confirmar</button>
          <p class="hidden" data-desfazer-erro="7"></p>
        </div>
      </footer>
    </article>
  `;
}

const $ = (sel) => document.querySelector(sel);
const btn = () => $(".js-configurar-item");
const card = () => $("[data-item-root]");
const form = () => $("[data-desfazer-form]");

describe("Botão de configuração do item — estados", () => {
  beforeEach(() => {
    jest.resetModules();
    document.cookie = "csrftoken=T";
  });

  afterEach(() => jest.resetAllMocks());

  test("quando marca entao vira Configurado: aria-pressed, rótulo de desfazer, faixa verde e autoria", async () => {
    montar();
    global.fetch = jest.fn().mockResolvedValue(OK_MARCAR);
    require("../js/execucao_item_configurado.js");

    btn().click();
    await flush();

    expect(btn().getAttribute("aria-pressed")).toBe("true");
    expect(btn().dataset.configurado).toBe("1");
    expect(btn().classList.contains("btn-configurado")).toBe(true);
    expect(btn().classList.contains("btn-configurar")).toBe(false);
    // continua clicável: no estado Configurado o clique é o "Desfazer"
    expect(btn().disabled).toBe(false);
    expect(btn().querySelector(".rotulo-ativo").textContent).toBe("✓ Configurado");
    expect(btn().querySelector(".rotulo-desfazer").textContent).toBe("↺ Desfazer");

    const meta = $(".js-configurado-meta");
    expect(meta.textContent).toBe("Configurado por <b>jonas</b> às 16:24");
    expect(meta.querySelector("b")).toBeNull(); // usuário como texto, nunca HTML

    expect(card().classList.contains("border-l-emerald-500")).toBe(true);
    expect(card().classList.contains("border-l-amber-400")).toBe(false);
  });

  test("quando o servidor recusa marcar entao o card continua pendente", async () => {
    montar();
    global.fetch = jest.fn().mockResolvedValue({
      ok: false,
      status: 403,
      json: async () => ({ ok: false, error: "SESSAO_INATIVA" }),
    });
    require("../js/execucao_item_configurado.js");

    btn().click();
    await flush();

    expect(btn().getAttribute("aria-pressed")).toBe("false");
    expect(card().classList.contains("border-l-amber-400")).toBe(true);
    expect($(".js-configurar-erro").textContent).toContain("Sessão inativa");
  });

  test("quando clica em Configurado entao abre o motivo no card sem chamar o servidor", () => {
    montar({ configurado: true });
    global.fetch = jest.fn();
    require("../js/execucao_item_configurado.js");

    btn().click();

    expect(global.fetch).not.toHaveBeenCalled();
    expect(form().classList.contains("hidden")).toBe(false);
    expect(btn().getAttribute("aria-expanded")).toBe("true");
  });

  test("quando confirma o desfazer com motivo entao volta a pendente e avisa que foi desfeito", async () => {
    montar({ configurado: true });
    global.fetch = jest.fn().mockResolvedValue(OK_DESFAZER);
    require("../js/execucao_item_configurado.js");

    btn().click();
    $("[data-desfazer-motivo]").value = "IP trocado";
    $("[data-desfazer-confirmar]").click();
    await flush();

    const [url, opts] = global.fetch.mock.calls[0];
    expect(url).toBe("/desfazer/7");
    expect(opts.body.get("motivo")).toBe("IP trocado");

    expect(btn().getAttribute("aria-pressed")).toBe("false");
    expect(btn().dataset.configurado).toBe("0");
    expect(btn().classList.contains("btn-configurar")).toBe(true);
    expect(btn().textContent.trim()).toBe("✓ Marcar como configurado");
    expect($(".js-configurado-meta").textContent).toBe(
      "Marcação desfeita. Aguardando validação técnica",
    );
    expect(card().classList.contains("border-l-amber-400")).toBe(true);
    expect(form().classList.contains("hidden")).toBe(true);
  });

  test("quando confirma sem motivo entao nao envia e o aviso some ao digitar", async () => {
    montar({ configurado: true });
    global.fetch = jest.fn();
    require("../js/execucao_item_configurado.js");

    btn().click();
    $("[data-desfazer-confirmar]").click();
    await flush();

    expect(global.fetch).not.toHaveBeenCalled();
    const erro = $("[data-desfazer-erro]");
    expect(erro.classList.contains("hidden")).toBe(false);
    expect(erro.textContent).toContain("motivo");

    const motivo = $("[data-desfazer-motivo]");
    motivo.value = "I";
    motivo.dispatchEvent(new Event("input", { bubbles: true }));
    expect(erro.classList.contains("hidden")).toBe(true);
  });

  test("quando cancela o desfazer entao fecha o motivo e continua configurado", () => {
    montar({ configurado: true });
    require("../js/execucao_item_configurado.js");

    btn().click();
    $("[data-desfazer-cancelar]").click();

    expect(form().classList.contains("hidden")).toBe(true);
    expect(btn().getAttribute("aria-pressed")).toBe("true");
    expect(btn().getAttribute("aria-expanded")).toBe("false");
  });

  test("quando o servidor recusa o desfazer entao mostra a mensagem e continua configurado", async () => {
    montar({ configurado: true });
    global.fetch = jest.fn().mockResolvedValue({
      ok: false,
      status: 400,
      json: async () => ({ ok: false, erro: "Chamado finalizado. Não é possível desfazer." }),
    });
    require("../js/execucao_item_configurado.js");

    btn().click();
    $("[data-desfazer-motivo]").value = "x";
    $("[data-desfazer-confirmar]").click();
    await flush();

    expect($("[data-desfazer-erro]").textContent).toContain("finalizado");
    expect(card().classList.contains("border-l-emerald-500")).toBe(true);
    expect(btn().getAttribute("aria-pressed")).toBe("true");
  });

  test("quando marca e depois desfaz no mesmo card entao o ciclo funciona sem recarregar", async () => {
    montar();
    global.fetch = jest.fn().mockResolvedValueOnce(OK_MARCAR).mockResolvedValueOnce(OK_DESFAZER);
    require("../js/execucao_item_configurado.js");

    btn().click();
    await flush();
    btn().click(); // agora é o Desfazer
    $("[data-desfazer-motivo]").value = "refazer";
    $("[data-desfazer-confirmar]").click();
    await flush();

    expect(global.fetch).toHaveBeenCalledTimes(2);
    expect(btn().getAttribute("aria-pressed")).toBe("false");
  });
});
