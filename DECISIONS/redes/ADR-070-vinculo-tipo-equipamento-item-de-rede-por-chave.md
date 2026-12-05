# ADR-070 — Vínculo TipoEquipamento → item de rede por chave (com instância)

- **Data:** 2026-12-05
- **Status:** Aceito (item 2 alterado pelo ADR-072)
- **Substitui:** ADR-055 (FK opcional para `RegraRedeEquipamento`)
- **Relacionados:** ADR-066, ADR-067, ADR-068, ADR-069

## Decisão

1. **O vínculo fica no cadastro, uma vez só (opção A).** `cadastro.TipoEquipamento` ganha o campo de texto
   **`chave_item_rede`** (ex. fictício: `ITEM`), que identifica o item de rede daquele tipo.
   Vazio = tipo sem regra de rede (a validação resulta em `REGRA_INEXISTENTE`).
2. **Texto, não FK.** As regras reais não estão no banco (ADR-068) e `cadastro` não pode depender de `redes`
   (Registry não conhece Operation). O valor é comparado sem diferenciar maiúsculas/minúsculas.
3. **Cada linha de regra (aba Endereçamento) passa a ter:**
   - **`chave`** — o item de rede ao qual a linha pertence. Várias linhas podem ter a mesma chave;
   - **`numero_logico_inicial`** — a primeira instância coberta pela linha:
     - item **fixo** (`OFFSET_FIXO`/`FAIXA`): cobre exatamente essa instância (padrão 1);
     - item **numerado** (`SEQUENCIAL`): cobre do inicial até o fim da faixa.
4. **Busca:** `ConjuntoRegras.regra_para(chave, perfil, numero_logico)` devolve a linha da chave, no perfil da loja,
   que cobre a instância. Sem número informado: item fixo usa a instância 1; item numerado devolve a primeira linha
   (e a validação acusa `NUMERO_LOGICO_AUSENTE`).
5. Linhas da mesma chave e perfil **não podem cobrir a mesma instância** — o carregamento recusa.
6. O técnico informa só o **número da instância** (ex.: PDV 3); o item vem do tipo de equipamento do Chamado.

## Contexto

O Chamado sabe o equipamento e o tipo de cada item, mas não qual regra de rede se aplica. Escolher a regra
na hora do setup (opção B) repetiria a decisão em cada Chamado e abriria espaço para erro. O ADR-055 previa uma FK
para `RegraRedeEquipamento`, mas as regras passaram a ser dados de um arquivo local (ADR-067/068).

Itens fixos com mais de uma unidade (duas impressoras do mesmo tipo, por exemplo) têm finais diferentes por unidade;
por isso a instância vale também para linhas fixas.

## Consequências

### Positivas
- Uma configuração por tipo de equipamento; o setup não pede escolha de regra.
- A chave coincide com a sigla de hostname, o que facilita conferir a planilha.
- Sem dependência entre `cadastro` e `redes`.

### Negativas / Trade-offs
- Chave digitada no cadastro pode não existir no arquivo de regras → `REGRA_INEXISTENTE` (sem erro de integridade no banco).
- As tabelas `PerfilRede` e `RegraRedeEquipamento` de `redes` (ADR-051/052) ficam sem uso; remoção a avaliar.
