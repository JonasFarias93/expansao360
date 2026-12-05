# Edição de Equipamentos no Cadastro

Melhoria funcional do EXPANSÃO360 (RF-01 — Cadastro Mestre).

**Fluxo obrigatório:** Verificar → Documentar → Testar → Aplicar → Validar.

**Base:** branch `dev` @ `6ab8e86` · suíte de referência: **200 passed, 1 skipped** (SQLite, 2026-12-04).

**Decisões:** [ADR-064](../../DECISIONS/domain/ADR-064-snapshot-equipamento-no-instalacaoitem.md) ·
[ADR-065](../../DECISIONS/domain/ADR-065-categoria-equipamento-protegida-com-vinculos.md)

---

## Objetivo

Permitir editar Equipamentos sem comprometer vínculos, a integridade dos dados
e os snapshots dos Chamados existentes.

---

## ETAPA 01 — Verificação ✅

Verificação inicial feita na `main`; refeita na `dev` em 2026-12-04.

| Componente | Situação | Local |
|---|---|---|
| Model `Equipamento` | Existe. `clean()` já garante código imutável | `web/cadastro/models.py:66` |
| `EquipamentoForm` | Existe (`nome`, `categoria`, `tem_ativo`, `configuravel`) | `web/cadastro/forms.py:159` |
| `EquipamentoUpdateView` | Existe, exige `cadastro.editar` | `web/cadastro/views.py:269` |
| Rota `registry:equipamento_update` | Existe — `/cadastro/equipamentos/<pk>/editar/` | `web/cadastro/urls.py:74` |
| Template `equipamentos_form.html` | **Não existe** — a rota hoje retorna **500** (`TemplateDoesNotExist`) | — |
| Botão Editar na listagem | Não existe | `equipamentos_list.html` |
| Testes da edição | Não existem | — |

### Lacunas de integridade encontradas na verificação

- **I-01 — Snapshot incompleto.** `InstalacaoItem` lia `nome` e `configuravel` ao vivo via FK.
  Editar o Equipamento alteraria gates, templates e histórico de Chamados existentes. → **ADR-064**
- **I-02 — Categoria sem proteção.** Nada impedia trocar a categoria de um Equipamento usado em
  `ItemKit`/`InstalacaoItem`, deixando Kits com Tipos de outra categoria. → **ADR-065**
- **Menor —** `equipamentos_create.html` referencia `form.codigo`, campo inexistente no form (renderiza vazio).
  Não replicar no template de edição.

---

## ETAPA 02 — Documentação ✅

- [x] **D01** — Lacuna registrada no RF-01 (`REQUIREMENTS.md`) e nesta página.
- [x] **D02** — Comportamento esperado (abaixo).
- [x] **D03** — Regras de integridade (abaixo).
- [x] **D04** — Critérios de aceitação (abaixo).
- [x] **D05** — ADR-064 e ADR-065 (status **Proposto**).

### D02 — Comportamento esperado

1. Cada linha da listagem de Equipamentos exibe a ação **Editar** somente para quem tem `cadastro.editar`.
   Para quem tem apenas `cadastro.visualizar`, o botão fica **oculto** (o backend continua retornando 403).
2. A tela de edição abre com os dados atuais; o código `EQP-xxxxxx` aparece **somente leitura**.
3. Campos editáveis: Nome, Categoria, Tem ativo, Configurável.
4. Salvar com sucesso → volta para a listagem com "Equipamento atualizado com sucesso."
5. Dados inválidos → permanece no formulário com os erros por campo.
6. Troca de categoria em Equipamento com vínculos → bloqueada, com erro no campo Categoria explicando o motivo.
7. Usuário sem `cadastro.editar` → HTTP 403.

### D03 — Regras de integridade

| # | Regra | Onde é garantida |
|---|---|---|
| R1 | Código `EQP-xxxxxx` imutável | `Equipamento.clean()` (já existe) + campo fora do form |
| R2 | Categoria imutável se houver `ItemKit` ou `InstalacaoItem` | `Equipamento.clean()` e `Equipamento.save()` — ADR-065 |
| R3 | Equipamento vinculado não pode ser excluído | FKs `PROTECT` (já existe) |
| R4 | Edição não altera Chamados existentes | snapshot `equipamento_nome` / `equipamento_configuravel` — ADR-064 |
| R5 | Edição exige `cadastro.editar` | `CapabilityRequiredMixin` (já existe) |

### D04 — Critérios de aceitação

- [ ] Cada equipamento possui ação Editar (visível só com `cadastro.editar`).
- [ ] Formulário abre preenchido com os dados atuais; código visível e não editável.
- [ ] Alterações de nome, Tem ativo e Configurável são persistidas.
- [ ] Código interno permanece imutável.
- [ ] Troca de categoria com vínculos é bloqueada no domínio (form, save e operações internas).
- [ ] Chamados existentes mantêm nome e configuração originais após a edição (execução, setup, gates e histórico).
- [ ] Itens migrados ficam marcados com `snapshot_aproximado = True`.
- [ ] Usuários sem autorização recebem 403.
- [ ] Suíte completa passa (base: 200 passed, 1 skipped + novos testes).
- [ ] Documentação atualizada e ADRs revisadas.

---

## ETAPA 03 — Testes (TDD) — ✅ concluída (vermelho)

**Bloco A — Snapshot (ADR-064)** — ✅ escrito (vermelho), 22 testes, 2026-12-04

Os testes ficam marcados com `xfail(strict=True)`: a suíte da `dev` segue verde e, quando a implementação
fizer um teste passar, o `strict` transforma o XPASS em falha — obrigando a remover o marcador na Etapa 04.
Motivo de cada falha conferido com `--runxfail`: campos inexistentes ou leitura ao vivo da FK (nenhum erro de teste).

| ID | Teste | Arquivo |
|---|---|---|
| T-A1 | Itens do kit gravam nome/configuravel; `snapshot_aproximado=False` | `chamados/tests/test_models_instalacao_item_snapshot_equipamento.py` |
| T-A2 | Setup avulso grava o snapshot | `chamados/tests/test_views_chamado_snapshot_equipamento.py` |
| T-A3 | Snapshot informado explicitamente é respeitado | `chamados/tests/test_models_instalacao_item_snapshot_equipamento.py` |
| T-A4 | Renomear/desmarcar Configurável não altera itens; re-save não recaptura; `__str__` | `chamados/tests/test_models_instalacao_item_snapshot_equipamento.py` |
| T-A5 | Setup (GET e salvar) usa `equipamento_configuravel` | `chamados/tests/test_views_chamado_snapshot_equipamento.py` |
| T-A6 | Mensagens de finalização e de setup usam `equipamento_nome` | ambos os arquivos acima |
| T-A7 | `itens_snapshot` e `HistoricoAtivoTimeline` usam o snapshot | `historico/tests/test_services_projecao_snapshot_equipamento.py` |
| T-A8 | Telas de setup e execução exibem o nome do snapshot | `chamados/tests/test_views_chamado_snapshot_equipamento.py` |
| T-A9 | Service de preenchimento retroativo: valores atuais, marca aproximado, idempotente | `chamados/tests/test_services_snapshot_equipamento_preenchimento.py` |
| T-A9 | Service de refinamento do nome via `itens_snapshot` | `historico/tests/test_services_snapshot_equipamento_refinamento.py` |

Contrato fixado pelos testes (nomenclatura: `docs/testing/auditoria-teste.md` + ADR-006):
- A lógica do preenchimento fica em **services** (camada testável); as migrações só chamam o service
  passando os models históricos (`apps.get_model`). Os services não importam models diretamente.
- `chamados/services/snapshot_equipamento.py` → `preencher_snapshot_equipamento(instalacao_item_model) -> int`;
  alvo: itens com `equipamento_nome == ""`. Chamado por `chamados/migrations/0004_add_snapshot_equipamento_instalacaoitem.py`.
- `historico/services/snapshot_equipamento.py` → `refinar_nome_snapshot_equipamento(instalacao_item_model, historico_execucao_model) -> int`;
  alvo: itens `snapshot_aproximado=True` com `HistoricoExecucao`; match por `id` do item.
  Chamado por `historico/migrations/0002_refine_snapshot_equipamento_nome.py`.
- Nomes de migração seguem o padrão existente (verbo do framework em inglês + termos do domínio):
  `0002_add_status_cancelado`, `0003_add_is_avulso_optional_projeto_kit`.

Suíte após o Bloco A: **200 passed, 1 skipped, 23 xfailed**.

**Bloco B — Categoria protegida (ADR-065)** — ✅ escrito

| ID | Teste | Situação hoje | Arquivo |
|---|---|---|---|
| T-B1 | Sem vínculos: troca de categoria permitida | passa (guarda) | `cadastro/tests/test_models_equipamento_categoria_protegida.py` |
| T-B2 | Com `ItemKit`: `full_clean()` erro em `categoria` | xfail | idem |
| T-B3 | Com `InstalacaoItem`: `full_clean()` e `save()` bloqueiam; nome editável | xfail / guarda | `chamados/tests/test_models_equipamento_categoria_vinculo_chamado.py` |
| T-B4 | Com `ItemKit`: `save()` direto bloqueia | xfail | `cadastro/tests/test_models_equipamento_categoria_protegida.py` |
| T-B5 | Com vínculos: nome, Tem ativo, Configurável editáveis; save sem trocar categoria ok | passa (guarda) | idem |

T-B3 fica em `chamados/tests/` para que testes de `cadastro/` não dependam de `chamados/`.

**Bloco C — Tela de edição** — ✅ escrito

| ID | Teste | Situação hoje | Arquivo |
|---|---|---|---|
| T01 | GET 200 com `cadastro.editar`, template `equipamentos_form.html` | xfail (500) | `cadastro/tests/test_views_equipamento_update.py` |
| T02 | Form preenchido; código exibido sem input `codigo` | xfail | idem |
| T03–T06 | POST altera nome, categoria (sem vínculo), Tem ativo, Configurável | passa (guarda) | idem |
| T07 | `codigo` enviado no POST é ignorado | passa (guarda) | idem |
| A06 | Mensagem "Equipamento atualizado com sucesso." | passa (guarda) | idem |
| T08 | Sem `cadastro.editar`: GET e POST → 403, nada persiste | passa (guarda) | idem |
| T09 | Nome vazio → 200 com erro, sem persistir | xfail (500) | idem |
| T09b | Categoria com vínculos pela tela → erro no campo, sem persistir | xfail (hoje salva: 302) | idem |
| T10 | Listagem exibe Editar por equipamento (com `cadastro.editar`) | xfail | `cadastro/tests/test_views_equipamento_list_acao_editar.py` |
| T10b | Listagem não exibe Editar (só `cadastro.visualizar`) | passa (guarda) | idem |
| T11 | Regressão: suíte completa | ✅ | — |

Testes novos de `cadastro/` usam só `iam` para capabilities (sem `execucao.tests._base`, ver O-02 em `docs/auditoria/alinhamento-codigo.md`).

**Resultado da Etapa 03:** suíte **213 passed, 1 skipped, 33 xfailed**. Motivo de cada xfail conferido com `--runxfail`.

## ETAPA 04 — Aplicação — pendente

Ordem pensada para commits atômicos (snapshot antes de expor a edição):

- [ ] A-S1 — Campos `equipamento_nome`, `equipamento_configuravel`, `snapshot_aproximado` + preenchimento em `InstalacaoItem.save()`.
- [ ] A-S2 — Migração `chamados/` (schema + backfill com valores atuais).
- [ ] A-S3 — Migração `historico/` (refina nome a partir de `itens_snapshot`).
- [ ] A-S4 — Consumidores: gates/validações (`chamados/models.py`, `chamados/views.py`).
- [ ] A-S5 — Consumidores: templates de execução e setup.
- [ ] A-S6 — Consumidor: `historico/services/projecao.py`.
- [ ] A-C1 — Proteção de categoria em `Equipamento.clean()`/`save()`.
- [ ] A01 — Criar `equipamentos_form.html` (código somente leitura; mesma identidade visual dos demais cadastros).
- [ ] A02 — Botão Editar na listagem (visível só com `cadastro.editar`).
- [ ] A03/A04 — Reutilizar rota `equipamento_update` e `EquipamentoForm`.
- [ ] A06 — Mensagens de sucesso e erro.

## ETAPA 05 — Validação final — pendente

- [ ] F01 — Edição pela interface.
- [ ] F02 — Persistência no banco.
- [ ] F03 — Vínculos com ItemKit íntegros (inclusive conferir se já existe ItemKit com Tipo de outra categoria nos dados reais).
- [ ] F04 — Chamados existentes inalterados após editar Equipamento.
- [ ] F05 — Suíte completa (PostgreSQL local).
- [ ] F06 — Atualizar este documento, ADRs para **Aceito**, CHANGELOG.

---

## Decisões confirmadas (2026-12-04)

- ADR-064 e ADR-065 **aceitos**.
- Botão Editar **oculto** para quem não tem `cadastro.editar`.
- Documentação oficial: os documentos do Projeto (REQUIREMENTS, ARCHITECTURE, contexto_base)
  prevalecem sobre as cópias do repositório.

## Pontos para confirmação

- [CONFIRMAR] Indicador visual de "snapshot retroativo" na UI — proposto como fora do escopo.
