# web/historico/tests/test_services_perfil_loja.py
"""
Fase 3 — Perfil histórico da loja (RF-09), serviço de leitura.

Regras: docs/historico/CONTRATO_DADOS_HISTORICO.md
"""

from __future__ import annotations

from datetime import timedelta

from cadastro.models import Categoria, Equipamento, Kit, Loja, Projeto, Subprojeto
from chamados.models import Chamado, EvidenciaChamado, InstalacaoItem
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from execucao.models import ExecutionSession

from historico.services.eventos import TipoEvento
from historico.services.perfil_loja import montar_perfil_loja

F = Chamado.Status.FINALIZADO
RETORNADO = InstalacaoItem.StatusRetorno.RETORNADO
NAO_RETORNADO = InstalacaoItem.StatusRetorno.NAO_RETORNADO


class PerfilLojaBase(TestCase):
    def setUp(self) -> None:
        self.agora = timezone.now()
        self.loja = Loja.objects.create(
            codigo="L1", nome="Loja 1", cidade="Recife", uf="PE"
        )
        self.outra = Loja.objects.create(codigo="L2", nome="Loja 2")
        self.projeto = Projeto.objects.create(codigo="P1", nome="Projeto 1")
        self.sub = Subprojeto.objects.create(
            projeto=self.projeto, codigo="S1", nome="Sub 1"
        )
        self.kit = Kit.objects.create(nome="Kit PDV")
        cat = Categoria.objects.create(nome="Infra")
        self.micro = Equipamento.objects.create(
            nome="Micro", categoria=cat, tem_ativo=True
        )
        self.user = get_user_model().objects.create_user(
            username="tec", password="x", first_name="Ana", last_name="Lima"
        )

    def chamado(
        self,
        *,
        loja=None,
        tipo=Chamado.Tipo.ENVIO,
        status=Chamado.Status.ABERTO,
        dias_atras: int = 0,
        ativos: tuple[str, ...] = (),
        status_retorno=None,
        origem=None,
        projeto="default",
    ) -> Chamado:
        quando = self.agora - timedelta(days=dias_atras)
        projeto = self.projeto if projeto == "default" else projeto
        c = Chamado.objects.create(
            loja=loja or self.loja,
            projeto=projeto,
            subprojeto=self.sub if projeto else None,
            kit=self.kit,
            is_avulso=projeto is None,
            tipo=tipo,
            chamado_origem=origem,
        )
        for ativo in ativos:
            InstalacaoItem.objects.create(
                chamado=c,
                equipamento=self.micro,
                tipo="PDV",
                quantidade=1,
                tem_ativo=True,
                ativo=ativo,
                numero_serie=f"SN-{ativo}",
                status_retorno=status_retorno,
            )
        Chamado.objects.filter(pk=c.pk).update(criado_em=quando - timedelta(hours=1))
        c.refresh_from_db()
        if status != Chamado.Status.ABERTO:
            c.status = status
            if status == F:
                c.finalizado_em = quando
            if status == Chamado.Status.CANCELADO:
                c.cancelado_em = quando
                c.cancelado_por = self.user
                c.motivo_cancelamento = "Loja fechada"
            c.save()  # dispara a projeção (signal), como na operação real
        return c


class TestPerfilLojaVazia(PerfilLojaBase):
    def test_quando_loja_sem_chamados_entao_indicadores_zerados(self) -> None:
        perfil = montar_perfil_loja(self.loja, agora=self.agora)

        ind = perfil.indicadores
        self.assertEqual(ind.total_chamados, 0)
        self.assertEqual(ind.total_projetos, 0)
        self.assertIsNone(ind.ultimo_atendimento)
        self.assertIsNone(ind.dias_desde_ultimo)
        self.assertEqual(perfil.eventos, [])
        self.assertEqual(perfil.equipamentos.na_loja, [])


class TestPerfilLojaChamadosEIndicadores(PerfilLojaBase):
    def test_lista_chamados_em_andamento_e_encerrados_so_da_loja(self) -> None:
        aberto = self.chamado()
        fin = self.chamado(status=F, dias_atras=10)
        cancelado = self.chamado(status=Chamado.Status.CANCELADO, dias_atras=5)
        self.chamado(loja=self.outra, status=F)

        perfil = montar_perfil_loja(self.loja, agora=self.agora)

        self.assertEqual(
            {c.id for c in perfil.chamados}, {aberto.pk, fin.pk, cancelado.pk}
        )
        ind = perfil.indicadores
        self.assertEqual(
            (ind.total_chamados, ind.finalizados, ind.em_andamento, ind.cancelados),
            (3, 1, 1, 1),
        )

    def test_periodo_e_intervalo_desde_ultimo_atendimento(self) -> None:
        self.chamado(status=F, dias_atras=30)
        self.chamado(status=F, dias_atras=4)
        self.chamado()  # em andamento não é atendimento

        ind = montar_perfil_loja(self.loja, agora=self.agora).indicadores

        self.assertEqual(ind.primeiro_atendimento, self.agora - timedelta(days=30))
        self.assertEqual(ind.ultimo_atendimento, self.agora - timedelta(days=4))
        self.assertEqual(ind.dias_desde_ultimo, 4)

    def test_projetos_agrupados_com_periodo_de_atendimento(self) -> None:
        outro = Projeto.objects.create(codigo="P2", nome="Projeto 2")
        self.chamado(status=F, dias_atras=20)
        self.chamado(status=F, dias_atras=2)
        self.chamado(status=F, dias_atras=8, projeto=outro)
        self.chamado(projeto=None)  # avulso

        perfil = montar_perfil_loja(self.loja, agora=self.agora)

        self.assertEqual(perfil.indicadores.total_projetos, 2)
        p1 = next(p for p in perfil.projetos if p.codigo == "P1")
        self.assertEqual(p1.total_chamados, 2)
        self.assertEqual(p1.primeiro_atendimento, self.agora - timedelta(days=20))
        self.assertEqual(p1.ultimo_atendimento, self.agora - timedelta(days=2))
        self.assertIn("Avulso", [p.nome for p in perfil.projetos])

    def test_renomear_projeto_nao_altera_o_passado(self) -> None:
        self.chamado(status=F, dias_atras=10)
        self.projeto.nome = "Projeto Renomeado"
        self.projeto.save()

        perfil = montar_perfil_loja(self.loja, agora=self.agora)

        self.assertEqual(perfil.chamados[0].projeto_nome, "Projeto 1")
        self.assertTrue(perfil.chamados[0].contexto_do_encerramento)

    def test_renomear_loja_no_cadastro_nao_altera_chamados(self) -> None:
        self.chamado(status=F, dias_atras=10)
        self.loja.nome = "Loja Nova"
        self.loja.save()

        perfil = montar_perfil_loja(self.loja, agora=self.agora)

        self.assertEqual(perfil.indicadores.total_chamados, 1)
        self.assertEqual(
            perfil.loja.nome, "Loja Nova"
        )  # identificação é o cadastro atual


class TestPerfilLojaEquipamentos(PerfilLojaBase):
    def codigos(self, movimentos) -> set[str]:
        return {m.ativo for m in movimentos}

    def test_envio_finalizado_coloca_ativo_na_loja(self) -> None:
        self.chamado(status=F, dias_atras=10, ativos=("A1", "A2"))

        eq = montar_perfil_loja(self.loja, agora=self.agora).equipamentos

        self.assertEqual(self.codigos(eq.enviados), {"A1", "A2"})
        self.assertEqual(self.codigos(eq.na_loja), {"A1", "A2"})
        self.assertEqual(eq.em_transito, [])

    def test_envio_em_andamento_e_transito_nao_localizacao(self) -> None:
        self.chamado(ativos=("A1",))

        eq = montar_perfil_loja(self.loja, agora=self.agora).equipamentos

        self.assertEqual(self.codigos(eq.em_transito), {"A1"})
        self.assertEqual(eq.na_loja, [])
        self.assertEqual(eq.enviados, [])

    def test_retorno_finalizado_tira_ativo_da_loja(self) -> None:
        envio = self.chamado(status=F, dias_atras=10, ativos=("A1",))
        self.chamado(
            tipo=Chamado.Tipo.RETORNO,
            status=F,
            dias_atras=3,
            ativos=("A1",),
            status_retorno=RETORNADO,
            origem=envio,
        )

        eq = montar_perfil_loja(self.loja, agora=self.agora).equipamentos

        self.assertEqual(self.codigos(eq.retornados), {"A1"})
        self.assertEqual(eq.na_loja, [])
        self.assertEqual(
            [m.direcao for m in eq.ultimas_movimentacoes], ["RETORNO", "ENVIO"]
        )

    def test_retorno_nao_retornado_mantem_ativo_na_loja(self) -> None:
        envio = self.chamado(status=F, dias_atras=10, ativos=("A1",))
        self.chamado(
            tipo=Chamado.Tipo.RETORNO,
            status=F,
            dias_atras=3,
            ativos=("A1",),
            status_retorno=NAO_RETORNADO,
            origem=envio,
        )

        eq = montar_perfil_loja(self.loja, agora=self.agora).equipamentos

        self.assertEqual(eq.retornados, [])
        self.assertEqual(self.codigos(eq.na_loja), {"A1"})

    def test_retorno_em_andamento_nao_altera_localizacao_efetiva(self) -> None:
        envio = self.chamado(status=F, dias_atras=10, ativos=("A1",))
        self.chamado(tipo=Chamado.Tipo.RETORNO, ativos=("A1",), origem=envio)

        eq = montar_perfil_loja(self.loja, agora=self.agora).equipamentos

        self.assertEqual(self.codigos(eq.na_loja), {"A1"})
        self.assertEqual(self.codigos(eq.em_transito), {"A1"})

    def test_ativo_enviado_depois_para_outra_loja_sai_desta(self) -> None:
        envio = self.chamado(status=F, dias_atras=10, ativos=("A1",))
        self.chamado(
            tipo=Chamado.Tipo.RETORNO,
            status=F,
            dias_atras=6,
            ativos=("A1",),
            status_retorno=RETORNADO,
            origem=envio,
        )
        self.chamado(loja=self.outra, status=F, dias_atras=2, ativos=("A1",))

        eq_l1 = montar_perfil_loja(self.loja, agora=self.agora).equipamentos
        eq_l2 = montar_perfil_loja(self.outra, agora=self.agora).equipamentos

        self.assertEqual(eq_l1.na_loja, [])
        self.assertEqual(self.codigos(eq_l2.na_loja), {"A1"})

    def test_chamado_cancelado_nao_gera_transito_nem_movimento(self) -> None:
        self.chamado(status=Chamado.Status.CANCELADO, ativos=("A1",))

        eq = montar_perfil_loja(self.loja, agora=self.agora).equipamentos

        self.assertEqual((eq.enviados, eq.na_loja, eq.em_transito), ([], [], []))


class TestPerfilLojaLinhaDoTempo(PerfilLojaBase):
    def test_eventos_ordenados_do_mais_recente_para_o_mais_antigo(self) -> None:
        c = self.chamado(dias_atras=0)
        ExecutionSession.objects.create(
            chamado=c,
            usuario=self.user,
            started_at=self.agora - timedelta(minutes=50),
            ended_at=self.agora - timedelta(minutes=40),
            ended_reason=ExecutionSession.EndReason.SAVE,
        )
        EvidenciaChamado.objects.create(
            chamado=c,
            tipo=EvidenciaChamado.Tipo.NF_SAIDA,
            arquivo=SimpleUploadedFile(
                "nf.pdf", b"%PDF-1.4", content_type="application/pdf"
            ),
        )
        Chamado.objects.filter(pk=c.pk).update(
            coleta_confirmada_em=self.agora - timedelta(minutes=10),
            coleta_confirmada_por=self.user,
        )
        c.refresh_from_db()
        c.status = F
        c.finalizado_em = self.agora - timedelta(minutes=5)
        c.save()

        eventos = montar_perfil_loja(self.loja, agora=self.agora).eventos

        datas = [e.ocorrido_em for e in eventos]
        self.assertEqual(datas, sorted(datas, reverse=True))
        tipos = {e.tipo for e in eventos}
        self.assertTrue(
            {
                TipoEvento.CHAMADO_ABERTO,
                TipoEvento.EXECUCAO_INICIADA,
                TipoEvento.EXECUCAO_ENCERRADA,
                TipoEvento.EVIDENCIA_ANEXADA,
                TipoEvento.COLETA_CONFIRMADA,
                TipoEvento.CHAMADO_FINALIZADO,
            }
            <= tipos
        )
        inicio = next(e for e in eventos if e.tipo == TipoEvento.EXECUCAO_INICIADA)
        self.assertEqual(inicio.usuario, "Ana Lima")

    def test_retorno_e_cancelamento_tem_eventos_proprios(self) -> None:
        envio = self.chamado(status=F, dias_atras=10, ativos=("A1",))
        self.chamado(
            tipo=Chamado.Tipo.RETORNO,
            status=F,
            dias_atras=3,
            ativos=("A1",),
            status_retorno=RETORNADO,
            origem=envio,
        )
        self.chamado(status=Chamado.Status.CANCELADO, dias_atras=1)

        eventos = montar_perfil_loja(self.loja, agora=self.agora).eventos

        tipos = [e.tipo for e in eventos]
        self.assertIn(TipoEvento.RETORNO_FINALIZADO, tipos)
        cancel = next(e for e in eventos if e.tipo == TipoEvento.CHAMADO_CANCELADO)
        self.assertEqual(cancel.descricao, "Loja fechada")
        self.assertEqual(cancel.usuario, "Ana Lima")

    def test_nao_inclui_eventos_de_outras_lojas(self) -> None:
        self.chamado(loja=self.outra, status=F)

        self.assertEqual(montar_perfil_loja(self.loja, agora=self.agora).eventos, [])


class TestPerfilLojaSomenteLeitura(PerfilLojaBase):
    def test_montar_perfil_nao_escreve_no_banco(self) -> None:
        envio = self.chamado(status=F, dias_atras=10, ativos=("A1",))
        self.chamado(tipo=Chamado.Tipo.RETORNO, ativos=("A1",), origem=envio)

        with CaptureQueriesContext(connection) as ctx:
            montar_perfil_loja(self.loja, agora=self.agora)

        escritas = [
            q["sql"]
            for q in ctx.captured_queries
            if q["sql"].lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE"))
        ]
        self.assertEqual(escritas, [])

    def test_numero_de_consultas_nao_cresce_com_chamados(self) -> None:
        for i in range(3):
            self.chamado(status=F, dias_atras=10 + i, ativos=(f"A{i}",))
        with CaptureQueriesContext(connection) as poucos:
            montar_perfil_loja(self.loja, agora=self.agora)

        for i in range(3, 9):
            self.chamado(status=F, dias_atras=10 + i, ativos=(f"A{i}",))
        with CaptureQueriesContext(connection) as muitos:
            montar_perfil_loja(self.loja, agora=self.agora)

        self.assertEqual(len(poucos.captured_queries), len(muitos.captured_queries))


class TestPerfilLojaTrilhaDeStatus(PerfilLojaBase):
    """ADR-078: transições e autores aparecem na linha do tempo."""

    def test_liberacoes_aparecem_com_responsavel(self) -> None:
        c = self.chamado(status=Chamado.Status.EM_ABERTURA)
        for novo in (
            Chamado.Status.ABERTO,
            Chamado.Status.AGUARDANDO_NF,
            Chamado.Status.AGUARDANDO_COLETA,
        ):
            c.definir_status(novo, usuario=self.user, origem="teste")
            c.save(update_fields=["status"])
        c.registrar_finalizacao(self.user)

        eventos = montar_perfil_loja(self.loja, agora=self.agora).eventos

        status = [e for e in eventos if e.tipo == TipoEvento.STATUS_ALTERADO]
        self.assertEqual(len(status), 3)  # abertura e finalização têm evento próprio
        self.assertTrue(all(e.usuario == "Ana Lima" for e in status))
        self.assertIn("Liberação de NF", " ".join(e.titulo for e in status))
        fim = next(e for e in eventos if e.tipo == TipoEvento.CHAMADO_FINALIZADO)
        self.assertEqual(fim.usuario, "Ana Lima")

    def test_evidencia_mostra_quem_anexou(self) -> None:
        c = self.chamado()
        EvidenciaChamado.objects.create(
            chamado=c,
            tipo=EvidenciaChamado.Tipo.NF_SAIDA,
            arquivo=SimpleUploadedFile(
                "nf.pdf", b"%PDF-1.4", content_type="application/pdf"
            ),
            criado_por=self.user,
        )

        eventos = montar_perfil_loja(self.loja, agora=self.agora).eventos

        ev = next(e for e in eventos if e.tipo == TipoEvento.EVIDENCIA_ANEXADA)
        self.assertEqual(ev.usuario, "Ana Lima")
