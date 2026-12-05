# ADR-069 — Perfil de rede da Loja: preenchido à mão e transitório

- **Data:** 2026-12-05
- **Status:** Substituído em parte (ADR-074: campo vira `segmentacao`, deixa de ser transitório)
- **Relacionados:** ADR-066, ADR-067, ADR-068

## Decisão

1. `cadastro.Loja` ganha o campo **`perfil_rede`**, preenchido **manualmente** (cadastro de lojas e admin):

   | Valor | Rótulo |
   |---|---|
   | `""` (padrão) | Não definido |
   | `LEGACY_FLAT` | Não segmentada (legado) |
   | `SEGMENTADO` | Segmentada |

2. **Não definido** é o padrão para todas as lojas existentes. Sem perfil, a validação de rede resulta em
   `REGRA_INEXISTENTE / PERFIL_LOJA_NAO_DEFINIDO` — o sistema não assume um perfil.
3. A **importação de lojas não altera** `perfil_rede`: o valor marcado à mão é preservado em reimportações.
4. `cadastro` não importa `redes` (Registry não conhece Operation): as opções ficam no próprio `cadastro`,
   com os **mesmos valores** usados pelo motor de validação (`LEGACY_FLAT`, `SEGMENTADO`). O consumidor
   repassa o valor da Loja para `redes`.
5. **Campo transitório.** As redes não segmentadas vão deixar de existir. Quando todas as lojas forem segmentadas,
   o campo poderá ser removido e o perfil `SEGMENTADO` passa a ser o único (novo ADR na época).

## Contexto

O perfil de rede (ADR-066) define qual conjunto de regras a loja segue. Ele não está na planilha de importação
de lojas e não há regra para calculá-lo. Como a convivência entre os dois perfis é temporária, a opção mais simples
é a marcação manual.

## Consequências

### Positivas
- Nenhuma loja é validada com o perfil errado: sem marcação, a validação diz que não há regra.
- Reimportar lojas não apaga o trabalho manual.
- Remoção futura simples: um campo, sem dependências em `redes`.

### Negativas / Trade-offs
- Depende de alguém marcar cada loja; lojas não marcadas ficam sem validação de rede.
- Os valores são repetidos em `cadastro` e em `redes` (texto igual nos dois lados), sem import entre eles.
