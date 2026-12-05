# web/redes/tests/test_services_regras_rede_carregamento.py
"""
ADR-068 — carregamento das regras de rede a partir do arquivo local (padrão `.env`).

Usa apenas o exemplo fictício versionado e arquivos temporários. Nunca o arquivo real.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from redes.services.regras_rede import (
    ConjuntoRegras,
    RegrasRedeInvalidas,
    carregar_regras,
    carregar_regras_configuradas,
)
from redes.services.validacao_rede import PoliticaIp

EXEMPLO = Path(__file__).resolve().parents[1] / "regras" / "regras-rede.example.json"


def _escrever(tmp_path: Path, dados: dict) -> Path:
    arquivo = tmp_path / "regras.json"
    arquivo.write_text(json.dumps(dados), encoding="utf-8")
    return arquivo


def _base_valida() -> dict:
    return json.loads(EXEMPLO.read_text(encoding="utf-8"))


# ------------------------------ arquivo válido ------------------------------


def test_quando_carregar_exemplo_entao_monta_regras_por_item() -> None:
    regras = carregar_regras(EXEMPLO)

    regra = regras.regra("END-002")
    assert regra.item == "Estação Exemplo"
    assert regra.grupo == "GRP-001"
    assert regra.perfil == "SEGMENTADO"
    assert regra.politica == PoliticaIp.SEQUENCIAL
    assert (regra.faixa_inicio, regra.faixa_fim) == (10, 19)
    assert regra.reservados == frozenset({15})


def test_quando_item_nao_define_mascara_e_gateway_entao_herda_do_grupo() -> None:
    regra = carregar_regras(EXEMPLO).regra("END-003")

    assert regra.prefixo_mascara == 27
    assert regra.gateway_final == 94


def test_quando_item_define_mascara_e_gateway_entao_sobrescreve_o_grupo(
    tmp_path,
) -> None:
    dados = _base_valida()
    dados["itens"][0].update({"prefixo": 30, "gateway_final": 6})

    regra = carregar_regras(_escrever(tmp_path, dados)).regra("END-001")

    assert regra.prefixo_mascara == 30
    assert regra.gateway_final == 6


def test_quando_carregar_entao_origem_aponta_planilha_aba_e_id() -> None:
    regra = carregar_regras(EXEMPLO).regra("END-001")

    assert (
        str(regra.origem)
        == "Exemplo — regras fictícias (exemplo)/Endereçamento/END-001"
    )


def test_quando_item_pendente_entao_regra_marcada_com_a_pendencia() -> None:
    regra = carregar_regras(EXEMPLO).regra("END-004")

    assert regra.pendencia == "PEN-001"


def test_quando_id_inexistente_entao_regra_none() -> None:
    assert carregar_regras(EXEMPLO).regra("END-999") is None


# --------------------------- arquivo inválido ---------------------------


def test_quando_arquivo_nao_existe_entao_erro_explicito(tmp_path) -> None:
    with pytest.raises(RegrasRedeInvalidas, match="não encontrado"):
        carregar_regras(tmp_path / "nao-existe.json")


def test_quando_json_malformado_entao_erro_explicito(tmp_path) -> None:
    arquivo = tmp_path / "regras.json"
    arquivo.write_text("{ isso não é json", encoding="utf-8")

    with pytest.raises(RegrasRedeInvalidas, match="JSON inválido"):
        carregar_regras(arquivo)


def test_quando_varios_problemas_entao_lista_todos_com_id_e_campo(tmp_path) -> None:
    dados = _base_valida()
    dados["itens"][0]["politica"] = "INVENTADA"
    dados["itens"][1]["grupo"] = "GRP-999"
    dados["grupos"][0]["prefixo"] = 40

    with pytest.raises(RegrasRedeInvalidas) as erro:
        carregar_regras(_escrever(tmp_path, dados))

    mensagens = erro.value.problemas
    assert any("END-001" in m and "politica" in m for m in mensagens)
    assert any("END-002" in m and "grupo" in m for m in mensagens)
    assert any("GRP-001" in m and "prefixo" in m for m in mensagens)


def test_quando_id_duplicado_entao_erro(tmp_path) -> None:
    dados = _base_valida()
    dados["itens"][1]["id"] = "END-001"

    with pytest.raises(RegrasRedeInvalidas) as erro:
        carregar_regras(_escrever(tmp_path, dados))

    assert any("END-001" in m and "duplicado" in m for m in erro.value.problemas)


def test_quando_governanca_nao_suportada_entao_erro(tmp_path) -> None:
    dados = _base_valida()
    dados["itens"][0]["governanca"] = "Exceção"

    with pytest.raises(RegrasRedeInvalidas) as erro:
        carregar_regras(_escrever(tmp_path, dados))

    assert any("END-001" in m and "governanca" in m for m in erro.value.problemas)


def test_quando_pendencia_sem_id_da_pendencia_entao_erro(tmp_path) -> None:
    dados = _base_valida()
    del dados["itens"][3]["pendencia"]

    with pytest.raises(RegrasRedeInvalidas) as erro:
        carregar_regras(_escrever(tmp_path, dados))

    assert any("END-004" in m and "pendencia" in m for m in erro.value.problemas)


# ----------------------- configuração (padrão .env) -----------------------


def test_quando_variavel_nao_configurada_entao_conjunto_vazio(settings) -> None:
    settings.REDES_REGRAS_ARQUIVO = None

    regras = carregar_regras_configuradas()

    assert isinstance(regras, ConjuntoRegras)
    assert regras.vazio


def test_quando_variavel_aponta_arquivo_entao_carrega(settings) -> None:
    settings.REDES_REGRAS_ARQUIVO = str(EXEMPLO)

    assert carregar_regras_configuradas().regra("END-001") is not None


def test_quando_variavel_aponta_arquivo_ausente_entao_erro(settings, tmp_path) -> None:
    settings.REDES_REGRAS_ARQUIVO = str(tmp_path / "nao-existe.json")

    with pytest.raises(RegrasRedeInvalidas):
        carregar_regras_configuradas()


# ------------------ item com mais de uma faixa por número lógico ------------------


def test_quando_item_tem_duas_faixas_entao_escolhe_pela_instancia() -> None:
    regras = carregar_regras(EXEMPLO)

    primeira = regras.regra_para("EST", "SEGMENTADO", 3)
    segunda = regras.regra_para("EST", "SEGMENTADO", 11)

    assert primeira.origem.linha_id == "END-002"
    assert segunda.origem.linha_id == "END-005"
    assert segunda.numero_logico_inicial == 11


@pytest.mark.parametrize("numero_logico", [0, 21])
def test_quando_numero_logico_fora_de_todas_as_faixas_entao_none(numero_logico) -> None:
    regras = carregar_regras(EXEMPLO)

    assert regras.regra_para("EST", "SEGMENTADO", numero_logico) is None


def test_quando_item_numerado_sem_numero_entao_devolve_a_primeira_linha() -> None:
    # A validação acusa NUMERO_LOGICO_AUSENTE em vez de "sem regra" (ADR-070)
    regra = carregar_regras(EXEMPLO).regra_para("EST", "SEGMENTADO", None)

    assert regra.origem.linha_id == "END-002"


@pytest.mark.parametrize(
    "numero_logico,linha", [(None, "END-001"), (1, "END-001"), (2, "END-006")]
)
def test_quando_item_fixo_com_varias_unidades_entao_escolhe_pela_instancia(
    numero_logico, linha
) -> None:
    regras = carregar_regras(EXEMPLO)

    assert (
        regras.regra_para("SRV", "SEGMENTADO", numero_logico).origem.linha_id == linha
    )


def test_quando_item_fixo_sem_a_instancia_pedida_entao_none() -> None:
    assert carregar_regras(EXEMPLO).regra_para("SRV", "SEGMENTADO", 3) is None


def test_quando_chave_em_caixa_diferente_entao_encontra() -> None:
    regra = carregar_regras(EXEMPLO).regra_para(" srv ", "segmentado", None)

    assert regra.origem.linha_id == "END-001"


def test_quando_item_de_outro_perfil_entao_none() -> None:
    assert carregar_regras(EXEMPLO).regra_para("SRV", "LEGACY_FLAT", None) is None


@pytest.mark.parametrize("chave", [None, "", "S R V", "SRV!"])
def test_quando_chave_ausente_ou_invalida_entao_erro(tmp_path, chave) -> None:
    dados = _base_valida()
    if chave is None:
        del dados["itens"][0]["chave"]
    else:
        dados["itens"][0]["chave"] = chave

    with pytest.raises(RegrasRedeInvalidas) as erro:
        carregar_regras(_escrever(tmp_path, dados))

    assert any("END-001" in m and "chave" in m for m in erro.value.problemas)


def test_quando_duas_linhas_fixas_cobrem_a_mesma_instancia_entao_erro(tmp_path) -> None:
    dados = _base_valida()
    dados["itens"][5]["numero_logico_inicial"] = (
        1  # END-006 passa a cobrir a mesma do END-001
    )

    with pytest.raises(RegrasRedeInvalidas) as erro:
        carregar_regras(_escrever(tmp_path, dados))

    assert any("END-006" in m and "sobrep" in m for m in erro.value.problemas)


def test_quando_faixas_do_mesmo_item_se_sobrepoem_entao_erro(tmp_path) -> None:
    dados = _base_valida()
    dados["itens"][4]["numero_logico_inicial"] = 5  # END-002 cobre 1–10

    with pytest.raises(RegrasRedeInvalidas) as erro:
        carregar_regras(_escrever(tmp_path, dados))

    assert any("END-005" in m and "sobrep" in m for m in erro.value.problemas)


def test_quando_numero_logico_inicial_invalido_entao_erro(tmp_path) -> None:
    dados = _base_valida()
    dados["itens"][4]["numero_logico_inicial"] = 0

    with pytest.raises(RegrasRedeInvalidas) as erro:
        carregar_regras(_escrever(tmp_path, dados))

    assert any(
        "END-005" in m and "numero_logico_inicial" in m for m in erro.value.problemas
    )


# --------------------------------- hostname ---------------------------------


def test_quando_carregar_entao_le_modelo_de_hostname() -> None:
    regras = carregar_regras(EXEMPLO)

    assert regras.regra("END-001").hostname == "SRV01"
    assert regras.regra("END-002").hostname == "EST{nn}"
    assert regras.regra("END-003").hostname is None


@pytest.mark.parametrize("hostname", ["SRV 01", "SRV_01!", "{nn}{nn}"])
def test_quando_hostname_com_formato_invalido_entao_erro(tmp_path, hostname) -> None:
    dados = _base_valida()
    dados["itens"][0]["hostname"] = hostname

    with pytest.raises(RegrasRedeInvalidas) as erro:
        carregar_regras(_escrever(tmp_path, dados))

    assert any("END-001" in m and "hostname" in m for m in erro.value.problemas)


def test_quando_item_fixo_usa_marcador_de_numero_entao_erro(tmp_path) -> None:
    dados = _base_valida()
    dados["itens"][0]["hostname"] = "SRV{nn}"  # END-001 é OFFSET_FIXO

    with pytest.raises(RegrasRedeInvalidas) as erro:
        carregar_regras(_escrever(tmp_path, dados))

    assert any("END-001" in m and "{nn}" in m for m in erro.value.problemas)
