# Configuração de rede no setup do Chamado

Decisões: **ADR-074** (segmentação da loja) e **ADR-075** (configuração calculada no setup).
Fluxo: Verificar → Documentar → Testar → Aplicar → Validar.

---

## ETAPA 01 — Verificação ✅

| Ponto | Situação |
|---|---|
| Serviço citado `redes/services/validacao.py` | **Não existe.** O motor é `redes/services/validacao_rede.py` + `regras_rede.py` (regras em JSON local, ADR-067/068) |
| `redes.PerfilRede` / `redes.RegraRedeEquipamento` | Existem no banco, **sem uso** no código (só um comentário cita) |
| Regras reais | Só `OFFSET_FIXO` e `SEQUENCIAL` → o Nº determina IP, máscara, gateway e hostname. Limites: PDV 1–20, TC 1–12, CP 1–3, VOIP 1–2, FARM/LASER/OFER/CONTR 1–2, demais 1 |
| Regras não segmentadas | Ausentes no arquivo (PEN-013/014) |
| Versão das regras | Campo `versao` do arquivo (ex.: `FNT-001 v02 …`) |
| Hostname | Convenção já definida: tipo + 2 dígitos (`PDV03`) |
| Setup hoje | Nº, IP, máscara, gateway e hostname digitados à mão; o gate (ADR-071) valida na ida para a fila |
| Chamado | Não guarda segmentação; o gate lê a da loja |
| Segmentação da loja | Plano do ADR-074 pronto (`docs/cadastro/segmentacao-loja.md`), ainda não aplicado |

## ETAPA 02 — Documentação ✅

- ADR-075 (aceito; duplicidade só dentro do Chamado; troca de segmentação recalcula). Este plano.

## ETAPA 03/04 — Testes e aplicação, por bloco ✅

**Bloco 1 — Segmentação da loja (ADR-074)** — checklist em `docs/cadastro/segmentacao-loja.md`.

**Bloco 2 — Serviço central (`redes.services.configuracao_rede`)**
- [x] Números permitidos por chave/perfil (união das linhas; sem números com final reservado).
- [x] Geração: IP, máscara, gateway, hostname, id da regra, versão — para fixo e sequencial (inclui PDV 11+ na 2ª linha).
- [x] Nº fora da regra / perfil sem regra / regra pendente → erro claro, sem configuração.
- Testes: `redes/tests/test_services_configuracao_rede.py` (9). Conferido com as regras reais: PDV 1–20, TC 1–12, CP 1–3, VOIP/FARM/LASER/OFER/CONTR 1–2, demais 1.

**Bloco 3 — Segmentação no Chamado (`chamados`)**
- [x] `Chamado.segmentacao_rede`; loja classificada → copiada e travada; loja Padrão → escolha obrigatória com item configurável.
- [x] Escolha não altera a loja; alterar a loja não altera o Chamado.
- [x] Gate usa a segmentação do Chamado (tradução `NAO_SEGMENTADO` → perfil `LEGACY_FLAT`).

**Bloco 4 — Setup (kit e avulso)**
- [x] Nº vira `<select>` com os números permitidos; usados por outro item da mesma chave ficam desabilitados.
- [x] IP/máscara/gateway/hostname só leitura, preenchidos ao escolher o Nº (JS) e **recalculados no servidor** ao salvar (POST de IP etc. ignorado).
- [x] Item guarda id da regra e versão das regras (snapshot).
- [x] Loja Padrão: escolha Segmentado/Não segmentado antes dos itens; aviso amarelo mantido quando faltar definição.
- [x] Gate (ADR-071) continua revalidando na ida para a fila.

## ETAPA 05 — Validação ✅

- [x] Suíte: **500 passed, 1 skipped** (SQLite e PostgreSQL); Jest **23 passed**.
- [x] Ponta a ponta no Chrome (servidor real, regras de exemplo): loja Padrão → Nº desabilitado até escolher a
  segmentação; Segmentada → opções da regra (sem o reservado); Nº usado num item fica desabilitado no outro da
  mesma chave; campos preenchidos; salvar → ABERTO, Chamado com `SEGMENTADO`, loja continua Padrão.
- [x] Serviço conferido com as regras reais (PDV 1–20, TC 1–12, CP 1–3 …).
- [ ] Smoke do Jonas.

Notas de implementação:
- Item com um único Nº possível (ex.: Gerência) já vem numerado (tela e servidor).
- Nº obrigatório: item no escopo sem Nº bloqueia com `NUMERO_LOGICO_AUSENTE`.
- Loja Padrão sem escolha: um bloqueio só, do Chamado (`SEGMENTACAO_NAO_ESCOLHIDA`).
- Testes isolados do `.env`: durante o pytest `REDES_REGRAS_ARQUIVO` começa vazio (settings).
