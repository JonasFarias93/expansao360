# web/chamados/models.py

from __future__ import annotations

from cadastro.models import Equipamento, Kit, Loja, Projeto, Subprojeto
from cadastro.services.codes import generate_code
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import IntegrityError, models, transaction
from django.db.models import Q
from django.utils import timezone


# ==================
# status configuração
# ==================
class StatusConfiguracao(models.TextChoices):
    AGUARDANDO = "AGUARDANDO", "Aguardando"
    EM_CONFIGURACAO = "EM_CONFIGURACAO", "Em configuração"
    CONFIGURADO = "CONFIGURADO", "Configurado"


# =========================
# NF Saida
# =========================
NF_SAIDA_ONLY_DIGITS_ERROR = "NF Saída deve conter apenas números."


# =======
# chamado
# =======
class Chamado(models.Model):
    class Status(models.TextChoices):
        EM_ABERTURA = "EM_ABERTURA", "Em abertura"
        ABERTO = "ABERTO", "Aberto"
        EM_CONFIGURACAO = "EM_CONFIGURACAO", "Em configuração"
        EM_EXECUCAO = "EM_EXECUCAO", "Em execução"
        AGUARDANDO_NF = "AGUARDANDO_NF", "Aguardando NF"
        AGUARDANDO_COLETA = "AGUARDANDO_COLETA", "Aguardando coleta"
        FINALIZADO = "FINALIZADO", "Finalizado"
        CANCELADO = "CANCELADO", "Cancelado"

    class Tipo(models.TextChoices):
        ENVIO = "ENVIO", "Envio (Matriz → Loja)"
        RETORNO = "RETORNO", "Retorno (Loja → Matriz)"

    class Prioridade(models.TextChoices):
        PADRAO = "MAIS_ANTIGO", "Padrão"
        BAIXA = "BAIXA", "Baixa"
        MEDIA = "MEDIA", "Média"
        ALTA = "ALTA", "Alta"
        CRITICA = "CRITICA", "Crítica"

    loja = models.ForeignKey(Loja, on_delete=models.PROTECT)
    projeto = models.ForeignKey(Projeto, on_delete=models.PROTECT, null=True, blank=True)
    subprojeto = models.ForeignKey(Subprojeto, on_delete=models.PROTECT, null=True, blank=True)
    kit = models.ForeignKey(Kit, on_delete=models.PROTECT, null=True, blank=True)
    is_avulso = models.BooleanField(default=False)

    tipo = models.CharField(max_length=20, choices=Tipo.choices, default=Tipo.ENVIO)

    class SegmentacaoRede(models.TextChoices):
        # ADR-075: segmentação usada neste Chamado (cópia da loja ou escolha quando a loja é Padrão).
        SEGMENTADO = "SEGMENTADO", "Segmentada"
        NAO_SEGMENTADO = "NAO_SEGMENTADO", "Não segmentada"

    segmentacao_rede = models.CharField(
        "Segmentação de rede",
        max_length=20,
        choices=SegmentacaoRede.choices,
        blank=True,
        default="",
        help_text="Definida no setup; não altera o cadastro da loja (ADR-075).",
    )

    chamado_origem = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="retornos",
        help_text="Chamado de origem (obrigatório quando tipo=RETORNO).",
    )

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.EM_ABERTURA,
        db_index=True,
    )
    prioridade = models.CharField(
        max_length=20,
        choices=Prioridade.choices,
        default=Prioridade.PADRAO,
        db_index=True,
    )

    criado_em = models.DateTimeField(auto_now_add=True)
    finalizado_em = models.DateTimeField(null=True, blank=True)
    cancelado_em = models.DateTimeField(null=True, blank=True)
    motivo_cancelamento = models.TextField(blank=True, default="")
    cancelado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="chamados_cancelados",
    )
    # ADR-078: quem finalizou (RF-08)
    finalizado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="chamados_finalizados",
    )
    protocolo = models.CharField(max_length=32, unique=True, editable=False)

    # =========================
    # Ticket externo (novo)
    # =========================
    ticket_externo_sistema = models.CharField(max_length=50, blank=True, default="")
    ticket_externo_id = models.CharField(max_length=50, blank=True, default="")

    # =========================
    # Coleta (novo gate ENVIO)
    # =========================
    coleta_confirmada_em = models.DateTimeField(null=True, blank=True)
    coleta_confirmada = models.BooleanField(default=False)

    coleta_confirmada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="chamados_coleta_confirmada",
    )

    # Administrativo/financeiro (já existia)
    contabilidade_numero = models.CharField(
        max_length=40, unique=True, null=True, blank=True
    )
    nf_saida_numero = models.CharField(
        max_length=40, unique=True, null=True, blank=True
    )

    def __str__(self) -> str:
        return self.protocolo or f"Chamado {self.pk}"

    def clean(self) -> None:
        super().clean()
        
        if not self.is_avulso:
            if not self.projeto_id:
                raise ValidationError({"projeto": "Chamado com projeto exige projeto."})
            if not self.subprojeto_id:
                raise ValidationError({"subprojeto": "Chamado com projeto exige subprojeto."})
            if not self.kit_id:
                raise ValidationError({"kit": "Chamado com projeto exige kit."})
        # =========================
        # Contabilidade + NF Saída (MVP)
        # =========================
        if self.contabilidade_numero is not None:
            self.contabilidade_numero = self.contabilidade_numero.strip()

        if self.nf_saida_numero is not None:
            # remove espaços (ex: " 123 45 " -> "12345")
            self.nf_saida_numero = "".join(self.nf_saida_numero.split())

            if self.nf_saida_numero and not self.nf_saida_numero.isdigit():
                raise ValidationError({"nf_saida_numero": NF_SAIDA_ONLY_DIGITS_ERROR})

        if self.tipo == self.Tipo.RETORNO:
            if not self.chamado_origem_id:
                raise ValidationError(
                    {"chamado_origem": "Chamado de retorno exige um chamado de origem."}
                )

            if self.pk and self.chamado_origem_id == self.pk:
                raise ValidationError(
                    {"chamado_origem": "Chamado não pode ser origem de si mesmo."}
                )

            origem = self.chamado_origem
            if origem and origem.status != self.Status.FINALIZADO:
                raise ValidationError(
                    {"chamado_origem": "Chamado de origem deve estar FINALIZADO."}
                )

        else:
            if self.chamado_origem_id:
                raise ValidationError(
                    {
                        "chamado_origem": "Chamado de envio não deve possuir chamado de origem."
                    }
                )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["ticket_externo_sistema", "ticket_externo_id"],
                condition=(
                    Q(ticket_externo_sistema__isnull=False)
                    & ~Q(ticket_externo_sistema="")
                    & Q(ticket_externo_id__isnull=False)
                    & ~Q(ticket_externo_id="")
                ),
                name="uq_chamado_ticket_externo_sistema_id",
            ),
        ]

    # -------------------------
    # geração de itens do chamado
    # -------------------------
    def gerar_itens_de_instalacao(self) -> None:
        """
        Gera itens do chamado a partir do kit.
        - Itens rastreáveis (equipamento.tem_ativo=True): explode em linhas unitárias para bipagem.
        - Itens contáveis (equipamento.tem_ativo=False): cria linha agregada com quantidade.

        Deve ser idempotente: se já existem itens, não cria novamente.
        """
        if self.kit is None:
            return
        if self.itens.exists():
            return

        for item_kit in self.kit.itens.select_related("equipamento", "tipo").all():
            eq = item_kit.equipamento

            if eq.tem_ativo:
                for _ in range(item_kit.quantidade):
                    InstalacaoItem.objects.create(
                        chamado=self,
                        equipamento=eq,
                        tipo=str(item_kit.tipo),
                        chave_item_rede=item_kit.tipo.chave_item_rede,
                        quantidade=1,
                        tem_ativo=True,
                        requer_configuracao=item_kit.requer_configuracao,
                        deve_configurar=item_kit.requer_configuracao,
                    )
            else:
                InstalacaoItem.objects.create(
                    chamado=self,
                    equipamento=eq,
                    tipo=str(item_kit.tipo),
                    chave_item_rede=item_kit.tipo.chave_item_rede,
                    quantidade=item_kit.quantidade,
                    tem_ativo=False,
                    requer_configuracao=item_kit.requer_configuracao,
                    deve_configurar=item_kit.requer_configuracao,
                )

    def pode_liberar_nf(self) -> bool:
        """
        Gate de NF (ENVIO):
        - precisa ter itens gerados
        - todo item rastreável (tem_ativo=True) deve ter ativo + numero_serie
        - todo item contável (tem_ativo=False) deve estar confirmado
        Configuração (IP) NÃO entra neste gate.
        """
        if self.tipo != self.Tipo.ENVIO:
            return False

        qs = self.itens.all()
        if not qs.exists():
            return False

        for item in qs:
            if item.tem_ativo:
                if (
                    not (item.ativo or "").strip()
                    or not (item.numero_serie or "").strip()
                ):
                    return False
            else:
                if not item.confirmado:
                    return False

        return True

    # ----------
    # finalizar
    # ----------
    def finalizar(self, usuario=None) -> None:
        """
        Finaliza o chamado aplicando regras de validação.

        ENVIO:
        - Itens rastreáveis: exige ativo + número de série.
        - Itens contáveis: exige confirmado=True.
        - Configuração: EXIGIDA APENAS quando item.deve_configurar=True
          exigindo:
            - status_configuracao=CONFIGURADO
            - ip preenchido
        - NF de saída é obrigatória (nf_saida_numero)
        - Coleta confirmada é obrigatória (coleta_confirmada_em)

        RETORNO:
        - Exige desfecho (status_retorno).
        - NAO_RETORNADO exige motivo.
        - RETORNADO rastreável exige ativo + número de série.
        """
        if self.status == self.Status.FINALIZADO:
            raise ValidationError("Chamado já está finalizado.")

        itens = list(self.itens.all())
        if not itens:
            raise ValidationError("Não é possível finalizar um chamado sem itens.")

        erros: list[str] = []

        # ==========================
        # ENVIO (Matriz -> Loja)
        # ==========================
        if self.tipo == self.Tipo.ENVIO:
            if not (self.nf_saida_numero or "").strip():
                erros.append("Não é possível finalizar: informe a NF de saída.")

            if self.coleta_confirmada_em is None:
                erros.append(
                    "Não é possível finalizar: confirme a coleta pela transportadora."
                )

            for item in itens:
                if item.deve_configurar:
                    if item.status_configuracao != StatusConfiguracao.CONFIGURADO:
                        erros.append(
                            "Não é possível finalizar: "
                            f"'{item.equipamento_nome} {item.tipo}' ainda não foi marcado como "
                            "CONFIGURADO."
                        )
                    if not item.ip:
                        erros.append(
                            "Não é possível finalizar: "
                            f"'{item.equipamento_nome} {item.tipo}' exige IP (configuração)."
                        )

                if item.tem_ativo:
                    if (
                        not (item.ativo or "").strip()
                        or not (item.numero_serie or "").strip()
                    ):
                        erros.append(
                            "Item rastreável "
                            f"'{item.equipamento_nome} {item.tipo}' "
                            "exige Ativo e Número de Série."
                        )
                else:
                    if not item.confirmado:
                        erros.append(
                            f"Item contável '{item.equipamento_nome} {item.tipo}' "
                            "precisa ser confirmado."
                        )

        # ==========================
        # RETORNO (Loja -> Matriz)
        # ==========================
        elif self.tipo == self.Tipo.RETORNO:
            for item in itens:
                if not item.status_retorno:
                    erros.append(
                        f"Defina o desfecho de retorno para '{item.equipamento_nome} {item.tipo}'."
                    )
                    continue

                if item.status_retorno == item.StatusRetorno.NAO_RETORNADO:
                    if not (item.motivo_nao_retorno or "").strip():
                        erros.append(
                            "Informe o motivo do não retorno para "
                            f"'{item.equipamento_nome} {item.tipo}'."
                        )
                    continue

                if item.status_retorno == item.StatusRetorno.RETORNADO:
                    if item.tem_ativo:
                        if (
                            not (item.ativo or "").strip()
                            or not (item.numero_serie or "").strip()
                        ):
                            erros.append(
                                "Item rastreável retornado "
                                f"'{item.equipamento_nome} {item.tipo}' "
                                "exige Ativo e Número de Série."
                            )

        else:
            erros.append(f"Tipo de chamado inválido: {self.tipo}")

        if erros:
            raise ValidationError(erros)

        self.registrar_finalizacao(usuario, origem="Chamado.finalizar")

    # -----------------------
    # transição de status (ADR-078)
    # -----------------------
    def definir_status(self, novo, *, usuario=None, origem: str = "") -> None:
        """
        Muda o status em memória e guarda o autor da transição.
        O próximo save() que gravar o status registra o ChamadoStatusLog.
        """
        self.status = novo
        self._transicao_usuario = usuario
        self._transicao_origem = origem

    def registrar_finalizacao(self, usuario=None, *, origem: str = "") -> None:
        """Ponto único de gravação da finalização: status, data e responsável."""
        self.definir_status(self.Status.FINALIZADO, usuario=usuario, origem=origem)
        self.finalizado_em = timezone.now()
        self.finalizado_por = usuario
        self.save(update_fields=["status", "finalizado_em", "finalizado_por"])

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        if "status" in field_names:
            instance._status_persistido = instance.status
        return instance

    # -----------------------
    # salvar / gerar protocolo
    # -----------------------
    def save(self, *args, **kwargs):  # type: ignore[override]
        """Salva e, se o status gravado mudou, registra a transição (ADR-078)."""
        update_fields = kwargs.get("update_fields")
        grava_status = update_fields is None or "status" in update_fields
        criando = self._state.adding
        anterior = getattr(self, "_status_persistido", None)

        with transaction.atomic():
            resultado = self._salvar_com_protocolo(*args, **kwargs)
            if grava_status and (criando or anterior is not None) and anterior != self.status:
                ChamadoStatusLog.objects.create(
                    chamado=self,
                    de_status="" if criando else anterior,
                    para_status=self.status,
                    usuario=getattr(self, "_transicao_usuario", None),
                    origem=getattr(self, "_transicao_origem", "") or "",
                )

        if grava_status:
            self._status_persistido = self.status
        self._transicao_usuario = None
        self._transicao_origem = ""
        return resultado

    def _salvar_com_protocolo(self, *args, **kwargs):
        if self.protocolo:
            return super().save(*args, **kwargs)
        # tentativa pequena de retry por segurança (embora select_for_update já resolva)
        for _ in range(3):
            self.protocolo = generate_code("CHA")
            try:
                with transaction.atomic():
                    return super().save(*args, **kwargs)
            except IntegrityError:
                self.protocolo = ""

        # se algo extremamente improvável acontecer, deixa o IntegrityError subir
        # (melhor falhar do que salvar sem protocolo)
        self.protocolo = generate_code("CHA")
        with transaction.atomic():
            return super().save(*args, **kwargs)


# ================
# item da instalação
# ================
class InstalacaoItem(models.Model):
    class StatusRetorno(models.TextChoices):
        RETORNADO = "RETORNADO", "Retornado"
        NAO_RETORNADO = "NAO_RETORNADO", "Não retornado"

    chamado = models.ForeignKey(Chamado, on_delete=models.CASCADE, related_name="itens")
    equipamento = models.ForeignKey(Equipamento, on_delete=models.PROTECT)

    # Snapshot do Equipamento no momento da criação do item (ADR-064).
    # Consumidores do Chamado leem estes campos, nunca o Equipamento atual via FK.
    equipamento_nome = models.CharField(
        max_length=120,
        blank=True,
        default="",
        help_text="Nome do equipamento no momento da criação do item (snapshot).",
    )
    equipamento_configuravel = models.BooleanField(
        default=False,
        help_text="Equipamento.configuravel no momento da criação do item (snapshot).",
    )
    snapshot_aproximado = models.BooleanField(
        default=False,
        help_text="True quando o snapshot foi preenchido retroativamente (sem garantia de valor original).",
    )

    tipo = models.CharField(max_length=80)
    quantidade = models.PositiveIntegerField()

    tem_ativo = models.BooleanField()
    confirmado = models.BooleanField(default=False)

    # compatibilidade com o kit (pode virar "sugere_configuracao" no futuro)
    requer_configuracao = models.BooleanField(
        default=False,
        help_text="(Compat) Informação vinda do kit. A obrigatoriedade é decidida no chamado.",
    )

    # decisão do chamado
    deve_configurar = models.BooleanField(
        default=False,
        help_text="Decisão do chamado: este item deve ser configurado?",
    )

    # Dados de rede (somente quando deve_configurar=True). Validados pelo gate de
    # rede na abertura (ADR-071); máscara, gateway e hostname ficam como texto e o
    # formato é conferido pelo motor de `redes`.
    ip = models.GenericIPAddressField(null=True, blank=True)
    numero_logico = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        help_text="Número do item na loja (ex.: PDV 3). Obrigatório para itens numerados.",
    )
    mascara = models.CharField(max_length=18, blank=True, default="")
    gateway = models.CharField(max_length=45, blank=True, default="")
    hostname = models.CharField(max_length=63, blank=True, default="")

    # Snapshot de TipoEquipamento.chave_item_rede (ADR-070/071): `tipo` é texto,
    # sem FK, então a chave é copiada na criação do item.
    chave_item_rede = models.CharField(
        max_length=40,
        blank=True,
        default="",
        help_text="Chave do item de rede no momento da criação do item (snapshot).",
    )
    # ADR-075: origem da configuração calculada (linha da regra e versão do arquivo de regras)
    regra_rede = models.CharField(max_length=40, blank=True, default="")
    versao_regras_rede = models.CharField(max_length=120, blank=True, default="")

    status_configuracao = models.CharField(
        max_length=20,
        choices=StatusConfiguracao.choices,
        default=StatusConfiguracao.AGUARDANDO,
        help_text="Estado atual do processo de configuração do item.",
    )
    # auditoria: item marcado como "configurado"
    configurado_em = models.DateTimeField(null=True, blank=True)

    configurado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="execucao_itens_configurados",
    )

    @property
    def configurado(self) -> bool:
        # ADR-077: o status é a fonte da verdade (configurado_em é a autoria)
        return self.status_configuracao == StatusConfiguracao.CONFIGURADO

    ativo = models.CharField(max_length=80, blank=True, default="")
    numero_serie = models.CharField(max_length=120, blank=True, default="")
    # ADR-076: MAC da interface de rede (itens com IP manual, monitorados via NAC).
    # Opcional; normalizado AA:BB:CC:DD:EE:FF; regras em chamados.services.mac_ativo.
    mac = models.CharField("MAC", max_length=17, blank=True, default="", db_index=True)

    status_retorno = models.CharField(
        max_length=20,
        choices=StatusRetorno.choices,
        null=True,
        blank=True,
        default=None,
        help_text="Obrigatório para itens em Chamado do tipo RETORNO.",
    )

    motivo_nao_retorno = models.CharField(
        max_length=255,
        blank=True,
        default="",
        help_text="Obrigatório quando status_retorno=NAO_RETORNADO.",
    )

    class Meta:
        verbose_name = "Item de Instalação"
        verbose_name_plural = "Itens de Instalação"

    def save(self, *args, **kwargs):  # type: ignore[override]
        # ADR-064: captura o snapshot apenas na criação e somente se não foi informado
        # (ex.: importação legada pode informar os valores de origem).
        if self._state.adding and not self.equipamento_nome:
            self.equipamento_nome = self.equipamento.nome
            self.equipamento_configuravel = self.equipamento.configuravel
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.equipamento_nome} {self.tipo} ({self.quantidade})"


class ItemConfiguracaoLog(models.Model):
    item = models.ForeignKey(
        InstalacaoItem,
        on_delete=models.CASCADE,
        related_name="logs_configuracao",
    )
    de_status = models.CharField(max_length=20, choices=StatusConfiguracao.choices)
    para_status = models.CharField(max_length=20, choices=StatusConfiguracao.choices)

    motivo = models.CharField(max_length=255, blank=True, default="")
    criado_em = models.DateTimeField(auto_now_add=True)

    criado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="logs_configuracao_criados",
    )

    class Meta:
        ordering = ["-criado_em", "-id"]

    def __str__(self) -> str:
        return f"{self.item_id}: {self.de_status} -> {self.para_status}"


# ==================
# evidências do chamado
# ==================
class EvidenciaChamado(models.Model):
    class Tipo(models.TextChoices):
        NF_SAIDA = "NF_SAIDA", "NF Saída"
        NF_RETORNO = "NF_RETORNO", "NF Retorno"
        CARTA_CONTEUDO = "CARTA_CONTEUDO", "Carta de Conteúdo"
        EXCECAO = "EXCECAO", "Exceção"
        OUTRO = "OUTRO", "Outro"

    chamado = models.ForeignKey(
        Chamado, on_delete=models.CASCADE, related_name="evidencias"
    )
    tipo = models.CharField(max_length=30, choices=Tipo.choices)
    arquivo = models.FileField(upload_to="execucao/evidencias/")
    descricao = models.CharField(max_length=255, blank=True, default="")
    criado_em = models.DateTimeField(auto_now_add=True)
    # ADR-078: quem anexou (RF-09 §4)
    criado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="evidencias_anexadas",
    )

    class Meta:
        ordering = ["-criado_em", "-id"]

    def __str__(self) -> str:
        return f"{self.get_tipo_display()} - {self.chamado.protocolo}"


# ================
# trilha de status (ADR-078)
# ================
class ChamadoStatusLog(models.Model):
    """
    Uma linha por transição de status do Chamado. Somente inserção.
    Gravado por Chamado.save() quando o status persistido muda.
    """

    chamado = models.ForeignKey(Chamado, on_delete=models.CASCADE, related_name="status_logs")
    de_status = models.CharField(max_length=20, blank=True, default="")
    para_status = models.CharField(max_length=20, choices=Chamado.Status.choices)
    ocorrido_em = models.DateTimeField(default=timezone.now, db_index=True)
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="chamado_status_logs",
    )
    origem = models.CharField(max_length=80, blank=True, default="")

    class Meta:
        ordering = ["ocorrido_em", "id"]
        indexes = [models.Index(fields=["chamado", "ocorrido_em"])]
        verbose_name = "Transição de status do Chamado"
        verbose_name_plural = "Transições de status do Chamado"

    def __str__(self) -> str:
        return f"{self.chamado_id}: {self.de_status or '—'} → {self.para_status}"

    @property
    def de_status_label(self) -> str:
        return Chamado.Status(self.de_status).label if self.de_status else ""

    def save(self, *args, **kwargs):  # type: ignore[override]
        if self.pk is not None:
            raise ValidationError("Transição de status é imutável.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):  # type: ignore[override]
        raise ValidationError("Transição de status não pode ser removida.")
