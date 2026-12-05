# web/redes/services/regras_rede.py
"""
Carregamento das regras de rede a partir do arquivo local (ADR-068, padrão `.env`).

- O arquivo REAL fica fora do Git e é apontado por `settings.REDES_REGRAS_ARQUIVO`.
- O repositório versiona só `web/redes/regras/regras-rede.example.json` (valores fictícios).
- Estrutura espelha as abas da planilha de regras (ADR-067): `rede_base`, `grupos`, `itens`.
- Erros de conteúdo são acumulados e reportados juntos, com o ID e o campo de cada problema.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from redes.services.validacao_rede import (
    MARCADOR_NUMERO_HOSTNAME,
    ContextoLoja,
    OrigemRegra,
    PoliticaIp,
    RegraEndereco,
)

ABA_ENDERECAMENTO = "Endereçamento"
PERFIS_VALIDOS = {"LEGACY_FLAT", "SEGMENTADO"}
GOVERNANCA_OFICIAL = "Regra oficial"
GOVERNANCA_PENDENCIA = "Pendência"
# Exceção e Reserva entram quando a planilha definir o escopo delas (ADR-067).
GOVERNANCAS_SUPORTADAS = {GOVERNANCA_OFICIAL, GOVERNANCA_PENDENCIA}
# Hostname: letras, dígitos e hífen, com no máximo um marcador "{nn}" (número lógico, 2 dígitos)
_CHAVE_VALIDA = re.compile(r"^[A-Z0-9_-]+$")
_HOSTNAME_VALIDO = re.compile(r"^[A-Z0-9-]*(\{NN\})?[A-Z0-9-]*$")


class RegrasRedeInvalidas(Exception):
    """O arquivo de regras não existe, não é JSON ou tem conteúdo inválido."""

    def __init__(self, mensagem: str, problemas: list[str] | None = None) -> None:
        self.problemas = problemas or []
        detalhe = "".join(f"\n  - {p}" for p in self.problemas)
        super().__init__(f"{mensagem}{detalhe}")


@dataclass(frozen=True)
class RedeBase:
    bandeira: str
    octeto1: int
    octeto2_inicial: int
    codigos_por_bloco: int
    octeto2_limite: int | None


@dataclass(frozen=True)
class ConjuntoRegras:
    regras_por_item: dict[str, RegraEndereco] = field(default_factory=dict)
    redes_base: dict[str, RedeBase] = field(default_factory=dict)
    versao: str = ""  # campo `versao` do arquivo de regras (snapshot no item, ADR-075)

    @property
    def vazio(self) -> bool:
        return not self.regras_por_item and not self.redes_base

    def opcoes_chave(self) -> list[tuple[str, str]]:
        """Uma opção por chave (ADR-072): `(CHAVE, "CHAVE — item(ns) da planilha")`, em ordem de chave."""
        itens: dict[str, list[str]] = {}
        for regra in sorted(self.regras_por_item.values(), key=lambda r: (r.chave, r.item)):
            nomes = itens.setdefault(regra.chave, [])
            if regra.item not in nomes:
                nomes.append(regra.item)
        return [(chave, f"{chave} — {' / '.join(nomes)}") for chave, nomes in sorted(itens.items())]

    def regra(self, item_id: str) -> RegraEndereco | None:
        return self.regras_por_item.get(item_id)

    def regra_para(
        self, chave: str, perfil: str, numero_logico: int | None
    ) -> RegraEndereco | None:
        """
        Linha da chave (item de rede, ADR-070) no perfil da loja que cobre a instância.
        Sem número: item fixo usa a instância 1; item numerado devolve a primeira linha
        (a validação acusa NUMERO_LOGICO_AUSENTE). None se nenhuma linha cobre.
        """
        chave_norm = (chave or "").strip().upper()
        perfil_norm = (perfil or "").strip().upper()
        linhas = sorted(
            (
                r
                for r in self.regras_por_item.values()
                if r.chave == chave_norm and r.perfil == perfil_norm
            ),
            key=lambda r: r.numero_logico_inicial,
        )
        if not linhas:
            return None
        if numero_logico is None:
            if linhas[0].politica == PoliticaIp.SEQUENCIAL:
                return linhas[0]
            numero_logico = 1
        for regra in linhas:
            if numero_logico in instancias(regra):
                return regra
        return None

    def contexto_loja(
        self, *, perfil: str | None, bandeira: str, codigo_historico: str | int | None
    ) -> ContextoLoja:
        """
        Contexto de validação a partir dos dados do cadastro da Loja
        (perfil de rede, `logomarca` como bandeira, `hist` como Cód. Histórico).
        `hist` inválido ou bandeira sem regra → rede base vazia (validação: REDE_BASE_NAO_DEFINIDA).
        """
        codigo = _codigo_historico(codigo_historico)
        rede = self.rede_base(bandeira, codigo) if codigo is not None else None
        return ContextoLoja(
            perfil=(perfil or "").strip().upper() or None, rede_base=rede or ""
        )

    def rede_base(self, bandeira: str, codigo: int | None) -> str | None:
        """
        Rede /24 da loja: `octeto1.(octeto2_inicial + (código-1)//bloco).(código % bloco).0`.
        Retorna None para bandeira desconhecida, código inválido ou acima do limite.
        """
        regra = self.redes_base.get((bandeira or "").strip().upper())
        if regra is None or not isinstance(codigo, int) or codigo < 1:
            return None
        bloco = (codigo - 1) // regra.codigos_por_bloco
        octeto2 = regra.octeto2_inicial + bloco
        limite = 255 if regra.octeto2_limite is None else min(regra.octeto2_limite, 255)
        if octeto2 > limite:
            return None
        octeto3 = codigo % regra.codigos_por_bloco
        return f"{regra.octeto1}.{octeto2}.{octeto3}.0"


def _codigo_historico(valor: str | int | None) -> int | None:
    """`Loja.hist` é texto no cadastro: aceita só dígitos (com espaços nas pontas)."""
    if isinstance(valor, bool):
        return None
    if isinstance(valor, int):
        return valor if valor >= 1 else None
    texto = (valor or "").strip()
    if not texto.isdigit():
        return None
    codigo = int(texto)
    return codigo if codigo >= 1 else None


# --------------------------------------------------------------------------
# Carregamento
# --------------------------------------------------------------------------


def _arquivo_configurado() -> Path | None:
    from django.conf import settings

    caminho = getattr(settings, "REDES_REGRAS_ARQUIVO", None)
    if not caminho:
        return None
    arquivo = Path(caminho)
    if not arquivo.is_absolute():
        arquivo = Path(settings.REPO_DIR) / arquivo
    return arquivo


def carregar_regras_configuradas() -> ConjuntoRegras:
    """Carrega o arquivo apontado por `settings.REDES_REGRAS_ARQUIVO`; sem a variável, conjunto vazio."""
    arquivo = _arquivo_configurado()
    if arquivo is None:
        return ConjuntoRegras()
    return carregar_regras(arquivo)


_CACHE_OPCOES: dict[tuple[str, float], list[tuple[str, str]]] = {}


def opcoes_chave_item_rede() -> tuple[list[tuple[str, str]], str | None]:
    """
    Opções de chave para o cadastro de tipos (ADR-072) e um aviso quando as regras
    não estão disponíveis. Cache pela data de modificação do arquivo.
    """
    arquivo = _arquivo_configurado()
    if arquivo is None:
        return [], "Regras de rede não configuradas (REDES_REGRAS_ARQUIVO vazio no .env)."
    try:
        chave_cache = (str(arquivo), arquivo.stat().st_mtime)
    except OSError:
        return [], f"Arquivo de regras de rede não encontrado: {arquivo} (REDES_REGRAS_ARQUIVO)."
    if chave_cache not in _CACHE_OPCOES:
        try:
            opcoes = carregar_regras(arquivo).opcoes_chave()
        except RegrasRedeInvalidas as exc:
            return [], str(exc)
        _CACHE_OPCOES.clear()
        _CACHE_OPCOES[chave_cache] = opcoes
    return list(_CACHE_OPCOES[chave_cache]), None


def carregar_regras(arquivo: Path | str) -> ConjuntoRegras:
    arquivo = Path(arquivo)
    if not arquivo.is_file():
        raise RegrasRedeInvalidas(
            f"Arquivo de regras de rede não encontrado: {arquivo}"
        )
    try:
        dados = json.loads(arquivo.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise RegrasRedeInvalidas(f"JSON inválido em {arquivo}: {exc}") from exc
    if not isinstance(dados, dict):
        raise RegrasRedeInvalidas(f"JSON inválido em {arquivo}: esperado um objeto")

    problemas: list[str] = []
    planilha = f"{dados.get('planilha') or arquivo.name} ({dados.get('versao') or 'sem versão'})"

    redes_base = _carregar_redes_base(dados.get("rede_base") or [], problemas)
    grupos = _carregar_grupos(dados.get("grupos") or [], problemas)
    regras = _carregar_itens(dados.get("itens") or [], grupos, planilha, problemas)

    if problemas:
        raise RegrasRedeInvalidas(f"Regras de rede inválidas em {arquivo}:", problemas)
    return ConjuntoRegras(
        regras_por_item=regras, redes_base=redes_base, versao=str(dados.get("versao") or "")
    )


def _carregar_redes_base(
    registros: list[Any], problemas: list[str]
) -> dict[str, RedeBase]:
    resultado: dict[str, RedeBase] = {}
    for registro, rid in _registros(registros, "rede_base", problemas):
        bandeira = _texto(registro, "bandeira", rid, problemas)
        octeto1 = _inteiro(registro, "octeto1", rid, problemas, minimo=0, maximo=255)
        octeto2 = _inteiro(
            registro, "octeto2_inicial", rid, problemas, minimo=0, maximo=255
        )
        bloco = _inteiro(
            registro, "codigos_por_bloco", rid, problemas, minimo=1, maximo=256
        )
        limite = _inteiro(
            registro,
            "octeto2_limite",
            rid,
            problemas,
            minimo=0,
            maximo=255,
            opcional=True,
        )
        if None in (bandeira, octeto1, octeto2, bloco):
            continue
        chave = bandeira.upper()
        if chave in resultado:
            problemas.append(f"{rid}: bandeira '{bandeira}' duplicada")
            continue
        resultado[chave] = RedeBase(bandeira, octeto1, octeto2, bloco, limite)
    return resultado


def _carregar_grupos(
    registros: list[Any], problemas: list[str]
) -> dict[str, dict[str, Any]]:
    grupos: dict[str, dict[str, Any]] = {}
    for registro, gid in _registros(registros, "grupos", problemas):
        perfil = _texto(registro, "perfil", gid, problemas)
        if perfil is not None and perfil.upper() not in PERFIS_VALIDOS:
            problemas.append(f"{gid}: campo 'perfil' inválido ({perfil})")
            perfil = None
        prefixo = _inteiro(registro, "prefixo", gid, problemas, minimo=0, maximo=32)
        gateway = _inteiro(
            registro, "gateway_final", gid, problemas, minimo=1, maximo=254
        )
        if perfil is None:
            continue
        grupos[gid] = {
            "perfil": perfil.upper(),
            "prefixo": prefixo,
            "gateway_final": gateway,
        }
    return grupos


def _carregar_itens(
    registros: list[Any],
    grupos: dict[str, dict[str, Any]],
    planilha: str,
    problemas: list[str],
) -> dict[str, RegraEndereco]:
    regras: dict[str, RegraEndereco] = {}
    for registro, iid in _registros(registros, "itens", problemas):
        grupo_id = _texto(registro, "grupo", iid, problemas)
        grupo = grupos.get(grupo_id) if grupo_id else None
        if grupo_id and grupo is None:
            problemas.append(
                f"{iid}: campo 'grupo' aponta para grupo inexistente ({grupo_id})"
            )

        nome = _texto(registro, "item", iid, problemas)
        chave = _texto(registro, "chave", iid, problemas)
        if chave is not None:
            chave = chave.upper()
            if not _CHAVE_VALIDA.match(chave):
                problemas.append(
                    f"{iid}: campo 'chave' inválido ({chave}); use letras, dígitos, _ ou -"
                )
                chave = None

        politica = None
        politica_txt = _texto(registro, "politica", iid, problemas)
        if politica_txt is not None:
            try:
                politica = PoliticaIp(politica_txt.upper())
            except ValueError:
                problemas.append(f"{iid}: campo 'politica' inválido ({politica_txt})")

        governanca = registro.get("governanca", GOVERNANCA_OFICIAL)
        if governanca not in GOVERNANCAS_SUPORTADAS:
            problemas.append(
                f"{iid}: campo 'governanca' não suportado ({governanca}); "
                f"use {sorted(GOVERNANCAS_SUPORTADAS)}"
            )
        pendencia = registro.get("pendencia")
        if governanca == GOVERNANCA_PENDENCIA and not pendencia:
            problemas.append(
                f"{iid}: campo 'pendencia' obrigatório quando governanca é Pendência"
            )

        final = _inteiro(
            registro, "final", iid, problemas, minimo=1, maximo=254, opcional=True
        )
        inicio = _inteiro(
            registro,
            "faixa_inicio",
            iid,
            problemas,
            minimo=1,
            maximo=254,
            opcional=True,
        )
        fim = _inteiro(
            registro, "faixa_fim", iid, problemas, minimo=1, maximo=254, opcional=True
        )
        if politica == PoliticaIp.OFFSET_FIXO and final is None:
            problemas.append(f"{iid}: campo 'final' obrigatório para OFFSET_FIXO")
        if politica in (PoliticaIp.FAIXA, PoliticaIp.SEQUENCIAL) and None in (
            inicio,
            fim,
        ):
            problemas.append(f"{iid}: campos 'faixa_inicio' e 'faixa_fim' obrigatórios")
        if inicio is not None and fim is not None and inicio > fim:
            problemas.append(f"{iid}: campo 'faixa_inicio' maior que 'faixa_fim'")
        numero_inicial = _inteiro(
            registro,
            "numero_logico_inicial",
            iid,
            problemas,
            minimo=1,
            maximo=999,
            opcional=True,
        )

        reservados = registro.get("reservados") or []
        if not isinstance(reservados, list) or not all(
            isinstance(r, int) and 1 <= r <= 254 for r in reservados
        ):
            problemas.append(
                f"{iid}: campo 'reservados' deve ser lista de finais (1–254)"
            )
            reservados = []

        prefixo = _inteiro(
            registro, "prefixo", iid, problemas, minimo=0, maximo=32, opcional=True
        )
        gateway = _inteiro(
            registro,
            "gateway_final",
            iid,
            problemas,
            minimo=1,
            maximo=254,
            opcional=True,
        )

        hostname = _hostname(registro, iid, politica, problemas)

        if grupo is None or nome is None or politica is None or chave is None:
            continue
        regras[iid] = RegraEndereco(
            grupo=grupo_id,
            item=nome,
            perfil=grupo["perfil"],
            politica=politica,
            origem=OrigemRegra(planilha=planilha, aba=ABA_ENDERECAMENTO, linha_id=iid),
            final=final,
            faixa_inicio=inicio,
            faixa_fim=fim,
            numero_logico_inicial=numero_inicial or 1,
            hostname=hostname,
            chave=chave,
            prefixo_mascara=prefixo if prefixo is not None else grupo["prefixo"],
            gateway_final=gateway if gateway is not None else grupo["gateway_final"],
            reservados=frozenset(reservados),
            pendencia=pendencia if governanca == GOVERNANCA_PENDENCIA else None,
        )
    _verificar_sobreposicao(regras, problemas)
    return regras


def instancias(regra: RegraEndereco) -> range:
    """Instâncias cobertas por uma linha: SEQUENCIAL cobre a faixa; fixo cobre só a sua."""
    if regra.politica != PoliticaIp.SEQUENCIAL:
        return range(regra.numero_logico_inicial, regra.numero_logico_inicial + 1)
    if regra.faixa_inicio is None or regra.faixa_fim is None:
        return range(0)
    quantidade = regra.faixa_fim - regra.faixa_inicio + 1
    return range(regra.numero_logico_inicial, regra.numero_logico_inicial + quantidade)


def _verificar_sobreposicao(
    regras: dict[str, RegraEndereco], problemas: list[str]
) -> None:
    """Linhas da mesma chave no mesmo perfil não podem cobrir a mesma instância (ADR-070)."""
    vistas: dict[tuple[str, str], list[RegraEndereco]] = {}
    for rid, regra in regras.items():
        chave = (regra.perfil, regra.chave)
        for anterior in vistas.get(chave, []):
            if set(instancias(regra)) & set(instancias(anterior)):
                problemas.append(
                    f"{rid}: sobrepõe {anterior.origem.linha_id} "
                    f"(mesma chave '{regra.chave}' e instância no perfil {regra.perfil})"
                )
                break
        vistas.setdefault(chave, []).append(regra)


# --------------------------------------------------------------------------
# Helpers de validação
# --------------------------------------------------------------------------


def _registros(registros: Any, secao: str, problemas: list[str]):
    if not isinstance(registros, list):
        problemas.append(f"{secao}: deve ser uma lista")
        return
    vistos: set[str] = set()
    for posicao, registro in enumerate(registros, start=1):
        if not isinstance(registro, dict):
            problemas.append(f"{secao}[{posicao}]: deve ser um objeto")
            continue
        rid = registro.get("id")
        if not isinstance(rid, str) or not rid.strip():
            problemas.append(f"{secao}[{posicao}]: campo 'id' obrigatório")
            continue
        if rid in vistos:
            problemas.append(f"{rid}: id duplicado em {secao}")
            continue
        vistos.add(rid)
        yield registro, rid


def _hostname(
    registro: dict, rid: str, politica: PoliticaIp | None, problemas: list[str]
) -> str | None:
    valor = registro.get("hostname")
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        return None
    if not isinstance(valor, str) or not _HOSTNAME_VALIDO.match(valor.strip().upper()):
        problemas.append(
            f"{rid}: campo 'hostname' inválido ({valor}); use letras, dígitos, hífen "
            f"e no máximo um {MARCADOR_NUMERO_HOSTNAME}"
        )
        return None
    hostname = valor.strip()
    if (
        MARCADOR_NUMERO_HOSTNAME in hostname.lower()
        and politica != PoliticaIp.SEQUENCIAL
    ):
        problemas.append(
            f"{rid}: campo 'hostname' usa {MARCADOR_NUMERO_HOSTNAME}, permitido só em SEQUENCIAL"
        )
        return None
    return hostname


def _texto(registro: dict, campo: str, rid: str, problemas: list[str]) -> str | None:
    valor = registro.get(campo)
    if not isinstance(valor, str) or not valor.strip():
        problemas.append(f"{rid}: campo '{campo}' obrigatório")
        return None
    return valor.strip()


def _inteiro(
    registro: dict,
    campo: str,
    rid: str,
    problemas: list[str],
    *,
    minimo: int,
    maximo: int,
    opcional: bool = False,
) -> int | None:
    valor = registro.get(campo)
    if valor is None:
        if not opcional:
            problemas.append(f"{rid}: campo '{campo}' obrigatório")
        return None
    if (
        isinstance(valor, bool)
        or not isinstance(valor, int)
        or not minimo <= valor <= maximo
    ):
        problemas.append(
            f"{rid}: campo '{campo}' deve ser inteiro entre {minimo} e {maximo}"
        )
        return None
    return valor
