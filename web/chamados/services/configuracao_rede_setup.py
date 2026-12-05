"""
Configuração de rede no setup do Chamado (ADR-074 / ADR-075).

- Segmentação usada no Chamado: a da loja quando classificada (travada); escolhida no
  Chamado quando a loja é Padrão. A escolha não altera o cadastro da loja.
- Dados de rede do item: calculados pelo `redes/` a partir do Nº (o navegador não decide).
- Tradução segmentação → perfil do motor de rede: NAO_SEGMENTADO → LEGACY_FLAT.

Dependências: chamados → redes (permitida); chamados → cadastro (leitura da loja).
"""

from __future__ import annotations

from redes.services.configuracao_rede import (
    MOTIVO_IP_POR_FAIXA_NAO_SUPORTADO,
    ConfiguracaoIndisponivel,
    gerar_configuracao,
    mapa_configuracoes,
    numeros_permitidos,
)
from redes.services.regras_rede import (
    ConjuntoRegras,
    RegrasRedeInvalidas,
    carregar_regras_configuradas,
)
from redes.services.validacao_rede import (
    MOTIVO_NUMERO_LOGICO_FORA_DA_REGRA,
    ContextoLoja,
)

SEGMENTADO = "SEGMENTADO"
NAO_SEGMENTADO = "NAO_SEGMENTADO"
SEGMENTACOES = (SEGMENTADO, NAO_SEGMENTADO)
PADRAO_LOJA = "PADRAO"

PERFIL_REDE_POR_SEGMENTACAO = {SEGMENTADO: "SEGMENTADO", NAO_SEGMENTADO: "LEGACY_FLAT"}

CAMPOS_REDE_CALCULADOS = [
    "ip",
    "mascara",
    "gateway",
    "hostname",
    "regra_rede",
    "versao_regras_rede",
]
CAMPOS_REDE_ITEM = ["numero_logico", *CAMPOS_REDE_CALCULADOS]

# Erros que o gate não explica bem (o Nº escolhido em si é o problema)
_MOTIVOS_DO_NUMERO = {
    MOTIVO_NUMERO_LOGICO_FORA_DA_REGRA,
    MOTIVO_IP_POR_FAIXA_NAO_SUPORTADO,
}


# --------------------------------------------------------------------------
# Segmentação
# --------------------------------------------------------------------------


def _segmentacao_da_loja(chamado) -> str:
    valor = chamado.loja.segmentacao
    return valor if valor in SEGMENTACOES else ""


def segmentacao_escolhivel(chamado) -> bool:
    """Loja Padrão: a segmentação é escolhida no Chamado."""
    return chamado.loja.segmentacao == PADRAO_LOJA


def segmentacao_efetiva(chamado) -> str:
    """Segmentação que vale para o Chamado ("" quando ainda não definida)."""
    em_abertura = chamado.status == chamado.Status.EM_ABERTURA
    if not em_abertura and chamado.segmentacao_rede:
        # Chamado já saiu da abertura: vale o que foi registrado, mesmo que a loja mude depois
        return chamado.segmentacao_rede
    return _segmentacao_da_loja(chamado) or chamado.segmentacao_rede


def perfil_rede_do_chamado(chamado) -> str:
    return PERFIL_REDE_POR_SEGMENTACAO.get(segmentacao_efetiva(chamado), "")


def aplicar_segmentacao(chamado, valor: str | None) -> list[str]:
    """
    Grava a segmentação no Chamado: a da loja quando classificada; senão a escolha recebida.
    Não altera o cadastro da loja. Retorna erros.
    """
    da_loja = _segmentacao_da_loja(chamado)
    if da_loja:
        novo = da_loja
    else:
        escolhido = (valor or "").strip().upper()
        if escolhido and escolhido not in SEGMENTACOES:
            return ["Segmentação inválida: escolha Segmentada ou Não segmentada."]
        novo = escolhido
    if chamado.segmentacao_rede != novo:
        chamado.segmentacao_rede = novo
        chamado.save(update_fields=["segmentacao_rede"])
    return []


# --------------------------------------------------------------------------
# Regras e itens
# --------------------------------------------------------------------------


def carregar_regras_ou_vazio() -> ConjuntoRegras:
    try:
        return carregar_regras_configuradas()
    except RegrasRedeInvalidas:
        return ConjuntoRegras()


def contexto_rede(
    chamado, regras: ConjuntoRegras, segmentacao: str | None = None
) -> ContextoLoja:
    seg = segmentacao_efetiva(chamado) if segmentacao is None else segmentacao
    loja = chamado.loja
    return regras.contexto_loja(
        perfil=PERFIL_REDE_POR_SEGMENTACAO.get(seg, ""),
        bandeira=loja.logomarca,
        codigo_historico=loja.hist,
    )


def item_no_escopo(item) -> bool:
    return bool(item.deve_configurar and item.equipamento_configuravel)


def limpar_rede_calculada(item) -> None:
    item.ip = None
    item.mascara = item.gateway = item.hostname = ""
    item.regra_rede = item.versao_regras_rede = ""


def _rotulo(item) -> str:
    from chamados.services.validacao_rede_abertura import rotulo_item

    return rotulo_item(item)


def aplicar_rede_no_item(
    item, numero_raw, regras: ConjuntoRegras, contexto: ContextoLoja
) -> list[str]:
    """
    Recalcula os dados de rede do item a partir do Nº (sem salvar). O que o navegador
    tenha enviado para IP/máscara/gateway/hostname não é lido. Retorna erros do Nº.
    """
    limpar_rede_calculada(item)
    texto = str(numero_raw or "").strip()
    permitidos = numeros_permitidos(regras, item.chave_item_rede, contexto.perfil or "")

    if not texto:
        # item com um único número possível (ex.: Gerência) é numerado automaticamente
        item.numero_logico = permitidos[0] if len(permitidos) == 1 else None
    elif texto.isdigit() and 1 <= int(texto) <= 32767:
        item.numero_logico = int(texto)
    else:
        item.numero_logico = None
        return [f"Item '{_rotulo(item)}': Nº '{texto}' inválido."]

    if item.numero_logico is None:
        return []
    try:
        cfg = gerar_configuracao(
            regras, contexto, item.chave_item_rede, item.numero_logico
        )
    except ConfiguracaoIndisponivel as exc:
        if exc.motivo in _MOTIVOS_DO_NUMERO:
            return [f"Item '{_rotulo(item)}': {exc.mensagem}"]
        return []  # sem regra, sem segmentação etc.: o gate explica

    item.ip = cfg.ip
    item.mascara = cfg.mascara
    item.gateway = cfg.gateway
    item.hostname = cfg.hostname
    item.regra_rede = cfg.regra_id
    item.versao_regras_rede = cfg.versao_regras
    return []


# --------------------------------------------------------------------------
# Dados para a tela (o JS só antecipa; o servidor recalcula ao salvar)
# --------------------------------------------------------------------------


def dados_rede_para_tela(chamado, itens, regras: ConjuntoRegras) -> dict[int, dict]:
    """
    Por item no escopo: números permitidos e configuração por número, para cada segmentação
    possível no Chamado (as duas quando a loja é Padrão; só a da loja quando classificada).
    """
    if segmentacao_escolhivel(chamado):
        segmentacoes = list(SEGMENTACOES)
    else:
        segmentacoes = (
            [segmentacao_efetiva(chamado)] if segmentacao_efetiva(chamado) else []
        )
    contextos = {seg: contexto_rede(chamado, regras, seg) for seg in segmentacoes}

    dados: dict[int, dict] = {}
    for item in itens:
        if not item.equipamento_configuravel:
            continue
        numeros: dict[str, list[int]] = {}
        configs: dict[str, dict[str, dict[str, str]]] = {}
        for seg, ctx in contextos.items():
            mapa = mapa_configuracoes(regras, ctx, item.chave_item_rede)
            numeros[seg] = numeros_permitidos(
                regras, item.chave_item_rede, ctx.perfil or ""
            )
            configs[seg] = {
                str(n): {
                    "ip": c.ip,
                    "mascara": c.mascara,
                    "gateway": c.gateway,
                    "hostname": c.hostname,
                }
                for n, c in mapa.items()
            }
        dados[item.id] = {
            "chave": item.chave_item_rede,
            "numeros": numeros,
            "configs": configs,
        }
    return dados
