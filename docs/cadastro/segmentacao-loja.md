# Segmentação da loja no cadastro

Decisão: **ADR-074**. Fluxo: Verificar → Documentar → Testar → Aplicar → Validar.
Escopo deste plano: **passo 1** (classificação no cadastro). Passos 2 e 3 estão no ADR-074.

---

## ETAPA 01 — Verificação ✅

| Ponto | Situação | Local |
|---|---|---|
| Loja | Já tem `perfil_rede` (ADR-069): `""` Não definido (default), `LEGACY_FLAT` Não segmentada (legado), `SEGMENTADO` Segmentada | `cadastro/models.py` |
| Formulários | Cadastro e edição usam `LojaForm` (campo "Perfil de rede"), renderizado em laço genérico | `cadastro/forms.py`, `lojas_form.html` |
| Listagem | **Não** exibe o perfil | `lojas_list.html` |
| Importação | Não envia o perfil: loja nova recebe o default; reimportação preserva | `cadastro/services/import_lojas.py` |
| Chamados | Não guarda configuração de rede no Chamado; o gate lê `loja.perfil_rede` | `chamados/services/validacao_rede_abertura.py:116` |
| Redes | Perfis válidos `LEGACY_FLAT` e `SEGMENTADO`; perfil vazio → `PERFIL_LOJA_NAO_DEFINIDO` | `redes/services/regras_rede.py:28`, `validacao_rede.py` |
| Regras reais | Só perfil `SEGMENTADO` no arquivo local (não segmentado: PEN-013/014) | `regras-rede.local.json` |
| Testes afetados | 6 arquivos usam o campo | `cadastro/tests/test_models_loja_perfil_rede.py`, `test_views_loja_perfil_rede.py`, `test_services_import_lojas.py`, `chamados/tests/_rede.py`, `test_services_validacao_rede_abertura.py` (+ testes de `redes/` usam só o vocabulário próprio, sem mudança) |

## ETAPA 02 — Documentação ✅

- ADR-074 (aceito); ADR-069 marcado como substituído em parte.
- RF-01 (Lojas) no REQUIREMENTS do repositório e do Project.
- Este plano.

## ETAPA 03 — Testes (TDD) ✅

- [x] Model: default `PADRAO`; três opções com rótulos Padrão / Segmentada / Não segmentada.
- [x] Migração: `""` → `PADRAO`, `LEGACY_FLAT` → `NAO_SEGMENTADO`, `SEGMENTADO` mantido (e reverso).
- [x] Form: campo "Segmentação da loja" com ajuda "Selecione a situação atual da loja."; novo cadastro vem Padrão; edição mantém o salvo.
- [x] Listagem: coluna Segmentação.
- [x] Importação: loja nova Padrão; reimportação preserva.
- [x] Gate: Segmentada aplica regras segmentadas; Não segmentada usa o perfil `LEGACY_FLAT`; Padrão bloqueia com mensagem própria.

## ETAPA 04 — Aplicação ✅

- [x] Renomear `perfil_rede` → `segmentacao`, novas opções e default; migração com dados.
- [x] `LojaForm`, admin, listagem.
- [x] Tradução segmentação → perfil de rede no gate (`chamados/`).

## ETAPA 05 — Validação ✅

- [x] Suíte completa (SQLite e PostgreSQL) + migração aplicada num banco com lojas nos três estados antigos.

Resultado: suíte 468 passed (SQLite). Migração validada em PostgreSQL: `""`→PADRAO, `LEGACY_FLAT`→NAO_SEGMENTADO, `SEGMENTADO` mantido; reversão restaura os valores.
Correção junto: menu lateral tinha `<a … />` em Histórico e Usuários (HTML inválido).
