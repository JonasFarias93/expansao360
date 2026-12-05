# Diagnóstico do app `redes` — 2026-12-04

Etapa **Verificar** do fluxo Verificar → Documentar → Testar → Aplicar → Validar.
Base: branch `dev` @ `89d8a06`. Nenhuma alteração de código.

> Atualização 2026-12-04: valores reais de endereçamento foram removidos deste documento (ADR-068).
> O serviço `validacao.py` citado abaixo foi removido e substituído pelo motor do ADR-066.

---

## 1. O que existe no código

| Componente | Situação | Local |
|---|---|---|
| `PerfilRede` (codigo, descricao, ativo, tipo `LEGACY_FLAT`/`SEGMENTADO`) | Existe, só no admin | `web/redes/models.py` |
| `RegraRedeEquipamento` (perfil, codigo, `ip_policy`, offsets, reservados; único por perfil+codigo) | Existe, só no admin. **Nenhum código usa os offsets/políticas** | `web/redes/models.py` |
| `classificar_ip(perfil, base_ip, ip)` | Existe — classifica apenas `TC` | `web/redes/services/validacao.py` |
| `validar_ip_para_tipo(perfil, base_ip, ip, tipo)` | Existe — valida apenas `TC`; regras fixas no código | idem |
| Views, URLs, templates | Não existem (`views.py` vazio; `redes/urls.py` removido no Bloco 4) | — |
| Testes | 13 testes (8 funções, parametrizadas), só do service para `TC` | `web/redes/tests/test_services_validacao_ip_tc.py` |
| Consumidores | **Nenhum.** Nenhum app importa `redes` | — |

## 2. O que a documentação diz

| Documento | Diz | Situação |
|---|---|---|
| ADR-046..050 (Aceitos) | Service MVP, reasons, prefixo /24, regras TC, typo | ✅ batem com o código |
| ADR-051..054 (Aceitos) | `PerfilRede`, `RegraRedeEquipamento`, `IpPolicy`, índice da instância na Execução | ✅ models existem; ⚠️ `IpPolicy`/offsets e índice não são usados em lugar nenhum |
| ADR-055 (Proposto) | `TipoEquipamento` → FK opcional para `RegraRedeEquipamento` | ❌ não implementado |
| ADR-056 (Proposto) | Validação de IP bloqueante (setup ou finalização) | ❌ não implementado |
| ADR-057 (Aceito) + `grupos-de-rede-template.md` | Grupo de Rede como contrato; o primeiro grupo é citado como "grupo oficial fechado" | ❌ o grupo **não estava documentado** no repositório |
| `todo-arquitetural-redes.md` | Critério para integrar: tipos estáveis, **perfil de rede explícito na loja/projeto**, regras além de TC | ❌ nenhum dos três critérios atendido |
| ARCHITECTURE.md (Projeto, oficial) §3.5 | `redes` expõe `validar_ip(ip) → bool` e "regras de rede por loja"; **é consumido por `chamados/`** | ❌ não existe `validar_ip(ip)`; `chamados/` não consome `redes` |

## 3. Divergências e lacunas

| # | Divergência | Impacto |
|---|---|---|
| R-01 | IP do item do Chamado (`InstalacaoItem.ip`) é salvo **sem nenhuma validação de rede** (`chamados/views.py:403-431`) — só exige não vazio | Operacional: IP fora da loja ou do tipo é aceito |
| R-02 | `Loja` não tem `PerfilRede`. O `base_ip` dos ADRs não tem fonte definida (candidato: `Loja.ip_banco_12`) | Bloqueia qualquer integração |
| R-03 | Regras do TC estão **fixas no código**; `RegraRedeEquipamento` (offsets/política) não é lida | Cadastro de regras no admin não tem efeito |
| R-04 | Só `TC` coberto; `TipoEquipamento` não aponta para regra (ADR-055) | Demais tipos (PDV, CONSULTA_PRECO…) sem validação |
| R-05 | Grupo oficial citado no template, sem documento | Contrato de referência ausente |
| R-06 | ARCHITECTURE.md descreve `validar_ip(ip) → bool` e consumo por `chamados/` | Doc oficial diverge do código |
| R-07 | Template de grupos cita perfil `RD_SEGMENTADO`; enum é `SEGMENTADO` | Nomenclatura inconsistente |
| R-08 | `docs/redes/README.md` aponta para `rede-grupos.md` e `todo-arquitetural.md` (não existem); `validacao-ip-mvp.md` cita `test_validacao_ip.py` (hoje `test_services_validacao_ip_tc.py`) | Links quebrados |
| R-09 | Número ADR-046 usado duas vezes (redes e reorganização do DECISIONS) | Já registrado anteriormente |
| R-10 | Lacunas de teste: SEGMENTADO com finais intermediários, formato inválido, perfil desconhecido, tipo ≠ TC, `classificar_ip` sem match; nenhum teste dos models (unicidade perfil+codigo) | Contrato parcialmente protegido |

## 4. Decisões necessárias antes de planejar

- [CONFIRMAR] **Objetivo do "início" do app redes** (ver opções na conversa / próxima seção do plano).
- [CONFIRMAR] Fonte do `base_ip` da loja: `Loja.ip_banco_12` ou campo próprio.
- [CONFIRMAR] Onde o perfil de rede fica: `Loja`, `Projeto` ou ambos (o TODO cita "loja/projeto").
- [CONFIRMAR] Conteúdo do primeiro grupo oficial (itens, offsets, hostname) — hoje só existe na cabeça de quem opera.
- [CONFIRMAR] Tipos de equipamento e regras reais além de TC.

## 5. Direção definida (2026-12-04)

Jonas definiu o objetivo: validar **IP, Máscara e Gateway** com **resultado estruturado por campo**
(informado, esperado, regra aplicada, status `VALIDO`/`DIVERGENTE`/`REGRA_INEXISTENTE`/`AVISO`).
Contrato registrado no **ADR-066 (Proposto)**, com as pendências listadas nele.
