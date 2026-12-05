# Gate de rede na abertura do Chamado

Decisão: **ADR-071**. Fluxo: Verificar → Documentar → Testar → Aplicar → Validar.
Base: `dev` @ `3c1d4f6` · suíte: **374 passed, 1 skipped**.

---

## ETAPA 01 — Verificação ✅

| Ponto | Situação | Local |
|---|---|---|
| Transições para ABERTO | Duas: setup com kit e setup avulso | `chamados/views.py:418` (`ChamadoAtualizarItensView`), `:723` (`ChamadoSetupAvulsoView`) |
| Bloqueio atual | Só "informe o IP" para item com configuração marcada, **na view** | `chamados/views.py:197-202`, `:405-411` |
| Setup avulso | **Abre o Chamado sem exigir IP**, mesmo com item configurável | `chamados/views.py:714-725` |
| Tipo do item | `InstalacaoItem.tipo` é texto (`str(TipoEquipamento)`), sem FK → a chave de rede precisa de snapshot | `chamados/models.py` |
| Dados de rede do item | Só `ip`; faltam número da instância, máscara, gateway, hostname | `chamados/models.py:443` |
| Dependência | `chamados` → `redes` é permitida; `redes` não importa `chamados` | ARCHITECTURE §4 |
| Testes afetados | 3 arquivos abrem Chamado pelo setup (2 com configuração marcada) | `execucao/tests/test_views_chamado_atualizar_itens.py`, `chamados/tests/test_views_chamado_snapshot_equipamento.py`, `chamados/tests/test_views_chamado_setup_avulso.py` |

## ETAPA 02 — Documentação ✅

- ADR-071 (aceito) — critério, escopo, snapshot da chave, consequências.
- Este plano.

## ETAPA 03 — Testes (TDD) — pendente

**Bloco A — Snapshot da chave no item**
- [ ] Item gerado pelo kit copia `TipoEquipamento.chave_item_rede` do `ItemKit.tipo`.
- [ ] Item do setup avulso copia a chave do tipo escolhido.
- [ ] Mudar a chave no tipo depois não altera itens existentes.

**Bloco B — Service do gate (`chamados`)**
- [ ] Item sem configuração marcada não é validado.
- [ ] Tudo `VALIDO` → libera.
- [ ] `DIVERGENTE` / `AVISO` → bloqueia, com item, campo, informado, esperado e motivo.
- [ ] `REGRA_INEXISTENTE / SEM_REGRA_PARA_CAMPO` → libera.
- [ ] Loja sem perfil, tipo sem chave, regra pendente, sem arquivo de regras → bloqueia com motivo claro.
- [ ] Item numerado sem número → bloqueia (`NUMERO_LOGICO_AUSENTE`).

**Bloco C — Views**
- [ ] Setup com kit: salvar com rede inválida mantém EM_ABERTURA e mostra os motivos; válida → ABERTO.
- [ ] Setup avulso: mesma regra (fecha a brecha atual).
- [ ] Tela de setup lista os bloqueios por item/campo.
- [ ] Campos novos (nº, máscara, gateway, hostname) salvos no item.
- [ ] Ajuste dos 3 arquivos de teste existentes (regras de exemplo via settings).

## ETAPA 04 — Aplicação — pendente

- [ ] Campos no `InstalacaoItem` + migração (`numero_logico`, `mascara`, `gateway`, `hostname`, `chave_item_rede`).
- [ ] Snapshot da chave na criação do item (kit e avulso).
- [ ] Service `chamados/services/validacao_rede_abertura.py`.
- [ ] Views de abertura usam o service; remove a regra duplicada da view.
- [ ] Template de setup: campos novos + quadro de validação.

## ETAPA 05 — Validação — pendente

- [ ] Suíte completa (SQLite e PostgreSQL).
- [ ] Simulação com regras reais (arquivo local) e loja segmentada.
- [ ] Smoke manual do Jonas no setup.
