# web/redes/services/validacao_rede.py
"""
Motor genérico de validação de configuração de rede (ADR-066, ADR-067).

- Valida IP, Máscara e Gateway de um item, campo a campo.
- A regra chega como DADO (`RegraEndereco`), com origem rastreável na planilha.
  Não há condicional por equipamento, tipo ou grupo neste módulo.
- O motor só diagnostica. Bloquear ou não é decisão do consumidor (ADR-056).

Puro: sem Django e sem banco. A busca da regra aplicável (por loja, grupo, item)
fica fora deste módulo e será construída a partir da planilha (ADR-067).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from ipaddress import AddressValueError, IPv4Address, IPv4Network, NetmaskValueError


class StatusCampo(str, Enum):
    VALIDO = "VALIDO"
    DIVERGENTE = "DIVERGENTE"
    REGRA_INEXISTENTE = "REGRA_INEXISTENTE"
    AVISO = "AVISO"


# Precedência do status geral (ADR-066, aceita em 2026-12-04)
_PRECEDENCIA = [
    StatusCampo.DIVERGENTE,
    StatusCampo.REGRA_INEXISTENTE,
    StatusCampo.AVISO,
    StatusCampo.VALIDO,
]


class Campo(str, Enum):
    IP = "IP"
    MASCARA = "MASCARA"
    GATEWAY = "GATEWAY"
    HOSTNAME = "HOSTNAME"


class PoliticaIp(str, Enum):
    # Mesmos valores de RegraRedeEquipamento.IpPolicy (ADR-053)
    OFFSET_FIXO = "OFFSET_FIXO"
    FAIXA = "FAIXA"
    SEQUENCIAL = "SEQUENCIAL"


# Motivos padronizados (ADR-047)
MOTIVO_OK = "OK"
MOTIVO_CAMPO_NAO_INFORMADO = "CAMPO_NAO_INFORMADO"
MOTIVO_INVALID_IP_FORMAT = "INVALID_IP_FORMAT"
MOTIVO_INVALID_MASCARA_FORMAT = "INVALID_MASCARA_FORMAT"
MOTIVO_PREFIX_MISMATCH = "PREFIX_MISMATCH"
MOTIVO_IP_DIVERGENTE = "IP_DIVERGENTE"
MOTIVO_IP_FORA_DA_FAIXA = "IP_FORA_DA_FAIXA"
MOTIVO_IP_RESERVADO = "IP_RESERVADO"
MOTIVO_TYPO_WARNING = "TYPO_WARNING"
MOTIVO_NUMERO_LOGICO_AUSENTE = "NUMERO_LOGICO_AUSENTE"
MOTIVO_FAIXA_ESGOTADA = "FAIXA_ESGOTADA"
MOTIVO_MASCARA_DIVERGENTE = "MASCARA_DIVERGENTE"
MOTIVO_GATEWAY_DIVERGENTE = "GATEWAY_DIVERGENTE"
MOTIVO_HOSTNAME_DIVERGENTE = "HOSTNAME_DIVERGENTE"

# Marcador do número lógico (2 dígitos) no modelo de hostname: "ITEM{nn}" → "ITEM03"
MARCADOR_NUMERO_HOSTNAME = "{nn}"
MOTIVO_SEM_REGRA = "SEM_REGRA"
MOTIVO_SEM_REGRA_PARA_CAMPO = "SEM_REGRA_PARA_CAMPO"
MOTIVO_PERFIL_LOJA_NAO_DEFINIDO = "PERFIL_LOJA_NAO_DEFINIDO"
MOTIVO_REGRA_DE_OUTRO_PERFIL = "REGRA_DE_OUTRO_PERFIL"
MOTIVO_REDE_BASE_NAO_DEFINIDA = "REDE_BASE_NAO_DEFINIDA"
MOTIVO_REGRA_PENDENTE = "REGRA_PENDENTE"
MOTIVO_NUMERO_LOGICO_FORA_DA_REGRA = "NUMERO_LOGICO_FORA_DA_REGRA"


# --------------------------------------------------------------------------
# Entradas
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class OrigemRegra:
    """De onde a regra veio na planilha (ADR-067). `linha_id` é o ID estável da linha."""

    planilha: str
    aba: str
    linha_id: str

    def __str__(self) -> str:
        return f"{self.planilha}/{self.aba}/{self.linha_id}"


@dataclass(frozen=True)
class RegraEndereco:
    """Regra de endereçamento de um item de grupo, para um perfil de rede."""

    grupo: str
    item: str
    perfil: str
    politica: PoliticaIp
    origem: OrigemRegra
    final: int | None = None  # OFFSET_FIXO
    faixa_inicio: int | None = None  # FAIXA / SEQUENCIAL
    faixa_fim: int | None = None  # FAIXA / SEQUENCIAL
    numero_logico_inicial: int = 1  # 1ª instância coberta (fixo: a instância da linha)
    hostname: str | None = None  # modelo: literal ("ITEM01") ou com "{nn}" ("ITEM{nn}")
    prefixo_mascara: int | None = None  # ex.: 26 para /26
    gateway_final: int | None = None  # último octeto do gateway
    reservados: frozenset[int] = field(default_factory=frozenset)
    pendencia: str | None = None  # ID da pendência (governança "Pendência", ADR-067)
    chave: str = ""  # item de rede (ADR-070): liga TipoEquipamento.chave_item_rede

    def descricao(self) -> str:
        return (
            f"{self.grupo}/{self.item} · {self.perfil} · {self.politica.value} "
            f"· origem {self.origem}"
        )


@dataclass(frozen=True)
class ContextoLoja:
    """Perfil de rede da loja (LEGACY_FLAT / SEGMENTADO) e um IP da rede da loja (/24)."""

    perfil: str | None
    rede_base: str


@dataclass(frozen=True)
class ConfiguracaoInformada:
    ip: str
    mascara: str
    gateway: str
    hostname: str = ""


# --------------------------------------------------------------------------
# Saída
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class ResultadoCampo:
    campo: Campo
    informado: str
    esperado: str | None
    status: StatusCampo
    regra: str
    motivo: str
    sugestao: str | None = None


@dataclass(frozen=True)
class ResultadoValidacaoRede:
    campos: tuple[ResultadoCampo, ...]

    @property
    def status_geral(self) -> StatusCampo:
        presentes = {c.status for c in self.campos}
        for status in _PRECEDENCIA:
            if status in presentes:
                return status
        return StatusCampo.VALIDO

    def campo(self, campo: Campo) -> ResultadoCampo:
        for resultado in self.campos:
            if resultado.campo == campo:
                return resultado
        raise KeyError(campo)


# --------------------------------------------------------------------------
# Motor
# --------------------------------------------------------------------------


def validar_configuracao_rede(
    contexto: ContextoLoja,
    regra: RegraEndereco | None,
    informado: ConfiguracaoInformada,
    *,
    numero_logico: int | None = None,
) -> ResultadoValidacaoRede:
    valores = {
        Campo.IP: informado.ip or "",
        Campo.MASCARA: informado.mascara or "",
        Campo.GATEWAY: informado.gateway or "",
        Campo.HOSTNAME: informado.hostname or "",
    }

    perfil_loja = (contexto.perfil or "").strip().upper()
    if not perfil_loja:
        return _todos_sem_regra(
            valores,
            regra.descricao() if regra else "—",
            MOTIVO_PERFIL_LOJA_NAO_DEFINIDO,
        )
    if regra is None:
        return _todos_sem_regra(valores, "—", MOTIVO_SEM_REGRA)
    if regra.perfil.strip().upper() != perfil_loja:
        return _todos_sem_regra(
            valores, regra.descricao(), MOTIVO_REGRA_DE_OUTRO_PERFIL
        )
    if regra.pendencia:
        return _todos_sem_regra(
            valores,
            regra.descricao(),
            MOTIVO_REGRA_PENDENTE,
            sugestao=f"Regra com pendência em aberto ({regra.pendencia}).",
        )

    rede = _rede_24(contexto.rede_base)
    return ResultadoValidacaoRede(
        campos=(
            _validar_ip(valores[Campo.IP], regra, rede, numero_logico),
            _validar_mascara(valores[Campo.MASCARA], regra),
            _validar_gateway(valores[Campo.GATEWAY], regra, rede),
            _validar_hostname(valores[Campo.HOSTNAME], regra, numero_logico),
        )
    )


# ------------------------------- IP -------------------------------


def _validar_ip(
    informado: str,
    regra: RegraEndereco,
    rede: IPv4Network | None,
    numero_logico: int | None,
) -> ResultadoCampo:
    def resultado(status, motivo, esperado=None, sugestao=None):
        return ResultadoCampo(
            Campo.IP, informado, esperado, status, regra.descricao(), motivo, sugestao
        )

    if rede is None:
        return resultado(StatusCampo.REGRA_INEXISTENTE, MOTIVO_REDE_BASE_NAO_DEFINIDA)

    # Esperado conforme a política (dados da regra)
    if regra.politica == PoliticaIp.OFFSET_FIXO and regra.final is not None:
        alvo = {regra.final}
        esperado = _ip_na_rede(rede, regra.final)
    elif regra.politica == PoliticaIp.FAIXA and None not in (
        regra.faixa_inicio,
        regra.faixa_fim,
    ):
        alvo = set(range(regra.faixa_inicio, regra.faixa_fim + 1))
        esperado = f"{_ip_na_rede(rede, regra.faixa_inicio)}–{regra.faixa_fim}"
    elif regra.politica == PoliticaIp.SEQUENCIAL and regra.faixa_inicio is not None:
        if numero_logico is None or numero_logico < 1:
            return resultado(StatusCampo.DIVERGENTE, MOTIVO_NUMERO_LOGICO_AUSENTE)
        if numero_logico < regra.numero_logico_inicial:
            return resultado(
                StatusCampo.REGRA_INEXISTENTE, MOTIVO_NUMERO_LOGICO_FORA_DA_REGRA
            )
        final = regra.faixa_inicio + (numero_logico - regra.numero_logico_inicial)
        if regra.faixa_fim is not None and final > regra.faixa_fim:
            return resultado(StatusCampo.REGRA_INEXISTENTE, MOTIVO_FAIXA_ESGOTADA)
        alvo = {final}
        esperado = _ip_na_rede(rede, final)
    else:
        return resultado(StatusCampo.REGRA_INEXISTENTE, MOTIVO_SEM_REGRA_PARA_CAMPO)

    if not informado.strip():
        return resultado(StatusCampo.DIVERGENTE, MOTIVO_CAMPO_NAO_INFORMADO, esperado)

    ip = _parse_ip(informado)
    if ip is None:
        return resultado(StatusCampo.DIVERGENTE, MOTIVO_INVALID_IP_FORMAT, esperado)
    if ip not in rede:
        return resultado(StatusCampo.DIVERGENTE, MOTIVO_PREFIX_MISMATCH, esperado)

    final_informado = int(str(ip).split(".")[-1])
    if final_informado in regra.reservados:
        return resultado(StatusCampo.DIVERGENTE, MOTIVO_IP_RESERVADO, esperado)
    if final_informado in alvo:
        return resultado(StatusCampo.VALIDO, MOTIVO_OK, esperado)

    if len(alvo) == 1:
        final_esperado = next(iter(alvo))
        if _parece_typo(final_informado, final_esperado):
            return resultado(
                StatusCampo.AVISO,
                MOTIVO_TYPO_WARNING,
                esperado,
                f"Você quis dizer {_ip_na_rede(rede, final_esperado)}?",
            )
        return resultado(StatusCampo.DIVERGENTE, MOTIVO_IP_DIVERGENTE, esperado)

    return resultado(StatusCampo.DIVERGENTE, MOTIVO_IP_FORA_DA_FAIXA, esperado)


def _parece_typo(informado: int, esperado: int) -> bool:
    """
    Dígito repetido a mais (ADR-050): ex. `.177` quando o esperado é `.17`.
    Dígito omitido (ex. `.1` quando o esperado é `.17`) NÃO é tratado como typo: costuma ser outro endereço válido
    (ex.: gateway) e deve aparecer como divergência. Regra de forma, não de equipamento.
    """
    a, b = str(informado), str(esperado)
    if len(a) != len(b) + 1:
        return False
    for i in range(1, len(a)):
        if a[i] == a[i - 1] and a[:i] + a[i + 1 :] == b:
            return True
    return False


# ----------------------------- MÁSCARA -----------------------------


def _validar_mascara(informado: str, regra: RegraEndereco) -> ResultadoCampo:
    def resultado(status, motivo, esperado=None):
        return ResultadoCampo(
            Campo.MASCARA, informado, esperado, status, regra.descricao(), motivo
        )

    if regra.prefixo_mascara is None:
        return resultado(StatusCampo.REGRA_INEXISTENTE, MOTIVO_SEM_REGRA_PARA_CAMPO)

    esperado = f"/{regra.prefixo_mascara}"
    if not informado.strip():
        return resultado(StatusCampo.DIVERGENTE, MOTIVO_CAMPO_NAO_INFORMADO, esperado)

    prefixo = _parse_prefixo(informado)
    if prefixo is None:
        return resultado(
            StatusCampo.DIVERGENTE, MOTIVO_INVALID_MASCARA_FORMAT, esperado
        )
    if prefixo != regra.prefixo_mascara:
        return resultado(StatusCampo.DIVERGENTE, MOTIVO_MASCARA_DIVERGENTE, esperado)
    return resultado(StatusCampo.VALIDO, MOTIVO_OK, esperado)


def _parse_prefixo(valor: str) -> int | None:
    texto = valor.strip().lstrip("/")
    if texto.isdigit():
        prefixo = int(texto)
        return prefixo if 0 <= prefixo <= 32 else None
    try:
        return IPv4Network(f"0.0.0.0/{texto}").prefixlen
    except (AddressValueError, NetmaskValueError, ValueError):
        return None


# ----------------------------- GATEWAY -----------------------------


def _validar_gateway(
    informado: str, regra: RegraEndereco, rede: IPv4Network | None
) -> ResultadoCampo:
    def resultado(status, motivo, esperado=None):
        return ResultadoCampo(
            Campo.GATEWAY, informado, esperado, status, regra.descricao(), motivo
        )

    if regra.gateway_final is None:
        return resultado(StatusCampo.REGRA_INEXISTENTE, MOTIVO_SEM_REGRA_PARA_CAMPO)
    if rede is None:
        return resultado(StatusCampo.REGRA_INEXISTENTE, MOTIVO_REDE_BASE_NAO_DEFINIDA)

    esperado = _ip_na_rede(rede, regra.gateway_final)
    if not informado.strip():
        return resultado(StatusCampo.DIVERGENTE, MOTIVO_CAMPO_NAO_INFORMADO, esperado)

    ip = _parse_ip(informado)
    if ip is None:
        return resultado(StatusCampo.DIVERGENTE, MOTIVO_INVALID_IP_FORMAT, esperado)
    if ip not in rede:
        return resultado(StatusCampo.DIVERGENTE, MOTIVO_PREFIX_MISMATCH, esperado)
    if str(ip) != esperado:
        return resultado(StatusCampo.DIVERGENTE, MOTIVO_GATEWAY_DIVERGENTE, esperado)
    return resultado(StatusCampo.VALIDO, MOTIVO_OK, esperado)


# ----------------------------- HOSTNAME -----------------------------


def _validar_hostname(
    informado: str, regra: RegraEndereco, numero_logico: int | None
) -> ResultadoCampo:
    def resultado(status, motivo, esperado=None):
        return ResultadoCampo(
            Campo.HOSTNAME, informado, esperado, status, regra.descricao(), motivo
        )

    if not regra.hostname:
        return resultado(StatusCampo.REGRA_INEXISTENTE, MOTIVO_SEM_REGRA_PARA_CAMPO)

    esperado = regra.hostname.strip().upper()
    if MARCADOR_NUMERO_HOSTNAME.upper() in esperado:
        if numero_logico is None or numero_logico < 1:
            return resultado(StatusCampo.DIVERGENTE, MOTIVO_NUMERO_LOGICO_AUSENTE)
        esperado = esperado.replace(
            MARCADOR_NUMERO_HOSTNAME.upper(), f"{numero_logico:02d}"
        )

    if not informado.strip():
        return resultado(StatusCampo.DIVERGENTE, MOTIVO_CAMPO_NAO_INFORMADO, esperado)
    if informado.strip().upper() != esperado:
        return resultado(StatusCampo.DIVERGENTE, MOTIVO_HOSTNAME_DIVERGENTE, esperado)
    return resultado(StatusCampo.VALIDO, MOTIVO_OK, esperado)


# ----------------------------- helpers -----------------------------


def _todos_sem_regra(
    valores: dict[Campo, str], regra: str, motivo: str, sugestao: str | None = None
) -> ResultadoValidacaoRede:
    return ResultadoValidacaoRede(
        campos=tuple(
            ResultadoCampo(
                campo,
                valor,
                None,
                StatusCampo.REGRA_INEXISTENTE,
                regra,
                motivo,
                sugestao,
            )
            for campo, valor in valores.items()
        )
    )


def _parse_ip(valor: str) -> IPv4Address | None:
    try:
        return IPv4Address((valor or "").strip())
    except (AddressValueError, ValueError):
        return None


def _rede_24(rede_base: str) -> IPv4Network | None:
    """Rede da loja: /24 do IP base (ADR-048), calculado por `ConjuntoRegras.rede_base` (ADR-068)."""
    ip = _parse_ip(rede_base)
    if ip is None:
        return None
    return IPv4Network(f"{ip}/24", strict=False)


def _ip_na_rede(rede: IPv4Network, final: int) -> str:
    return str(rede.network_address + final)
