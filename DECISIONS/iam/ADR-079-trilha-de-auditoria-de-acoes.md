# ADR-079 — Trilha de auditoria de ações

- **Data:** 2026-12-06
- **Status:** Aceito (escopo de ações a detalhar na V4)
- **Relacionados:** RF-10 §Auditoria; ADR-023, ADR-024; ADR-078; checklist do Histórico (H-13)

## Contexto

RF-10 exige rastrear quem executou cada ação. Hoje só existem logs específicos
(`ExecutionSessionLog`, `ItemConfiguracaoLog`) — não há trilha geral, nem registro de acesso negado.
Histórico operacional (o que aconteceu com Chamados, lojas e ativos) e auditoria (quem fez o quê no
sistema) são coisas diferentes.

## Decisão

1. **Model `iam.AuditoriaAcao`**, somente inserção: `ocorrido_em`, `usuario` (null para anônimo),
   `capability`, `acao`, `entidade` (ex.: `chamados.Chamado`), `registro_id`, `resultado`
   (`PERMITIDO` | `NEGADO` | `ERRO`), `detalhe` (JSON curto), `ip`.
2. **Acessos negados são registrados** (decisão do Jonas, 2026-12-06): toda negação por capability
   (HTTP 403 no `CapabilityRequiredMixin` / decorators) gera uma linha `NEGADO`.
3. **Ações permitidas registradas** são as que exigem capability de escrita (RF-10: abrir, editar itens,
   alterar prioridade, executar, gates, finalizar, gerar retorno, cadastro). A lista final é fechada na V4.
4. **Proteção**: sem update/delete pela aplicação (`save` só cria; `delete` bloqueado); admin somente
   leitura; sem capability que permita editar.
5. A tela de consulta fica na Central de Histórico (página Auditoria), exigindo `historico.visualizar`.
   [CONFIRMAR] se a página de auditoria deve exigir capability própria (ex.: `auditoria.visualizar`).

## Consequências

- `iam/` grava a auditoria no próprio ponto de decisão de permissão — sem signals entre apps.
- Volume de linhas cresce com o uso: índice por (`ocorrido_em`), (`usuario`, `ocorrido_em`) e
  (`entidade`, `registro_id`); política de retenção fica para depois.
