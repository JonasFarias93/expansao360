# Motor de validação de rede (IP, Máscara, Gateway)

Contrato **as-is** do motor genérico definido no ADR-066 e no ADR-067.

- Implementação: `web/redes/services/validacao_rede.py` (puro: sem Django, sem banco)
- Testes: `web/redes/tests/test_services_validacao_rede_{ip,mascara_gateway,resultado}.py`
- Fixture: `web/redes/tests/_regras_fixture.py` — **valores arbitrários, não são regras reais**

---

## Entrada

```python
validar_configuracao_rede(
    contexto: ContextoLoja,              # perfil da loja + IP da rede da loja
    regra: RegraEndereco | None,         # regra aplicável (dado, vindo da planilha)
    informado: ConfiguracaoInformada,    # ip, mascara, gateway como o técnico digitou
    *, numero_logico: int | None = None, # instância do item (SEQUENCIAL)
) -> ResultadoValidacaoRede
```

| Tipo | Campos |
|---|---|
| `ContextoLoja` | `perfil` (`LEGACY_FLAT`/`SEGMENTADO`/`None`), `rede_base` (um IP da rede da loja; o motor usa o /24) |
| `RegraEndereco` | `grupo`, `item`, `perfil`, `politica`, `origem`, `final`, `faixa_inicio`, `faixa_fim`, `prefixo_mascara`, `gateway_final`, `reservados` |
| `OrigemRegra` | `planilha`, `aba`, `linha_id` → `"planilha/aba/ID"` |
| `ConfiguracaoInformada` | `ip`, `mascara`, `gateway`, `hostname` (opcional na chamada) |

A **busca** da regra aplicável (por loja, grupo, item, perfil) não faz parte do motor:
será construída junto com os modelos, a partir da primeira aba real da planilha (ADR-067).

## Saída

`ResultadoValidacaoRede.campos` traz sempre quatro `ResultadoCampo`, na ordem IP, MASCARA, GATEWAY, HOSTNAME:

| Atributo | Conteúdo |
|---|---|
| `campo` | `IP`, `MASCARA`, `GATEWAY`, `HOSTNAME` |
| `informado` | exatamente o que foi digitado |
| `esperado` | ex. fictícios: `10.20.30.17`, `10.20.30.40–55`, `/26`, ou `None` sem regra |
| `status` | `VALIDO`, `DIVERGENTE`, `REGRA_INEXISTENTE`, `AVISO` |
| `regra` | `grupo/item · perfil · política · origem planilha/aba/ID` |
| `motivo` | código padronizado (tabela abaixo) |
| `sugestao` | opcional (ex.: typo) |

`status_geral`: `DIVERGENTE` > `REGRA_INEXISTENTE` > `AVISO` > `VALIDO`.

## Regras do motor (genéricas, por dado)

| Situação | Status | Motivo |
|---|---|---|
| Sem regra | todos `REGRA_INEXISTENTE` | `SEM_REGRA` |
| Loja sem perfil (com ou sem regra encontrada) | todos `REGRA_INEXISTENTE` | `PERFIL_LOJA_NAO_DEFINIDO` |
| Regra de outro perfil (loja segmentada só segue segmentação, e vice-versa) | todos `REGRA_INEXISTENTE` | `REGRA_DE_OUTRO_PERFIL` |
| Rede base da loja ausente/inválida | IP e Gateway `REGRA_INEXISTENTE` | `REDE_BASE_NAO_DEFINIDA` |
| Regra sem dado para o campo (ex.: sem máscara) | campo `REGRA_INEXISTENTE` | `SEM_REGRA_PARA_CAMPO` |
| Campo vazio com regra | `DIVERGENTE` | `CAMPO_NAO_INFORMADO` |
| Formato inválido | `DIVERGENTE` | `INVALID_IP_FORMAT` / `INVALID_MASCARA_FORMAT` |
| IP/Gateway fora do /24 da loja (ADR-048) | `DIVERGENTE` | `PREFIX_MISMATCH` |
| Final reservado | `DIVERGENTE` | `IP_RESERVADO` |
| `OFFSET_FIXO` diferente | `DIVERGENTE` | `IP_DIVERGENTE` |
| `OFFSET_FIXO` com dígito repetido a mais (ex. fictício `.177` vs `.17`, ADR-050) | `AVISO` | `TYPO_WARNING` |
| `FAIXA` fora | `DIVERGENTE` | `IP_FORA_DA_FAIXA` |
| `SEQUENCIAL` sem número lógico | `DIVERGENTE` | `NUMERO_LOGICO_AUSENTE` |
| `SEQUENCIAL` com número lógico abaixo do `numero_logico_inicial` da linha | `REGRA_INEXISTENTE` | `NUMERO_LOGICO_FORA_DA_REGRA` |
| `SEQUENCIAL` além do fim da faixa | `REGRA_INEXISTENTE` | `FAIXA_ESGOTADA` |
| Máscara diferente (aceita `/26`, `26`, `255.255.255.192`) | `DIVERGENTE` | `MASCARA_DIVERGENTE` |
| Gateway diferente | `DIVERGENTE` | `GATEWAY_DIVERGENTE` |
| Hostname diferente (padrão sigla + número; `{nn}` = número lógico com 2 dígitos; sem diferenciar maiúsculas) | `DIVERGENTE` | `HOSTNAME_DIVERGENTE` |
| Item numerado sem número lógico (hostname com `{nn}`) | `DIVERGENTE` | `NUMERO_LOGICO_AUSENTE` |

Um campo inválido não impede a avaliação dos outros.
Dígito **omitido** (ex. `.1` vs `.17`) é `DIVERGENTE`, não aviso: costuma ser outro endereço válido (ex.: gateway).

## Regras: arquivo local (ADR-068)

- `redes.services.regras_rede.carregar_regras_configuradas()` lê o arquivo apontado por `REDES_REGRAS_ARQUIVO`
  (`.env`); sem a variável devolve um conjunto vazio.
- `ConjuntoRegras.regra_para(chave, perfil, numero_logico)` → a linha da chave (item de rede, ADR-070) que cobre
  a instância. Linhas fixas cobrem uma instância cada; SEQUENCIAIS cobrem um intervalo. Sem número: fixo usa a
  instância 1; numerado devolve a primeira linha (validação acusa `NUMERO_LOGICO_AUSENTE`). `None` se nenhuma cobre.
- A chave vem de `cadastro.TipoEquipamento.chave_item_rede` (texto; vazio = sem regra).
- `ConjuntoRegras.regra(item_id)` → `RegraEndereco` (máscara/gateway herdados do grupo, sobrescrevíveis no item;
  origem `planilha (versão)/Endereçamento/ID`).
- `ConjuntoRegras.rede_base(bandeira, codigo)` → rede /24 da loja, para `ContextoLoja.rede_base`.
- `ConjuntoRegras.contexto_loja(perfil=, bandeira=, codigo_historico=)` → `ContextoLoja` a partir dos dados do cadastro:

  | Contexto | Origem no cadastro (`cadastro.Loja`) |
  |---|---|
  | bandeira | `logomarca` (salvo em maiúsculas) |
  | código histórico | `hist` (texto; aceita só dígitos) |
  | perfil | `perfil_rede` — marcado à mão, transitório (ADR-069); vazio = não definido |

  O Java (`Loja.codigo`) não entra na rede nem no hostname. Quem chama (consumidor) lê a `Loja`;
  `redes` não importa `cadastro`. Segundo a operação, o `ip_banco_12` não diverge da rede calculada.
- Item com governança `Pendência` → todos os campos `REGRA_INEXISTENTE`, motivo `REGRA_PENDENTE`, sugestão citando a pendência.
- Formato e configuração: `web/redes/regras/README.md`. Exemplo fictício: `web/redes/regras/regras-rede.example.json`.

## Fora desta fatia

- Busca da regra e modelos de dados (grupos, itens, reservas, exceções, origem) — a partir da planilha.
- Importação da planilha.
- Máscara/gateway informados no item do Chamado e consumo no setup/finalização (ADR-056).
- CIDR como campo validado.
