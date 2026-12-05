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

## ETAPA 03 — Testes (TDD) ✅

Padrão: `xfail(strict=True)`, com o motivo de cada falha conferido via `--runxfail`.
Regras: só as **fictícias** de `redes/regras/regras-rede.example.json`, via
`override_settings(REDES_REGRAS_ARQUIVO=...)` (apoio em `chamados/tests/_rede.py`).
Suíte (raiz do repo): **375 passed, 1 skipped, 35 xfailed**. A base era 374, e 3 guardas novos passam desde já.

**Bloco A — Snapshot da chave no item** (`test_models_instalacao_item_snapshot_chave_rede.py`)
- [x] Item gerado pelo kit copia `TipoEquipamento.chave_item_rede` do `ItemKit.tipo`.
- [x] Tipo sem chave → item sem chave.
- [x] Mudar a chave no tipo depois não altera itens existentes.
- [x] Item do setup avulso copia a chave do tipo escolhido (no arquivo de views do Bloco C).

**Bloco B — Service do gate** (`test_services_validacao_rede_abertura.py`)
- [x] Fora do escopo: item sem configuração marcada; equipamento não configurável; sem item configurável libera mesmo sem arquivo de regras.
- [x] Libera: tudo `VALIDO`; campo que a regra deixa vazio (`SEM_REGRA_PARA_CAMPO`); item fixo na 2ª instância.
- [x] Bloqueia por campo, com item, campo, informado, esperado, motivo e regra: `IP_DIVERGENTE`, `TYPO_WARNING`, vários campos (um bloqueio por campo), `CAMPO_NAO_INFORMADO`, `NUMERO_LOGICO_AUSENTE`.
- [x] Bloqueia por item (um bloqueio, campo vazio): `TIPO_SEM_CHAVE_REDE`, `PERFIL_LOJA_NAO_DEFINIDO`, `SEM_REGRA`, `REGRA_PENDENTE` (mensagem cita a pendência), `REDE_BASE_NAO_DEFINIDA`.
- [x] Arquivo de regras não configurado ou não encontrado → `REGRAS_REDE_INDISPONIVEIS`, sem exceção.
- [x] Mensagem identifica o item pelo snapshot (`nome — tipo`) e traz informado e esperado.

**Bloco C — Views** (`test_views_chamado_setup_gate_rede.py`)
- [x] Setup com kit: rede válida → ABERTO *(guarda, já passa)*; divergente → EM_ABERTURA, volta ao setup, salva o informado e mostra o motivo; IP em formato inválido não quebra; sem arquivo de regras não abre; configuração desmarcada abre *(guarda)*.
- [x] Campos novos (nº, máscara, gateway, hostname) salvos no item e exibidos no setup.
- [x] Tela de setup expõe `bloqueios_rede` (item/campo/motivo) e `motivos_bloqueio`.
- [x] Setup avulso: copia a chave; enviar sem rede ou com rede divergente mantém EM_ABERTURA (**fecha a brecha**); rede válida → ABERTO *(guarda)*; tela exibe campos e bloqueios.
- [x] Testes existentes: só `test_views_chamado_snapshot_equipamento.py` mudou (T-A5/T-A6 fixavam o texto "informe o IP"; agora conferem o nome do snapshot na mensagem do gate). Os outros dois arquivos não precisaram de ajuste: um é do modo operacional e o outro usa equipamento não configurável.

**Decisões de implementação (dentro do ADR-071, sem ADR novo)**
- O setup **salva os dados informados mesmo quando o gate bloqueia**.
- `mascara`, `gateway` e `hostname` são texto, e o formato é validado pelo motor. `ip` continua `GenericIPAddressField`: um IP em formato inválido não é gravado, e a tela mostra uma mensagem de erro (evita erro do PostgreSQL no tipo `inet`).
- Setup avulso: os campos de rede de cada item vão no formulário "Enviar para fila".
- [CONFIRMAR] O gate **não** acusa dois itens do mesmo Chamado com o mesmo número/IP. Fica como melhoria futura.

## ETAPA 04 — Aplicação ✅

- [x] Campos no `InstalacaoItem` + migração `chamados/0005` (`numero_logico`, `mascara`, `gateway`, `hostname`, `chave_item_rede`).
- [x] Snapshot da chave na criação do item: kit (`gerar_itens_de_instalacao`) e avulso.
- [x] Service `chamados/services/validacao_rede_abertura.py`: `validar_rede_abertura(chamado)` → `ResultadoGateRede` (`liberado`, `bloqueios`, `mensagens()`).
- [x] Duplicidade de IP e de hostname no mesmo Chamado bloqueia (decisão do Jonas, testes no Bloco B).
- [x] Views de abertura usam o service (`_promover_ou_bloquear`); a regra "informe o IP" da view foi removida.
- [x] Template: componente `_campos_rede_item.html` (nº, IP, máscara, gateway, hostname + bloqueios do item) no setup com kit e no avulso; quadro "Pendências de rede".
- [x] Rótulo do item inclui o número (`Micro — PDV nº 2`) para distinguir unidades iguais.

## ETAPA 05 — Validação

- [x] Suíte completa: **415 passed, 1 skipped** em SQLite e em PostgreSQL (375 + 35 xfail que passaram a valer + 5 novos).
- [x] Simulação com as regras reais (arquivo local, fora do Git): loja segmentada com 2 PDV, Farma e FortiGate. Vazio → em abertura; PDV 2 com o IP do PDV 1 → em abertura (divergente + duplicado); corrigido → ABERTO. O FortiGate sem hostname é liberado, como a regra prevê.
- [ ] Smoke manual do Jonas no setup (kit e avulso).

**Antes de usar:** apontar `REDES_REGRAS_ARQUIVO` no `.env`, rodar `migrate`, preencher a chave nos tipos de equipamento e o perfil de rede nas lojas.
