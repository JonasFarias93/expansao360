# Coleta de MAC para ativos configuráveis

Planejamento do Jonas (2026-12-05). Decisão: **ADR-076 (aceito)**.
Fluxo: Verificar → Documentar → Testar → Aplicar → Validar.

---

## ETAPA 01 — Auditoria do código ✅

| # | Pergunta do plano | Situação no código |
|---|---|---|
| 1 | Como `InstalacaoItem` guarda Ativo e Nº de série | Dois textos livres no item: `ativo` (80) e `numero_serie` (120). Só itens `tem_ativo=True` (rastreáveis, explodidos 1 por unidade) |
| 2 | Onde a execução grava | **Dois caminhos**: `execucao/views.py` `ChamadoSalvarExecucaoView` (~375) e `chamados/views.py` `ChamadoAtualizarItensView` modo operacional (~495). É a dívida O-01 já registrada |
| 3 | Existe entidade persistente de ativo? | **Não.** O "ativo" é o texto `InstalacaoItem.ativo` em cada Chamado. A identidade entre Chamados é esse texto. `historico.HistoricoAtivoTimeline` é projeção gerada na finalização (chave `ativo` + `numero_serie`), não cadastro |
| 4 | Como o Cadastro marca itens que precisam de configuração | `Equipamento.configuravel` (geral), `ItemKit.requer_configuracao` (sugestão do kit), `InstalacaoItem.deve_configurar` (decisão do Chamado) |
| 5 | Distinção "configuração geral" × "IP manual" | **Não existe flag de IP manual.** O mais próximo e explícito é `TipoEquipamento.chave_item_rede` (ADR-070): o tipo tem regra de rede → IP fixo calculado (ADR-075). Todas as regras reais são de IP fixo |
| 6 | Snapshot no Chamado | `InstalacaoItem.chave_item_rede` já é snapshot do tipo (ADR-071) |
| 7 | Onde guardar o MAC respeitando `chamados/` | Não há lugar hoje. Nenhum campo MAC em nenhum app |
| 8 | Consulta do MAC anterior / conflito | Possível por consulta aos `InstalacaoItem` com o mesmo `ativo` (texto). Não existe verificação de conflito de nada entre Chamados |
| 9 | Equipamentos com mais de uma interface | Não modelado (nenhuma noção de interface de rede) |

### Divergências encontradas (apontar antes de mudar)

- **REQUIREMENTS do repositório ≠ REQUIREMENTS do Project (oficial).** A numeração difere: no repositório RF-05 é
  "Evidências" e não existe RF-11; no Project RF-05 é "Execução pelo Técnico", RF-06 "Gates", RF-11 "Rastreabilidade
  por Ativo". O plano cita RF-05/06/11 na numeração do Project.
- **`contexto_base.md` só existe no Project**, não no repositório.
- **RF-11 (Project) diz que "cada ativo rastreável deve possuir identificador único (ID interno)"**, mas o código não
  tem entidade de ativo: a identidade é o texto digitado em cada Chamado.
- A sincronização Project ↔ repositório já estava pendente (tarefa "docs-sync").

## ETAPA 02 — Documentação ✅

- [x] Este relatório e o ADR-076 (aceito com as decisões do Jonas).
- [x] Sincronização Project ↔ repositório (pré-requisito decidido pelo Jonas):
  - REQUIREMENTS: versão oficial do Project passa a valer também no repositório; resíduos de
    conversa e RF-05 duplicado removidos; RF-01, RF-02, RF-05, RF-06 e RF-11 atualizados;
    RF-01 lista divergências abertas entre requisito e código.
  - ARCHITECTURE: versão do Project atualizada com o código real (`users/`, `historico/`,
    `redes/` como é hoje, dependências ADR-071/072/075, responsabilidades do MAC) e
    copiada para o repositório.
  - contexto_base (só no Project): apps, decisões de rede e MAC, próximos passos.
- [x] CHANGELOG: seção documental separada das funcionalidades.

### Mapa da numeração antiga do REQUIREMENTS do repositório

| Antigo (repositório) | Agora (oficial) |
|---|---|
| RF-03 Separação Setup/Execução | RF-02 (EM_ABERTURA → ABERTO após setup) e RF-04 |
| RF-04 Execução em Fila | RF-04 Fila Operacional |
| RF-05 Evidências | RF-07 Evidências |
| RF-06 Gates | RF-06 Gates |
| RF-07 Fluxo Direto e Inverso | RF-03 Chamado de Retorno |
| RF-08 Imutabilidade | RF-08 Finalização |
| RF-09 Chamado Externo | RF-02 (ticket externo único) |
| RF-10 Capabilities | RF-10 |
| RNF-01 Separação arquitetural | ARCHITECTURE §1, §2, §7 |
| RNF-02/03 Ferramentas | ARCHITECTURE §9 |

## ETAPA 03 — Testes ✅

Escritos antes do código (xfail strict), na branch `feature/coleta-mac`:

| Arquivo | Cobre |
|---|---|
| `web/chamados/tests/test_services_mac_ativo.py` | normalização, quem coleta, MAC anterior do mesmo Ativo, conflito com outro Ativo, MAC sem Ativo |
| `web/execucao/tests/test_views_execucao_coleta_mac.py` | campo só no item com IP manual, MAC anterior na tela, gravação pelos dois caminhos, recusa sem gravar nada e sessão mantida |
| `web/historico/tests/test_services_projecao_mac.py` | MAC no retrato do Chamado e na timeline do Ativo |
| `web/execucao/static/execucao/__tests__/execucao_salvar_mac.test.js` | `mac_<id>` no payload e mensagem do servidor na recusa |

## ETAPA 04 — Implementação ✅

- `InstalacaoItem.mac` (17, opcional, indexado) — migration `chamados/0007_mac_ativo`
- `chamados/services/mac_ativo.py` — `normalizar_mac`, `item_coleta_mac`, `mac_registrado`,
  `preparar_dados_ativo` (aplica Ativo/Série/MAC sem salvar e devolve erros), `anotar_coleta_mac` (tela)
- "Mesmo ativo" compara `UPPER(TRIM(ativo))` no banco
- Execução (`ChamadoSalvarExecucaoView`, AJAX) e modo operacional (`ChamadoAtualizarItensView`) usam o
  serviço: valida todos os itens primeiro; com erro, **nada é gravado** (AJAX devolve 400 com `erros`; o
  modo operacional mostra a mensagem e volta para a tela). A sessão não é encerrada.
- Tela: campo MAC (opcional) só no item com IP manual e aviso do MAC já registrado para o mesmo Ativo,
  com o Chamado de origem
- JS: envia `mac_<id>` e mostra a mensagem do servidor quando o MAC é recusado
- Histórico: `mac` no retrato dos itens e `HistoricoAtivoTimeline.mac` — migration `historico/0003_mac_ativo`

## ETAPA 05 — Validação ✅

- pytest SQLite e PostgreSQL: 528 passed, 1 skipped; Jest: 26 passed; `makemigrations --check` limpo
- Navegador (Chrome + PostgreSQL): MAC de outro ativo recusado com a mensagem e sessão mantida; MAC
  corrigido gravado normalizado (`00-11-22-33-44-55` → `00:11:22:33:44:55`); aviso do MAC anterior exibido

### Pontos confirmados pelo Jonas (2026-12-05)

- O aviso do MAC anterior é calculado pelo servidor: aparece ao abrir a tela (ou depois de salvar),
  não enquanto o técnico digita o Ativo.
- Item já bipado fica travado como hoje: para incluir o MAC depois, o técnico usa "Editar item".

## Versionamento (recomendação do Jonas)

1. Sincronizar documentos e código; conferir testes e diff.
2. Branch/PR (`dev` → `main`). Hoje `dev` está **82 commits** à frente de `main` (última tag `v0.6.1`).
3. Tag de versão **só depois** da validação e do merge.
