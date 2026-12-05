# ADR-066 — Resultado estruturado da validação de rede (IP, Máscara, Gateway)

- **Data:** 2026-12-04
- **Status:** Aceito (2026-12-04)
- **Relacionados:** ADR-046, ADR-047, ADR-048, ADR-049, ADR-050, ADR-053, ADR-056, ADR-057

## Decisão

1. A validação de configuração de rede de um equipamento passa a cobrir **três campos**:
   **IP**, **Máscara** e **Gateway**.
2. O resultado **não é booleano**. Para cada campo o serviço informa:

   | Atributo | Significado |
   |---|---|
   | `campo` | `IP`, `MASCARA` ou `GATEWAY` |
   | `informado` | valor recebido, como foi informado |
   | `esperado` | valor (ou faixa/conjunto) definido pela regra; `None` quando não há regra |
   | `status` | `VALIDO`, `DIVERGENTE`, `REGRA_INEXISTENTE` ou `AVISO` |
   | `regra` | identificação da regra aplicada (perfil de rede + grupo/item + política), para auditoria |
   | `motivo` | reason padronizado (ADR-047), curto e testável |
   | `sugestao` | opcional, texto para o usuário |

3. Significado dos status:

   | Status | Quando |
   |---|---|
   | `VALIDO` | o informado atende à regra |
   | `DIVERGENTE` | existe regra e o informado não a atende |
   | `REGRA_INEXISTENTE` | não há regra cadastrada para o campo naquele contexto (perfil / grupo / tipo) |
   | `AVISO` | atende ou quase atende, mas há indício de erro (ex.: dígito repetido a mais, ADR-050) — não bloqueia por si |

4. O resultado agrega os três campos e expõe um **status geral** derivado deles,
   sem esconder o detalhe por campo, pela precedência
   `DIVERGENTE` > `REGRA_INEXISTENTE` > `AVISO` > `VALIDO`.
5. **Bloquear ou não** continua sendo decisão do consumidor (setup ou finalização do Chamado — ADR-056).
   O serviço de redes só diagnostica.
6. Comparação normalizada, exibição fiel ao informado:
   - Máscara aceita prefixo (`/26`) ou notação decimal (`255.255.255.192`) e compara pelo prefixo.
   - Gateway e IP comparados como IPv4 completo; a UI pode exibir só o final (ex.: `.62`).
   - Formato inválido em um campo resulta em `DIVERGENTE` com motivo `INVALID_*_FORMAT`, sem impedir a análise dos outros campos.

### Exemplo ilustrativo (valores fictícios, não são regra)

| Campo | Informado | Esperado | Status |
|---|---|---|---|
| IP | 10.0.0.5 | 10.0.0.5 | VALIDO |
| Máscara | /24 | /26 | DIVERGENTE |
| Gateway | .200 | .62 | DIVERGENTE |

Status geral: `DIVERGENTE`.

## Contexto

O contrato do ADR-046 (`ValidationResult(is_valid, reason, severity, suggestion)`) responde apenas
"válido ou não" para o IP. Na operação, o técnico precisa saber **qual campo** está errado,
**o que era esperado** e **por qual regra**, e a auditoria precisa reproduzir a decisão.
Máscara e gateway hoje não são validados nem registrados.

## Consequências

### Positivas
- Diagnóstico campo a campo, explicável ao técnico e auditável.
- "Regra inexistente" fica explícita, em vez de ser confundida com erro ou acerto.
- Base para o enforcement do ADR-056 sem acoplar a decisão de bloqueio ao domínio de redes.

### Negativas / Trade-offs
- Exige que as regras tenham **máscara e gateway esperados** por perfil/grupo/item — hoje
  `PerfilRede` e `RegraRedeEquipamento` não têm esses dados (ADR-057 os prevê só no template).
- Exige que o item do Chamado registre **máscara e gateway informados** — hoje `InstalacaoItem` só tem `ip`.
- Convive com o contrato do ADR-046 até decisão sobre ele.

## Decisões tomadas (2026-12-04)

- **Precedência do status geral:** aceita (item 4).
- **Máscara/gateway esperados:** seguem o ADR-057 — padrão definido no perfil de rede, com sobrescrita
  documentada no item do grupo.
- **Perfil de rede fica na Loja.** Uma loja `SEGMENTADO` segue todas as regras da segmentação;
  uma loja não segmentada segue as regras de não segmentação. Não há mistura de perfis numa loja.
- **Nomenclatura:** tipos novos em PT-BR (ADR-006): `ResultadoValidacaoRede`, `ResultadoCampo`, `StatusCampo`.
- **Regras:** serão desenhadas pelo Jonas em planilha e implementadas aos poucos, como **dados**
  com origem rastreável — ver ADR-067.

## Implementação

- Motor genérico: `web/redes/services/validacao_rede.py` — contrato em `docs/redes/motor-validacao-rede.md`.
- Primeira fatia (2026-12-04): resultado por campo, políticas `OFFSET_FIXO`/`FAIXA`/`SEQUENCIAL`, reservas,
  perfil da loja, rede base, typo. Sem modelos, sem importação, sem consumo pelo Chamado.

## Atualização — 2026-12-05: campo HOSTNAME

O resultado passa a ter **quatro campos**: IP, Máscara, Gateway e **Hostname**.
Padrão único para todas as bandeiras: **sigla do tipo + número com 2 dígitos** (ex. fictício: `ITEM01`).
A sigla é dado da regra (`hostname`): literal para item fixo, ou modelo com `{nn}` para item numerado,
que recebe o número lógico da instância. Comparação sem diferenciar maiúsculas/minúsculas e espaços nas pontas.

## Pendências resolvidas (2026-12-04)

- **Destino do contrato do ADR-046:** opção (a) — as funções antigas foram removidas (não tinham consumidores);
  o motor deste ADR é o único contrato. As regras do TC viraram dado (ADR-067/068).
- **Rede base da loja:** calculada a partir de bandeira + código, pelas regras locais (ADR-068).
  A conferência com `Loja.ip_banco_12` é pendência de dado na planilha privada.
