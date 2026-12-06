# web/historico/services/busca_global.py
"""
Busca global da Central de Histórico (Plano Fase 7 / RF-14 proposto) — somente leitura.

O usuário informa um termo e, opcionalmente, o tipo. O sistema procura em todos os
tipos compatíveis e devolve os resultados agrupados por categoria; cada resultado
abre a página histórica correspondente.

Permissão: toda a Central exige `historico.visualizar` (verificado na view).
Não há escopo de lojas por usuário ainda (RF-10, futuro); quando houver, filtrar aqui.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from cadastro.models import Loja
from chamados.models import Chamado
from django.db.models import Q
from django.urls import reverse

from historico.services.consulta_chamado import buscar_nf, normalizar_nf
from historico.services.rastreio_ativo import buscar_ativos

LIMITE_POR_GRUPO = 10


class TipoBusca:
    TUDO = "tudo"
    LOJA = "loja"
    ATIVO = "ativo"
    SERIE = "serie"
    NF = "nf"
    CHAMADO = "chamado"

    OPCOES = (
        (TUDO, "Tudo"),
        (LOJA, "Loja"),
        (ATIVO, "Ativo"),
        (SERIE, "Nº de série"),
        (NF, "Nota fiscal"),
        (CHAMADO, "Chamado"),
    )
    VALORES = frozenset(v for v, _ in OPCOES)


@dataclass(frozen=True)
class Resultado:
    titulo: str
    subtitulo: str
    url: str
    exato: bool = False


@dataclass(frozen=True)
class Grupo:
    tipo: str
    rotulo: str
    resultados: list[Resultado]


@dataclass
class ResultadoBuscaGlobal:
    termo: str
    tipo: str
    grupos: list[Grupo] = field(default_factory=list)

    @property
    def total(self) -> int:
        return sum(len(g.resultados) for g in self.grupos)


def buscar(termo: str, tipo: str = TipoBusca.TUDO) -> ResultadoBuscaGlobal:
    termo = (termo or "").strip()
    tipo = tipo if tipo in TipoBusca.VALORES else TipoBusca.TUDO
    resultado = ResultadoBuscaGlobal(termo=termo, tipo=tipo)
    if not termo:
        return resultado

    def quer(t: str) -> bool:
        return tipo in (TipoBusca.TUDO, t)

    candidatos = [
        (TipoBusca.LOJA, "Lojas", _lojas),
        (TipoBusca.CHAMADO, "Chamados", _chamados),
        (TipoBusca.ATIVO, "Ativos", lambda t: _ativos(t, "codigo")),
        (TipoBusca.SERIE, "Números de série", lambda t: _ativos(t, "serie")),
        (TipoBusca.NF, "Notas fiscais", _nfs),
    ]
    urls_vistas: set[str] = set()
    for t, rotulo, funcao in candidatos:
        if quer(t):
            # o mesmo ativo pode casar por código e por série: aparece só uma vez
            itens = [r for r in funcao(termo) if r.url not in urls_vistas]
            urls_vistas.update(r.url for r in itens)
            if itens:
                resultado.grupos.append(Grupo(tipo=t, rotulo=rotulo, resultados=itens))
    return resultado


# =========================
# grupos
# =========================
def _lojas(termo: str) -> list[Resultado]:
    lojas = Loja.objects.filter(
        Q(codigo__icontains=termo) | Q(hist__icontains=termo) | Q(nome__icontains=termo)
    ).order_by("codigo")[:LIMITE_POR_GRUPO]
    return [
        Resultado(
            titulo=f"{loja.codigo} — {loja.nome}",
            subtitulo=" · ".join(
                p
                for p in (
                    f"Hist {loja.hist}" if loja.hist else "",
                    f"{loja.cidade}/{loja.uf}" if loja.cidade else "",
                )
                if p
            ),
            url=reverse("historico:loja", args=[loja.codigo]),
            exato=termo.lower() in (loja.codigo.lower(), (loja.hist or "").lower()),
        )
        for loja in lojas
    ]


def _chamados(termo: str) -> list[Resultado]:
    filtro = Q(protocolo__icontains=termo) | Q(ticket_externo_id__icontains=termo)
    if termo.isdigit():
        filtro |= Q(pk=int(termo))
    chamados = (
        Chamado.objects.filter(filtro)
        .select_related("loja")
        .order_by("-criado_em", "-pk")[:LIMITE_POR_GRUPO]
    )
    return [
        Resultado(
            titulo=c.protocolo,
            subtitulo=f"{c.tipo} · {c.loja.codigo} — {c.loja.nome} · {c.get_status_display()}",
            url=reverse("historico:execucao_detalhe", args=[c.pk]),
            exato=c.protocolo.lower() == termo.lower(),
        )
        for c in chamados
    ]


def _ativos(termo: str, por: str) -> list[Resultado]:
    return [
        Resultado(
            titulo=a.codigo,
            subtitulo=" · ".join(
                p
                for p in (
                    f"S/N {a.numero_serie}" if a.numero_serie else "",
                    a.equipamento,
                    f"último: {a.ultimo_protocolo} ({a.ultima_loja})",
                )
                if p
            ),
            url=reverse("historico:ativo_timeline", args=[a.codigo]),
            exato=(a.codigo == termo.upper())
            if por == "codigo"
            else (a.numero_serie.lower() == termo.lower()),
        )
        for a in buscar_ativos(termo, limite=LIMITE_POR_GRUPO, por=por)
    ]


def _nfs(termo: str) -> list[Resultado]:
    nf = normalizar_nf(termo)
    resultados = []
    for n in buscar_nf(termo, limite=LIMITE_POR_GRUPO):
        if n.nf_numero:
            url = reverse("historico:nf", args=[n.nf_numero])
            titulo = f"NF {n.nf_numero}"
        else:
            url = reverse("historico:execucao_detalhe", args=[n.chamado_id])
            titulo = "Sem NF"
        resultados.append(
            Resultado(
                titulo=titulo,
                subtitulo=" · ".join(
                    p
                    for p in (
                        f"contábil {n.contabil_numero}" if n.contabil_numero else "",
                        n.protocolo,
                        n.loja,
                    )
                    if p
                ),
                url=url,
                exato=bool(nf) and n.nf_numero == nf,
            )
        )
    return resultados
