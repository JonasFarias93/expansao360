# ADR-049 — Regras MVP para tipo TC por perfil de rede (LEGACY vs SEGMENTADO)

**Data:** 2026-02-04  
**Status:** Substituído pelo ADR-067 e ADR-068 (2026-12-04)

## Decisão (original)
Definir regras MVP para o tipo `TC`, variando conforme o perfil de rede (`LEGACY_FLAT` / `SEGMENTADO`):
finais aceitos e rejeitados por perfil.

## Atualização — 2026-12-04

Os **valores** desta regra (finais aceitos/rejeitados) foram **removidos do repositório**, que é público (ADR-068).
A regra passou a ser **dado**: vive no arquivo local de regras de rede (fora do Git) e na planilha privada de regras,
com origem rastreável. O código que a implementava foi removido; o motor genérico (ADR-066) a aplica a partir dos dados.

## Contexto
A transição de rede “flat” para “segmentada” altera o range esperado de IP por tipo.
O sistema precisa refletir isso de forma explícita e testável.

## Consequências
- Nenhum valor de endereçamento real no código ou na documentação pública.
- Mudança de regra = mudança de dado, sem alterar código.
