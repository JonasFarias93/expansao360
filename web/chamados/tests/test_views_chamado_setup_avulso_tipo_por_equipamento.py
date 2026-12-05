"""
Chamado avulso — "Adicionar item": o Tipo depende do Equipamento.

- Tela: Tipo começa desabilitado e vazio; as opções vêm do endpoint de tipos por equipamento
  (tipos disponíveis da categoria do equipamento), carregadas pelo JS ao trocar o equipamento.
- Servidor: recusa combinação inválida (tipo de outra categoria ou indisponível), mesmo que o
  filtro do navegador seja contornado.
"""

from __future__ import annotations

from django.urls import reverse

from cadastro.models import Categoria, Equipamento, TipoEquipamento
from chamados.models import Chamado, InstalacaoItem
from chamados.tests._base import WebAuthBaseTestCase, grant_cap


class TestAvulsoTipoPorEquipamento(WebAuthBaseTestCase):
    def setUp(self) -> None:
        super().setUp()
        grant_cap(self.user, "execucao.chamado.criar")
        self.cat_micro = Categoria.objects.create(nome="Micros")
        self.cat_monitor = Categoria.objects.create(nome="Monitores")
        self.micro = Equipamento.objects.create(
            nome="Micro", categoria=self.cat_micro, tem_ativo=True
        )
        self.monitor = Equipamento.objects.create(
            nome="Monitor", categoria=self.cat_monitor, tem_ativo=True
        )
        self.pdv = TipoEquipamento.objects.create(categoria=self.cat_micro, nome="PDV")
        self.lcd = TipoEquipamento.objects.create(
            categoria=self.cat_monitor, nome="LCD"
        )
        self.antigo = TipoEquipamento.objects.create(
            categoria=self.cat_monitor, nome="CRT", disponivel=False
        )
        self.chamado = Chamado.objects.create(
            loja=self.loja, is_avulso=True, status=Chamado.Status.EM_ABERTURA
        )
        self.url = reverse("execucao:chamado_setup_avulso", args=[self.chamado.id])

    def _adicionar(self, equipamento, tipo):
        return self.client.post(
            self.url,
            {"equipamento": equipamento.pk, "tipo": tipo.pk, "quantidade": 1},
            follow=True,
        )

    def test_quando_tipo_da_categoria_do_equipamento_entao_adiciona(self) -> None:
        self._adicionar(self.monitor, self.lcd)

        self.assertEqual(InstalacaoItem.objects.filter(chamado=self.chamado).count(), 1)

    def test_quando_tipo_de_outra_categoria_entao_recusa_com_mensagem(self) -> None:
        resp = self._adicionar(self.monitor, self.pdv)

        self.assertEqual(InstalacaoItem.objects.filter(chamado=self.chamado).count(), 0)
        mensagens = " | ".join(str(m) for m in resp.context["messages"])
        self.assertIn("não pertence ao equipamento", mensagens)

    def test_quando_tipo_indisponivel_entao_recusa(self) -> None:
        self._adicionar(self.monitor, self.antigo)

        self.assertEqual(InstalacaoItem.objects.filter(chamado=self.chamado).count(), 0)

    def test_quando_abrir_tela_entao_tipo_comeca_desabilitado_e_sem_lista_geral(
        self,
    ) -> None:
        resp = self.client.get(self.url)
        html = resp.content.decode()

        url_tipos = reverse("registry:ajax_tipos_por_equipamento")
        self.assertIn(f'data-tipos-url="{url_tipos}"', html)
        self.assertIn('id="avulso-tipo"', html)
        self.assertRegex(html, r'<select[^>]*id="avulso-tipo"[^>]*\bdisabled\b')
        self.assertNotIn(f'value="{self.pdv.pk}">PDV<', html)
        self.assertNotIn(f'value="{self.lcd.pk}">LCD<', html)
        self.assertIn("chamados/js/avulso_tipos.js", html)
