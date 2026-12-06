# ADR-078 — Transições do Chamado centralizadas + log de eventos de status

- **Data:** 2026-12-05
- **Status:** Aceito
- **Substitui:** ADR-044 (recalcular status no Salvar), ADR-045 (status EM_CONFIGURACAO)
- **Relacionados:** ADR-009 (gate NF e fechamento), ADR-071 (gate de rede), ADR-077, Plano de Ação do fluxo (Fase 1)

## Contexto

A auditoria do fluxo (`claude/AUDITORIA_FLUXO_CHAMADO.md`) mostrou o status do Chamado sendo decidido em
vários lugares: `recalcular_status`, `pode_liberar_nf`, cinco views que faziam `chamado.status = ...` e
duas regras de finalização diferentes (`Chamado.finalizar()` × `validar_finalizacao`). Isso permitiu o B1
(o "Salvar" levava um Chamado sem itens a `AGUARDANDO_COLETA`) e B2 (finalizar sem gravar a data).
Não havia registro de quem mudou o status nem quando.

## Decisão

1. **Gates** em `chamados/services/gates.py`: `gate_abertura`, `gate_1`, `gate_2`, `gate_3`,
   `gate_4` (= `gate_finalizacao`) e `gate_cancelamento`. Cada um devolve `list[Pendencia]`
   (lista vazia = liberado), reaproveitando os dataclasses de `finalizacao.py`. Não mudam estado.
2. **Máquina de estados** em `chamados/services/transicoes.py`:
   - `TRANSICOES = {(origem, destino): gate}` é a lista fechada de transições.
   - `transicionar(chamado, destino, usuario, observacao=, campos=)`:
     trava a linha (`select_for_update`), lê a origem **do banco**, consulta o gate sobre o objeto em
     memória (dados digitados contam e são gravados junto via `campos`), grava status e datas
     (`finalizado_em`; `cancelado_em/por/motivo`) e cria o evento.
   - Erros: `TransicaoBloqueada(pendencias)`, `TransicaoInvalida`, `ChamadoEncerrado` (todos `ValidationError`).
   - `garantir_editavel(chamado)`: guard único para FINALIZADO/CANCELADO, usado por todas as views de escrita.
   - `finalizar_chamado` (validação estruturada + transição) e `avancar_no_salvar`.
3. **Log**: `ChamadoEventoStatus` (chamado, de, para, usuário, data, observação). Só inserção:
   `save()` de registro existente e `delete()` levantam erro; admin somente leitura.
4. **Regra única de finalização**: `validar_finalizacao` incorpora o que só `Chamado.finalizar()` exigia
   (≥ 1 item; IP em item configurável). `Chamado.finalizar()` vira adaptador do domínio.
5. **Salvar execução** (substitui ADR-044): `avancar_no_salvar` tenta, em ordem e cada uma pelo seu gate,
   ABERTO→EM_EXECUCAO, EM_EXECUCAO→AGUARDANDO_NF (se o contábil foi informado) e
   AGUARDANDO_NF→AGUARDANDO_COLETA (se a NF foi informada), parando no primeiro bloqueio.
   A NF digitada antes do Gate 2 é descartada com aviso.
   *Por quê:* a tela de execução só tem o "Salvar" para contábil e NF. Liberar NF/coleta como ações
   próprias (`chamado.liberar_nf`, `chamado.liberar_coleta`, RF-10) fica para a Fase 7 / tela da Fase 2.5.
6. **`EM_CONFIGURACAO` sai do enum** do Chamado (D5; substitui ADR-045). A migração `0010` move
   registros antigos para `EM_EXECUCAO` e grava o evento. `StatusConfiguracao` do item não muda.
7. **Capability continua na view**: `chamados/` não importa `iam/`.

### Transições

| Origem | Destino | Gate |
|---|---|---|
| EM_ABERTURA | ABERTO | `gate_abertura` (rede, ADR-071/075) |
| ABERTO | EM_EXECUCAO | `gate_1` (hoje sem pré-condição; Fase 2.1) |
| EM_EXECUCAO | AGUARDANDO_NF | `gate_2` (itens bipados/confirmados + contábil) |
| AGUARDANDO_NF | AGUARDANDO_COLETA | `gate_3` (contábil + NF) |
| AGUARDANDO_COLETA | FINALIZADO | `gate_finalizacao` (D1: confirmar coleta e finalizar são duas ações) |
| EM_EXECUCAO | FINALIZADO | só RETORNO |
| EM_ABERTURA … AGUARDANDO_COLETA | CANCELADO | `gate_cancelamento` (motivo) |

## Consequências

- Fora de `transicoes.py` nenhum código de produção atribui `Chamado.status` (só a criação em `EM_ABERTURA`).
- Toda transição tem evento: quem, quando, de → para (auditoria §13; base da timeline da Fase 3.6).
- O contábil não leva mais de ABERTO direto a AGUARDANDO_NF: passa por EM_EXECUCAO.
- Finalizar de um status que não seja AGUARDANDO_COLETA (ENVIO) devolve 400 com `TRANSICAO_INVALIDA`.
- Testes de modelo que finalizavam Chamado em `EM_ABERTURA` passaram a montar o cenário real.
- [CONFIRMAR] IP obrigatório para item configurável na finalização (vinha de `Chamado.finalizar()`).
