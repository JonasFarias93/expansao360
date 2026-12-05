# Regras de rede — arquivo local (ADR-068)

O esquema **real** de endereçamento das lojas **não fica no Git**: o repositório é público.
Esta pasta é ignorada pelo Git por inteiro, exceto este `README.md` e o `regras-rede.example.json`.

## Como configurar

1. Gere o JSON real a partir da planilha privada de regras (mesma estrutura do exemplo).
2. Salve-o fora do repositório **ou** nesta pasta (ex.: `web/redes/regras/regras-rede.local.json` — será ignorado).
3. Aponte no `.env`:

   ```
   REDES_REGRAS_ARQUIVO=web/redes/regras/regras-rede.local.json
   ```

   Caminho relativo é resolvido a partir da raiz do repositório.

Sem a variável, o sistema funciona e toda validação de rede resulta em `REGRA_INEXISTENTE`.
Com a variável apontando para um arquivo ausente ou inválido, o carregamento falha com erro explícito.

Antes de commitar, confira: `git status` não pode listar nenhum arquivo desta pasta além destes dois.

## Estrutura

| Chave | Aba da planilha | Campos |
|---|---|---|
| `planilha`, `versao` | — | identificam a origem (entram no resultado da validação) |
| `rede_base[]` | Rede base | `id`, `bandeira`, `octeto1`, `octeto2_inicial`, `codigos_por_bloco`, `octeto2_limite` |
| `grupos[]` | Grupos (VLANs) | `id`, `perfil`, `vlan`, `nome`, `prefixo`, `gateway_final` |
| `itens[]` | Endereçamento | `id`, `chave`, `grupo`, `item`, `politica`, `final` ou `faixa_inicio`/`faixa_fim`, `numero_logico_inicial` (SEQUENCIAL, padrão 1), `hostname`, `reservados`, `prefixo`/`gateway_final` (opcionais, sobrescrevem o grupo), `governanca`, `pendencia` |

Rede base: `octeto2 = octeto2_inicial + (código − 1) // codigos_por_bloco`; `octeto3 = código % codigos_por_bloco`.

`chave` (obrigatória): o item de rede da linha — o mesmo texto do campo `chave_item_rede` do tipo de equipamento
no cadastro (ADR-070). Letras, dígitos, `_` ou `-`; sem diferenciar maiúsculas.
`numero_logico_inicial`: em linha fixa, é a instância da linha (padrão 1) — ex.: duas unidades do mesmo item,
cada uma com seu final; em linha SEQUENCIAL, é a primeira instância da faixa.

Um mesmo item pode ter **várias linhas SEQUENCIAIS**, cada uma cobrindo um intervalo de números lógicos
(ex.: instâncias 1–10 numa faixa, 11–20 em outra). Final esperado = `faixa_inicio + (número lógico − numero_logico_inicial)`.
Linhas da mesma chave que cobrem a mesma instância são recusadas no carregamento.

`hostname`: sigla do tipo + número com 2 dígitos, igual para todas as bandeiras. Item fixo usa o literal
(ex.: `SRV01`); item SEQUENCIAL usa `{nn}`, substituído pelo número lógico (ex.: `EST{nn}` → `EST03`).
Aceita letras, dígitos e hífen. Sem `hostname`, o campo resulta em `REGRA_INEXISTENTE`.

`governanca` aceita, por enquanto, `Regra oficial` e `Pendência`. Item `Pendência` resulta em `REGRA_INEXISTENTE`
com motivo `REGRA_PENDENTE`.
