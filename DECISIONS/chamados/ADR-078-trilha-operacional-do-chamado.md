# ADR-078 — Trilha operacional do Chamado (status, finalização e evidência)

- **Data:** 2026-12-06
- **Status:** Aceito
- **Relacionados:** RF-08, RF-09, RF-11; ADR-077; `docs/auditoria/CHECKLIST_ALINHAMENTO_HISTORICO.md` (H-04, H-05, H-07)

## Contexto

O diagnóstico da Central de Histórico mostrou três fatos que o domínio não registra:

| Item | Lacuna | Consequência |
|---|---|---|
| H-05 | Não há registro das transições de status do Chamado | Liberação para execução e liberação de NF não têm data; a linha do tempo de status (RF-09 §2) não pode ser montada |
| H-04 | `Chamado` não guarda quem finalizou | `HistoricoExecucao.finalizado_por` é sempre `None`; RF-08 exige o responsável |
| H-07 | `EvidenciaChamado` não guarda quem anexou | RF-09 §4 exige o usuário que anexou |

O Histórico não pode criar esses dados — só projeta o que a operação registra.

## Decisão

1. **`chamados.ChamadoStatusLog`** (novo model em `chamados/`): uma linha por transição de status.
   - Campos: `chamado` (FK, CASCADE — o `seed_dev --reset` apaga Chamados de teste; em produção Chamado não é apagado), `de_status`, `para_status`, `ocorrido_em`, `usuario` (FK, null), `origem` (texto curto: view/serviço/comando).
   - Somente inserção: sem edição nem exclusão pela aplicação; admin somente leitura.
   - Gravado pelo próprio `Chamado.save()` quando o status persistido muda (inclusive na criação).
     Quem muda o status chama `chamado.definir_status(novo, usuario=..., origem=...)` antes do `save`;
     assim nenhuma transição fica sem registro, mesmo vinda de um caminho esquecido (fica sem autor).
     Nunca por signal em outro app. `QuerySet.update(status=...)` não é registrado — não usar em produção.
   - Chamados antigos não recebem transições inventadas: o log começa a partir da implantação.
2. **`Chamado.finalizado_por`** (FK `User`, null): gravado por `finalizar(usuario)`.
   - A projeção (`gerar_historico_execucao`) passa a ler `chamado.finalizado_por` — resolve o `None` do signal sem mudar o acoplamento (H-10 segue registrado).
3. **`EvidenciaChamado.criado_por`** (FK `User`, null): gravado no upload.
4. Registros anteriores ficam com usuário `null` e o Histórico mostra "não registrado".

## Consequências

- Linha do tempo de status completa para Chamados novos; pré-requisito da V3 (consulta por chamado).
- Três migrations em `chamados/` (um model novo e duas colunas nulas) — sem migração de dados.
- Todas as views/serviços que mudam status passam a informar o usuário; testes cobrem que cada transição gera exatamente um log.
- `historico/` só lê os novos campos; continua sem escrever em `chamados/`.

## Implementação (2026-12-06)

- `chamados/migrations/0009_trilha_operacional_adr078.py`
- Ponto único de finalização: `Chamado.registrar_finalizacao(usuario)` — usado pela tela e por `finalizar()`.
- **Bug corrigido junto:** a tela de finalização (`ChamadoFinalizarView`) só trocava o status; não gravava
  `finalizado_em`. Chamados antigos: `python manage.py preencher_finalizacao_legada [--aplicar]` (em `execucao/`)
  preenche data e responsável a partir da sessão encerrada com `FINALIZE`; sem essa sessão, fica como está.
- Projeção do histórico: o contexto do cadastro (loja, projeto, kit) fica congelado no primeiro encerramento;
  data e responsável são completados depois.
