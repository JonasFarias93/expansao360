# Changelog — EXPANSÃO360

Todas as mudanças relevantes do projeto são documentadas neste arquivo.
O versionamento segue o padrão **SemVer**.

---

## [Não lançado]

### Execução — novo visual dos itens do Chamado

#### 🎨 Interface
* Card de item em 3 zonas: cabeçalho (título, badges e Qtd), identificação do ativo (Ativo, Nº de série e MAC
  em 3 colunas) e bloco padronizado "Configurações de rede" (IP, máscara, gateway e hostname em fonte monoespaçada)
* Status discreto: faixa lateral verde (configurado) ou âmbar (pendente) e badge "Configurado" com autoria e horário
* Botões "Editar" e "Editar item" com o mesmo estilo; barra "Salvar execução" fixa no rodapé da tela
* **Desfazer** configuração do item no próprio card, com motivo obrigatório (registrado no log) — ADR-077
* Botão de configuração único: "Marcar como configurado" (hover verde) → "Configurado"; no hover/foco vira
  "↺ Desfazer" (âmbar) e o clique abre o motivo. `aria-pressed` acompanha o estado
* "Editar" da rede troca por Salvar/Cancelar; IP com formato inválido não é enviado
* "Salvar execução": spinner com a largura mantida, `aria-busy` e aviso "Execução salva às HH:MM"
* Foco visível pelo teclado e transições de 150 ms nos botões da execução

#### 🐛 Bug Fixes
* Depois de "Marcar como configurado", o botão voltava a mostrar "Marcar configurado" (agora mostra "Configurado")
* Folha de estilo da tela de execução não carregava (arquivo com nome errado: `execusao.css`)
* "Marcar configurado" não atualizava o status do item: progresso da execução e contador da fila ficavam em 0.
  O status passa a ser a fonte única; migração `chamados/0008` alinha os itens já marcados (ADR-077)
* Barra de progresso da configuração contava sempre 0: `exclude(ip="")` em campo de IP virava `ip = NULL` no SQL
* "Abrir para continuar" ficava desabilitado depois de salvar (o bloqueio sem sessão travava o próprio botão de retomar)
* Finalizar chamado: com a sessão encerrada a tela mostrava uma caixa vazia ("Pendências para finalizar:")
  e o técnico clicava de novo; agora explica que a sessão terminou e como retomar. Mensagens viram texto, não HTML
* `pode_finalizar` era sempre falso e o script de bloqueio reabilitava o botão: o servidor passa a decidir
  (permissão + sessão + chamado em aberto) e botões marcados `data-servidor-desabilitado` não são reabilitados
* **Finalizar travava em chamados reais**: a validação exigia Ativo de item contável (todo item tem o campo)
  e configuração de equipamento não configurável. Agora segue o Gate 2 e `Chamado.finalizar()`: rastreável exige
  Ativo + Nº de série, contável exige confirmação, configuração só no escopo do setup; RETORNO exige o desfecho
  de cada item (não retornado com motivo dispensa Ativo)

### Execução — coleta de MAC (ADR-076)

#### ✨ Features
* Item com IP manual (rastreável, configuração marcada e item de rede no snapshot) ganha o campo **MAC**,
  opcional, ao lado de Ativo e Nº de série
* MAC aceito com `:`, `-`, `.` ou sem separador e gravado como `AA:BB:CC:DD:EE:FF`
* MAC já registrado para **outro** Ativo é recusado com a mensagem do ativo e do Chamado; nada é gravado
  e a sessão continua
* MAC diferente para o **mesmo** Ativo é aceito; a tela mostra o MAC já registrado e o Chamado de origem
* Histórico leva o MAC no retrato dos itens e na timeline do Ativo
* MAC não bloqueia a liberação de NF (Gate 2)

#### 🛠️ Técnico
* Serviço único `chamados/services/mac_ativo.py` para os dois caminhos de gravação da execução
* Migrations `chamados/0007_mac_ativo` e `historico/0003_mac_ativo`

---

## [v0.7.0] — 2026-12-05

### 📝 Documentação e decisões (sem mudança de comportamento)

* **Sincronização Project ↔ repositório:** `REQUIREMENTS.md` e `ARCHITECTURE.md` do repositório passam a ser
  cópia da versão oficial do Project, atualizada pelo código real da `dev` (mapa da numeração antiga em
  `docs/execucao/coleta-mac.md`)
* REQUIREMENTS: resíduos de conversa e RF-05 duplicado removidos; RF-01 (item de rede, planejamento do
  Projeto, divergências abertas), RF-02 (setup de rede, ticket externo único), RF-05 (coleta de MAC),
  RF-06 (gate de abertura; MAC não bloqueia o Gate 2) e RF-11 (identificação do ativo e MAC)
* ARCHITECTURE: `users/` e `historico/` existentes; `redes/` como é hoje; dependências `cadastro → redes`
  e `chamados → redes`; responsabilidades do MAC por app; ferramentas (ruff via pre-commit)
* **ADR-076 (aceito):** coleta de MAC de ativos com IP manual (NAC) — implementação pendente
* ADRs desta rodada: 071 a 076

### Chamados — gate de rede na abertura (ADR-071)

#### ✨ Features
* O Chamado só vai para a fila (ABERTO) quando a rede de todos os itens com configuração marcada está correta,
  no setup com kit e no setup avulso
* Setup ganha nº, máscara, gateway e hostname por item; os bloqueios aparecem por item e campo, com o informado e o esperado
* Bloqueia IP ou hostname repetido dentro do mesmo Chamado
* Item do Chamado guarda em snapshot a chave de rede do tipo de equipamento
* Setup do Chamado: **Nº vira dropdown** com os números permitidos pela regra; IP, máscara, gateway e hostname são calculados pelo `redes/` (só leitura) e recalculados no servidor ao salvar; o mesmo Nº não pode repetir na mesma chave; item com Nº único já vem preenchido (ADR-075)
* Loja Padrão: a segmentação é escolhida no Chamado (não altera a loja); trocar a escolha recalcula os itens; loja classificada vem travada (ADR-075)
* Item do Chamado guarda a linha da regra e a versão das regras usadas (ADR-075)
* Loja ganha **Segmentação** (Padrão, Segmentada, Não segmentada) no cadastro, na edição e na listagem; substitui o perfil de rede, com migração dos dados (ADR-074)
* Projeto ganha **Data** e **Quantidade de máquinas esperadas**; lista de projetos mostra Código, Nome, Data, Máquinas esperadas e Editar (ADR-073)
* Tela unificada de projeto: dados + subprojetos inline salvos juntos (criação e edição); remover subprojeto em uso é bloqueado; item "Subprojetos" sai do menu e as rotas antigas redirecionam (ADR-073)
* Chave do item de rede do tipo de equipamento escolhida num dropdown com as chaves do arquivo de regras; chave fora das regras aparece marcada (ADR-072)

#### 🐛 Correções
* Menu lateral: links Histórico e Usuários abriam com `<a … />` (HTML inválido)
* Chamado avulso: Tipo passa a listar só os tipos do equipamento escolhido, é limpo ao trocar o equipamento e fica desabilitado sem equipamento; o servidor recusa combinação inválida
* Endpoint de tipos por equipamento passa a exigir login (respondia a usuário anônimo)
* Setup avulso enviava o Chamado para a fila sem exigir IP de item configurável
* Editar categoria: botão "+ Adicionar tipo" não fazia nada (a tela carregava o JS do Kit); novo `formset_linhas.js` (genérico, usado também em projetos)
* Selects de categoria mostravam "Categoria object (N)": `Categoria.__str__` (removido em 0fb9f9d) restaurado
* Cadastro: título "Cadastro" (sem "Registry"), caixinhas do mesmo tamanho e alinhadas ao título; `_card` não desenha corpo vazio (some a faixa branca no Cadastro e no Histórico)
* Editar categoria: linha de tipo sem texto técnico, coluna do item de rede mais larga e Nome, Item de rede, Disponível e Remover nivelados (linhas existentes e nova usam o mesmo partial)

#### ⚠️ Atenção
* Sem `REDES_REGRAS_ARQUIVO`, loja sem perfil de rede ou tipo sem chave, Chamado com item configurável não abre
* Migrações `chamados/0005` e `chamados/0006`, `cadastro/0005` (converte dados)
* Testes não leem mais o arquivo de regras real do `.env`

### Redes — motor de validação de configuração de rede

#### ✨ Features
* Motor genérico `redes.services.validacao_rede`: valida IP, Máscara e Gateway campo a campo, com
  informado, esperado, regra aplicada (origem na planilha) e status `VALIDO`/`DIVERGENTE`/`REGRA_INEXISTENTE`/`AVISO`
  (ADR-066, ADR-067 — propostos)
* Políticas `OFFSET_FIXO`, `FAIXA` e `SEQUENCIAL`, reservas, perfil da loja e regra global de prefixo
* Ainda não consumido por nenhum fluxo; regras chegam como dados
* Regras reais carregadas de arquivo local fora do Git (`REDES_REGRAS_ARQUIVO`, padrão `.env` — ADR-068);
  exemplo fictício versionado; rede base da loja calculada por bandeira + código; regras com pendência
* `TipoEquipamento.chave_item_rede`: o tipo de equipamento aponta o item de rede (editável na tela da categoria e no admin); regras ganham `chave` e instância por linha, inclusive para itens fixos com várias unidades (ADR-070)
* `Loja.perfil_rede` (Não definido / Não segmentada / Segmentada), marcado à mão no cadastro e no admin; preservado na importação de lojas (ADR-069)
* Contexto da loja montado a partir dos dados do cadastro (`logomarca` como bandeira, `hist` como código)
* Hostname como quarto campo validado: padrão único sigla + número (2 dígitos), com `{nn}` para itens numerados
* Item com várias faixas SEQUENCIAIS por intervalo de número lógico (`numero_logico_inicial`), escolhidas por instância


### Edição de Equipamentos no Cadastro

#### ✨ Features
* Tela de edição de Equipamento (`/cadastro/equipamentos/<pk>/editar/`) com código somente leitura
* Ação **Editar** na listagem de Equipamentos, visível apenas com `cadastro.editar`
* Aviso na tela quando a categoria está bloqueada por vínculos

#### 🔒 Integridade
* **ADR-064** — `InstalacaoItem` guarda snapshot do Equipamento (`equipamento_nome`, `equipamento_configuravel`,
  `snapshot_aproximado`); gates, mensagens, templates e histórico leem o snapshot
* **ADR-065** — categoria do Equipamento não pode ser alterada quando há vínculos com Kits ou Chamados
  (validado em `clean()` e `save()`)

#### 🗄️ Migrações
* `chamados/0004_add_snapshot_equipamento_instalacaoitem` — novos campos + preenchimento retroativo
  (valores atuais do cadastro, itens marcados `snapshot_aproximado=True`)
* `historico/0002_refine_snapshot_equipamento_nome` — usa o nome gravado em `HistoricoExecucao.itens_snapshot`
  quando disponível

---

## [v0.6.1] — 2026-05-31

### Grupos, Capabilities e Sistema de Login

Esta release consolida o sistema de identidade operacional com grupos de permissões,
fluxo de autenticação completo e onboarding automatizado.

---

### ✨ Features

#### Sistema de Login
* Página de login customizada (`/login/`) com layout escuro da marca
* Redirecionamento automático para login quando não autenticado
* Página 403 amigável para usuários sem permissão
* `LOGIN_URL`, `LOGIN_REDIRECT_URL`, `LOGOUT_REDIRECT_URL` configurados
* `CapabilityRequiredMixin` redireciona não autenticados para login (antes lançava 403)

#### Grupos de Capabilities
* `GroupCapability` — nova model que associa capabilities a grupos Django
* Dois grupos padrão criados:
  * `tecnico` — acesso operacional completo (fila, chamados, execução, evidências)
  * `administrador` — tecnico + cadastro + histórico + gestão de usuários
* Signal `m2m_changed` — ao adicionar usuário a um grupo, capabilities são concedidas automaticamente
* Ao remover do grupo, capabilities exclusivas são revogadas

#### Capabilities Novas
* `execucao.sessao_tomar` — tomar sessão ativa de outro usuário
* `cadastro.admin` — acesso completo ao cadastro mestre
* `historico.visualizar` — ver histórico e auditoria
* `users.admin` — gerenciar usuários e capabilities
* Todas as capabilities agora possuem `description` preenchida

#### setup_capabilities
* Novo management command `python web/manage.py setup_capabilities`
* Cria/atualiza todas as capabilities com descrição
* Cria/atualiza grupos `tecnico` e `administrador` com capabilities associadas
* Idempotente — pode rodar múltiplas vezes

#### UserCreateView
* Ao criar usuário, grupo é atribuído automaticamente pelo perfil:
  * `TECNICO`, `COORDENADOR`, `LOGISTICA` → grupo `tecnico`
  * `AUDITOR`, `ADMINISTRADOR` → grupo `administrador`

#### seed_dev
* Usuário `dev` adicionado ao grupo `tecnico` automaticamente
* Aviso se grupo não existir (rode `setup_capabilities` primeiro)

#### Makefile
* `make setup-dev` → migrate + setup_capabilities + seed_dev (onboarding completo)
* `make setup-capabilities` → cria capabilities e grupos padrão

---

### 🔄 Changed

* `iam/mixins.py` — não autenticados são redirecionados para login (antes: 403)
* `iam/models.py` — adicionado `GroupCapability`
* `iam/apps.py` — registra signal de sincronização de capabilities
* `seed_dev` — capabilities com descrição, grupo tecnico atribuído

---

### 🧪 Quality

* 189 testes passando
* Sem regressões

---

## [v0.6.0] — 2026-05-31

### Sprint Operacional — Correções, Novos Apps e UX

Esta release consolida um ciclo completo de melhorias incrementais sobre a base v0.5.0,
com foco em correção de bugs críticos de rastreabilidade, novos apps de domínio
e melhorias de experiência operacional.

---

### 🐛 Bug Fixes

#### Fila Operacional
* Corrigido bug onde chamados desapareciam da fila após configuração de itens
* `EM_CONFIGURACAO` removido do `recalcular_status` — configuração é estado de item, não de chamado
* Testes de regressão adicionados para garantir que chamados permanecem na fila durante todo o ciclo

#### Snapshot Operacional
* Corrigida propagação de `requer_configuracao` → `deve_configurar` no snapshot do chamado
* Itens configuráveis do Kit agora chegam corretamente na fila operacional com `deve_configurar=True`

#### Evidências
* Corrigido erro 403 (CSRF) ao enviar evidências no chamado
* Adicionado `ensure_csrf_cookie` na `ChamadoExecucaoView`
* Removido `only` do include que bloqueava o token CSRF

#### Template
* Corrigido `ev.nome_arquivo` inexistente — substituído por `ev.descricao`

---

### ✨ Features

#### seed_dev — Dados de Desenvolvimento
* Novo management command `python web/manage.py seed_dev`
* Popula dados mínimos para testar o fluxo completo (loja, projeto, kit, equipamento, usuário)
* Idempotente — pode rodar múltiplas vezes sem duplicar dados
* Suporte a `--reset` para limpar e recriar tudo
* Usuário `dev` criado com capabilities básicas
* Disponível via `make seed-dev` e `make seed-dev-reset`

#### Cancelamento de Chamado
* Novo status `CANCELADO` no ciclo de vida do chamado
* Campos auditáveis: `cancelado_em`, `cancelado_por`, `motivo_cancelamento`
* Botão de cancelar na tela de execução (protegido por `data-skip-readonly`)
* Motivo obrigatório — não é possível cancelar sem justificativa
* Capability `execucao.chamado.cancelar` protege a ação
* Service `cancelar_chamado` com regras explícitas e 7 testes

#### UX Operacional
* Botão "Editar IP" protegido por `can_edit` (requer sessão ativa)
* Botão "Salvar IP" adicionado no modo edição — sem precisar salvar todos os itens
* Removidos botões de status de configuração (`Aguardando`, `Em execução`, `Configurado`)
* Mantido apenas o botão "Marcar configurado"
* Resumo de equipamentos na sidebar do chamado (agrupado por nome)
* TAB behavior para leitura de código de barras — após série, vai direto para o próximo ativo

---

### 🏗️ Novos Apps

#### `historico/` — Memória Auditável
* `HistoricoExecucao` — snapshot imutável consolidado de cada chamado finalizado/cancelado
* `HistoricoAtivoTimeline` — linha do tempo de ativos rastreáveis
* Signal automático: ao finalizar ou cancelar chamado, projeção é gerada
* Service `gerar_historico_execucao` idempotente
* Views: detalhe do chamado, histórico da loja, timeline do ativo
* Página de busca centralizada com filtros por protocolo, loja e ativo
* Link "Histórico & Auditoria" no menu lateral
* 6 testes cobrindo projeção, idempotência e timeline

#### `users/` — Identidade Operacional
* `UserProfile` — contexto operacional do usuário (perfil, status, equipe, supervisor)
* Status operacional: `ATIVO`, `AFASTADO`, `BLOQUEADO`, `DESLIGADO`
* Perfis: `TECNICO`, `COORDENADOR`, `LOGISTICA`, `AUDITOR`, `ADMINISTRADOR`
* `OperationalAuthBackend` — bloqueia login de usuários inativos
* UI completa: lista, detalhe, criação, edição de perfil
* Gerenciamento de capabilities por usuário via interface web
* Link "Usuários" no menu lateral
* `iam/mixins.py` atualizado com bypass para superuser
* 9 testes cobrindo profile e autenticação operacional

---

### 🔄 Changed

* `views.py` de chamados reorganizado por seção lógica (abertura → fila → execução → workflow → itens → configuração → finalização → cancelamento → evidências)
* `iam/mixins.py` — superuser bypassa verificação de capability
* `seed_dev` — equipamento criado com `configuravel=True`
* `seed_dev --reset` — ordem correta de deleção respeitando FKs protegidas

---

### 🧪 Quality

* 189 testes passando (era 160 na v0.5.0)
* TDD respeitado em todas as features críticas
* Nenhuma regressão conhecida

---

## [v0.5.0] — 2026-02-14

### Consolidação Arquitetural

* Split definitivo de domínios: `chamados`, `execucao`, `redes`, `iam`
* State Manager centralizado com contrato `data-*`
* Fluxo Salvar → Encerrar Sessão consistente
* Suíte de testes padronizada e organizada por domínio
* 160 testes passando

---

## [v0.4.1] — 2026-02-14

### Changed

* Reset estrutural de migrations após split definitivo
* Remoção de duplicidade de templatetags
* Alinhamento de admin ao boundary de domínio

### Internal

* Boundary final: chamados = domínio / execucao = sessão/fila
* pytest 160 passed / 1 skipped
* manage.py check limpo

---

## [v0.4.0] — 2026-02-13

### PostgreSQL como banco padrão

* PostgreSQL definido como banco oficial
* Configuração via variáveis de ambiente
* docker-compose com healthcheck
* CI ajustado para Postgres obrigatório
* Novo target `make compose-smoke`

---

## [v0.3.6] — 2026-02-08

### Lookup de Loja por Código (Java)

* Endpoint de lookup assíncrono de loja
* Novo input "Loja (Java)" no Abrir Chamado
* Validação server-side + proteção contra ID inválido
* Testes: 200, 404, 400

---

## [v0.3.5] — 2026-02-07

### Execução operacional mais clara

* Separação explícita entre setup e execução
* Reativação de evidências
* Projetos com cor definida
* Cards-resumo na fila operacional
* Introdução de templatetags (`execucao_ui`)

---

## [v0.3.3] — 2026-02-04

### Consolidação funcional (Cadastro + Execução + IAM)

* Registry, Operation e IAM estabilizados
* UI normalizada
* Cobertura de testes ampliada

---

## [v0.3.2] — 2026-02-03

### Tipos de Equipamento por Categoria

* `TipoEquipamento` vinculado à `Categoria`
* Ativar/inativar tipos sem apagar histórico
* `ItemKit.tipo` migra de texto livre para FK

---

## [v0.3.1] — 2026-02-02

### Importação de Lojas (CSV/XLSX)

* Import idempotente
* Normalização automática (UF, logomarca)
* UX aprimorada na listagem

---

## [v0.3.0] — 2026-01-30

### Fluxo Inverso e Consolidação Operacional

* Suporte a fluxo direto e inverso
* Regras completas de finalização
* Evidências associadas
* IAM mínimo por capability

---

## [v0.2.0] — 2026-01-22

### Web v1 (Registry + Chamado)

* Core independente de framework
* CLI funcional
* Cadastro via Web
* Chamado com protocolo automático
* Snapshot operacional de itens
* Workflow básico

---

Última revisão: 2026-05-31
Fonte: Tags Git + código versionado