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

## ETAPA 04 — Aplicação — ✅ concluída (2026-12-04)

| Passo | Commit | Testes liberados |
|---|---|---|
| A-S1/A-S2 — campos + `save()` + service + migração `chamados/0004` | `353608d` | T-A1..T-A4, T-A2, T-A9 (chamados) |
| A-S3 — service + migração `historico/0002` | `69c1ad5` | T-A9 (historico) |
| A-S4 — gates e mensagens em `chamados/` | `3c9ad17` | T-A5, T-A6 |
| A-S5 — templates de setup/execução | `6700c55` | T-A8 |
| A-S6 — projeção do histórico | `d472f7b` | T-A7 |
| A-C1 — categoria protegida em `clean()`/`save()` | `726f652` | T-B2..T-B4 |
| A01 — `equipamentos_form.html` + aviso de categoria protegida | `a965553` | T01, T02, T09, T09b (+2 testes do aviso) |
| A02 — ação Editar na listagem (`can_editar_cadastro`) | `224d87e` | T10 |

Correção durante a aplicação: o teste T-A6 esperava `'Micro PDV'`, mas `InstalacaoItem.tipo` guarda
`str(TipoEquipamento)` (`"PDV (PDV)"`). A expectativa foi corrigida para usar o `tipo` real do item.

## ETAPA 05 — Validação final

- [ ] **F01** — Edição pela interface: **pendente de smoke manual do Jonas** (ambiente local).
- [x] **F02** — Persistência: coberta por T03–T07 e validada em SQLite e PostgreSQL 16.
- [ ] **F03** — Vínculos ItemKit nos **dados reais**: rodar a consulta abaixo antes do deploy.
- [x] **F04** — Chamados existentes inalterados: T-A4..T-A8 + simulação de migração com dados.
- [x] **F05** — Suíte completa: **248 passed, 1 skipped** em SQLite e em PostgreSQL 16 (base era 200 + 1).
- [x] **F06** — Documentação: este arquivo, ADR-064/065 aceitos, `CHANGELOG.md` (`[Não lançado]`).

### Simulação da migração com dados existentes (SQLite e PostgreSQL 16)

Dados criados → banco revertido para `chamados 0003` / `historico 0001` → cadastro alterado
(`Micro` → `MicroComputador`, configurável → não) → `migrate`:

| Chamado | Histórico? | `equipamento_nome` | `equipamento_configuravel` | `snapshot_aproximado` |
|---|---|---|---|---|
| 1 | não | `MicroComputador` (atual) | `False` (atual) | `True` |
| 2 | sim | `Micro` (da finalização) | `False` (atual) | `True` |

Comportamento conforme ADR-064, inclusive a limitação: o `configuravel` de itens antigos é o valor atual.

### F03 — consulta para os dados reais

```python
# python manage.py shell
from cadastro.models import ItemKit
from django.db.models import F
inconsistentes = ItemKit.objects.exclude(tipo__categoria=F("equipamento__categoria"))
print(inconsistentes.count())
for i in inconsistentes.select_related("kit", "equipamento", "tipo"):
    print(i.kit.nome, "|", i.equipamento.nome, i.equipamento.categoria_id, "|", i.tipo.nome, i.tipo.categoria_id)
```

Resultado esperado: `0`. Se houver registros, são inconsistências anteriores ao ADR-065 (a regra impede novas, não corrige as antigas).

### Pontos de atenção

- **Limitação conhecida (ADR-064):** em Chamados abertos antes da migração, se o Equipamento teve `configuravel`
  alterado antes do deploy, o snapshot herda o valor atual. Como não havia tela de edição (apenas admin), o risco é baixo.
- **Inconsistência fora do escopo:** `lojas_list.html` exibe "Editar" para qualquer usuário com `cadastro.visualizar`
  (o backend bloqueia com 403). Mesmo padrão deveria ser aplicado lá.

## Decisões confirmadas (2026-12-04)

- ADR-064 e ADR-065 **aceitos**.
- Botão Editar **oculto** para quem não tem `cadastro.editar`.
- Documentação oficial: os documentos do Projeto (REQUIREMENTS, ARCHITECTURE, contexto_base)
  prevalecem sobre as cópias do repositório.

## Pontos para confirmação

- [CONFIRMAR] Indicador visual de "snapshot retroativo" na UI — proposto como fora do escopo.
