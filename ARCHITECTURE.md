# Arquitetura — EXPANSÃO360

Este documento descreve **como o sistema EXPANSÃO360 é construído** —
quais apps existem, o que cada um faz, como eles se comunicam
e onde cada regra de negócio vive.

> O que o sistema deve fazer: consulte `REQUIREMENTS.md`.
> Decisões técnicas pontuais: consulte `DECISIONS/`.
> Fonte de verdade: código em `web/`, ADRs em `DECISIONS/`, testes automatizados.
>
> Documento oficial (Project). O `ARCHITECTURE.md` do repositório é cópia deste.

Última revisão: 2026-12-05 (sincronizado com o código da branch `dev`)

---

# 1. Princípio Central

A arquitetura do EXPANSÃO360 é organizada em torno de uma regra simples:

> **Apps de baixo fornecem. Apps de cima consomem.**
> **Nenhum app conhece quem o consome.**

Isso significa:

- `cadastro/` não sabe que `chamados/` existe
- `chamados/` não sabe que `execucao/` existe
- `execucao/` não sabe que `historico/` existe

Essa regra protege o sistema de acoplamento acidental.
Quando você muda `historico/`, `chamados/` não quebra.
Quando você muda `cadastro/`, nenhum chamado é afetado.

Quando o Registry precisa verificar se algo está em uso por quem o consome
(ex.: Equipamento ou Subprojeto vinculado a Chamados), a verificação é genérica,
pelas relações reversas do Django — sem importar o app consumidor (ADR-065, ADR-073).

---

# 2. Separação Registry vs Operation

O princípio arquitetural central é a separação entre dois mundos:

**Registry (Cadastro Mestre)**
— define o que existe e como deve ser.
— dados estruturais, relativamente estáveis.
— alterações impactam apenas operações futuras.
— nunca guarda histórico operacional.

**Operation (Execução de Campo)**
— registra o que aconteceu de fato.
— eventos reais, imutáveis.
— histórico preservado.
— referencia o Registry, nunca o contrário.

---

# 3. Mapa de Apps

## Visão geral

| App           | Status      | Papel                                                        |
|---------------|-------------|--------------------------------------------------------------|
| `cadastro/`   | Existe      | Registry — entidades estruturais                             |
| `chamados/`   | Existe      | Domínio central — Chamado, ciclo de vida, gates, itens       |
| `execucao/`   | Existe      | Operação em campo — sessão, fila, log                        |
| `iam/`        | Existe      | Capabilities — o que cada ação exige                         |
| `redes/`      | Existe      | Regras de rede: endereçamento, validação, configuração       |
| `users/`      | Existe (inicial) | Perfil do usuário (`UserProfile`)                       |
| `historico/`  | Existe (inicial) | Projeção materializada do Chamado finalizado e do ativo |
| `dashboards/` | Não existe  | Métricas e relatórios                                        |

---

## 3.1 `cadastro/` — Registry

**Papel:** Manter as entidades estruturais que servem de base
para todas as operações. É a memória institucional do sistema.

**Entidades que expõe:**

- `Loja` — inclui a **segmentação** (Padrão, Segmentada, Não segmentada — ADR-074)
- `Projeto` (com data e máquinas esperadas) e `Subprojeto`, editado dentro do Projeto (ADR-073)
- `Equipamento`, `Categoria`
- `TipoEquipamento` — inclui o **item de rede** (`chave_item_rede`, ADR-070/072).
  Tipo com item de rede = IP manual (base da coleta de MAC, ADR-076)
- `Kit`, `ItemKit`

**Regras:**

- Alterações no cadastro não afetam chamados já criados
- Entidades vinculadas a chamados existentes não podem ser excluídas
- A categoria de um Equipamento com vínculos não muda (ADR-065)

**Consome:** `redes/` — só tipos/categorias, para listar as chaves de item de rede (ADR-072).
`Equipamento` não depende de `redes/`.

**É consumido por:** `chamados/`

**Fonte:** `web/cadastro/`

---

## 3.2 `chamados/` — Domínio Central

**Papel:** Dono do domínio Chamado.
Concentra o ciclo de vida, as regras de negócio, os gates operacionais,
o snapshot de itens e as evidências.

> Origem: ADR-058 e ADR-059 — separação formal do domínio Chamado do app `execucao/`.

**Entidades que expõe:**

- `Chamado` — entidade central, com tipo (ENVIO/RETORNO), status, itens e a
  **segmentação de rede usada** (ADR-075)
- `InstalacaoItem` — item do chamado (snapshot do equipamento e da chave de rede;
  Ativo, Nº de série, dados de rede calculados, regra e versão das regras;
  **MAC** — ADR-076)
- `EvidenciaChamado` — documento PDF vinculado ao chamado
- `StatusConfiguracao` — status de configuração do item (fonte da verdade; `configurado_em/por`
  é a autoria da passagem para CONFIGURADO — ADR-077)
- `ItemConfiguracaoLog` — log de alterações de configuração de item
- `ChamadoEventoStatus` — log de transições de status (quem, quando, de → para); só inserção (ADR-078)

**Responsabilidades:**

- Dono do STATUS do Chamado
- Dono das regras de transição de status (gates)
- Geração do snapshot de itens no momento da abertura
- Setup de rede: segmentação do Chamado, Nº do item e rede calculada pelo `redes/` (ADR-075)
- Registro do MAC no item e verificação de conflito entre ativos (ADR-076,
  serviço único `chamados/services/mac_ativo.py`, usado pelos dois caminhos de gravação da execução)
- Configuração do item: `status_configuracao` é a fonte da verdade; marcar, desfazer (com motivo) e log
  passam por `chamados/services/configuracao_item.py` (ADR-077)
- Validação de integridade (retorno só de envio finalizado, etc.)

**Máquina de estados (ADR-078):** `chamados/services/transicoes.py` é o único lugar que muda o status.
`transicionar(chamado, destino, usuario)` trava a linha, confere a origem no banco, consulta o gate da
transição (`chamados/services/gates.py`, cada gate devolve `list[Pendencia]`), grava o status e um
`ChamadoEventoStatus`. `garantir_editavel` é o guard único de FINALIZADO/CANCELADO usado pelas views.
As views só checam capability e chamam o serviço.

**Gates implementados aqui:**

| Gate | Transição | Regra (`chamados/services/gates.py`) |
|------|-----------|--------------------------------------|
| Abertura | EM_ABERTURA → ABERTO | Rede dos itens marcados conforme as regras (ADR-071/075) |
| Gate 1 | ABERTO → EM_EXECUCAO | ≥ 1 item; sessão ativa exigida pelas views que disparam (salvar, atualizar itens) |
| Gate 2 | EM_EXECUCAO → AGUARDANDO_NF | Rastreáveis bipados + contáveis confirmados + itens marcados (de equipamento configurável) CONFIGURADOS + ticket externo (C.EQUIPAMENTO) + chamado contábil. MAC não bloqueia |
| Gate 3 | AGUARDANDO_NF → AGUARDANDO_COLETA | Chamado contábil ("Chamado NF") + evidência: PDF da NF de saída **com** Nº da NF, ou DEC (Declaração de Conteúdo) sem Nº da NF |
| Coleta | (ação, sem transição) | Só em AGUARDANDO_COLETA; grava quem/quando (D1: não finaliza) |
| Gate 4 | AGUARDANDO_COLETA → FINALIZADO | `validar_finalizacao`: ≥ 1 item, coleta confirmada, fiscais (NF ou DEC), itens completos (configuráveis com status CONFIGURADO e IP) |
| — | não encerrado → CANCELADO | Motivo obrigatório |

A tela de execução mostra as pendências do gate da próxima etapa (`transicoes.proxima_etapa`, RF-06).

**Consome:** `cadastro/`, `iam/`, `redes/`

**É consumido por:** `execucao/`, `historico/`, `dashboards/`

**Fonte:** `web/chamados/models.py`, `web/chamados/services/`, `web/chamados/views.py`

---

## 3.3 `execucao/` — Operação em Campo

**Papel:** Gerenciar o trabalho ativo do técnico sobre um chamado.
Controla quem está trabalhando, quando começou, quando parou,
e apresenta a fila de chamados disponíveis.

**Entidades que expõe:**

- `ExecutionSession` — sessão ativa de um técnico em um chamado
- `ExecutionSessionLog` — auditoria de todas as sessões (quem, quando, como saiu)

**Responsabilidades:**

- Criar e encerrar sessões de execução
- Travar o chamado para outros técnicos enquanto há sessão ativa
- Expirar sessão após 1 hora de inatividade (sem perda de dados)
- Registrar no log quem trabalhou, quando e como saiu (manual ou expiração)
- Apresentar a fila operacional (chamados ABERTO+)
- Marcar e desfazer a configuração do item no card (desfazer exige motivo); as regras ficam
  em `chamados/` (ADR-077)
- Apresentar Ativo, Nº de série e — para itens com IP manual — o **MAC**, mostrando o já
  registrado; a gravação e as regras do MAC ficam em `chamados/` (ADR-076)

**Sobre a Fila Operacional:**

- A **ordenação** da fila (FIFO + prioridade) é responsabilidade de `execucao/`
- A **elegibilidade** dos chamados (status ABERTO+) é definida por `chamados/`
- `execucao/` consulta `chamados/` — nunca replica as regras

**Sobre Gates:**

- `execucao/` **chama** o gate definido em `chamados/`
- `execucao/` **registra** o resultado no log
- `execucao/` nunca **define** a regra do gate

> O-01 (resolvida na gravação): Ativo, Nº de série e MAC continuam chegando por dois caminhos
> (`execucao/views.py` e o modo operacional de `chamados/views.py`), mas os dois gravam pelo
> mesmo serviço de `chamados/` (`mac_ativo.preparar_dados_ativo`, ADR-076).

**Consome:** `chamados/`, `iam/`

**É consumido por:** `historico/`, `dashboards/`

**Fonte:** `web/execucao/models.py`, `web/execucao/views.py`

---

## 3.4 `iam/` — Capabilities

**Papel:** Definir o que pode ser feito no sistema e validar
se um usuário tem permissão para fazer.

**O que expõe:**

- `user_has_capability(user, capability) → bool`
- `CapabilityRequiredMixin` — para proteger views
- Catálogo de capabilities disponíveis

**Princípios:**

- `iam/` não depende de `users/` — recebe o usuário e responde
- Negação por padrão — sem capability explícita, ação negada
- Backend é a fonte de verdade — UI nunca garante permissão
- Capabilities são independentes de tela

**Capabilities (catálogo de requisitos, RF-10):**

| Capability | O que permite |
|---|---|
| `chamado.abrir` | Abrir novo chamado |
| `chamado.editar_itens` | Editar itens após status ABERTO |
| `chamado.alterar_prioridade` | Alterar prioridade do chamado |
| `chamado.executar` | Assumir chamado da fila |
| `chamado.liberar_nf` | Avançar para AGUARDANDO_NF |
| `chamado.liberar_coleta` | Avançar para AGUARDANDO_COLETA |
| `chamado.finalizar` | Finalizar chamado |
| `retorno.gerar` | Gerar chamado de RETORNO |
| `cadastro.editar` | Criar e editar entidades do cadastro |
| `historico.visualizar` | Visualizar histórico de lojas e ativos |

> No código, os códigos têm prefixo de app (ex.: `execucao.chamado.criar`,
> `cadastro.visualizar`, `cadastro.editar`). Alinhar o catálogo é tarefa pendente.

**Consome:** nada

**É consumido por:** `users/`, `cadastro/`, `chamados/`, `execucao/`

**Fonte:** `web/iam/`

---

## 3.5 `redes/` — Regras de Rede

**Papel:** Domínio técnico das regras de endereçamento — independente da UI e dos outros apps.

**Regras como dados (ADR-067, ADR-068):** as regras reais ficam num arquivo JSON **fora do
Git** (`REDES_REGRAS_ARQUIVO` no `.env`); o repositório tem só um exemplo fictício.

**O que expõe:**

- `regras_rede` — carrega e valida o arquivo de regras; rede base da loja (bandeira + código
  histórico); regra por item de rede, perfil e número; opções de chave (ADR-072)
- `validacao_rede` — valida IP, máscara, gateway e hostname campo a campo, com informado,
  esperado, regra e motivo (ADR-066)
- `configuracao_rede` — números permitidos por item de rede e geração de IP, máscara, gateway
  e hostname a partir do número (ADR-075)

**Perfis do motor:** `SEGMENTADO` e `LEGACY_FLAT`. A tradução da segmentação da Loja/Chamado
(`NAO_SEGMENTADO` → `LEGACY_FLAT`) fica em `chamados/`.

**Consome:** nada

**É consumido por:** `chamados/` (setup e gate de abertura), `cadastro/` (opções de chave)

**Fonte:** `web/redes/services/`, `web/redes/regras/`

> `redes.PerfilRede` e `redes.RegraRedeEquipamento` (models antigos) não são usados;
> remoção pendente.

---

## 3.6 `users/` — Usuários *(inicial)*

**Papel:** Perfil de usuário e habilitação de capabilities.

**Hoje:** `UserProfile`.

**Princípio:**

- `users/` habilita capabilities — não as define
- As capabilities são definidas em `iam/`
- Um usuário herda exatamente o que foi habilitado — sem permissão implícita

**Consome:** `iam/`

---

## 3.7 `historico/` — Histórico *(inicial)*

**Papel:** Projetar e consolidar o histórico de operações,
com rastreabilidade por Loja e por Ativo.

**Hoje:** projeção **materializada**, gerada por signal quando o Chamado é finalizado
ou cancelado:

- `HistoricoExecucao` — retrato do Chamado (itens, com o MAC de cada item, e evidências)
- `HistoricoAtivoTimeline` — linha do tempo por Ativo (código, Nº de série e MAC no
  momento do evento — cópia, não cadastro de MAC; ADR-076)

**Princípio fundamental:**

> `historico/` só escreve as próprias tabelas de projeção, derivadas dos registros
> operacionais. Nunca altera `chamados/` nem `execucao/` e não é fonte de dado novo
> (ex.: não existe "cadastro de MAC" no histórico).

**Consome:** `chamados/`, `execucao/` (leitura)

**É consumido por:** `dashboards/`

---

## 3.8 `dashboards/` — Métricas *(não existe ainda)*

**Papel:** Agregar dados operacionais em métricas e relatórios.

- Apenas leitura — nunca escreve nem altera dados
- Consome dados já consolidados pelo `historico/`

---

# 4. Fluxo de Dependências

```
                        ┌─────────────┐
                        │  cadastro/  │──── opções de chave ───┐
                        │  (Registry) │      (ADR-072)         │
                        └──────┬──────┘                        ▼
                               │ fornece entidades       ┌─────────┐
                               ▼                         │ redes/  │
          ┌────────┐    ┌─────────────┐  regras/cálculo │(regras) │
          │  iam/  │───▶│  chamados/  │◀────────────────┤         │
          │        │    │  (Domínio)  │                 └─────────┘
          └────────┘    └──────┬──────┘
               │               │ gates + chamado
               │               ▼
               │        ┌─────────────┐
               └───────▶│  execucao/  │
                        │  (Operação) │
                        └──────┬──────┘
                               │ eventos + logs
                               ▼
                        ┌─────────────┐
                        │ historico/  │
                        │  (Projeção) │
                        └──────┬──────┘
                               │ dados consolidados
                               ▼
                        ┌─────────────┐
                        │ dashboards/ │
                        │  (Leitura)  │
                        └─────────────┘

users/ consome iam/.
redes/ não importa nenhum outro app.
```

**Regra de ouro:**
Nenhum app importa de um app que está acima dele nesse fluxo.

---

# 5. Ciclo de Vida do Chamado

```
EM_ABERTURA → ABERTO → EM_EXECUCAO → AGUARDANDO_NF → AGUARDANDO_COLETA → FINALIZADO
```

| Status | O que significa | Quem pode avançar |
|--------|-----------------|-------------------|
| `EM_ABERTURA` | Planejamento — itens, segmentação e rede | Técnico com `chamado.abrir` |
| `ABERTO` | Na fila — disponível para execução | — |
| `EM_EXECUCAO` | Técnico com sessão ativa trabalhando | Técnico com `chamado.executar` |
| `AGUARDANDO_NF` | Itens validados — aguardando nota fiscal | Técnico com `chamado.liberar_nf` |
| `AGUARDANDO_COLETA` | NF emitida — aguardando coleta física | Técnico com `chamado.liberar_coleta` |
| `FINALIZADO` | Estado terminal — imutável | Técnico com `chamado.finalizar` |

**Regras:**

- Chamados em `EM_ABERTURA` não aparecem na fila operacional
- Só vão para `ABERTO` com a rede dos itens marcados correta (ADR-071)
- `FINALIZADO` é terminal — nenhuma edição posterior
- Correções geram novo chamado — o original nunca é alterado
- O STATUS é propriedade de `chamados/` — `execucao/` registra quem avançou, não decide se pode
- `CANCELADO` é terminal como `FINALIZADO` (motivo obrigatório; a partir de qualquer status não encerrado)
- `EM_CONFIGURACAO` não é status do Chamado (removido — ADR-078); a configuração é do item
- Toda transição gera `ChamadoEventoStatus` (ADR-078)

---

# 6. Snapshot Operacional

Quando um Kit é selecionado na abertura do Chamado (ou um item avulso é adicionado),
`chamados/` gera um snapshot dos itens naquele momento.

**Regras do snapshot:**

- Itens rastreáveis (com ativo) → gerados individualmente, um por unidade
- Itens contáveis (sem ativo) → gerados como linha agregada com quantidade
- O item guarda nome e "configurável" do Equipamento (ADR-064) e a chave de rede do Tipo (ADR-071)
- A configuração de rede guarda a regra e a versão das regras usadas (ADR-075)
- Alterações futuras no Kit, no Cadastro ou nas regras de rede não afetam o Chamado já criado

**Fonte:** `web/chamados/models.py` — `gerar_itens_de_instalacao()`

---

# 7. Modelo em Camadas

```
┌─────────────────────────────────┐
│      Interfaces / Adapters      │
│   Web (Django Views/Templates)  │
└─────────────────┬───────────────┘
                  │
┌─────────────────▼───────────────┐
│          Application            │
│     Orquestração / Services     │
└─────────────────┬───────────────┘
                  │
┌─────────────────▼───────────────┐
│        Domain / Models          │
│  Regras puras, Gates, Entidades │
└─────────────────────────────────┘
```

**Diretrizes:**

- Models não concentram regra crítica de orquestração
- Views orquestram — não implementam regra de negócio
- Templates não implementam regra — apenas refletem estado
- JavaScript só antecipa na tela o que o servidor decide e valida (ex.: rede do setup)
- Admin é ferramenta técnica — não é interface operacional

---

# 8. IAM — Como Corta o Sistema

O IAM é transversal — todo app que executa uma ação sensível
valida capability antes de prosseguir.

**Fluxo de uma ação protegida:**

```
Usuário solicita ação
        ↓
View verifica a capability do usuário
        ↓
    NÃO TEM → HTTP 403, ação bloqueada
    TEM     → ação executada
        ↓
execucao/ registra no log (quem, quando, o quê)
```

**Onde o enforcement acontece:**

- Sempre no backend (views/services)
- Templates ocultam ações não permitidas — mas não garantem segurança
- Domínio é permission-agnostic — não conhece IAM

---

# 9. Stack e Ferramentas

**Framework:** Django 5.2

**Banco de dados:** PostgreSQL (SQLite opcional para testes locais: `DB_ENGINE=sqlite`)

**Frontend:** Tailwind via CDN (sem build)

**Qualidade de código:** ruff (lint e `ruff-format`) via pre-commit

**Testes Python:**
- `pytest` + `pytest-django` (+ `pytest-cov` quando configurado)
- Localização: `tests/` e `web/*/tests/`
- Abordagem: TDD no domínio, regressão protegida; padrão `xfail(strict=True)` para testes
  escritos antes da implementação
- Nomenclatura: `test_<camada>_<contrato>.py`, `test_quando_<contexto>_entao_<resultado>`
  (`docs/testing/auditoria-teste.md`); nomes do domínio em PT-BR (ADR-006)
- Os testes **não** leem o arquivo de regras de rede real do `.env`: com pytest,
  `REDES_REGRAS_ARQUIVO` começa vazio e cada teste usa as regras de exemplo
  (`override_settings`)

**Testes JavaScript:**
- `Jest` + `jsdom`
- Localização: `web/**/static/**/__tests__/`

**Ambiente:** Conda (Python 3.11); dependências em `pyproject.toml` e `environment.yml` (ADR-062)

---

# 10. Princípios Arquiteturais Ativos

- Apps de baixo fornecem — apps de cima consomem
- Registry não conhece Operation
- STATUS pertence ao domínio (`chamados/`)
- Gates são definidos em `chamados/`, chamados por `execucao/`
- Histórico é projeção — nunca fonte de dado novo
- IAM é transversal — enforcement sempre no backend
- O servidor decide; o navegador só antecipa
- Dados de rede reais ficam fora do repositório
- Chamados finalizados são imutáveis
- Correções geram novos chamados — nunca alteram o original
- Decisões técnicas registradas em ADR

---

# 11. Fora de Escopo Atual

- APIs públicas / integrações externas
- Integração com IPAM / verificação da rede real (ADR-075)
- Multitenancy
- Mobile / offline-first
- Infra hardening avançado

---

Fonte:
- Estrutura real em `web/`
- Testes automatizados
- ADRs em `DECISIONS/` (especialmente ADR-058, ADR-059, ADR-064 a ADR-077)
