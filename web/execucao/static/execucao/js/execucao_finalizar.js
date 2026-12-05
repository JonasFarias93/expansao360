/**
 * Usado em:
 * - web/chamados/templates/execucao/chamado_execucao.html (card operacional)
 *
 * Responsabilidade:
 * - "Finalizar chamado" via AJAX. Em caso de recusa mostra o motivo real:
 *   sessão encerrada (SEM_SESSAO), falta de permissão ou pendências (fiscais, coleta, itens).
 * - Mensagens do servidor entram como texto (nunca como HTML).
 *
 * Pré-requisitos DOM:
 * - #btn-finalizar-chamado[data-url]
 * - #finalizar-feedback
 */

(function () {
  const btn = document.getElementById("btn-finalizar-chamado");
  if (!btn) return;

  const feedback = document.getElementById("finalizar-feedback");
  const url = btn.dataset.url;
  const ROTULO = "Finalizar chamado";

  function getCookie(name) {
    const value = `; ${document.cookie}`;
    const parts = value.split(`; ${name}=`);
    if (parts.length === 2) return parts.pop().split(";").shift() || null;
    return null;
  }

  function mostrar(titulo, linhas) {
    if (!feedback) return;
    const forte = document.createElement("strong");
    forte.textContent = titulo;
    const nos = [forte];
    if (linhas && linhas.length) {
      const ul = document.createElement("ul");
      ul.className = "list-disc pl-5 mt-2";
      for (const texto of linhas) {
        const li = document.createElement("li");
        li.textContent = texto;
        ul.appendChild(li);
      }
      nos.push(ul);
    }
    feedback.replaceChildren(...nos);
    feedback.classList.remove("hidden");
  }

  function limpar() {
    if (!feedback) return;
    feedback.replaceChildren();
    feedback.classList.add("hidden");
  }

  function liberar() {
    btn.disabled = false;
    btn.removeAttribute("aria-busy");
    btn.textContent = ROTULO;
  }

  btn.addEventListener("click", async () => {
    if (btn.disabled) return; // evita envio duplo
    btn.disabled = true;
    btn.setAttribute("aria-busy", "true");
    btn.textContent = "Finalizando…";
    limpar();

    try {
      const resp = await fetch(url, {
        method: "POST",
        headers: {
          "X-CSRFToken": getCookie("csrftoken"),
          "X-Requested-With": "XMLHttpRequest",
        },
      });

      let data = null;
      try {
        data = await resp.json();
      } catch (_) {
        data = null;
      }

      if (resp.ok && data && data.ok !== false) {
        window.location.reload(); // sucesso → tela somente leitura
        return;
      }

      if (resp.status === 403 && data && data.error === "SEM_SESSAO") {
        mostrar(
          "A sessão deste chamado foi encerrada.",
          ['Clique em "Abrir para continuar" (ou abra o chamado de novo) e finalize em seguida.'],
        );
      } else if (resp.status === 403) {
        mostrar("Você não tem permissão para finalizar este chamado.");
      } else if (data && data.pendencias) {
        const p = data.pendencias;
        const linhas = [
          ...(p.fiscais || []).map((x) => `Fiscal: ${x.message}`),
          ...(p.coleta || []).map((x) => `Coleta: ${x.message}`),
          ...(p.itens || []).map((x) => `${x.equipamento || "Item"} (item ${x.item_id}): ${x.message}`),
        ];
        mostrar("Pendências para finalizar:", linhas);
      } else {
        mostrar("Erro inesperado ao finalizar. Tente novamente.");
      }
      liberar();
    } catch (err) {
      mostrar("Erro de conexão ao finalizar. Tente novamente.");
      liberar();
    }
  });
})();
