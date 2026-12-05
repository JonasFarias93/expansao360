# ADR-066 — Resultado estruturado da validação de rede (IP, Máscara, Gateway)

- **Data:** 2026-12-04
- **Status:** Proposto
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
   | `AVISO` | atende ou quase atende, mas há indício de erro (ex.: typo `.111` vs `.11`, ADR-050) — não bloqueia por si |

4. O resultado agrega os três campos e expõe um **status geral** derivado deles,
   sem esconder o detalhe por campo. [CONFIRMAR] precedência proposta:
   `DIVERGENTE` > `REGRA_INEXISTENTE` > `AVISO` > `VALIDO`.
5. **Bloquear ou não** continua sendo decisão do consumidor (setup ou finalização do Chamado — ADR-056).
   O serviço de redes só diagnostica.
6. Comparação normalizada, exibição fiel ao informado:
   - Máscara aceita prefixo (`/25`) ou notação decimal (`255.255.255.128`) e compara pelo prefixo.
   - Gateway e IP comparados como IPv4 completo; a UI pode exibir só o final (ex.: `.126`).
   - Formato inválido em um campo resulta em `DIVERGENTE` com motivo `INVALID_*_FORMAT`, sem impedir a análise dos outros campos.

### Exemplo ilustrativo (valores não são regra)

| Campo | Informado | Esperado | Status |
|---|---|---|---|
| IP | 10.244.239.5 | 10.244.239.5 | VALIDO |
| Máscara | /24 | /25 | DIVERGENTE |
| Gateway | .222 | .126 | DIVERGENTE |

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

## Pendências para aceitar este ADR

- [CONFIRMAR] Precedência do status geral (item 4).
- [CONFIRMAR] Onde ficam máscara/gateway esperados: no perfil (padrão) com sobrescrita por item de grupo, como no template do ADR-057?
- [CONFIRMAR] Fonte do IP base da loja (`Loja.ip_banco_12` ou campo próprio) e onde fica o perfil de rede (Loja/Projeto).
- [CONFIRMAR] Destino do contrato do ADR-046: as funções atuais passam a usar o resultado novo, ou permanecem como estão?
- [CONFIRMAR] Nomenclatura em PT-BR para os tipos novos (ADR-006), ex.: `ResultadoValidacaoRede`, `ResultadoCampo`, `StatusCampo`,
  embora o módulo atual use nomes em inglês (`ValidationResult`, `Severity`).
- [CONFIRMAR] Regra real de pelo menos um grupo (ex.: `RETAGUARDA_LOJA`) para servir de primeiro caso de teste.
