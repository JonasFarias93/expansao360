# ADR-067 — Regras de rede como dados, com origem rastreável na planilha

- **Data:** 2026-12-04
- **Status:** Proposto
- **Relacionados:** ADR-049, ADR-050, ADR-051, ADR-052, ADR-053, ADR-057, ADR-066
- **Contrato da planilha:** `docs/redes/planilha-regras-contrato.md`

## Decisão

1. **Regras de rede são dados, não código.** O serviço de validação é um motor genérico:
   recebe a loja (e seu perfil), o item a validar e os valores informados, busca a regra aplicável
   e compara campo a campo conforme a política da regra (ADR-053). **Nenhum `if` por equipamento,
   tipo ou grupo** no código de validação.
2. **A planilha é a fonte de autoria.** O Jonas desenha as regras na planilha; o sistema importa
   e guarda a configuração. A importação é um comando idempotente, com modo de simulação
   (mostra o que mudaria) e relatório de erros por linha.
3. **Toda regra importada carrega sua origem:** planilha, versão/data, aba e **ID estável da linha**
   (não o número da linha, que muda quando alguém insere linhas). O resultado da validação (ADR-066)
   expõe essa origem no atributo `regra`, para que qualquer decisão seja rastreável até a planilha.
4. **Governança explícita por registro** (seção F da planilha):

   | Tipo | Efeito na validação |
   |---|---|
   | Regra oficial | define o esperado |
   | Exceção | sobrepõe a regra oficial no escopo que declara (loja, item, número lógico), com justificativa |
   | Reserva | endereço que não pode ser usado por outro item → informado nele é `DIVERGENTE` |
   | Pendência | regra ainda não definida → `REGRA_INEXISTENTE`, com a pendência citada no motivo |

5. **Perfil na loja (ADR-066):** a loja define se é `SEGMENTADO` ou não; o motor aplica apenas as regras
   daquele perfil.
6. **Implementação incremental, por grupo.** Um grupo só passa a ser validado depois de importado;
   até lá, os itens dele resultam em `REGRA_INEXISTENTE`.
7. As regras de `TC` hoje fixas no código (ADR-049, ADR-050) serão **convertidas em dados** quando o grupo
   correspondente for desenhado na planilha. Destino das funções atuais: pendência do ADR-066.

## Contexto

As regras de endereçamento variam por perfil de rede, grupo, item e número lógico, e têm exceções históricas.
Codificá-las como condicionais por equipamento torna cada regra nova uma mudança de código, esconde a origem
da decisão e não escala. O conhecimento hoje está em planilhas e na experiência da operação; o sistema precisa
transformá-lo em configuração auditável sem reescrever código a cada regra.

## Consequências

### Positivas
- Regra nova ou corrigida = linha na planilha + reimportação, sem deploy.
- Cada resultado de validação aponta a linha da planilha que o produziu.
- Testes do motor são genéricos (cenários de dados), não um teste por equipamento.

### Negativas / Trade-offs
- Exige um formato de planilha disciplinado (IDs estáveis, colunas obrigatórias, valores padronizados).
- O modelo de dados de `redes` precisa crescer (grupos, itens, reservas, exceções, origem) — a modelagem
  será decidida a partir da primeira aba real da planilha, não antes.
- Edições feitas direto no admin divergiriam da planilha. [CONFIRMAR] se o admin passa a ser somente leitura
  para regras importadas.

## Pendências para aceitar este ADR

- [CONFIRMAR] Seções A e B da planilha (a mensagem começou pela lista da seção C).
- Hostname: resolvido em 2026-12-05 — entra como campo validado (ADR-066, padrão sigla + número).
- [CONFIRMAR] CIDR também entra como campo validado, ou é derivado de IP + máscara.
- [CONFIRMAR] Admin somente leitura para regras importadas.
- [CONFIRMAR] Formato do ID estável das linhas (proposta em `docs/redes/planilha-regras-contrato.md`).
