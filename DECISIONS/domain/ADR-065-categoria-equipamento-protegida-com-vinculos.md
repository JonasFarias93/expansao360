# ADR-065 — Categoria do Equipamento protegida quando há vínculos

- **Data:** 2026-12-04
- **Status:** Aceito (2026-12-04)
- **Relacionados:** ADR-036 (TipoEquipamento governado por Categoria), ADR-064 (snapshot do Equipamento), RF-01

## Decisão

1. A `categoria` de um `Equipamento` **não pode ser alterada** quando o Equipamento possui vínculos com:
   - `ItemKit` (`cadastro`);
   - `InstalacaoItem` (`chamados`).
2. A regra vive **no domínio** (`cadastro/models.py`, model `Equipamento`), não apenas no formulário:
   - `Equipamento.clean()` — erro no campo `categoria`, exibido pelo formulário;
   - `Equipamento.save()` — mesma verificação, para bloquear alterações feitas por outras interfaces,
     scripts, comandos de gestão ou operações internas.
3. A detecção de vínculos é **genérica**: percorre as relações reversas do model
   (`Equipamento._meta.related_objects`) e verifica se existe algum registro apontando para o Equipamento.
   Assim `cadastro/` não importa `chamados/` — preserva "Registry não conhece Operation" —
   e qualquer vínculo futuro passa a proteger a categoria automaticamente.
   Relações atuais (verificado em 2026-12-04): `cadastro.ItemKit.equipamento` e
   `chamados.InstalacaoItem.equipamento`, ambas `PROTECT`.
4. Nome, `tem_ativo` e `configuravel` continuam editáveis: Chamados existentes têm snapshot próprio (ADR-064)
   e Kits só influenciam Chamados futuros.
5. Equipamento sem vínculos pode ter a categoria alterada normalmente.

## Contexto

`ItemKit` referencia `equipamento` e `tipo`, e `TipoEquipamento` pertence a uma `Categoria`.
Nada garantia `tipo.categoria == equipamento.categoria`. Trocar a categoria de um Equipamento já usado
em Kits deixaria Kits com Tipos de outra categoria (vínculo inconsistente).
Em Chamados, a categoria define o contexto em que o item foi planejado; alterá-la reinterpretaria operações passadas.

## Consequências

### Positivas
- Integridade garantida independentemente da interface.
- Direção de dependência preservada (sem import de `chamados/` em `cadastro/`).
- Mensagem clara ao usuário quando a troca é bloqueada.

### Negativas / Trade-offs
- `QuerySet.update()` ignora `save()`/`clean()` — limitação conhecida do Django; uso proibido para `categoria`
  de Equipamento em código de aplicação.
- Para corrigir uma categoria errada em Equipamento já vinculado será preciso criar um novo Equipamento
  (fluxo administrativo fora do escopo).
- A verificação no `save()` adiciona consultas apenas quando a categoria muda.
