# ADR-076 — Coleta de MAC de ativos com IP manual (NAC)

- **Data:** 2026-12-05
- **Status:** Proposto
- **Relacionados:** ADR-064 (snapshot), ADR-070 (chave do item de rede), ADR-071, ADR-075

## Contexto

Equipamentos com IP manual serão monitorados via NAC, que identifica dispositivos pelo MAC. A coleta é
opcional nesta etapa, aparece só para itens com IP manual e não bloqueia o Gate 2. Auditoria em
`docs/execucao/coleta-mac.md`: não há entidade de ativo (o ativo é o texto `InstalacaoItem.ativo`), não há flag de
"IP manual" e não há noção de interface de rede.

## Proposta

1. **Quando o campo MAC aparece** — item rastreável (`tem_ativo`) **no escopo de rede** do Chamado
   (`deve_configurar` + equipamento configurável) **cujo tipo tem regra de rede** (`chave_item_rede` no snapshot).
   Ter regra de rede = IP fixo calculado (ADR-075) = IP manual. Informação explícita do Cadastro, já preservada no
   snapshot; nada baseado em nome ou categoria.
   - Alternativa B: flag nova no `TipoEquipamento` (ex.: "monitorado via NAC") + snapshot. Útil se existir item
     com IP fixo que **não** deve ter MAC coletado (ex.: AP, switch, FortiGate).
2. **Onde o MAC fica** — campo `mac` no `InstalacaoItem` (dono: `chamados/`), junto de `ativo` e `numero_serie`.
   Formato normalizado `AA:BB:CC:DD:EE:FF` (aceita `-`, `.` ou sem separador na digitação).
   Não se cria cadastro independente de MAC nem entidade de ativo nesta etapa.
3. **MAC já registrado** — consulta aos `InstalacaoItem` do **mesmo ativo** (texto, normalizado) em outros Chamados;
   o mais recente aparece para o técnico como "MAC já registrado" e pode ser reaproveitado.
4. **Conflito** — salvar um MAC que já está registrado para **outro ativo** é recusado com mensagem citando o ativo e
   o Chamado. Nunca associação silenciosa.
5. **Persistência** — gravado no mesmo salvamento de Ativo/Série (os dois caminhos de gravação da execução passam a
   usar um serviço único em `chamados/`); sobrevive à liberação da sessão porque é campo do item.
6. **Histórico** — a projeção (`itens_snapshot` e `HistoricoAtivoTimeline`) passa a levar o MAC. Não é segunda fonte:
   é cópia gerada na finalização a partir do item.
7. **Gate 2** — ausência de MAC não bloqueia.
8. **Uma interface por ativo** nesta etapa: o MAC é o da interface que recebe o IP configurado.

## Pontos para o Jonas

- [CONFIRMAR] Critério de exibição: **(A) tipo com regra de rede** (recomendado: já é explícito e está no snapshot) ou
  **(B) flag nova "monitorado via NAC"** no tipo? (B) é necessário se AP/switch/FortiGate não devem ter MAC.
- [CONFIRMAR] Mesmo ativo com **MAC diferente** do já registrado (ex.: placa trocada): aceitar e mostrar o anterior
  (recomendado) ou exigir confirmação explícita?
- [CONFIRMAR] Uma interface por ativo nesta etapa (recomendado)? Equipamentos com cabo + Wi-Fi ficam para depois.
- [CONFIRMAR] Identidade do ativo para "mesmo ativo": o texto **Ativo** (recomendado, é o que a timeline usa) ou o par
  Ativo + Nº de série?
- [CONFIRMAR] Documentação: atualizar o REQUIREMENTS do **Project** (numeração RF-05 Execução / RF-11 Rastreabilidade)
  e alinhar o do repositório a ele (tarefa docs-sync) antes de registrar o MAC?

## Consequências (se aceito como proposto)

- Migração simples (um campo no item); nenhuma tabela nova.
- Unificação dos dois caminhos de gravação da execução (resolve parte da dívida O-01).
- RF-11 precisa ser ajustado: hoje promete ID interno de ativo que o código não tem.
