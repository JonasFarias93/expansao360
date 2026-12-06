from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

from django.utils import timezone
from execucao.models import NF_SAIDA_ONLY_DIGITS_ERROR, Chamado, InstalacaoItem


# =========================
# Tipos estruturados (UI / API / testes)
# =========================
@dataclass(frozen=True)
class Pendencia:
    code: str  # ex: "COLETA_NAO_CONFIRMADA"
    message: str  # ex: "Confirme a coleta antes de finalizar."
    field: str | None = None  # ex: "nf_saida_numero"


@dataclass(frozen=True)
class PendenciaItem:
    item_id: int
    equipamento: str
    code: str  # ex: "ITEM_FALTA_SERIAL"
    message: str
    field: str | None = None


@dataclass(frozen=True)
class ValidacaoFinalizacao:
    fiscais: list[Pendencia]
    coleta: list[Pendencia]
    itens: list[PendenciaItem]
    gerais: list[Pendencia] = field(default_factory=list)  # ex.: Chamado sem itens

    @property
    def ok(self) -> bool:
        return not (self.gerais or self.fiscais or self.coleta or self.itens)

    @property
    def pendencias(self) -> list[Pendencia | PendenciaItem]:
        return [*self.gerais, *self.fiscais, *self.coleta, *self.itens]


# =========================
# Regras MVP (PR6)
# =========================
def validar_finalizacao(chamado: Chamado) -> ValidacaoFinalizacao:
    """
    Valida se um chamado está apto a ser FINALIZADO.

    Retorna estrutura com pendências por categoria:
    - fiscais: contábil / NF (quando aplicável)
    - coleta: confirmação obrigatória (MVP)
    - itens: por item, apontando o que falta (MVP)

    Este service não muda estado. Apenas valida.
    """

    fiscais: list[Pendencia] = []
    coleta: list[Pendencia] = []
    itens: list[PendenciaItem] = []

    # -------------
    # Coleta (MVP: obrigatório)
    # -------------
    if getattr(chamado, "coleta_confirmada_em", None) is None:
        coleta.append(
            Pendencia(
                code="COLETA_NAO_CONFIRMADA",
                message="Confirme a coleta antes de finalizar.",
                field="coleta_confirmada",
            )
        )

    # -------------
    # Fiscais (quando aplicável)
    # MVP sugerido:
    # - Se fluxo exige NF: NF não vazia e somente dígitos
    # - Contábil obrigatório quando exigir NF (entrada do fluxo fiscal)
    # Obs: se isso mudar depois, fica centralizado aqui.
    # -------------
    exige_nf = _exige_nf_saida(chamado)

    if exige_nf:
        cont = (getattr(chamado, "contabilidade_numero", "") or "").strip()
        nf = (getattr(chamado, "nf_saida_numero", "") or "").strip()

        if not cont:
            fiscais.append(
                Pendencia(
                    code="FISCAL_FALTA_CONTABIL",
                    message="Informe o chamado contábil antes de finalizar.",
                    field="contabilidade_numero",
                )
            )

        if not nf:
            fiscais.append(
                Pendencia(
                    code="FISCAL_FALTA_NF_SAIDA",
                    message="Informe a NF de saída antes de finalizar.",
                    field="nf_saida_numero",
                )
            )
        else:
            # mantém alinhado com a regra já usada no form:
            nf_digits = "".join(nf.split())
            if not nf_digits.isdigit():
                fiscais.append(
                    Pendencia(
                        code="FISCAL_NF_SAIDA_INVALIDA",
                        message=NF_SAIDA_ONLY_DIGITS_ERROR,
                        field="nf_saida_numero",
                    )
                )

    # -------------
    # Itens
    # MVP:
    # - configuráveis: se deve_configurar=True, exige configurado_em (quando existir)
    # - rastreáveis: se tiver campos (ativo/serial), valida o que existir
    #   (sem “inventar” regra; valida apenas se o item expõe o campo)
    # -------------
    gerais: list[Pendencia] = []
    eh_retorno = getattr(chamado, "tipo", None) == Chamado.Tipo.RETORNO
    lista_itens = list(_iter_itens(chamado))
    if not lista_itens:
        # mesma regra de Chamado.finalizar() (ADR-078 unifica as duas)
        gerais.append(
            Pendencia(
                code="CHAMADO_SEM_ITENS",
                message="Não é possível finalizar um chamado sem itens.",
            )
        )
    for item in lista_itens:
        if eh_retorno:
            itens.extend(_validar_item_retorno(item))
        else:
            itens.extend(_validar_item_envio(item))

    return ValidacaoFinalizacao(
        fiscais=fiscais,
        coleta=coleta,
        itens=itens,
        gerais=gerais,
    )


def finalizar_chamado(chamado: Chamado) -> ValidacaoFinalizacao:
    """
    Regra de domínio da finalização: valida e, sem pendências, grava status FINALIZADO
    e `finalizado_em` no MESMO save (o signal do histórico já recebe a data).
    Com pendências, não muda nada e devolve o resultado da validação.
    O chamador trava a linha (select_for_update) e cuida de sessão e permissão.
    """
    result = validar_finalizacao(chamado)
    if not result.ok:
        return result

    chamado.status = Chamado.Status.FINALIZADO
    chamado.finalizado_em = timezone.now()
    chamado.save(update_fields=["status", "finalizado_em"])
    return result


# =========================
# Helpers (internos)
# =========================
def _exige_nf_saida(chamado: Chamado) -> bool:
    # MVP: ENVIO exige NF.
    # Se no seu domínio existir chamado.exige_nf_saida() ou algo assim,
    # troque aqui (centralizado).
    if getattr(chamado, "tipo", None) == Chamado.Tipo.ENVIO:
        return True
    # fallback: se existir método de domínio
    fn = getattr(chamado, "exige_nf_saida", None)
    if callable(fn):
        return bool(fn())
    return False


def _iter_itens(chamado: Chamado) -> Iterable[object]:
    # garante itens gerados
    gen = getattr(chamado, "gerar_itens_de_instalacao", None)
    if callable(gen):
        gen()

    rel = getattr(chamado, "itens", None)
    if rel is None:
        return []

    qs = getattr(rel, "select_related", None)
    if callable(qs):
        return rel.select_related("equipamento").all().order_by("id")

    # fallback (se já vier lista)
    return list(rel)


def _label_equipamento(item: object) -> str:
    # ADR-064: o nome vem do snapshot do item, não do Equipamento atual
    snapshot = getattr(item, "equipamento_nome", "")
    if snapshot:
        return str(snapshot)
    eq = getattr(item, "equipamento", None)
    if eq is None:
        return "—"
    # preferir campos comuns
    nome = getattr(eq, "nome", None)
    if nome:
        return str(nome)
    codigo = getattr(eq, "codigo", None)
    if codigo:
        return str(codigo)
    return str(eq)


def _pendencia(
    item, code: str, message: str, field: str | None = None
) -> PendenciaItem:
    return PendenciaItem(
        item_id=int(getattr(item, "id", 0) or 0),
        equipamento=_label_equipamento(item),
        code=code,
        message=message,
        field=field,
    )


def _pendencias_rastreavel(item) -> list[PendenciaItem]:
    pend: list[PendenciaItem] = []
    if not (getattr(item, "ativo", "") or "").strip():
        pend.append(
            _pendencia(
                item,
                "ITEM_FALTA_ATIVO",
                "Item rastreável exige ATIVO preenchido.",
                "ativo",
            )
        )
    if not (getattr(item, "numero_serie", "") or "").strip():
        pend.append(
            _pendencia(
                item,
                "ITEM_FALTA_SERIAL",
                "Item rastreável exige Nº de série preenchido.",
                "numero_serie",
            )
        )
    return pend


def _validar_item_envio(item) -> list[PendenciaItem]:
    """
    Mesmas regras do Gate 2 (REQUIREMENTS) e de Chamado.finalizar():
    - rastreável (tem_ativo): Ativo + Nº de série
    - contável: contagem confirmada
    - configuração: só para item marcado E de equipamento configurável (escopo do setup);
      configurado = status CONFIGURADO (ADR-077)
    """
    pend: list[PendenciaItem] = []

    no_escopo_config = getattr(item, "deve_configurar", False) and getattr(
        item, "equipamento_configuravel", False
    )
    if no_escopo_config and not getattr(item, "configurado", False):
        pend.append(
            _pendencia(
                item,
                "ITEM_NAO_CONFIGURADO",
                "Item exige configuração, mas não está configurado.",
                "status_configuracao",
            )
        )
    if no_escopo_config and not getattr(item, "ip", None):
        # mesma regra de Chamado.finalizar() (ADR-078 unifica as duas)
        pend.append(
            _pendencia(item, "ITEM_SEM_IP", "Item configurável exige IP.", "ip")
        )

    if getattr(item, "tem_ativo", False):
        pend.extend(_pendencias_rastreavel(item))
    elif not getattr(item, "confirmado", False):
        pend.append(
            _pendencia(
                item,
                "ITEM_NAO_CONFIRMADO",
                "Item contável precisa ter a instalação confirmada.",
                "confirmado",
            )
        )
    return pend


def _validar_item_retorno(item) -> list[PendenciaItem]:
    """Mesmas regras de Chamado.finalizar() para RETORNO: desfecho por item."""
    status = getattr(item, "status_retorno", "") or ""
    if not status:
        return [
            _pendencia(
                item,
                "ITEM_SEM_DESFECHO_RETORNO",
                "Defina o desfecho do retorno (retornado ou não retornado).",
                "status_retorno",
            )
        ]
    if status == InstalacaoItem.StatusRetorno.NAO_RETORNADO:
        if not (getattr(item, "motivo_nao_retorno", "") or "").strip():
            return [
                _pendencia(
                    item,
                    "ITEM_RETORNO_SEM_MOTIVO",
                    "Informe o motivo do não retorno.",
                    "motivo_nao_retorno",
                )
            ]
        return []
    if getattr(item, "tem_ativo", False):
        return _pendencias_rastreavel(item)
    return []
