                                                

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ('medicaments', '0001_initial'),
    ]

    operations = [
        migrations.CreateModel(
            name='LotStock',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('numero_lot', models.CharField(max_length=50, verbose_name='numéro de lot')),
                ('date_peremption', models.DateField(verbose_name='date de péremption')),
                ('quantite_recue', models.PositiveIntegerField(default=0, verbose_name='quantité reçue')),
                ('quantite_restante', models.PositiveIntegerField(default=0, verbose_name='quantité restante')),
                ('bloque', models.BooleanField(default=False, verbose_name='bloqué')),
                ('motif_blocage', models.CharField(blank=True, max_length=255, verbose_name='motif du blocage')),
                ('date_creation', models.DateTimeField(auto_now_add=True, verbose_name='date de création')),
                ('medicament', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='lots', to='medicaments.medicament', verbose_name='médicament')),
            ],
            options={
                'verbose_name': 'lot de stock',
                'verbose_name_plural': 'lots de stock',
                'ordering': ['date_peremption', 'id'],
                'permissions': [('bloquer_lot', 'Peut bloquer ou débloquer un lot')],
            },
        ),
        migrations.CreateModel(
            name='MouvementStock',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('type_mouvement', models.CharField(choices=[('reception', "Réception d'achat"), ('vente', 'Vente'), ('retour', 'Retour client'), ('correction', "Correction d'inventaire"), ('perte', 'Perte ou destruction')], max_length=20, verbose_name='type')),
                ('quantite', models.IntegerField(verbose_name='quantité (signée)')),
                ('quantite_lot_apres', models.PositiveIntegerField(verbose_name='quantité du lot après le mouvement')),
                ('reference', models.CharField(blank=True, help_text='Numéro du document source, par exemple VEN-2026-000012.', max_length=30, verbose_name='référence du document')),
                ('motif', models.CharField(blank=True, max_length=255, verbose_name='motif')),
                ('date_mouvement', models.DateTimeField(auto_now_add=True, verbose_name='date')),
                ('lot', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='mouvements', to='stock.lotstock', verbose_name='lot')),
            ],
            options={
                'verbose_name': 'mouvement de stock',
                'verbose_name_plural': 'mouvements de stock',
                'ordering': ['-date_mouvement', '-id'],
                'permissions': [('corriger_stock', 'Peut corriger le stock (inventaire)')],
            },
        ),
    ]
