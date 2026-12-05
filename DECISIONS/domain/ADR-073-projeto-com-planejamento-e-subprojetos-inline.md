# ADR-073 — Projeto com data e máquinas esperadas; subprojetos editados dentro do projeto

- **Data:** 2026-12-05
- **Status:** Aceito
- **Relacionados:** ADR-065 (vínculos verificados sem importar consumidores)

## Decisão

1. **`Projeto` ganha dois campos de planejamento** (pedido do Jonas em 2026-12-05):
   - `data` (`DateField`) — data prevista ou de início do rollout;
   - `maquinas_esperadas` (`PositiveIntegerField`) — total de máquinas/equipamentos previstos.
   Ambos **opcionais** (`null`/`blank`): projetos existentes não têm esses dados. [CONFIRMAR] se devem virar
   obrigatórios no formulário.
2. **Subprojetos são editados dentro do projeto.** A tela "Editar projeto" tem dois cards, no padrão de
   "Editar categoria": *Dados do projeto* (nome, data, máquinas esperadas e cor) e *Subprojetos*
   (`inlineformset_factory`, só o nome; o projeto pai é implícito). Um único **Salvar** grava os dois.
   A criação de projeto usa a mesma tela, já permitindo cadastrar subprojetos.
3. **Remover subprojeto em uso é bloqueado** com mensagem no formulário. `Chamado.subprojeto` é `PROTECT`;
   a verificação é genérica pelas relações reversas (`Subprojeto.possui_vinculos()`), sem `cadastro` importar
   `chamados` (mesmo padrão do ADR-065).
4. **Sai o item "Subprojetos" do menu.** As rotas antigas redirecionam: lista e criação → lista de projetos;
   edição de um subprojeto → edição do projeto pai. Assim não há dois caminhos para editar o mesmo dado.
5. A **cor do projeto** (usada na fila operacional) continua editável no card de dados.
6. O código do projeto (`PRO-…`) aparece só como informação no cabeçalho da edição; o dos subprojetos não aparece.

## Contexto

Subprojeto só existe dentro de um projeto, mas tinha menu, lista e formulário próprios, com o projeto escolhido
num dropdown. O rollout precisa registrar data e volume esperado de máquinas por projeto.

## Consequências

- Uma tela só para projeto e subprojetos; menos navegação e nada de escolher o projeto pai.
- Migração `cadastro` com dois campos opcionais; nenhum dado existente muda.
- Testes da lista de subprojetos (criados hoje) são substituídos pelos da tela unificada.
