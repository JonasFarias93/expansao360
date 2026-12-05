"""
ADR-074 — `Loja.perfil_rede` (ADR-069) vira `Loja.segmentacao`.

Converte os valores sem perder classificação:
  ""           → PADRAO          (não definido)
  LEGACY_FLAT  → NAO_SEGMENTADO
  SEGMENTADO   → SEGMENTADO
Reversível pelo mapeamento inverso.
"""

from django.db import migrations, models

SEGMENTACAO_POR_PERFIL = {"": "PADRAO", "LEGACY_FLAT": "NAO_SEGMENTADO", "SEGMENTADO": "SEGMENTADO"}
PERFIL_POR_SEGMENTACAO = {v: k for k, v in SEGMENTACAO_POR_PERFIL.items()}


def _converter(apps, mapa):
    Loja = apps.get_model("cadastro", "Loja")
    for antigo, novo in mapa.items():
        Loja.objects.filter(segmentacao=antigo).update(segmentacao=novo)


def para_segmentacao(apps, schema_editor):
    _converter(apps, SEGMENTACAO_POR_PERFIL)


def para_perfil_rede(apps, schema_editor):
    _converter(apps, PERFIL_POR_SEGMENTACAO)


class Migration(migrations.Migration):
    dependencies = [
        ("cadastro", "0004_add_planejamento_projeto"),
    ]

    operations = [
        migrations.RenameField(model_name="loja", old_name="perfil_rede", new_name="segmentacao"),
        # sem choices durante a conversão (aceita valores antigos e novos)
        migrations.AlterField(
            model_name="loja",
            name="segmentacao",
            field=models.CharField(blank=True, default="", max_length=20),
        ),
        migrations.RunPython(para_segmentacao, para_perfil_rede),
        migrations.AlterField(
            model_name="loja",
            name="segmentacao",
            field=models.CharField(
                "Segmentação da loja",
                choices=[("PADRAO", "Padrão"), ("SEGMENTADO", "Segmentada"), ("NAO_SEGMENTADO", "Não segmentada")],
                default="PADRAO",
                help_text="Selecione a situação atual da loja.",
                max_length=20,
            ),
        ),
    ]
