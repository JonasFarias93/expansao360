from django.db import migrations, models


def preencher(apps, schema_editor):
    from chamados.services.snapshot_equipamento import preencher_snapshot_equipamento

    preencher_snapshot_equipamento(apps.get_model("chamados", "InstalacaoItem"))


class Migration(migrations.Migration):
    """ADR-064 — snapshot do Equipamento no InstalacaoItem + preenchimento retroativo."""

    dependencies = [
        ("cadastro", "0001_initial"),
        ("chamados", "0003_add_is_avulso_optional_projeto_kit"),
    ]

    operations = [
        migrations.AddField(
            model_name="instalacaoitem",
            name="equipamento_nome",
            field=models.CharField(
                blank=True,
                default="",
                help_text="Nome do equipamento no momento da criação do item (snapshot).",
                max_length=120,
            ),
        ),
        migrations.AddField(
            model_name="instalacaoitem",
            name="equipamento_configuravel",
            field=models.BooleanField(
                default=False,
                help_text="Equipamento.configuravel no momento da criação do item (snapshot).",
            ),
        ),
        migrations.AddField(
            model_name="instalacaoitem",
            name="snapshot_aproximado",
            field=models.BooleanField(
                default=False,
                help_text="True quando o snapshot foi preenchido retroativamente (sem garantia de valor original).",
            ),
        ),
        migrations.RunPython(preencher, migrations.RunPython.noop),
    ]
