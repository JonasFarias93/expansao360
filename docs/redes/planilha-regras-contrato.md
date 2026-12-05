# Contrato da planilha de regras de rede

Decisão: **ADR-067** (regras como dados, origem rastreável).
Status: **rascunho** — estrutura definida pelo Jonas em 2026-12-04, colunas propostas para validação.

A planilha é a fonte de autoria das regras. O sistema importa cada linha como configuração.
Para isso funcionar sem um `if` por equipamento, cada aba precisa seguir as regras abaixo.

---

## Regras gerais (todas as abas)

1. **Coluna `ID` obrigatória e estável.** Identifica a linha para sempre, mesmo se ela mudar de posição.
   Proposta: prefixo da aba + número, sem reutilizar (`GRP-001`, `ITM-014`, `RES-003`). [CONFIRMAR]
2. **Valores padronizados.** Perfis, políticas, severidades e tipos de governança usam só os valores listados
   (viram listas suspensas na planilha).
3. **Uma informação por coluna.** Nada de "`.X ou .Y (ver obs)`" numa célula: faixas e listas têm colunas próprias.
4. **Linha sem `ID` ou com valor fora do padrão** é rejeitada na importação, com o motivo no relatório.
5. **Coluna `Origem / Observação`** para registrar de onde veio a regra (documento, chamado, pessoa, data).

---

## Seções A e B

[CONFIRMAR] Não constam na definição recebida. Hipótese: A = Perfis de rede (máscara e gateway padrão por perfil),
B = Lojas (perfil de cada loja e rede base).

---

## C. Endereçamento por item

| Coluna | Conteúdo | Exemplo de valor |
|---|---|---|
| `ID` | estável | `END-001` |
| `Chave` | item de rede; liga ao tipo de equipamento do cadastro (ADR-070) | `ITEM` |
| `Grupo` | ID do grupo (seção D) | `GRP-001` |
| `Item` | nome do item no grupo | `Item A` |
| `Perfil` | `LEGACY_FLAT` ou `SEGMENTADO` | |
| `Nº lógico inicial (instância)` | fixo: a instância da linha (padrão 1); `SEQUENCIAL`: instância que recebe a `Faixa início`. Uma chave pode ter várias linhas, sem instâncias em comum | |
| `Política` | `OFFSET_FIXO`, `FAIXA` ou `SEQUENCIAL` (ADR-053) | |
| `Final esperado` | para `OFFSET_FIXO` | |
| `Faixa início` / `Faixa fim` | para `FAIXA` e `SEQUENCIAL` | |
| `Hostname` | sigla + número com 2 dígitos; `{nn}` para item numerado (ex.: `ITEM{nn}`), literal para item fixo (ex.: `ITEM01`) | |
| `Reservas` | finais reservados (um por linha na aba de reservas, ver F) | |
| `Exceções` | referência à exceção (ID da seção F) | |

## D. Grupos de rede

| Coluna | Conteúdo |
|---|---|
| `ID` | estável |
| `Grupo` | nome estável (ex.: `GRUPO_A`) |
| `Itens internos` | um item por linha na seção C (não listar vários numa célula) |
| `Equipamentos relacionados` | tipos de equipamento do cadastro ligados ao item |
| `Hostname` | padrão do hostname (ex.: `{filial}-PDV{numero}`) [CONFIRMAR sintaxe] |

## E. Validação

| Coluna | Conteúdo |
|---|---|
| `ID` | estável |
| `Item` | ID da linha da seção C |
| `IP` | regra/valor esperado (derivado da seção C) |
| `Máscara` | prefixo (ex.: `/26`) ou vazio = padrão do perfil |
| `Gateway` | final ou IP; vazio = padrão do perfil |
| `CIDR` | rede esperada [CONFIRMAR se é campo validado ou derivado de IP + máscara] |
| `Hostname` | padrão; vazio = padrão do grupo |
| `Severidade` | `ERROR` ou `WARN` quando diverge |

## F. Governança

| Coluna | Conteúdo |
|---|---|
| `ID` | estável |
| `Tipo` | `Regra oficial`, `Exceção`, `Reserva`, `Pendência` |
| `Escopo` | a que se aplica: perfil, grupo, item, número lógico, loja |
| `Valor` | o que a exceção/reserva define |
| `Justificativa` | obrigatória para exceção |
| `Origem da regra` | documento, pessoa, chamado, data |

---

## Como uma linha vira validação

```
Loja (perfil) + item informado (grupo, item, número lógico) + IP/máscara/gateway informados
        ↓ busca
Regra oficial do item no perfil  ←  sobreposta por Exceção do escopo, se houver
        ↓ compara campo a campo (política da regra)
ResultadoCampo(campo, informado, esperado, status, regra = "planilha/aba/ID", motivo)
```
