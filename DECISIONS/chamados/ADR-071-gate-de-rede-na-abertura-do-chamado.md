# ADR-071 — Gate de rede na abertura do Chamado

- **Data:** 2026-12-05
- **Status:** Aceito
- **Substitui:** ADR-056 (validação de IP bloqueante — proposto)
- **Relacionados:** ADR-064, ADR-066, ADR-067, ADR-068, ADR-069, ADR-070

## Decisão

1. **O Chamado só vai para a fila operacional (EM_ABERTURA → ABERTO) se a rede de todos os itens com
   configuração marcada estiver correta.** Vale para os dois caminhos de abertura: setup com kit e setup avulso.
2. **Escopo:** itens com `deve_configurar = True`. Itens sem configuração não são validados.
3. **Critério — bloqueia tudo que não for `VALIDO`:**

   | Resultado do campo | Abertura |
   |---|---|
   | `VALIDO` | libera |
   | `DIVERGENTE` | bloqueia |
   | `AVISO` | bloqueia |
   | `REGRA_INEXISTENTE` com motivo `SEM_REGRA_PARA_CAMPO` (a regra existe e deixa o campo vazio de propósito, ex.: hostname de item sem hostname) | libera |
   | `REGRA_INEXISTENTE` por qualquer outro motivo (sem regra, loja sem perfil, rede base, pendência, faixa esgotada, número fora da regra) | bloqueia |

   Sem arquivo de regras configurado (ADR-068), nenhum item configurável é liberado; a mensagem diz isso.
4. **O gate é regra de domínio de `chamados`** (service), usado pelas duas views de abertura e pela tela de setup,
   que mostra o motivo de cada bloqueio. `chamados` consome `redes` (ADR-066/067); `redes` não conhece `chamados`.
5. **O item do Chamado passa a registrar** o que o técnico informa — `numero_logico`, `mascara`, `gateway`, `hostname`
   (além do `ip` que já existe) — e guarda em snapshot a **chave do item de rede** (`chave_item_rede`), copiada do
   tipo de equipamento na criação do item (mesma lógica do ADR-064). O item não tem vínculo com `TipoEquipamento`.
6. **Duplicidade no mesmo Chamado bloqueia** (decidido por Jonas em 2026-12-05): dois itens no escopo com o mesmo
   IP (`IP_DUPLICADO`) ou o mesmo hostname (`HOSTNAME_DUPLICADO`) são bloqueados, e a mensagem cita o outro item.
   A conferência é só dentro do Chamado, não entre Chamados.
7. **Implementação:** o setup grava o que foi informado mesmo quando bloqueia (o técnico não perde o que digitou);
   `mascara`, `gateway` e `hostname` são texto validado pelo motor; `ip` segue `GenericIPAddressField`, e IP em
   formato inválido não é gravado e gera mensagem. Escopo efetivo: `deve_configurar` **e** equipamento configurável
   (snapshot), igual à regra que já existia na view.
8. Itens criados antes desta mudança ficam sem chave; se estiverem com configuração marcada num Chamado ainda
   EM_ABERTURA, a abertura é bloqueada até o setup ser refeito.

## Contexto

O motor de validação (ADR-066) e as regras reais (ADR-067/068/070) já existem, mas nenhum fluxo os usava.
Hoje o único bloqueio da abertura é "informe o IP" no setup com kit, escrito na view; o setup avulso
abre o Chamado sem exigir IP. A operação definiu que o Chamado só entra na fila com a abertura toda correta.

## Consequências

### Positivas
- A fila operacional só recebe Chamados com rede conferida campo a campo.
- Um único lugar decide a abertura; as duas views deixam de ter regras próprias.
- O técnico vê, por item e por campo, o informado, o esperado e o motivo.

### Negativas / Trade-offs
- Ambiente sem arquivo de regras não abre Chamado com item configurável.
- Loja sem perfil de rede (ADR-069) e tipo sem chave (ADR-070) passam a impedir a abertura até serem cadastrados.
- Chamados EM_ABERTURA existentes com item configurável precisam refazer o setup.
