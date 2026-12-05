# ADR-072 — Chave do item de rede escolhida das regras (dropdown)

- **Data:** 2026-12-05
- **Status:** Aceito
- **Altera:** ADR-070 (item 2: "cadastro não pode depender de redes")
- **Relacionados:** ADR-067, ADR-068, ADR-071

## Decisão

1. **O cadastro de tipos e categorias pode depender de `redes`** (decidido por Jonas em 2026-12-05).
   A dependência é `cadastro → redes`, só leitura das regras. `redes` continua sem importar `cadastro`.
2. **O `Equipamento` não é ligado a `redes`.** Ele pode ou não receber configuração: quem decide é o Chamado
   (`deve_configurar`), e a regra vem do tipo do item.
3. **`TipoEquipamento.chave_item_rede` é escolhida num dropdown** cujas opções vêm do arquivo de regras
   (`REDES_REGRAS_ARQUIVO`, ADR-068), uma por chave, no formato `CHAVE — item(ns) da planilha`.
   - Primeira opção: `— sem item de rede —` (vazio).
   - Valor salvo que não está mais nas regras continua como opção, marcado `(não está nas regras)`,
     para não ser apagado sem querer.
   - Sem arquivo de regras (ou arquivo inválido): o campo mostra só o vazio e o valor atual, e a tela avisa.
   - O formulário só aceita valores da lista (acaba o erro de digitação que só aparecia na abertura do Chamado).
4. O campo continua **texto** no banco (sem FK): as regras não estão no banco (ADR-068).
5. O admin segue como ferramenta técnica, com texto livre validado pelo model.

## Contexto

Com texto livre, uma chave digitada errada (ex.: `FARMA` em vez de `FARM`) era aceita no cadastro e só aparecia
como `SEM_REGRA` no gate da abertura (ADR-071). O ADR-070 evitou `cadastro → redes` por cautela; o Jonas
liberou a dependência para tipos e categorias, mantendo o equipamento fora.

## Consequências

- Regra nova na planilha + arquivo atualizado → aparece no dropdown sem mudar código.
- Ambiente sem arquivo de regras não consegue atribuir chave nova (só manter ou limpar).
- As opções são lidas do arquivo com cache pela data de modificação do arquivo.
