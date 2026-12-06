# Checklist — Alinhamento da Central de Histórico

Fase 0 do **Plano de Implantação — Central de Histórico**.
Cruza `REQUIREMENTS.md` (RF-09, RF-10, RF-11), `ARCHITECTURE.md` (§3.7) e o código real.

- **Data da auditoria:** 2026-12-06
- **Base:** branch `dev` @ `b359f48`
- **Baseline de testes:** 558 passed, 1 skipped (PostgreSQL 16, pytest na raiz)
- **Regra:** diagnóstico primeiro, correção somente depois do item auditado.

Classificação: **IMPLEMENTADO** · **PARCIAL** · **AUSENTE** · **DIVERGENTE**

---

## 0. Divergência documental resolvida

| Fonte | Diz | Código real |
|---|---|---|
| Instruções do Project ("Decisões Já Tomadas") | "Histórico da loja é um app futuro — ainda não existe" | ❌ desatualizado |
| `contexto_base.md` / checklist anterior (Bloco 5) | `historico/` "não existe" | ❌ desatualizado |
| `ARCHITECTURE.md` §3 e §3.7 (rev. 2026-12-05) | `historico/` "Existe (inicial)", projeção materializada por signal | ✅ confere |

**Conclusão:** `web/historico/` existe, está em `INSTALLED_APPS` e roteado em `config/urls.py`
(`/historico/`, namespace `historico`). O `ARCHITECTURE.md` está correto; as instruções do Project
e o `contexto_base.md` precisam de atualização. [CONFIRMAR] Jonas atualiza o texto do Project.

---

## 1. Inventário do app `historico/`

| Arquivo | Conteúdo |
|---|---|
| `models.py` | `HistoricoExecucao` (snapshot do Chamado finalizado/cancelado), `HistoricoAtivoTimeline` (evento por ativo) |
| `signals.py` | `post_save` de `Chamado` → `gerar_historico_execucao` quando FINALIZADO/CANCELADO |
| `services/projecao.py` | `gerar_historico_execucao`, `_gerar_timeline_ativos` |
| `services/snapshot_equipamento.py` | ADR-064 — refino retroativo de `equipamento_nome` (usado por migração) |
| `views.py` | 4 TemplateViews: busca, loja, ativo, detalhe de execução |
| `templates/historico/` | `busca.html`, `loja.html`, `ativo_timeline.html`, `detalhe_execucao.html` |
| `tests/` | 4 arquivos, **só serviços de projeção**; nenhuma view testada |

Há ainda uma segunda listagem chamada "Histórico de Chamados" em `execucao:historico`
(`chamados/views.py::HistoricoView`) — lista de Chamados ao vivo, sem relação com o app `historico/`.

---

## 2. Itens auditados

### H-01 — Permissão das páginas do Histórico
- **Requisito:** RF-10 §Histórico — requer `historico.visualizar`; negação → HTTP 403.
- **Arquivo/função:** `historico/views.py` — as 4 views (`required_capability`).
- **Comportamento encontrado:** todas exigem `execucao.chamado.visualizar`. `historico.visualizar`
  existe em `setup_capabilities` mas não é usada em lugar nenhum.
- **Teste existente:** nenhum.
- **Classificação:** **DIVERGENTE**
- **Ação:** trocar para `historico.visualizar`; testes de 403/200/login. → **corrigido nesta entrega**.

### H-02 — Somente leitura
- **Requisito:** RF-09 §Permissões; princípio "Histórico consulta, nunca escreve".
- **Arquivo/função:** `historico/views.py`.
- **Comportamento encontrado:** views são `TemplateView` (só GET). Escrita existe apenas no signal,
  nas próprias tabelas de projeção (permitido por ARCHITECTURE §3.7).
- **Teste existente:** nenhum.
- **Classificação:** **PARCIAL** (correto, sem teste)
- **Ação:** teste garantindo 405 em POST e nenhuma alteração. → **nesta entrega**.

### H-03 — Histórico da loja (lista de Chamados)
- **Requisito:** RF-09 §1 — todos os Chamados da Loja, tipo, status atual, criação, finalização, responsável.
- **Arquivo/função:** `HistoricoLojaView` → `HistoricoExecucao.filter(loja_codigo=…)`.
- **Comportamento encontrado:** lista **só** Chamados finalizados/cancelados (a projeção nasce no
  encerramento). Chamados em andamento não aparecem. Identificação da loja vem do snapshot.
- **Teste existente:** nenhum.
- **Classificação:** **PARCIAL**
- **Ação:** perfil da loja via serviço de leitura que combina a projeção (contexto histórico) com
  consulta ao vivo de `chamados/` (status atual). → **nesta entrega (Fase 3)**.

### H-04 — Responsável pela finalização
- **Requisito:** RF-09 §1, RF-08 ("data e responsável pela finalização são registrados").
- **Arquivo/função:** `Chamado.finalizar()`; `HistoricoExecucao.finalizado_por`; `signals.py`.
- **Comportamento encontrado:** `Chamado` **não tem** `finalizado_por`. O signal chama
  `gerar_historico_execucao(instance)` sem usuário → `finalizado_por` é sempre `None`.
- **Classificação:** **AUSENTE** (dívida já registrada)
- **Ação:** fora do escopo do Histórico — exige campo em `chamados/` (Registry de Operation).
  Proposta: `Chamado.finalizado_por` gravado em `finalizar(usuario)`. **Precisa de ADR.** [CONFIRMAR]

### H-05 — Linha do tempo de status
- **Requisito:** RF-09 §2 — cada transição de estado com data/hora e usuário.
- **Arquivo/função:** `chamados/models.py`, `chamados/services/chamado_status.py`.
- **Comportamento encontrado:** **não existe log de transição de status**. Há apenas timestamps
  pontuais: `criado_em`, `coleta_confirmada_em/_por`, `finalizado_em`, `cancelado_em/_por`,
  `EvidenciaChamado.criado_em`, `ExecutionSession.started_at/ended_at`.
  Liberação para execução e liberação de NF **não têm data registrada**.
- **Classificação:** **AUSENTE**
- **Ação:** a linha do tempo desta entrega usa só os eventos com data real (sem inventar datas).
  Log de transição (`ChamadoStatusLog` em `chamados/`) é pré-requisito da V3 (consulta por chamado).
  **Precisa de ADR.** [CONFIRMAR]

### H-06 — Execuções de técnicos
- **Requisito:** RF-09 §3 — técnico, início, fim, tipo de saída.
- **Arquivo/função:** `execucao/models.py` — `ExecutionSession` (`usuario`, `started_at`, `ended_at`,
  `ended_reason`), `ExecutionSessionLog` (troca de sessão).
- **Comportamento encontrado:** dados existem; nenhuma tela do Histórico os mostra.
- **Classificação:** **PARCIAL**
- **Ação:** sessões entram na linha do tempo da loja. → **nesta entrega**.

### H-07 — Evidências
- **Requisito:** RF-09 §4 — tipo, data de upload, usuário que anexou, obrigatoriedade.
- **Arquivo/função:** `EvidenciaChamado`; `HistoricoExecucao.evidencias_snapshot`.
- **Comportamento encontrado:** tipo e data existem. **Usuário que anexou não é registrado.**
- **Classificação:** **PARCIAL**
- **Ação:** evidências na linha do tempo (sem usuário). Campo `criado_por` → ADR futuro. [CONFIRMAR]

### H-08 — Timeline do ativo (`HistoricoAtivoTimeline`)
- **Requisito:** RF-11 — movimentação efetiva só após FINALIZADO; estado atual inferido.
- **Arquivo/função:** `services/projecao.py::_gerar_timeline_ativos`.
- **Comportamento encontrado:**
  1. Chamado de RETORNO **cancelado** gera evento `RETORNADO` (o `if` testa o tipo antes do status).
  2. Item de RETORNO com `status_retorno=NAO_RETORNADO` também gera `RETORNADO`.
- **Teste existente:** `test_services_projecao*.py` não cobrem esses casos.
- **Classificação:** **DIVERGENTE**
- **Ação:** corrigir na V2 (rastreabilidade por ativo). O perfil da loja **não usa** esta tabela para
  localização: calcula a partir dos itens de Chamados FINALIZADOS, respeitando `status_retorno`.

### H-09 — Preservação do projeto histórico
- **Requisito:** Plano 1.2; RF-01 ("alterações no Cadastro não afetam Chamados já criados").
- **Arquivo/função:** `Chamado.projeto` (FK viva); `HistoricoExecucao.projeto_nome` (snapshot).
- **Comportamento encontrado:** Chamado encerrado guarda o nome do projeto no snapshot.
  Chamado em andamento mostra o nome atual do cadastro. Risco: `update_or_create` reescreve o
  snapshot se um Chamado encerrado for salvo de novo (não deveria acontecer — FINALIZADO é imutável).
- **Classificação:** **PARCIAL** (suficiente para V1)
- **Ação:** perfil da loja usa o snapshot quando existe. Teste de "renomear projeto não altera o
  passado". → **nesta entrega**.

### H-10 — Acoplamento do signal
- **Requisito:** ARCHITECTURE §1 ("nenhum app conhece quem o consome").
- **Arquivo/função:** `historico/signals.py`.
- **Comportamento encontrado:** se `gerar_historico_execucao` falhar, `Chamado.save()` falha.
- **Classificação:** **DIVERGENTE** (dívida já registrada)
- **Ação:** fora desta entrega; manter registrado.

### H-11 — Escopo de lojas por usuário
- **Requisito:** RF-09 §Permissões ("usuários veem apenas Lojas permitidas"); RF-10 (escopo futuro).
- **Comportamento encontrado:** não há modelo de escopo em `iam/`.
- **Classificação:** **AUSENTE** (previsto como futuro em RF-10)
- **Ação:** nenhuma agora; serviços recebem a loja já autorizada para facilitar o escopo depois.

### H-12 — Busca
- **Requisito:** Plano Fase 7 / RF-14 (proposto).
- **Arquivo/função:** `HistoricoBuscaView`.
- **Comportamento encontrado:** busca só em projeções (protocolo, nome da loja, projeto) e ativo
  (`icontains`). Não encontra lojas sem Chamado encerrado, não busca por série nem NF.
- **Classificação:** **PARCIAL**
- **Ação:** nesta entrega, só um atalho para o perfil da loja (lista lojas do cadastro).
  Busca global completa → V5.

### H-13 — Auditoria de ações
- **Requisito:** RF-10 §Auditoria; Plano Fase 6.
- **Comportamento encontrado:** só `ExecutionSessionLog` (troca de sessão) e `ItemConfiguracaoLog`.
  Não há trilha geral de ações nem de acessos negados.
- **Classificação:** **AUSENTE**
- **Ação:** V4. **Precisa de ADR.**

---

## 3. Resumo

| Classificação | Itens |
|---|---|
| IMPLEMENTADO | — |
| PARCIAL | H-02, H-03, H-06, H-07, H-09, H-12 |
| AUSENTE | H-04, H-05, H-11, H-13 |
| DIVERGENTE | H-01, H-08, H-10 |

## 4. O que a V1 (Fundação + Perfil da loja) resolve

H-01 (corrigido) · H-02 (testado) · H-03 · H-06 · H-07 (parcial) · H-09 · H-12 (atalho).

## 5. Decisões (Jonas, 2026-12-06)

| Item | Decisão | Situação |
|---|---|---|
| H-01 | Usuários atuais já têm `historico.visualizar` | ✅ corrigido (`7787151`) |
| H-08 | Corrigir sem ADR | ✅ corrigido (`e11669a`); rodar `manage.py corrigir_timeline_ativos --aplicar` em produção |
| H-04, H-05, H-07 | `Chamado.finalizado_por`, `ChamadoStatusLog`, `EvidenciaChamado.criado_por` | ✅ ADR-078 implementado |
| H-14 | **Bug achado no ADR-078:** a tela de finalização não gravava `finalizado_em` | ✅ corrigido; legado: `manage.py preencher_finalizacao_legada --aplicar` |
| H-09 | Projeção reescrevia loja/projeto ao salvar de novo | ✅ contexto do cadastro congelado no primeiro encerramento |
| H-13 | Trilha de auditoria; **acessos negados são registrados**; página exige `historico.visualizar` | ✅ ADR-079 implementado (V4) |
| — | Trabalho sempre na branch `dev` | regra de processo |
| V2 | Rastreabilidade por ativo: busca por código/série, localização, trânsito, ciclos, lojas, documentos, inconsistências | ✅ entregue |
| V5 | Visão geral (indicadores, acesso rápido, encerramentos e pesquisas recentes) e busca global agrupada | ✅ entregue |
| V3 | Consulta por Chamado (qualquer status) e por NF; Declaração de Conteúdo; vínculo ENVIO↔RETORNO | ✅ entregue |

## 6. Critérios de conclusão do plano (§8)

| Critério | Situação |
|---|---|
| Uma única área Histórico com seis páginas internas | ✅ visão geral, chamados, loja, ativo, NF, auditoria — uma entrada na barra lateral, mesma navegação em todas; a antiga "Histórico de Chamados" foi incorporada (redirect 301) |
| Perfil consolidado de cada loja | ✅ V1 |
| Histórico completo e cronológico dos chamados | ✅ V1/V3 + trilha de status (ADR-078) para chamados novos |
| Rastreabilidade por ID e número de série | ✅ V2 |
| Localização efetiva dos ativos corretamente inferida | ✅ V2 (só FINALIZADO move) |
| Pesquisa por número de NF | ✅ V3 |
| Consulta detalhada por chamado | ✅ V3 |
| Auditoria de ações dos usuários | ✅ V4 (ADR-079) |
| Busca global integrada | ✅ V5 |
| Vínculos entre loja, projeto, ativo, NF e chamado | ✅ navegação cruzada entre as seis páginas |
| Permissões aplicadas no backend | ✅ `historico.visualizar` em todas as páginas, testado (403) |
| Consultas exclusivamente de leitura | ✅ testes de 405 e de "nenhuma escrita" nos serviços |
| Testes automatizados e homologação aprovados | ⏳ testes ✅; **homologação com dados reais pendente** (Jonas) |

Pendências registradas: escopo de lojas por usuário (RF-10, futuro);
signal do histórico acoplado ao `Chamado.save()` (H-10); `ended_reason="FINALIZE"` fora das choices.
