from __future__ import annotations

from chamados.tests._base import anexar_evidencia

from cadastro.models import Categoria, Equipamento, ItemKit, Kit, TipoEquipamento
from django.utils import timezone
from execucao.models import Chamado
from execucao.tests._base import ChamadoBaseTestCase

from chamados.services.transicoes import avancar_no_salvar


def _status_apos_salvar(chamado: Chamado) -> str:
    """ADR-078: avancar_no_salvar substitui recalcular_status (ADR-044)."""
    avancar_no_salvar(chamado)
    return Chamado.objects.get(pk=chamado.pk).status


class TestAvancarNoSalvar(ChamadoBaseTestCase):
    def setUp(self) -> None:
        super().setUp()

        # sobrescreve o kit básico com um kit que realmente gera itens
        self.categoria = Categoria.objects.create(nome="Informatica")
        self.tipo = TipoEquipamento.objects.create(categoria=self.categoria, nome="TC")
        self.kit = Kit.objects.create(nome="Kit Gate NF")

        # rastreável
        self.eq_micro = Equipamento.objects.create(
            codigo="MICRO_TC",
            nome="Micro TC",
            categoria=self.categoria,
            tem_ativo=True,
            configuravel=True,
        )

        # contável (acessório)
        self.eq_mouse = Equipamento.objects.create(
            codigo="MOUSE",
            nome="Mouse",
            categoria=self.categoria,
            tem_ativo=False,
            configuravel=False,
        )

        ItemKit.objects.create(
            kit=self.kit,
            tipo=self.tipo,
            equipamento=self.eq_micro,
            quantidade=2,
            requer_configuracao=False,
        )
        ItemKit.objects.create(
            kit=self.kit,
            tipo=self.tipo,
            equipamento=self.eq_mouse,
            quantidade=2,
            requer_configuracao=False,
        )

        self.chamado = Chamado.objects.create(
            loja=self.loja,
            projeto=self.projeto,
            subprojeto=self.sub,
            kit=self.kit,
            status=Chamado.Status.ABERTO,
            ticket_externo_sistema="GLPI",
            ticket_externo_id="T-1",
        )

    def _ensure_itens_gerados(self) -> None:
        # evita múltiplas gerações no mesmo chamado, se gerar não for idempotente
        if not self.chamado.itens.exists():
            self.chamado.gerar_itens_de_instalacao()

    def _deixar_itens_ok_para_nf(self) -> None:
        """Prepara itens para o gate de NF (mesma regra do pode_liberar_nf)."""
        self._ensure_itens_gerados()

        for item in self.chamado.itens.all():
            if item.tem_ativo:
                item.ativo = "ATV-123"
                item.numero_serie = "SN-123"
                item.save(update_fields=["ativo", "numero_serie"])
            else:
                item.confirmado = True
                item.save(update_fields=["confirmado"])

    def _marcar_um_item_configurado(self) -> None:
        """Marca pelo menos um item como configurado (sinal para EM_CONFIGURACAO)."""
        self._ensure_itens_gerados()
        item = self.chamado.itens.first()
        assert item is not None
        item.configurado_em = timezone.now()
        item.save(update_fields=["configurado_em"])

    def test_quando_status_em_abertura_entao_nao_muda(self) -> None:
        self.chamado.status = Chamado.Status.EM_ABERTURA
        self.chamado.save(update_fields=["status"])

        self.assertEqual(
            str(_status_apos_salvar(self.chamado)), str(Chamado.Status.EM_ABERTURA)
        )

    def test_quando_status_aberto_entao_promove_para_em_execucao(self) -> None:
        self.chamado.status = Chamado.Status.ABERTO
        self.chamado.save(update_fields=["status"])
        self._ensure_itens_gerados()  # Gate 1 exige ≥ 1 item (Fase 2.1)

        self.assertEqual(
            str(_status_apos_salvar(self.chamado)), str(Chamado.Status.EM_EXECUCAO)
        )

    def test_quando_item_configurado_e_status_em_execucao_entao_permanece_em_execucao(
        self,
    ) -> None:
        self.chamado.status = Chamado.Status.EM_EXECUCAO
        self.chamado.save(update_fields=["status"])

        self._marcar_um_item_configurado()

        self.assertEqual(
            str(_status_apos_salvar(self.chamado)), str(Chamado.Status.EM_EXECUCAO)
        )

    def test_quando_item_configurado_e_status_aberto_entao_promove_para_em_execucao(
        self,
    ) -> None:
        self.chamado.status = Chamado.Status.ABERTO
        self.chamado.save(update_fields=["status"])

        self._marcar_um_item_configurado()

        self.assertEqual(
            str(_status_apos_salvar(self.chamado)), str(Chamado.Status.EM_EXECUCAO)
        )

    def test_quando_aguardando_nf_entao_nao_regride_mesmo_com_item_configurado(
        self,
    ) -> None:
        self.chamado.status = Chamado.Status.AGUARDANDO_NF
        self.chamado.save(update_fields=["status"])

        self._marcar_um_item_configurado()

        self.assertEqual(
            str(_status_apos_salvar(self.chamado)), str(Chamado.Status.AGUARDANDO_NF)
        )

    def test_quando_aguardando_coleta_entao_nao_regride_mesmo_com_item_configurado(
        self,
    ) -> None:
        self.chamado.status = Chamado.Status.AGUARDANDO_COLETA
        self.chamado.save(update_fields=["status"])

        self._marcar_um_item_configurado()

        self.assertEqual(
            str(_status_apos_salvar(self.chamado)), str(Chamado.Status.AGUARDANDO_COLETA)
        )

    def test_quando_nf_saida_preenchida_em_execucao_sem_contabil_entao_nao_pula_gates(
        self,
    ) -> None:
        # B1: NF preenchida não leva direto a AGUARDANDO_COLETA (pularia Gate 2 e Gate 3)
        self.chamado.status = Chamado.Status.EM_EXECUCAO
        self.chamado.nf_saida_numero = "12345"
        self.chamado.save(update_fields=["status", "nf_saida_numero"])

        self.assertEqual(
            str(_status_apos_salvar(self.chamado)), str(Chamado.Status.EM_EXECUCAO)
        )

    def test_quando_chamado_sem_itens_com_contabil_e_nf_entao_continua_em_execucao(
        self,
    ) -> None:
        self.chamado.kit = None
        self.chamado.status = Chamado.Status.EM_EXECUCAO
        self.chamado.contabilidade_numero = "PED-B1"
        self.chamado.nf_saida_numero = "12345"
        self.chamado.save(
            update_fields=["kit", "status", "contabilidade_numero", "nf_saida_numero"]
        )
        self.assertFalse(self.chamado.itens.exists())

        self.assertEqual(
            str(_status_apos_salvar(self.chamado)), str(Chamado.Status.EM_EXECUCAO)
        )

    def test_quando_aguardando_nf_com_contabil_e_nf_entao_promove_para_aguardando_coleta(
        self,
    ) -> None:
        anexar_evidencia(self.chamado, "NF_SAIDA")  # Gate 3 exige o PDF da NF
        self.chamado.status = Chamado.Status.AGUARDANDO_NF
        self.chamado.contabilidade_numero = "PED-002"
        self.chamado.nf_saida_numero = "12345"
        self.chamado.save(
            update_fields=["status", "contabilidade_numero", "nf_saida_numero"]
        )

        self.assertEqual(
            str(_status_apos_salvar(self.chamado)), str(Chamado.Status.AGUARDANDO_COLETA)
        )

    def test_quando_em_execucao_passa_gate2_e_tem_nf_entao_avanca_um_gate_por_vez(
        self,
    ) -> None:
        anexar_evidencia(self.chamado, "NF_SAIDA")  # Gate 3 exige o PDF da NF
        # Gates avaliados em sequência: Gate 2 (itens + contábil) e depois Gate 3 (NF)
        self.chamado.status = Chamado.Status.EM_EXECUCAO
        self.chamado.contabilidade_numero = "PED-003"
        self.chamado.nf_saida_numero = "12345"
        self.chamado.save(
            update_fields=["status", "contabilidade_numero", "nf_saida_numero"]
        )
        self._deixar_itens_ok_para_nf()

        self.assertEqual(
            str(_status_apos_salvar(self.chamado)), str(Chamado.Status.AGUARDANDO_COLETA)
        )

    def test_quando_envio_com_contabil_e_gate_nf_ok_entao_promove_para_aguardando_nf_e_eh_idempotente(
        self,
    ) -> None:
        self.chamado.tipo = Chamado.Tipo.ENVIO
        self.chamado.status = Chamado.Status.EM_EXECUCAO
        self.chamado.contabilidade_numero = "PED-001"
        self.chamado.save(update_fields=["tipo", "status", "contabilidade_numero"])

        self._deixar_itens_ok_para_nf()

        self.assertTrue(self.chamado.pode_liberar_nf())
        self.assertEqual(
            str(_status_apos_salvar(self.chamado)), str(Chamado.Status.AGUARDANDO_NF)
        )

        # idempotência: rodar de novo mantendo as condições não muda
        self.assertTrue(self.chamado.pode_liberar_nf())
        self.assertEqual(
            str(_status_apos_salvar(self.chamado)), str(Chamado.Status.AGUARDANDO_NF)
        )

    def test_quando_perde_condicao_depois_de_aguardando_nf_entao_nao_regride(
        self,
    ) -> None:
        self.chamado.status = Chamado.Status.AGUARDANDO_NF
        self.chamado.contabilidade_numero = None
        self.chamado.save(update_fields=["status", "contabilidade_numero"])

        self.assertEqual(
            str(_status_apos_salvar(self.chamado)), str(Chamado.Status.AGUARDANDO_NF)
        )

    def test_quando_roda_duas_vezes_com_mesmo_estado_entao_e_idempotente(self) -> None:
        self.chamado.status = Chamado.Status.ABERTO
        self.chamado.save(update_fields=["status"])
        self._ensure_itens_gerados()
        s1 = str(_status_apos_salvar(self.chamado))

        self.chamado.status = s1
        self.chamado.save(update_fields=["status"])
        s2 = str(_status_apos_salvar(self.chamado))

        self.assertEqual(s1, s2)
    def test_configurar_item_nao_remove_chamado_da_fila(self) -> None:
        """
        Configurar item NÃO deve mover chamado para fora da fila operacional.
        Fila inclui: ABERTO, EM_EXECUCAO, AGUARDANDO_NF, AGUARDANDO_COLETA.
        """
        from execucao.models import Chamado as ChamadoModel

        STATUS_FILA = {
            ChamadoModel.Status.ABERTO,
            ChamadoModel.Status.EM_EXECUCAO,
            ChamadoModel.Status.AGUARDANDO_NF,
            ChamadoModel.Status.AGUARDANDO_COLETA,
        }

        self.chamado.status = Chamado.Status.EM_EXECUCAO
        self.chamado.save(update_fields=["status"])

        self._marcar_um_item_configurado()

        novo = _status_apos_salvar(self.chamado)
        self.assertIn(novo, STATUS_FILA)

    def test_cada_gate_vencido_gera_um_evento(self) -> None:
        anexar_evidencia(self.chamado, "NF_SAIDA")  # Gate 3 exige o PDF da NF
        self.chamado.status = Chamado.Status.EM_EXECUCAO
        self.chamado.contabilidade_numero = "PED-EV"
        self.chamado.nf_saida_numero = "777"
        self.chamado.save(update_fields=["status", "contabilidade_numero", "nf_saida_numero"])
        self._deixar_itens_ok_para_nf()

        eventos = avancar_no_salvar(self.chamado)

        self.assertEqual(
            [(e.de_status, e.para_status) for e in eventos],
            [
                (Chamado.Status.EM_EXECUCAO, Chamado.Status.AGUARDANDO_NF),
                (Chamado.Status.AGUARDANDO_NF, Chamado.Status.AGUARDANDO_COLETA),
            ],
        )

    def test_quando_aberto_sem_itens_entao_nao_entra_em_execucao(self) -> None:
        # Fase 2.1: Gate 1 exige ≥ 1 item
        self.chamado.kit = None
        self.chamado.status = Chamado.Status.ABERTO
        self.chamado.save(update_fields=["kit", "status"])

        self.assertEqual(str(_status_apos_salvar(self.chamado)), str(Chamado.Status.ABERTO))
