# ADR-050 — Typo warning não bloqueante (dígito repetido)

**Data:** 2026-02-04  
**Status:** Aceito (generalizado no motor do ADR-066, 2026-12-04)

## Decisão
Adicionar regra de **alerta de digitação** (não bloqueante):

- Quando o final informado tem **um dígito repetido a mais** em relação ao final esperado
  (exemplo fictício: `.177` quando o esperado é `.17`), retornar `AVISO / TYPO_WARNING` com sugestão.
- Dígito **omitido** não é tratado como typo: costuma ser outro endereço válido e aparece como divergência.

Essa regra **não invalida** o IP por si só — apenas alerta.

## Contexto
Erros de digitação em IP são comuns e caros operacionalmente.
Nem todo typo deve bloquear o fluxo, mas deve orientar o técnico.

## Consequências
- O técnico é alertado antes de finalizar.
- A regra é de forma (dígitos), não de equipamento: vale para qualquer item com final fixo.
- `TYPO_WARNING` é motivo oficial, testável e traduzível na UI.
