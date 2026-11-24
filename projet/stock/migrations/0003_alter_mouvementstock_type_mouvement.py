                                                

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('stock', '0002_initial'),
    ]

    operations = [
        migrations.AlterField(
            model_name='mouvementstock',
            name='type_mouvement',
            field=models.CharField(choices=[('entree_achat', "Réception d'achat"), ('sortie_vente', 'Vente'), ('retour_vente', 'Retour client'), ('correction', "Correction d'inventaire"), ('perte', 'Perte ou destruction')], max_length=20, verbose_name='type'),
        ),
    ]
