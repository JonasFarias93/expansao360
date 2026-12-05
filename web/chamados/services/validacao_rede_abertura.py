"""
Gate de rede na abertura do Chamado (ADR-071).

O Chamado só sai de EM_ABERTURA para a fila (ABERTO) quando todos os itens com
configuração marcada têm a rede conforme as regras (motor de `redes`).

Critério por campo: só VALIDO passa. Exceção: REGRA_INEXISTENTE com motivo
SEM_REGRA_PARA_CAMPO (a regra deixa o campo vazio de propósito).
Além disso, dois itens do mesmo Chamado não podem repetir IP nem hostname.

Dependência: chamados → redes (permitida). `redes` não conhece `chamados`.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from chamados.services.configuracao_rede_setup import contexto_rede, segmentacao_efetiva
from redes.services.regras_rede import (
    ConjuntoRegras,
    RegrasRedeInvalidas,
    carregar_regras_configuradas,
)
from redes.services.validacao_rede import (
    MOTIVO_SEM_REGRA_PARA_CAMPO,
    Campo,
    ConfiguracaoInformada,
    ResultadoCampo,
    StatusCampo,
    validar_configuracao_rede,
)

MOTIVO_TIPO_SEM_CHAVE_REDE = "TIPO_SEM_CHAVE_REDE"
MOTIVO_SEGMENTACAO_NAO_ESCOLHIDA = "SEGMENTACAO_NAO_ESCOLHIDA"
MOTIVO_NUMERO_LOGICO_AUSENTE = "NUMERO_LOGICO_AUSENTE"
MOTIVO_REGRAS_REDE_INDISPONIVEIS = "REGRAS_REDE_INDISPONIVEIS"
MOTIVO_IP_DUPLICADO = "IP_DUPLICADO"
MOTIVO_HOSTNAME_DUPLICADO = "HOSTNAME_DUPLICADO"

_TEXTO_MOTIVO_ITEM = {
    MOTIVO_TIPO_SEM_CHAVE_REDE: "o tipo de equipamento não tem chave de rede no cadastro",
    MOTIVO_REGRAS_REDE_INDISPONIVEIS: "regras de rede indisponíveis (arquivo não configurado ou inválido)",
    MOTIVO_NUMERO_LOGICO_AUSENTE: "escolha o Nº do item",
    "PERFIL_LOJA_NAO_DEFINIDO": "a segmentação de rede não está definida (loja como Padrão)",
    "SEM_REGRA": "não há regra de rede para este item no perfil da loja",
    "REGRA_DE_OUTRO_PERFIL": "a regra encontrada é de outro perfil de rede",
    "REGRA_PENDENTE": "a regra de rede deste item tem pendência em aberto",
}


@dataclass(frozen=True)
class BloqueioRede:
    item_id: (
        int | None
    )  # None: bloqueio do Chamado inteiro (ex.: segmentação não escolhida)
    item: str
    campo: str  # "IP", "MASCARA", "GATEWAY", "HOSTNAME" ou "" (item inteiro)
    informado: str
    esperado: str | None
    motivo: str
    regra: str = ""
    sugestao: str | None = None

    @property
    def mensagem(self) -> str:
        if self.item_id is None:
            return self.sugestao or self.motivo
        if not self.campo:
            texto = _TEXTO_MOTIVO_ITEM.get(self.motivo, self.motivo)
            extra = f" {self.sugestao}" if self.sugestao else ""
            return f"Item '{self.item}': {texto}.{extra}"
        if self.motivo in (MOTIVO_IP_DUPLICADO, MOTIVO_HOSTNAME_DUPLICADO):
            return f"Item '{self.item}' — {self.campo}: '{self.informado}' repetido no Chamado. {self.sugestao or ''}".rstrip()
        esperado = self.esperado or "—"
        informado = self.informado or "(vazio)"
        return (
            f"Item '{self.item}' — {self.campo}: informado '{informado}', "
            f"esperado '{esperado}' ({self.motivo})."
        )


@dataclass(frozen=True)
class ResultadoGateRede:
    bloqueios: tuple[BloqueioRede, ...] = ()

    @property
    def liberado(self) -> bool:
        return not self.bloqueios

    def mensagens(self) -> list[str]:
        return [b.mensagem for b in self.bloqueios]


def itens_no_escopo(chamado) -> list:
    return [
        item
        for item in chamado.itens.all().order_by("id")
        if item.deve_configurar and item.equipamento_configuravel
    ]


def validar_rede_abertura(
    chamado, *, regras: ConjuntoRegras | None = None
) -> ResultadoGateRede:
    itens = itens_no_escopo(chamado)
    if not itens:
        return ResultadoGateRede()

    if regras is None:
        try:
            regras = carregar_regras_configuradas()
        except RegrasRedeInvalidas:
            regras = ConjuntoRegras()

    bloqueios: list[BloqueioRede] = []
    if regras.vazio:
        for item in itens:
            bloqueios.append(_bloqueio_item(item, MOTIVO_REGRAS_REDE_INDISPONIVEIS))
        return ResultadoGateRede(bloqueios=tuple(bloqueios))

    if not segmentacao_efetiva(chamado):
        # ADR-075: loja Padrão sem escolha no Chamado — um bloqueio só, do Chamado inteiro
        return ResultadoGateRede(
            bloqueios=(
                BloqueioRede(
                    item_id=None,
                    item="",
                    campo="",
                    informado="",
                    esperado=None,
                    motivo=MOTIVO_SEGMENTACAO_NAO_ESCOLHIDA,
                    sugestao="Escolha a segmentação de rede do Chamado (Segmentada ou Não segmentada): "
                    "a loja está como Padrão no cadastro.",
                ),
            )
        )

    contexto = contexto_rede(chamado, regras)

    for item in itens:
        bloqueios.extend(_validar_item(item, regras, contexto))
    bloqueios.extend(_duplicidades(itens))
    return ResultadoGateRede(bloqueios=tuple(bloqueios))


# --------------------------------------------------------------------------


def rotulo_item(item) -> str:
    rotulo = f"{item.equipamento_nome} — {item.tipo}"
    if item.numero_logico is not None:
        rotulo += f" nº {item.numero_logico}"
    return rotulo


def _bloqueio_item(
    item, motivo: str, *, regra: str = "", sugestao: str | None = None
) -> BloqueioRede:
    return BloqueioRede(
        item_id=item.id,
        item=rotulo_item(item),
        campo="",
        informado="",
        esperado=None,
        motivo=motivo,
        regra=regra,
        sugestao=sugestao,
    )


def _campo_passa(resultado: ResultadoCampo) -> bool:
    if resultado.status == StatusCampo.VALIDO:
        return True
    return (
        resultado.status == StatusCampo.REGRA_INEXISTENTE
        and resultado.motivo == MOTIVO_SEM_REGRA_PARA_CAMPO
    )


def _validar_item(item, regras: ConjuntoRegras, contexto) -> list[BloqueioRede]:
    chave = (item.chave_item_rede or "").strip()
    if not chave:
        return [_bloqueio_item(item, MOTIVO_TIPO_SEM_CHAVE_REDE)]
    if item.numero_logico is None:
        return [_bloqueio_item(item, MOTIVO_NUMERO_LOGICO_AUSENTE)]

    regra = (
        regras.regra_para(chave, contexto.perfil or "", item.numero_logico)
        if contexto.perfil
        else None
    )
    informado = ConfiguracaoInformada(
        ip=item.ip or "",
        mascara=item.mascara or "",
        gateway=item.gateway or "",
        hostname=item.hostname or "",
    )
    resultado = validar_configuracao_rede(
        contexto, regra, informado, numero_logico=item.numero_logico
    )

    falhas = [c for c in resultado.campos if not _campo_passa(c)]
    if not falhas:
        return []

    # Motivo que vale para o item inteiro (todos os campos com o mesmo motivo de regra)
    motivos = {c.motivo for c in resultado.campos}
    if len(motivos) == 1 and all(
        c.status == StatusCampo.REGRA_INEXISTENTE for c in resultado.campos
    ):
        unico = resultado.campos[0]
        if unico.motivo in _TEXTO_MOTIVO_ITEM:
            return [
                _bloqueio_item(
                    item, unico.motivo, regra=unico.regra, sugestao=unico.sugestao
                )
            ]

    return [
        BloqueioRede(
            item_id=item.id,
            item=rotulo_item(item),
            campo=c.campo.value,
            informado=c.informado,
            esperado=c.esperado,
            motivo=c.motivo,
            regra=c.regra,
            sugestao=c.sugestao,
        )
        for c in falhas
    ]


def _duplicidades(itens: list) -> list[BloqueioRede]:
    bloqueios: list[BloqueioRede] = []
    for campo, motivo, valor_de in (
        (Campo.IP, MOTIVO_IP_DUPLICADO, lambda i: (i.ip or "").strip()),
        (
            Campo.HOSTNAME,
            MOTIVO_HOSTNAME_DUPLICADO,
            lambda i: (i.hostname or "").strip().upper(),
        ),
    ):
        grupos: dict[str, list] = defaultdict(list)
        for item in itens:
            valor = valor_de(item)
            if valor:
                grupos[valor].append(item)
        for valor, repetidos in grupos.items():
            if len(repetidos) < 2:
                continue
            for item in repetidos:
                outros = ", ".join(rotulo_item(o) for o in repetidos if o.id != item.id)
                bloqueios.append(
                    BloqueioRede(
                        item_id=item.id,
                        item=rotulo_item(item),
                        campo=campo.value,
                        informado=valor,
                        esperado=None,
                        motivo=motivo,
                        sugestao=f"Também usado por: {outros}.",
                    )
                )
    return bloqueios
