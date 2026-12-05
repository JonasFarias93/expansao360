# ADR-075 — Configuração de rede calculada no setup a partir do número do item

- **Data:** 2026-12-05
- **Status:** Aceito
- **Relacionados:** ADR-067, ADR-068, ADR-070, ADR-071, ADR-074

## Decisão

1. **O Chamado registra a segmentação usada** (`Chamado.segmentacao_rede`: `SEGMENTADO` ou `NAO_SEGMENTADO`):
   - loja **Segmentada / Não segmentada** → copiada da loja e **travada** no Chamado;
   - loja **Padrão** → o usuário **escolhe** no setup; obrigatória quando há item configurável;
   - a escolha fica no Chamado e **não altera** o cadastro da loja; mudar a loja depois não altera Chamados.
2. **O usuário escolhe só o Nº.** O campo vira um dropdown com os números permitidos para a chave do tipo no
   perfil (instâncias das linhas de regra, sem números cujo endereço é reservado). IP, máscara, gateway e
   hostname são **calculados pelo `redes/`** e exibidos só para leitura.
3. **O servidor recalcula e não confia no navegador:** ao salvar, os dados de rede do item são gerados a partir
   de (segmentação do Chamado, chave do tipo, Nº). Valores de IP/máscara/gateway/hostname vindos do POST são
   ignorados. O JS só antecipa a visualização.
4. **Serviço central em `redes/`** (`redes.services.configuracao_rede`): números permitidos por chave/perfil e
   geração da configuração (IP, máscara, gateway, hostname, id da linha de regra, versão do arquivo de regras).
   A validação continua em `validacao_rede` e o gate do ADR-071 revalida tudo no momento de ir para a fila.
5. **Snapshot da regra no item:** além dos dados de rede, o item guarda o id da linha de regra (ex.: `END-002`) e
   a versão do arquivo de regras usada. Mudar as regras depois não muda Chamados existentes.
6. **Nº obrigatório** para item no escopo; item com um único Nº possível já vem numerado.
7. **Duplicidade:** dentro do Chamado, o mesmo Nº não pode ser usado em dois itens da mesma chave (o dropdown
   desabilita os já usados e o servidor bloqueia); IP e hostname repetidos continuam bloqueados (ADR-071).
8. **Validação da rede real** (IPAM, disponibilidade) fica fora deste ADR. Ping não prova que um IP está livre.
9. `redes.PerfilRede` e `redes.RegraRedeEquipamento` (models antigos, sem uso) **não** são usados; a remoção
   segue como tarefa separada.

## Decisões do Jonas (2026-12-05)

- **Duplicidade entre Chamados não bloqueia** (por enquanto). A conferência é só dentro do Chamado.
- **Trocar a segmentação** (loja Padrão) **recalcula automaticamente** os dados de rede de todos os itens
  (IP, máscara, gateway, hostname); a tela atualiza na hora e o servidor recalcula ao salvar.

## Consequências

- Configuração tecnicamente coerente por construção; o gate vira rede de segurança.
- Enquanto o arquivo de regras não tiver regras **não segmentadas** (PEN-013/014), Chamado em loja Não segmentada
  (ou Padrão com escolha "Não segmentado") com item configurável **não abre** (motivo "sem regra").
- Regra de faixa livre (`FAIXA`, só nas regras de exemplo) não define IP pelo número: **não é suportada no setup por
  enquanto** (motivo `IP_POR_FAIXA_NAO_SUPORTADO`). As regras reais atuais não usam `FAIXA`; se passarem a usar,
  o IP será escolhido num dropdown dos endereços da faixa.
