# ADR-064 — Snapshot completo do Equipamento no InstalacaoItem

- **Data:** 2026-12-04
- **Status:** Aceito (2026-12-04)
- **Relacionados:** ADR-025 (snapshot operacional na abertura), ADR-065 (categoria protegida), RF-01, RF-02

## Decisão

1. `InstalacaoItem` passa a guardar uma cópia dos dados do Equipamento que o Chamado consome:
   - `equipamento_nome` — nome do Equipamento no momento da criação do item.
   - `equipamento_configuravel` — valor de `Equipamento.configuravel` no momento da criação do item.
   - `snapshot_aproximado` (bool, default `False`) — `True` quando o snapshot **não** foi capturado
     na criação do item, e sim preenchido retroativamente (migração ou importação sem a informação de origem).
2. O preenchimento acontece **no domínio**, em `InstalacaoItem.save()`, quando o item está sendo criado
   e `equipamento_nome` não foi informado. Assim vale para todos os caminhos de criação
   (`Chamado.gerar_itens_de_instalacao()`, adição avulsa em `ChamadoSetupAvulsoView`, futuras importações),
   sem depender de cada chamador.
   Um chamador que já tenha os valores de origem (ex.: importação de planilha legada) pode informá-los explicitamente.
3. Após a criação, os campos de snapshot **não são reescritos** por nenhum fluxo.
   Edições posteriores no Equipamento (cadastro) não alteram itens existentes.
4. A FK `InstalacaoItem.equipamento` **permanece**: identifica *qual* equipamento é (rastreabilidade, filtros, PROTECT).
   Para *como ele era* no momento do Chamado, os consumidores leem o snapshot.

### Consumidores que passam a ler o snapshot

| Área | Local (base `dev` @ `6ab8e86`) | Antes | Depois |
|---|---|---|---|
| Regras/gates | `chamados/views.py:199, 405, 429` | `item.equipamento.configuravel` | `item.equipamento_configuravel` |
| Mensagens de validação | `chamados/models.py:307-360`, `chamados/views.py:202, 410` | `item.equipamento.nome` | `item.equipamento_nome` |
| Representação | `chamados/models.py:473` (`__str__`) | `self.equipamento.nome` | `self.equipamento_nome` |
| Templates de execução/setup | `chamado_execucao.html:41`, `chamado_setup_avulso.html:63,65`, `components/_itens_chamado.html`, `_itens_chamado_setup.html`, `_itens_chamado_execucao.html` | `item.equipamento.nome` / `.configuravel` | `item.equipamento_nome` / `item.equipamento_configuravel` |
| Projeção do histórico | `historico/services/projecao.py:18, 104` | `item.equipamento.nome` | `item.equipamento_nome` |

Fora do escopo (leem o Equipamento atual por natureza, não o Chamado):
`cadastro/models.py:332` (`ItemKit.nome_exibicao`), `cadastro/views.py:440`, `chamados/admin.py:78` (busca no admin),
`seed_dev`. A mensagem de sucesso em `chamados/views.py:763` usa o equipamento recém-selecionado (equivalente ao snapshot).

## Contexto

O snapshot do item já copiava `tipo`, `tem_ativo`, `requer_configuracao` e `deve_configurar`,
mas `nome` e `configuravel` eram lidos ao vivo via FK. Consequência: editar o Equipamento no cadastro
alterava a regra de configuração/IP de Chamados em andamento e reescrevia o nome exibido em Chamados
finalizados e no histórico — violando RF-01 ("Alterações no Cadastro não afetam Chamados já criados")
e a imutabilidade de Chamados finalizados (RF-08).

O problema estava latente porque não havia tela de edição de Equipamento; habilitar a edição o exporia.

## Migração e limitação dos registros existentes

**Não é possível recuperar com certeza** o nome e a configuração vigentes na criação dos itens já existentes:
o sistema nunca os registrou. Todo valor preenchido retroativamente é uma **aproximação**, não uma recuperação histórica.

Estratégia (respeitando a direção de dependência — `chamados/` não conhece `historico/`).
A lógica fica em services que recebem as classes de model (`chamados.services.snapshot_equipamento`,
`historico.services.snapshot_equipamento`); as migrações apenas os chamam com `apps.get_model`:

1. **Migração de `chamados/`** (schema + dados):
   adiciona os três campos e preenche todos os itens existentes com os valores **atuais** do Equipamento,
   marcando `snapshot_aproximado = True`.
2. **Migração de `historico/`** (dados, depende da migração 1):
   para itens cujo Chamado possui `HistoricoExecucao`, substitui `equipamento_nome` pelo valor gravado em
   `itens_snapshot` (chave `id` do item) — esse nome foi capturado na finalização/cancelamento e é uma
   aproximação melhor que o valor atual. `snapshot_aproximado` continua `True`.
   `equipamento_configuravel` não tem fonte histórica e mantém o valor atual.

### Tratamento dos registros aproximados

- Permanecem válidos para a operação: gates e templates usam o snapshot normalmente.
- São identificáveis (`snapshot_aproximado = True`) para auditoria e para futura sinalização na UI.
- Nunca são re-preenchidos automaticamente.
- A futura importação de planilhas legadas (`importar_chamados_legado`) deve gravar o snapshot a partir da planilha
  e só marcar `snapshot_aproximado = True` quando a planilha não trouxer o dado.
- [CONFIRMAR] Exibir ou não um indicador "snapshot retroativo" no histórico/execução — fora do escopo desta entrega.

## Consequências

### Positivas
- Chamados ficam imunes a edições no cadastro; histórico estável mesmo se regenerado
  (`gerar_historico_execucao` é idempotente via `update_or_create`).
- Habilita a edição de nome e configuração do Equipamento sem risco operacional.
- A limitação dos dados antigos fica explícita e consultável, em vez de silenciosa.

### Negativas / Trade-offs
- Duplicação intencional de dados (nome/configuração) entre Registry e Operation.
- Dados de itens anteriores à migração são aproximados.
- Testes e fixtures que criam `InstalacaoItem` passam a exercitar o preenchimento automático;
  testes que validavam leitura ao vivo precisam ser revistos.
