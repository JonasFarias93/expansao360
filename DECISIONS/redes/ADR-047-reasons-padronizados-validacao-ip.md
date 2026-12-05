# ADR-047 — Reasons padronizados para validação/classificação de IP (MVP)

**Data:** 2026-02-04  
**Status:** Aceito (princípio) — lista de reasons substituída (2026-12-04)

## Decisão
Padronizar o campo `reason` retornado pelo serviço de redes como **strings curtas, consistentes e testáveis**.

Reasons MVP:

- `INVALID_IP_FORMAT`
- `PREFIX_MISMATCH` (não pertence à loja)
- `NOT_IMPLEMENTED`

Reasons específicos das regras do `TC` foram removidos junto com o serviço legado (2026-12-04),
porque descreviam valores reais de endereçamento (ADR-068).

Warning:
- `TYPO_WARNING`

## Contexto
Sem reasons padronizados, a aplicação tende a:

- gerar mensagens inconsistentes
- dificultar assert de testes
- dificultar observabilidade (logs/analytics)
- misturar regra de negócio com texto de UI

O domínio precisa devolver *códigos* (reasons) e permitir que UI traduza isso.

## Consequências
- Testes automatizados validam `reason` (contrato forte).
- UI pode mapear reasons para mensagens amigáveis.
- Mudanças em texto de mensagem não quebram regra de negócio.
- Novos reasons devem ser adicionados de forma incremental e versionada via ADR.

## Atualização — 2026-12-04

O princípio (códigos curtos, estáveis e testáveis) continua valendo. A lista vigente de motivos está em
`docs/redes/motor-validacao-rede.md` (motor do ADR-066).
