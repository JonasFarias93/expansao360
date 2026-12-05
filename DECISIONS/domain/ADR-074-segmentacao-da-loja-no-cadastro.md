# ADR-074 — Segmentação da loja como característica do cadastro

- **Data:** 2026-12-05
- **Status:** Aceito
- **Substitui em parte:** ADR-069 (o campo deixa de ser "transitório" e muda de valores)
- **Relacionados:** ADR-066, ADR-070, ADR-071

## Decisão

1. **A segmentação é uma característica estrutural da Loja**, guardada no cadastro. Ela **reaproveita** o campo
   criado no ADR-069 (não há um segundo campo para a mesma informação), renomeado para `segmentacao`:

   | Valor | Rótulo | Significado |
   |---|---|---|
   | `PADRAO` (default) | Padrão | Sem definição específica: a configuração de rede será escolhida no Chamado |
   | `SEGMENTADO` | Segmentada | Loja definida como segmentada |
   | `NAO_SEGMENTADO` | Não segmentada | Loja definida como não segmentada |

   Padrão **não** significa "sem segmentação". Novas lojas (cadastro e importação) nascem como Padrão.
2. **Migração preserva os cadastros:** `""` (não definido) → `PADRAO`; `LEGACY_FLAT` → `NAO_SEGMENTADO`;
   `SEGMENTADO` continua. A reimportação de lojas não altera a segmentação (como no ADR-069).
3. **Responsabilidades:**
   - `cadastro/` guarda a classificação e não conhece quem a consome;
   - `chamados/` registra a configuração usada em cada Chamado (passo 2);
   - `redes/` interpreta a configuração e aplica as regras técnicas (IP, máscara, gateway).
4. **Tradução para o motor de rede fica em `chamados/`** (quem conhece os dois lados): `SEGMENTADO` → perfil
   `SEGMENTADO`; `NAO_SEGMENTADO` → perfil `LEGACY_FLAT`. O vocabulário de `redes/` não muda.
5. **Até o passo 2 existir, loja Padrão continua bloqueando** a abertura de Chamado com item configurável
   (mesmo comportamento atual do "não definido"), com mensagem dizendo que a escolha no Chamado ainda não
   está disponível.

## Próximos passos (fora deste ADR)

- **Passo 2 — escolha no Chamado:** loja Padrão + item configurável → o usuário escolhe Segmentada ou Não
  segmentada na abertura; a escolha fica registrada **no Chamado** e **não altera o cadastro da loja**.
  Mudar o cadastro depois não altera Chamados existentes.
- **Passo 3 — preenchimento pelo `redes/`:** conforme a configuração, `redes/` sugere máscara, gateway e, quando
  houver dados suficientes, IP.

## Contexto

O ADR-069 tratou o perfil de rede como dado transitório, preenchido à mão até as redes não segmentadas
deixarem de existir. O Jonas redefiniu: a segmentação é informação institucional da loja, com uma terceira
opção (Padrão) para lojas ainda sem definição, decidida caso a caso no Chamado.

## Consequências

- Uma fonte de verdade para a segmentação.
- Migração de dados (não só de esquema); reversível pelo mapeamento inverso.
- Rótulo do campo muda de "Perfil de rede" para "Segmentação da loja"; a listagem de lojas passa a exibi-la.
