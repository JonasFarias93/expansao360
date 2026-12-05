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

## ETAPA 03 — Testes (TDD) — pendente

**Bloco A — Snapshot (ADR-064)**
- [ ] T-A1 — Item criado via `gerar_itens_de_instalacao()` grava `equipamento_nome` e `equipamento_configuravel`.
- [ ] T-A2 — Item criado via setup avulso grava o snapshot.
- [ ] T-A3 — Valores informados explicitamente na criação são respeitados (caso importação).
- [ ] T-A4 — Editar nome/configuravel do Equipamento **não** altera itens existentes.
- [ ] T-A5 — Gates/validações usam `equipamento_configuravel` (Equipamento alterado após o Chamado não muda a exigência de IP).
- [ ] T-A6 — Mensagens de validação usam `equipamento_nome`.
- [ ] T-A7 — `gerar_historico_execucao` usa o snapshot (`itens_snapshot` e `HistoricoAtivoTimeline`).
- [ ] T-A8 — Templates de execução/setup exibem o nome do snapshot.
- [ ] T-A9 — Migração: itens existentes preenchidos e marcados `snapshot_aproximado = True`;
      itens com `HistoricoExecucao` recebem o nome de `itens_snapshot`.

**Bloco B — Categoria protegida (ADR-065)**
- [ ] T-B1 — Equipamento sem vínculos: troca de categoria permitida.
- [ ] T-B2 — Com `ItemKit`: `clean()` levanta erro em `categoria`.
- [ ] T-B3 — Com `InstalacaoItem`: `clean()` levanta erro em `categoria`.
- [ ] T-B4 — Com vínculos: `save()` direto também bloqueia.
- [ ] T-B5 — Com vínculos: editar nome/Tem ativo/Configurável continua permitido.

**Bloco C — Tela de edição**
- [ ] T01 — GET da edição retorna 200 para quem tem `cadastro.editar`.
- [ ] T02 — Formulário carregado com os dados atuais; código exibido.
- [ ] T03 — POST altera o nome.
- [ ] T04 — POST altera a categoria (sem vínculos).
- [ ] T05 — POST altera Tem ativo.
- [ ] T06 — POST altera Configurável.
- [ ] T07 — Código preservado após POST (inclusive tentativa de enviar `codigo`).
- [ ] T08 — Usuário sem `cadastro.editar` → 403 (GET e POST).
- [ ] T09 — Dados inválidos (nome vazio) → 200 com erros, sem persistir.
- [ ] T09b — Troca de categoria com vínculos via tela → erro no campo, sem persistir.
- [ ] T10 — Listagem exibe link Editar para cada equipamento (usuário com `cadastro.editar`).
- [ ] T10b — Listagem **não** exibe link Editar para usuário só com `cadastro.visualizar`.
- [ ] T11 — Regressão: suíte completa.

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
