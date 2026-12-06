# Contrato de Dados — Central de Histórico

Fase 1 do **Plano de Implantação — Central de Histórico**.
Define de onde vem cada informação mostrada no Histórico e o formato comum dos eventos.

> Histórico consulta, consolida e apresenta. Nunca cria, altera ou corrige registros operacionais.

Diagnóstico de origem: `docs/auditoria/CHECKLIST_ALINHAMENTO_HISTORICO.md`.

---

## 1. Fontes

| Informação | Fonte | Observação |
|---|---|---|
| Identificação da loja | `cadastro.Loja` | Dado atual do Registry (código, hist, nome, endereço) |
| Chamados da loja | `chamados.Chamado` | Consulta ao vivo — inclui em andamento |
| Projeto/subprojeto de Chamado encerrado | `historico.HistoricoExecucao.projeto_*` | Snapshot do encerramento — preserva o passado |
| Projeto/subprojeto de Chamado em andamento | `chamados.Chamado.projeto` (FK) | Contexto atual |
| Itens e ativos | `chamados.InstalacaoItem` | `ativo`, `numero_serie`, `status_retorno` |
| Sessões dos técnicos | `execucao.ExecutionSession`, `execucao.ExecutionSessionLog` | |
| Evidências | `chamados.EvidenciaChamado` | `criado_por` desde o ADR-078 |
| Transições de status | `chamados.ChamadoStatusLog` | Desde o ADR-078; Chamados anteriores não têm |
| NF | `Chamado.nf_saida_numero`, `Chamado.contabilidade_numero` | Sem data própria |
| Coleta | `Chamado.coleta_confirmada_em/_por` | |
| Finalização | `Chamado.finalizado_em`, `Chamado.finalizado_por` | Responsável desde o ADR-078 |
| Cancelamento | `Chamado.cancelado_em/_por/motivo_cancelamento` | |
| Timeline do ativo (projeção) | `historico.HistoricoAtivoTimeline` | Não usada para localização até corrigir H-08 |

Regra de dependência: `historico/` importa de `cadastro/`, `chamados/` e `execucao/`. Nenhum deles
importa de `historico/` (exceto o signal já registrado como dívida, H-10).

---

## 2. Contrato do evento histórico

`historico.services.eventos.EventoHistorico` (dataclass imutável):

| Campo | Tipo | Obrigatório |
|---|---|---|
| `id` | `str` — `"<tipo>:<origem>:<pk>"`, estável entre consultas | sim |
| `tipo` | `TipoEvento` | sim |
| `ocorrido_em` | `datetime` | sim |
| `titulo` | `str` | sim |
| `descricao` | `str` | não |
| `chamado_id` / `protocolo` | `int` / `str` | quando aplicável |
| `loja_codigo` | `str` | quando aplicável |
| `ativo` | `str` | quando aplicável |
| `usuario` | `str` (nome exibível) | quando registrado |

Tipos disponíveis na V1 (só eventos com data real registrada):

| Tipo | Origem | Data |
|---|---|---|
| `CHAMADO_ABERTO` | `Chamado` (+ autor no `ChamadoStatusLog` inicial) | `criado_em` |
| `STATUS_ALTERADO` | `ChamadoStatusLog` (exceto abertura, finalização e cancelamento) | `ocorrido_em` |
| `EXECUCAO_INICIADA` | `ExecutionSession` | `started_at` |
| `EXECUCAO_ENCERRADA` | `ExecutionSession` | `ended_at` (+ `ended_reason`) |
| `SESSAO_TRANSFERIDA` | `ExecutionSessionLog` | `created_at` |
| `EVIDENCIA_ANEXADA` | `EvidenciaChamado` | `criado_em` |
| `COLETA_CONFIRMADA` | `Chamado` | `coleta_confirmada_em` |
| `CHAMADO_FINALIZADO` | `Chamado` (ENVIO) | `finalizado_em` |
| `RETORNO_FINALIZADO` | `Chamado` (RETORNO) | `finalizado_em` |
| `CHAMADO_CANCELADO` | `Chamado` | `cancelado_em` |

Liberação para execução e liberação de NF vêm do `ChamadoStatusLog` (ADR-078) e só existem para
transições feitas depois da implantação. O Histórico **não inventa** datas para Chamados anteriores.

Ordenação: `ocorrido_em` DESC; empate resolvido pelo `id`.

---

## 3. Localização efetiva do ativo

Implementação única: `historico/services/ativos.py` (usada pelo perfil da loja e pelo rastreio do ativo).

Identidade do ativo: código sem espaços nas pontas e em maiúsculas (`Upper(Trim(ativo))`) — a mesma
chave que o domínio usa no ADR-076. `" atv-1"` e `"ATV-1"` são o mesmo ativo.

Regra (RF-11): só Chamado **FINALIZADO** move o ativo.

Movimentação efetiva de um ativo = item com `ativo` preenchido em Chamado FINALIZADO:

- ENVIO → ativo passa a estar **na loja do Chamado**
- RETORNO com `status_retorno=RETORNADO` → ativo volta para a **Matriz**
- RETORNO com `status_retorno=NAO_RETORNADO` → **não move** (continua na loja)

Localização atual = última movimentação efetiva por `finalizado_em` (empate: maior `chamado_id`),
considerando **todas** as lojas.

Em trânsito = item com `ativo` em Chamado não FINALIZADO e não CANCELADO.

---

## 4. Preservação do contexto de projeto

- Chamado encerrado com `HistoricoExecucao` → projeto/subprojeto do snapshot.
- Demais → FK atual (`Chamado.projeto`).
- Chamado sem projeto (`is_avulso`) → "Avulso".
- Agrupamento por projeto usa o **código** do projeto (estável); o nome exibido é o mais recente
  entre os Chamados do grupo.

## 5. Atendimento

"Atendimento" = Chamado **FINALIZADO** da loja.
Período de atendimento = primeiro e último `finalizado_em`.

## 6. Rastreio do ativo (V2)

`historico/services/rastreio_ativo.py` — `montar_rastreio_ativo(codigo)` e `buscar_ativos(termo)`.

| Informação | Regra |
|---|---|
| Localização efetiva | Última movimentação efetiva (§3); sem nenhuma → Matriz, "sem movimentação efetiva" |
| Em trânsito | Participações em Chamado não FINALIZADO e não CANCELADO |
| Ciclo | ENVIO efetivo para uma loja, fechado pelo RETORNO com item RETORNADO |
| Inconsistências (só apontadas) | novo ENVIO sem RETORNO do ciclo anterior; RETORNO sem ENVIO; ativo em mais de um Chamado em andamento; mais de um nº de série |
| Documentos | Evidências do Chamado de cada participação |
| Busca | Código (contém, normalizado) ou nº de série (contém); um resultado por ativo |

A página do ativo não usa mais `HistoricoAtivoTimeline` (projeção); consulta os itens de Chamado ao vivo,
como o perfil da loja. A tabela continua sendo gerada e corrigida pelos comandos já existentes.

## 7. Consulta por Chamado e por NF (V3)

`historico/services/consulta_chamado.py`; linha do tempo comum em `historico/services/linha_do_tempo.py`.

| Informação | Fonte / regra |
|---|---|
| Página do Chamado | `/historico/chamados/<id>/` — qualquer status (antes só encerrados, via projeção) |
| Projeto/subprojeto/kit | Snapshot do encerramento quando existe; senão o cadastro atual |
| Documento fiscal (RF-07) | NF prevalece (número ou PDF de NF); sem NF e com Carta de Conteúdo → DEC; senão Pendente |
| Datas fiscais | Contábil informado = transição para AGUARDANDO_NF; NF informada = transição para AGUARDANDO_COLETA (ADR-078) |
| Sessões | `ExecutionSession` — técnico, início, fim, duração, motivo de saída |
| Relacionados | `chamado_origem` (RETORNO → ENVIO) e `retornos` (ENVIO → RETORNOs) |
| NF | `/historico/nf/<número>/` — número normalizado como no domínio (sem espaços, só dígitos); único por Chamado |
| Busca | NF de saída (contém) ou chamado contábil (contém) |

## 8. Visão geral e busca global (V5)

`historico/services/busca_global.py` e `historico/services/visao_geral.py`; página `/historico/`.

| Item | Regra |
|---|---|
| Tipos de busca | Tudo, Loja (código, hist, nome), Ativo (código), Nº de série, Nota fiscal (NF ou contábil), Chamado (protocolo, ticket externo, id) |
| Resultado | Agrupado por categoria, até 10 por grupo; correspondência exata marcada; o mesmo ativo não se repete entre "Ativo" e "Nº de série" |
| Permissão | `historico.visualizar` (toda a Central). Escopo de lojas por usuário: não existe ainda (RF-10) |
| Pesquisas recentes | Sessão do usuário (8 últimas, sem repetição) — sem entidade nova |
| Indicadores | Chamados (finalizados / em andamento), lojas atendidas, ativos rastreados, NFs registradas, ações e negações na auditoria nos últimos 7 dias |
| Links antigos | `?loja=`, `?ativo=`, `?nf=` continuam funcionando |

Indicadores de *uso do próprio Histórico* (quem consultou o quê) não existem: a auditoria registra
escritas e negações, não leituras (ADR-079).
