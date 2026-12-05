# ADR-063 — Views operacionais e URLs consolidadas em `execucao/`

- **Data:** 2026-12-04
- **Status:** Proposto
- **Substitui parcialmente:** ADR-060 (seção "Boundary final (contrato)" — Views e wrappers de compatibilidade)

## Decisão

1. As views do **trabalho operacional do técnico** pertencem a `execucao/`:
   - `ChamadoFilaView` (fila operacional)
   - `ChamadoExecucaoView` (tela de execução do chamado)
   - `ChamadoSalvarExecucaoView` (salvar progresso + recálculo de status)
   - além de `chamado_abrir` e `chamado_take_session` (já previstas no ADR-060)
2. As views de **preparação e workflow do Chamado** permanecem em `chamados/`
   (seleção/abertura, setup, histórico, evidências, NF/contábil, coleta, finalizar, cancelar).
3. `execucao/urls.py` é o **único arquivo físico de rotas** do fluxo operacional,
   montado em `config/urls.py` sob o namespace `execucao`. Ele importa views de
   `chamados.views`, `chamados.api_views` e `execucao.views`.
   `chamados/urls.py` e `redes/urls.py` (include morto) foram removidos.
4. A camada de wrappers de compatibilidade em `execucao/services/*` deixa de existir.
   Serviços de workflow do Chamado são importados diretamente de `chamados.services.*`.

## Contexto

O ADR-060 definiu que `execucao/` teria apenas `chamado_abrir` e `chamado_take_session`,
com fila, execução e salvar em `chamados/`.

O `ARCHITECTURE.md` reestruturado redefiniu a responsabilidade de `execucao/`:
controlar sessões **e apresentar a fila operacional**, chamando os gates/regras
definidos em `chamados/` sem nunca defini-los.

O checklist de alinhamento do código executou essa visão:

- Bloco 3 — `1808a1b` (3.1), `422cea3` (3.2), `2b8585a` (3.3)
- Bloco 4 / item 1.1 — `1dfd1dc` (separação de URLs e remoção de `redes/urls.py`)
- Itens 2.1 / 2.2 — `f9df92e`, `0e39248` (remoção dos re-exports órfãos)

Este ADR registra formalmente a mudança de boundary já aplicada no código.

## Consequências

### Positivas

- Código, `ARCHITECTURE.md` e ADRs voltam a descrever o mesmo boundary.
- Direção de dependência preservada: `execucao/` → `chamados/`; `chamados/` não conhece `execucao/`.
- Uma única fonte de rotas do fluxo operacional; sem includes duplicados ou mortos.

### Negativas / Trade-offs

- `execucao/urls.py` referencia views de dois apps — aceitável enquanto `chamados/`
  não tiver namespace de URL próprio.
- Permanece em aberto (ver `docs/auditoria/alinhamento-codigo.md`, observação O-01):
  `ChamadoSalvarExecucaoView` persiste `chamado.status` com o valor calculado por
  `chamados/`. Avaliar se a escrita deve migrar para um service de `chamados/`.

### Não altera

- `Meta.app_label = "execucao"` dos models em `chamados/models.py` e o plano de
  migração Postgres descritos no ADR-060 continuam válidos.
