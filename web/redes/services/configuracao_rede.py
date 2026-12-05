"""
Configuração de rede gerada a partir do número do item (ADR-075).

Serviço central do domínio `redes/`: dado o perfil de rede da loja, a chave do item de rede
(ADR-070) e o número da instância (ex.: PDV 3), diz quais números são permitidos e gera
IP, máscara, gateway e hostname — com a origem (linha da regra) e a versão das regras.

A validação continua em `validacao_rede`; o que este serviço gera passa nela (testado).
`redes/` não conhece `chamados/` nem `cadastro/`.
"""

from __future__ import annotations

from dataclasses import dataclass
from ipaddress import IPv4Network

from redes.services.regras_rede import ConjuntoRegras, instancias
from redes.services.validacao_rede import (
    MARCADOR_NUMERO_HOSTNAME,
    MOTIVO_NUMERO_LOGICO_FORA_DA_REGRA,
    MOTIVO_PERFIL_LOJA_NAO_DEFINIDO,
    MOTIVO_REDE_BASE_NAO_DEFINIDA,
    MOTIVO_REGRA_PENDENTE,
    MOTIVO_SEM_REGRA,
    ContextoLoja,
    PoliticaIp,
    RegraEndereco,
    _ip_na_rede,
    _rede_24,
)

MOTIVO_TIPO_SEM_CHAVE_REDE = "TIPO_SEM_CHAVE_REDE"
MOTIVO_IP_POR_FAIXA_NAO_SUPORTADO = "IP_POR_FAIXA_NAO_SUPORTADO"


@dataclass(frozen=True)
class ConfiguracaoGerada:
    numero: int
    ip: str
    mascara: str
    gateway: str
    hostname: str
    regra_id: str
    versao_regras: str


class ConfiguracaoIndisponivel(Exception):
    """Não há configuração para gerar; `motivo` usa o vocabulário do motor de validação."""

    def __init__(self, motivo: str, mensagem: str) -> None:
        super().__init__(mensagem)
        self.motivo = motivo
        self.mensagem = mensagem


# --------------------------------------------------------------------------


def _linhas(regras: ConjuntoRegras, chave: str, perfil: str) -> list[RegraEndereco]:
    chave_norm = (chave or "").strip().upper()
    perfil_norm = (perfil or "").strip().upper()
    if not chave_norm or not perfil_norm:
        return []
    return sorted(
        (
            r
            for r in regras.regras_por_item.values()
            if r.chave == chave_norm and r.perfil == perfil_norm
        ),
        key=lambda r: r.numero_logico_inicial,
    )


def _final(regra: RegraEndereco, numero: int) -> int | None:
    """Último octeto do IP da instância `numero` na linha (None quando a regra não define pelo número)."""
    if regra.politica == PoliticaIp.OFFSET_FIXO:
        return regra.final
    if regra.politica == PoliticaIp.SEQUENCIAL and regra.faixa_inicio is not None:
        return regra.faixa_inicio + (numero - regra.numero_logico_inicial)
    return None


def _numero_permitido(regra: RegraEndereco, numero: int) -> bool:
    if regra.pendencia or numero not in instancias(regra):
        return False
    final = _final(regra, numero)
    return final is not None and final not in regra.reservados


def numeros_permitidos(regras: ConjuntoRegras, chave: str, perfil: str) -> list[int]:
    """Números de instância permitidos para a chave no perfil (sem pendências e sem finais reservados)."""
    numeros: set[int] = set()
    for regra in _linhas(regras, chave, perfil):
        numeros.update(n for n in instancias(regra) if _numero_permitido(regra, n))
    return sorted(numeros)


def _mascara(prefixo: int | None) -> str:
    if prefixo is None:
        return ""
    return str(IPv4Network(f"0.0.0.0/{prefixo}").netmask)


def _hostname(regra: RegraEndereco, numero: int) -> str:
    modelo = (regra.hostname or "").strip().upper()
    return modelo.replace(MARCADOR_NUMERO_HOSTNAME.upper(), f"{numero:02d}")


def gerar_configuracao(
    regras: ConjuntoRegras, contexto: ContextoLoja, chave: str, numero: int
) -> ConfiguracaoGerada:
    perfil = (contexto.perfil or "").strip().upper()
    if not perfil:
        raise ConfiguracaoIndisponivel(
            MOTIVO_PERFIL_LOJA_NAO_DEFINIDO, "Segmentação de rede não definida."
        )
    if not (chave or "").strip():
        raise ConfiguracaoIndisponivel(
            MOTIVO_TIPO_SEM_CHAVE_REDE,
            "O tipo de equipamento não tem chave de rede no cadastro.",
        )

    linhas = _linhas(regras, chave, perfil)
    if not linhas:
        raise ConfiguracaoIndisponivel(
            MOTIVO_SEM_REGRA,
            f"Não há regra de rede para '{chave.upper()}' no perfil {perfil}.",
        )

    regra = regras.regra_para(chave, perfil, numero)
    if regra is None:
        raise ConfiguracaoIndisponivel(
            MOTIVO_NUMERO_LOGICO_FORA_DA_REGRA,
            f"Número {numero} fora da regra de '{chave.upper()}'.",
        )
    if regra.pendencia:
        raise ConfiguracaoIndisponivel(
            MOTIVO_REGRA_PENDENTE, f"Regra com pendência em aberto ({regra.pendencia})."
        )
    if regra.politica == PoliticaIp.FAIXA:
        raise ConfiguracaoIndisponivel(
            MOTIVO_IP_POR_FAIXA_NAO_SUPORTADO,
            f"A regra de '{chave.upper()}' é de faixa livre: o IP não é definido pelo número.",
        )
    if not _numero_permitido(regra, numero):
        raise ConfiguracaoIndisponivel(
            MOTIVO_NUMERO_LOGICO_FORA_DA_REGRA,
            f"Número {numero} não permitido para '{chave.upper()}' (fora da faixa ou reservado).",
        )

    rede = _rede_24(contexto.rede_base)
    if rede is None:
        raise ConfiguracaoIndisponivel(
            MOTIVO_REDE_BASE_NAO_DEFINIDA,
            "Rede da loja não definida (confira bandeira e código histórico no cadastro).",
        )

    return ConfiguracaoGerada(
        numero=numero,
        ip=_ip_na_rede(rede, _final(regra, numero)),
        mascara=_mascara(regra.prefixo_mascara),
        gateway=_ip_na_rede(rede, regra.gateway_final)
        if regra.gateway_final is not None
        else "",
        hostname=_hostname(regra, numero),
        regra_id=regra.origem.linha_id,
        versao_regras=regras.versao,
    )


def mapa_configuracoes(
    regras: ConjuntoRegras, contexto: ContextoLoja, chave: str
) -> dict[int, ConfiguracaoGerada]:
    """Configuração de cada número permitido (para a tela antecipar os campos)."""
    mapa: dict[int, ConfiguracaoGerada] = {}
    for numero in numeros_permitidos(regras, chave, contexto.perfil or ""):
        try:
            mapa[numero] = gerar_configuracao(regras, contexto, chave, numero)
        except ConfiguracaoIndisponivel:
            continue
    return mapa
