# ADR-044 — Recalcular status automaticamente no Salvar (Execução)

**Data:** 2026-02-09  
**Status:** Substituído pelo ADR-078 (2026-12-05)

## Decisão
Implementar o service `chamados.services.chamado_status.recalcular_status(chamado)`
como regra central de promoção automática de status no gatilho **Salvar**
(fora do fluxo de Finalizar).

## Contexto
O progresso salvo (itens / contábil / NF) deve promover status sem intervenção manual,
permitindo continuidade por outro técnico e padronizando o fluxo operacional.

Sem uma função central, a promoção de status tende a ficar dispersa em views/forms,
aumentando risco de inconsistência.

## Consequências
- Promoções automáticas:
  - `ABERTO → EM_EXECUCAO` (primeiro salvar)
  - `contábil + pode_liberar_nf() → AGUARDANDO_NF`
  - `nf_saida_numero → AGUARDANDO_COLETA`
- Sem regressão de status neste PR.
- Função idempotente e coberta por testes unitários.
- Regras de promoção ficam centralizadas em um único ponto.

## Atualização — 2026-12-04

A decisão permanece válida; apenas a **localização** do service mudou.

- Originalmente implementado em `execucao/services/chamado_status.py`.
- Movido para `chamados/services/chamado_status.py` no split de domínio (ADR-058 / ADR-060),
  alinhado ao princípio "STATUS pertence ao domínio (`chamados/`)".
- O re-export de compatibilidade em `execucao/services/chamado_status.py` foi removido
  em `f9df92e` (checklist de alinhamento, item 2.1). Auditoria confirmou zero consumidores
  do caminho antigo.
- Consumidor atual: `execucao/views.py` (`ChamadoSalvarExecucaoView`), que **chama** o service
  definido em `chamados/`.