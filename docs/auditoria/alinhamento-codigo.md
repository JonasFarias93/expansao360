# Auditoria — Alinhamento do Código com a Arquitetura

Registro das verificações feitas sobre o `CHECKLIST_ALINHAMENTO_CODIGO.md`.

**Regra:** diagnóstico primeiro, correção somente depois da auditoria do item.

**Referências:** `ARCHITECTURE.md`, `contexto_base.md`, `DECISIONS/`.

---

## Item 2.1 — `execucao/services/chamado_status.py`

- **Data da auditoria:** 2026-12-04
- **Base:** branch `dev` @ `1dfd1dc`
- **Risco previsto:** baixo
- **Resultado:** ✅ código alinhado · ⚠️ documentação divergente (corrigida)

### Verificação

| Pergunta | Resultado |
|---|---|
| O arquivo ainda existe? | Não. Removido em `f9df92e` (2026-06-16). Era um re-export de 3 linhas de `chamados.services.chamado_status.recalcular_status`. |
| Algum arquivo importa por `execucao.services.chamado_status`? | Não. Busca incluiu imports absolutos/relativos, `mock.patch` e strings dinâmicas. |
| Onde `recalcular_status` é definido? | Apenas em `web/chamados/services/chamado_status.py:31`. Só importa `chamados.models`. |

### Referências encontradas

| Local | Referência | Situação |
|---|---|---|
| `web/execucao/views.py:21`, `:403` | import canônico + uso no Salvar | ✅ |
| `web/chamados/tests/test_services_recalcular_status.py:8` | import canônico + 13 usos | ✅ |
| `DECISIONS/execucao/ADR-044-...md:7` | citava caminho antigo | ⚠️ → corrigido |
| `DECISIONS/architecture/ADR-060-...md:15` | citava wrappers `execucao/services/*` | ⚠️ → nota + ADR-063 |

### Comparação com a arquitetura

| Princípio | Código | Avaliação |
|---|---|---|
| STATUS pertence a `chamados/` | service em `chamados/services/` | ✅ |
| `execucao/` consome `chamados/` | `execucao` → `chamados` | ✅ |
| `chamados/` não conhece `execucao/` | sem imports de `execucao` | ✅ |

### Correções aplicadas (somente documentação)

- **D1** — ADR-044: caminho atualizado para `chamados.services.chamado_status` + seção "Atualização".
- **D2** — ADR-060: nota de substituição parcial; criado **ADR-063 (Proposto)** registrando
  views operacionais e URLs em `execucao/`; índice `DECISIONS/README.md` atualizado.

Nenhuma alteração de código. Testes não afetados.

---

## Observações em aberto

### O-01 — Escrita de status em `execucao/`

- **Onde:** `web/execucao/views.py:403-406` (`ChamadoSalvarExecucaoView`)
- **O quê:** a view recebe o status calculado por `chamados/` e faz
  `chamado.status = novo_status; chamado.save(update_fields=["status"])`.
- **Princípio em tensão:** "`execucao/` registra, não decide".
  A regra é decidida em `chamados/`, mas a persistência acontece em `execucao/`.
- **Status:** [CONFIRMAR] — decisão do Jonas. Não corrigir até decisão.
- **Possível correção (se aceita):** service em `chamados/` que calcula **e** aplica o status;
  a view apenas chama. Exige ajuste nos testes de salvar.

### O-02 — Compat layer em `execucao/tests/_base.py`

- **Onde:** `web/execucao/tests/_base.py` reexporta `chamados.tests._base` (`import *`).
- **Consumidores:** testes de `cadastro/` importam `execucao.tests._base` (ex.: `test_views_loja_list_busca.py`),
  o que faz testes do Registry dependerem de `chamados/` e de uma camada de compatibilidade.
- **Encontrado em:** 2026-12-04, durante a Etapa 03 da edição de Equipamentos.
- **Status:** registrado, não corrigido. Candidato a item do checklist de alinhamento (remoção de compat layers).

---

## Próximo item

- **2.2** — `execucao/services/finalizacao.py`
