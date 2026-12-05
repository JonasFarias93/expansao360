from django.db import migrations


def refinar(apps, schema_editor):
    from historico.services.snapshot_equipamento import refinar_nome_snapshot_equipamento

    refinar_nome_snapshot_equipamento(
        apps.get_model("chamados", "InstalacaoItem"),
        apps.get_model("historico", "HistoricoExecucao"),
    )


class Migration(migrations.Migration):
    """ADR-064 — refina o nome retroativo do snapshot a partir de HistoricoExecucao.itens_snapshot."""

    dependencies = [
        ("historico", "0001_initial"),
        ("chamados", "0004_add_snapshot_equipamento_instalacaoitem"),
    ]

    operations = [
        migrations.RunPython(refinar, migrations.RunPython.noop),
    ]
