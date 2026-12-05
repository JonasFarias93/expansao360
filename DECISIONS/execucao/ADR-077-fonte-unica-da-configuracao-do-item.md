# ADR-077 — Fonte única da configuração do item (marcar e desfazer)

- **Data:** 2026-12-05
- **Status:** Aceito
- **Relacionados:** ADR-045 (EM_CONFIGURACAO), PR5/PR6 (configurado_em), ADR-075 (rede calculada)

## Contexto

O item do Chamado guarda a configuração em dois lugares que não conversam:

| Campo | Quem grava | Quem lê |
|---|---|---|
| `configurado_em` / `configurado_por` | botão "Marcar configurado" (único caminho na tela) | finalização (`validar_finalizacao`), botão e rodapé do card |
| `status_configuracao` | view `item_set_status_configuracao` (sem tela que a use; capability fora do catálogo) | barra de progresso da execução, contador da fila, `Chamado.finalizar()` |

Consequência: depois de marcar um item, a barra de progresso e a fila continuam em 0 configurados.
Não existe "Desfazer": voltar o status não limpa `configurado_em`, então o item seguiria configurado.

## Decisão

1. **`status_configuracao` é a fonte da verdade.** `configurado_em` e `configurado_por` passam a ser a
   autoria da passagem para CONFIGURADO e só existem quando o status é CONFIGURADO.
2. **Um serviço único em `chamados/`** (`services/configuracao_item.py`) muda o status:
   - `marcar_configurado(item, user)`: status CONFIGURADO + autoria + log. Idempotente (não troca a autoria).
   - `desfazer_configuracao(item, user, motivo)`: exige motivo; status AGUARDANDO; limpa a autoria; log com motivo.
   - `definir_status(item, user, status, motivo)`: usado pela view de status; mesmas regras.
3. **Desfazer na tela de execução**: AJAX, com sessão ativa e a capability `execucao.chamado_editar`
   (a mesma de marcar). O motivo é digitado no próprio card (sem caixa de diálogo do navegador).
4. `InstalacaoItem.configurado` passa a refletir o status.
5. **Migração de dados**: item com `configurado_em` preenchido e status diferente de CONFIGURADO passa a
   CONFIGURADO (o único caminho que existia na tela era o botão). Item CONFIGURADO sem autoria fica como está.

## Consequências

- Progresso, fila e finalização passam a concordar.
- Cada marcar/desfazer gera `ItemConfiguracaoLog` (de → para, motivo, quem).
- A finalização continua exigindo o item configurado; a regra de IP não muda.
- Máscara e gateway ficam **somente leitura** na execução (decisão do Jonas, 2026-12-05): pelo ADR-075 são
  calculados pelo servidor e têm um único valor certo por item. Na execução só o IP é editável.
