# Arquitetura — EXPANSÃO360

Este documento descreve **como o sistema EXPANSÃO360 é construído** —
quais apps existem, o que cada um faz, como eles se comunicam
e onde cada regra de negócio vive.

> O que o sistema deve fazer: consulte `REQUIREMENTS.md`.
> Decisões técnicas pontuais: consulte `DECISIONS/`.
> Fonte de verdade: código em `web/`, ADRs em `DECISIONS/`, testes automatizados.
>
> Documento oficial (Project). O `ARCHITECTURE.md` do repositório é cópia deste.

Última revisão: 2026-12-06 (sincronizado com o código da branch `dev` — Central de Histórico)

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
| `historico/`  | Existe      | Central de Histórico — consultas de leitura e projeção do encerramento |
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

**Consome:** `redes/` — para listar as chaves de item de rede (ADR-072) e, no import de lojas,
para conferir a rede de cada loja (bandeira + Cód. Histórico → rede; IP Banco 12 = .12 da rede).
`Equipamento` e `Loja` não dependem de `redes/`: a conferência é só do comando de importação.

**Importação de lojas:** `manage.py import_lojas <planilha> [--dry-run] [--relatorio avisos.csv]`
— lê a planilha corporativa de filiais (.xls, .xlsx ou CSV), idempotente por Filial, preserva a
segmentação, limpa marcadores (IP 0.0.0.0, telefone 00000000) com aviso e nunca bloqueia por
divergência de rede (só relata). Guia: `docs/cadastro/IMPORT_LOJAS.md`.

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
- `ChamadoStatusLog` — uma linha por transição de status, com autor e origem; somente inserção (ADR-078)
- `Chamado.finalizado_por` e `EvidenciaChamado.criado_por` — responsável pela finalização e por cada
  anexo (ADR-078)
- `ItemConfiguracaoLog` — log de alterações de configuração de item

**Responsabilidades:**

- Dono do STATUS do Chamado
- Dono das regras de transição de status (gates)
- Registro de toda transição de status: `Chamado.save()` grava o `ChamadoStatusLog` quando o status
  persistido muda; quem muda informa o autor com `definir_status(novo, usuario=..., origem=...)`.
  Finalização por um ponto único, `registrar_finalizacao(usuario)` (data + responsável) — ADR-078
- Geração do snapshot de itens no momento da abertura
- Setup de rede: segmentação do Chamado, Nº do item e rede calculada pelo `redes/` (ADR-075)
- Registro do MAC no item e verificação de conflito entre ativos (ADR-076,
  serviço único `chamados/services/mac_ativo.py`, usado pelos dois caminhos de gravação da execução)
- Configuração do item: `status_configuracao` é a fonte da verdade; marcar, desfazer (com motivo) e log
  passam por `chamados/services/configuracao_item.py` (ADR-077)
- Validação de integridade (retorno só de envio finalizado, etc.)

**Gates implementados aqui:**

| Gate | Transição | Regra |
|------|-----------|-------|
| Abertura | EM_ABERTURA → ABERTO | Rede dos itens marcados conforme as regras (ADR-071/075) |
| Gate 1 | ABERTO → EM_EXECUCAO | Chamado tem itens + técnico com sessão ativa |
| Gate 2 | EM_EXECUCAO → AGUARDANDO_NF | Itens validados + C.EQUIPAMENTO preenchido (MAC não bloqueia) |
| Gate 3 | AGUARDANDO_NF → AGUARDANDO_COLETA | NF preenchida + evidência obrigatória anexada |
| Gate 4 | AGUARDANDO_COLETA → FINALIZADO | Coleta confirmada |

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
- **Trilha de auditoria (ADR-079):** `AuditoriaAcao` (somente inserção) e `AuditoriaMiddleware`, que
  grava NEGADO em todo 403 (com a capability que faltou ou motivo "regra"), PERMITIDO em toda escrita
  autenticada e ERRO em escrita que terminou em exceção. `CapabilityNegada` / `exigir_capability` /
  `marcar_negacao` informam a capability quando a negação acontece fora do mixin (view de função,
  serviço). A entidade afetada vem do nome do parâmetro da URL — `iam/` não importa apps de cima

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

**É consumido por:** `users/`, `cadastro/`, `chamados/`, `execucao/`, `historico/` (leitura da auditoria)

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

**É consumido por:** `chamados/` (setup e gate de abertura), `cadastro/` (opções de chave e conferência
de rede no import de lojas)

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

## 3.7 `historico/` — Central de Histórico

**Papel:** Memória operacional do sistema. Consulta, consolida e apresenta o que aconteceu com
lojas, ativos, notas fiscais, chamados e usuários. **Nunca cria, altera ou corrige registros
operacionais.**

**Uma única área Histórico:** uma entrada "Histórico" na barra lateral e a mesma navegação (abas
Visão geral · Chamados · Lojas · Ativos · Notas fiscais · Auditoria) em todas as páginas.
A antiga lista "Histórico de Chamados" (`/execucao/historico/`) foi incorporada como página
"Chamados"; o endereço antigo redireciona (301) mantendo os filtros.

**Páginas** (todas exigem `historico.visualizar`):

| Página | Rota | Requisito |
|---|---|---|
| Visão geral + busca global | `/historico/` | RF-14 |
| Perfil histórico da loja | `/historico/lojas/<código>/` | RF-09 |
| Rastreabilidade do ativo | `/historico/ativos/<código>/` | RF-11 |
| Lista de chamados (busca por texto, loja, status, tipo, período) | `/historico/chamados/` | RF-12 |
| Consulta do chamado | `/historico/chamados/<id>/` | RF-12 |
| Consulta por NF | `/historico/nf/<número>/` | RF-12 |
| Auditoria de ações | `/historico/auditoria/` | RF-13 |

**Duas formas de leitura:**

1. **Consulta ao vivo** (serviços em `historico/services/`) dos registros de `chamados/`,
   `execucao/`, `cadastro/` e da auditoria de `iam/` — é o que as páginas mostram, inclusive
   chamados em andamento. Regras em `docs/historico/CONTRATO_DADOS_HISTORICO.md`:
   - identidade do ativo = código sem espaços e em maiúsculas (a mesma chave do ADR-076);
   - só Chamado FINALIZADO move o ativo (ENVIO → loja; RETORNO com item RETORNADO → Matriz);
   - linha do tempo só com fatos que têm data registrada — nada é inventado.
2. **Projeção materializada**, gerada por signal quando o Chamado é finalizado ou cancelado:
   - `HistoricoExecucao` — retrato do Chamado. O **contexto do cadastro** (loja, projeto, kit) fica
     congelado no primeiro encerramento; data e responsável são completados depois
   - `HistoricoAtivoTimeline` — evento por ativo (código, Nº de série e MAC no momento do evento —
     cópia, não cadastro de MAC; ADR-076)

**Princípio fundamental:**

> `historico/` só escreve as próprias tabelas de projeção, derivadas dos registros
> operacionais. Nunca altera `chamados/`, `execucao/` nem `iam/` e não é fonte de dado novo
> (ex.: não existe "cadastro de MAC" no histórico). Inconsistências encontradas (ex.: ativo em dois
> chamados abertos) são **apontadas**, nunca corrigidas — a correção é um novo chamado.

**Comandos de manutenção da projeção:** `corrigir_timeline_ativos` (tipo e data dos eventos de ativo).

**Consome:** `cadastro/`, `chamados/`, `execucao/`, `iam/` (leitura)

**É consumido por:** `dashboards/`

> Dívida registrada: o signal acopla a projeção ao `Chamado.save()` (se a projeção falhar, o save falha).

**Fonte:** `web/historico/`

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
historico/ também lê cadastro/ (identificação da loja) e iam/ (trilha de auditoria).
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
    NÃO TEM → HTTP 403, ação bloqueada ──┐
    TEM     → ação executada             │
        ↓                                ▼
AuditoriaMiddleware (iam/) registra: quem, quando, ação, capability,
registro afetado e resultado (PERMITIDO / NEGADO / ERRO) — ADR-079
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
- Histórico é projeção — nunca fonte de dado novo; consulta, consolida e apresenta
- Toda transição de status do Chamado e toda ação sensível ficam registradas (ADR-078, ADR-079)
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
- ADRs em `DECISIONS/` (especialmente ADR-058, ADR-059, ADR-064 a ADR-079)
