/**
 * @jest-environment jsdom
 *
 * Marcar como configurado (AJAX): depois do OK do servidor, o rodapé vira o badge verde
 * "Configurado", o metadado mostra "Configurado por <usuário> às HH:MM" e a faixa
 * lateral do card passa de âmbar (pendente) para verde.
 */

async function flush() {
  for (let i = 0; i < 6; i += 1) await Promise.resolve();
}

describe("Marcar como configurado — visual do card", () => {
  beforeEach(() => {
    jest.resetModules();
    document.body.innerHTML = `
      <article data-item-root="1" data-item-id="7" class="border-l-4 border-l-amber-400">
        <footer>
          <button type="button" class="js-configurar-item btn btn-secondary" data-url="/cfg/7" data-item-id="7">
            ✓ Marcar como configurado
          </button>
          <span class="js-configurado-meta" data-item-id="7">Aguardando validação técnica</span>
          <span class="js-configurar-erro hidden" data-item-id="7"></span>
          <button type="button" class="hidden" data-desfazer-btn="7">Desfazer</button>
          <div class="hidden" data-desfazer-form="7">
            <input data-desfazer-motivo="7" />
            <button type="button" data-desfazer-cancelar="7">Cancelar</button>
            <button type="button" data-desfazer-confirmar="7" data-url="/desfazer/7">Confirmar</button>
            <p class="hidden" data-desfazer-erro="7"></p>
          </div>
        </footer>
      </article>
    `;
    document.cookie = "csrftoken=T";
  });

  afterEach(() => jest.resetAllMocks());

  test("quando o servidor confirma entao mostra badge, autoria e faixa verde", async () => {
    global.fetch = jest.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({
        ok: true,
        configurado_por: "<b>jonas</b>",
        configurado_em: "2026-12-05T16:24:00",
      }),
    });
    require("../js/execucao_item_configurado.js");

    const btn = document.querySelector(".js-configurar-item");
    btn.click();
    await flush();

    expect(btn.textContent.trim()).toBe("✓ Configurado");
    expect(btn.classList.contains("status-configurado")).toBe(true);
    expect(btn.classList.contains("btn")).toBe(false);
    expect(btn.disabled).toBe(true);

    const meta = document.querySelector(".js-configurado-meta");
    expect(meta.textContent).toBe("Configurado por <b>jonas</b> às 16:24");
    expect(meta.querySelector("b")).toBeNull(); // usuário como texto, nunca HTML

    const card = document.querySelector("[data-item-root]");
    expect(card.classList.contains("border-l-emerald-500")).toBe(true);
    expect(card.classList.contains("border-l-amber-400")).toBe(false);
    // ADR-077: depois de marcar, o Desfazer aparece
    expect(document.querySelector("[data-desfazer-btn]").classList.contains("hidden")).toBe(false);
  });

  test("quando o servidor recusa entao o card continua pendente", async () => {
    global.fetch = jest.fn().mockResolvedValue({
      ok: false,
      status: 403,
      json: async () => ({ ok: false, error: "SESSAO_INATIVA" }),
    });
    require("../js/execucao_item_configurado.js");

    document.querySelector(".js-configurar-item").click();
    await flush();

    const card = document.querySelector("[data-item-root]");
    expect(card.classList.contains("border-l-amber-400")).toBe(true);
    expect(document.querySelector(".js-configurar-erro").textContent).toContain("Sessão inativa");
  });

  test("desfazer: pede motivo no card, envia e volta o card para pendente", async () => {
    global.fetch = jest
      .fn()
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => ({ ok: true, configurado_por: "jonas", configurado_em: "2026-12-05T16:24:00" }),
      })
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => ({ ok: true, item_id: 7, status: "AGUARDANDO" }),
      });
    require("../js/execucao_item_configurado.js");

    document.querySelector(".js-configurar-item").click();
    await flush();

    document.querySelector("[data-desfazer-btn]").click();
    const form = document.querySelector("[data-desfazer-form]");
    expect(form.classList.contains("hidden")).toBe(false);

    document.querySelector("[data-desfazer-motivo]").value = "IP trocado";
    document.querySelector("[data-desfazer-confirmar]").click();
    await flush();

    const [url, opts] = global.fetch.mock.calls[1];
    expect(url).toBe("/desfazer/7");
    expect(opts.body.get("motivo")).toBe("IP trocado");

    const btn = document.querySelector(".js-configurar-item");
    expect(btn.textContent.trim()).toBe("✓ Marcar como configurado");
    expect(btn.disabled).toBe(false);
    expect(btn.classList.contains("status-configurado")).toBe(false);
    expect(document.querySelector(".js-configurado-meta").textContent).toBe(
      "Aguardando validação técnica",
    );
    const card = document.querySelector("[data-item-root]");
    expect(card.classList.contains("border-l-amber-400")).toBe(true);
    expect(card.classList.contains("border-l-emerald-500")).toBe(false);
    expect(form.classList.contains("hidden")).toBe(true);
    expect(document.querySelector("[data-desfazer-btn]").classList.contains("hidden")).toBe(true);
  });

  test("desfazer sem motivo: nao envia e mostra o aviso no card", async () => {
    global.fetch = jest.fn();
    require("../js/execucao_item_configurado.js");
    document.querySelector("[data-desfazer-btn]").classList.remove("hidden");

    document.querySelector("[data-desfazer-btn]").click();
    document.querySelector("[data-desfazer-confirmar]").click();
    await flush();

    expect(global.fetch).not.toHaveBeenCalled();
    const erro = document.querySelector("[data-desfazer-erro]");
    expect(erro.classList.contains("hidden")).toBe(false);
    expect(erro.textContent).toContain("motivo");

    const motivo = document.querySelector("[data-desfazer-motivo]");
    motivo.value = "I";
    motivo.dispatchEvent(new Event("input", { bubbles: true }));
    expect(erro.classList.contains("hidden")).toBe(true);
  });

  test("desfazer recusado pelo servidor: mostra a mensagem e o card continua configurado", async () => {
    global.fetch = jest
      .fn()
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => ({ ok: true, configurado_por: "jonas", configurado_em: "2026-12-05T16:24:00" }),
      })
      .mockResolvedValueOnce({
        ok: false,
        status: 400,
        json: async () => ({ ok: false, erro: "Chamado finalizado. Não é possível desfazer." }),
      });
    require("../js/execucao_item_configurado.js");

    document.querySelector(".js-configurar-item").click();
    await flush();
    document.querySelector("[data-desfazer-btn]").click();
    document.querySelector("[data-desfazer-motivo]").value = "x";
    document.querySelector("[data-desfazer-confirmar]").click();
    await flush();

    expect(document.querySelector("[data-desfazer-erro]").textContent).toContain("finalizado");
    expect(document.querySelector("[data-item-root]").classList.contains("border-l-emerald-500")).toBe(true);
  });
});
