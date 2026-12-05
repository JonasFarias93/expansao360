# ADR-068 — Regras de rede reais fora do repositório (arquivo local, padrão `.env`)

- **Data:** 2026-12-04
- **Status:** Aceito
- **Relacionados:** ADR-066, ADR-067

## Decisão

1. O esquema real de endereçamento (rede base por bandeira, VLANs, finais, hostname) **não é versionado**.
   O repositório é público e esse esquema descreve a infraestrutura interna das lojas.
2. Mesmo padrão do `.env`:
   - O arquivo real fica na máquina/servidor e é apontado pela variável **`REDES_REGRAS_ARQUIVO`** (no `.env`).
   - O repositório versiona só o código, o **exemplo fictício** `web/redes/regras/regras-rede.example.json`
     e o `README.md` da pasta.
   - A pasta `web/redes/regras/` é **ignorada pelo Git por inteiro**, exceto esses dois arquivos — um arquivo
     real colocado ali por engano não sobe.
3. Formato: **JSON**, com a mesma estrutura das abas da planilha de regras (ADR-067): `rede_base`, `grupos`, `itens`.
   Cada registro mantém o **ID estável** da linha da planilha, que vira a origem rastreável no resultado da validação.
4. Sem `REDES_REGRAS_ARQUIVO`, o sistema funciona e toda validação de rede resulta em `REGRA_INEXISTENTE`.
   Com a variável apontando para um arquivo ausente ou inválido, o carregamento falha com erro explícito,
   citando o ID e o campo de cada problema.
5. Testes usam apenas dados fictícios (o exemplo e fixtures). Nenhum teste depende do arquivo real.

## Contexto

As regras reais foram recebidas em 2026-12-04, a partir de material interno da operação.
O repositório `JonasFarias93/expansao360` é público. Publicar o esquema exporia a topologia de rede da empresa.
A origem detalhada de cada regra fica registrada na planilha privada (aba Fontes), não aqui.

## Consequências

### Positivas
- Código, contrato e testes continuam públicos; o dado sensível fica fora.
- Cada ambiente (dev, homologação, produção) aponta para seu próprio arquivo.
- A planilha privada continua sendo a fonte de autoria; o JSON é a forma que o sistema lê.

### Negativas / Trade-offs
- O arquivo real precisa ser distribuído por canal seguro, fora do Git.
- Mudança de regra exige atualizar o arquivo em cada ambiente (até existir importação para o banco).
- Nenhum CI público consegue validar as regras reais — só o formato, pelo exemplo.
