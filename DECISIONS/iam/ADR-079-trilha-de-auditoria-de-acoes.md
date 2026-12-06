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
5. A tela de consulta fica na Central de Histórico (página Auditoria) e exige a mesma capability do
   Histórico, `historico.visualizar` (decisão do Jonas, 2026-12-06) — sem capability própria.

## Consequências

- `iam/` grava a auditoria no próprio ponto de decisão de permissão — sem signals entre apps.
- Volume de linhas cresce com o uso: índice por (`ocorrido_em`), (`usuario`, `ocorrido_em`) e
  (`entidade`, `registro_id`); política de retenção fica para depois.

## Implementação (2026-12-06)

- `iam.AuditoriaAcao` (`iam/migrations/0003`), somente inserção; admin somente leitura.
- `iam.middleware.AuditoriaMiddleware` (último da lista em `settings.MIDDLEWARE`) grava:
  - **NEGADO** em toda resposta 403, qualquer método. `detalhe.motivo` = `capability` (faltou a
    permissão, com o código em `capability`) ou `regra` (ex.: sessão ativa exigida);
  - **PERMITIDO** em toda escrita (POST/PUT/PATCH/DELETE) autenticada — o status final fica em
    `status_http` (um 400 de validação continua PERMITIDO: o IAM liberou, a regra recusou);
  - **ERRO** quando a escrita termina em exceção (500), com o nome da exceção.
  - Não grava leituras permitidas, 405, login/logout, nem requisições anônimas redirecionadas ao login.
- Cobertura da lista de ações aprovada (Jonas, 2026-12-06): as ações exigem capability via
  `CapabilityRequiredMixin` (abertura, itens, gates, finalização, cancelamento, evidências, cadastro,
  usuários/capabilities), view de função (`exigir_capability`) ou serviço (`CapabilityNegada`) — todas
  passam pelo middleware. Mudança de prioridade e geração de RETORNO ainda não têm tela; ao serem
  criadas, já entram.
- `CapabilityNegada(PermissionDenied)` carrega a capability que faltou; `marcar_negacao()` para views
  que respondem 403 sem exceção. `iam/` não importa apps de cima: a entidade vem do nome do parâmetro
  da URL (`chamado_id` → `chamados.Chamado`, `item_id`, `evidencia_id`, `user_id`, `pk` + model da view).
- Falha ao gravar a auditoria é logada e não derruba a requisição.
- IP = `REMOTE_ADDR`. O IP não é dado crítico para a auditoria (decisão do Jonas, 2026-12-06):
  não há ajuste para proxy reverso.
- Consulta: `/historico/auditoria/` (filtros por usuário, resultado, ação, capability, entidade,
  registro e período) e seção "Auditoria do chamado" na consulta do Chamado.

