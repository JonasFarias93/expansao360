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
});
