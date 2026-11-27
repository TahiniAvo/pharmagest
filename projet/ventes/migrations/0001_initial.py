                                                

import django.core.validators
import django.db.models.deletion
from decimal import Decimal
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ('clients', '0001_initial'),
        ('medicaments', '0001_initial'),
        ('stock', '0001_initial'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='LigneVente',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('quantite', models.PositiveIntegerField(validators=[django.core.validators.MinValueValidator(1)], verbose_name='Quantité')),
                ('prix_unitaire', models.DecimalField(decimal_places=2, max_digits=10, verbose_name='Prix unitaire appliqué')),
                ('lot', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='lignes_vente', to='stock.lotstock')),
                ('medicament', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='lignes_vente', to='medicaments.medicament')),
            ],
            options={
                'verbose_name': 'ligne de vente',
                'verbose_name_plural': 'lignes de vente',
            },
        ),
        migrations.CreateModel(
            name='RetourVente',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('numero', models.CharField(blank=True, editable=False, max_length=30, null=True, unique=True, verbose_name='Numéro')),
                ('type_retour', models.CharField(choices=[('retour', 'Retour'), ('annulation', 'Annulation')], default='retour', max_length=20, verbose_name='Type')),
                ('date_retour', models.DateTimeField(auto_now_add=True, verbose_name='Date du retour')),
                ('motif', models.TextField(verbose_name='Motif')),
                ('montant_total', models.DecimalField(decimal_places=2, default=Decimal('0'), max_digits=12, verbose_name='Valeur des articles retournés')),
                ('mode_remboursement', models.CharField(choices=[('aucun', 'Aucun remboursement'), ('especes', 'Espèces'), ('mobile_money', 'Mobile money'), ('autre', 'Autre moyen')], default='aucun', max_length=20, verbose_name='Mode de remboursement')),
                ('montant_rembourse', models.DecimalField(decimal_places=2, default=Decimal('0'), max_digits=12, verbose_name='Montant remboursé')),
                ('utilisateur', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='retours_ventes', to=settings.AUTH_USER_MODEL, verbose_name='Responsable')),
            ],
            options={
                'verbose_name': 'retour de vente',
                'verbose_name_plural': 'retours de vente',
                'ordering': ['-date_retour'],
            },
        ),
        migrations.CreateModel(
            name='LigneRetour',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('quantite', models.PositiveIntegerField(validators=[django.core.validators.MinValueValidator(1)], verbose_name='Quantité retournée')),
                ('prix_unitaire', models.DecimalField(decimal_places=2, max_digits=10, verbose_name='Prix unitaire')),
                ('remis_en_stock', models.BooleanField(default=False, verbose_name='Remis en stock')),
                ('ligne_vente', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='lignes_retour', to='ventes.lignevente')),
                ('retour', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='lignes', to='ventes.retourvente')),
            ],
            options={
                'verbose_name': 'ligne de retour',
                'verbose_name_plural': 'lignes de retour',
            },
        ),
        migrations.CreateModel(
            name='Vente',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('numero', models.CharField(blank=True, editable=False, max_length=30, null=True, unique=True, verbose_name='Numéro')),
                ('date_vente', models.DateTimeField(auto_now_add=True, verbose_name='Date de la vente')),
                ('statut', models.CharField(choices=[('validee', 'Validée'), ('partiellement_retournee', 'Partiellement retournée'), ('retournee', 'Retournée / annulée')], default='validee', max_length=30, verbose_name='Statut')),
                ('total', models.DecimalField(decimal_places=2, default=Decimal('0'), max_digits=12, verbose_name='Total')),
                ('cle_unicite', models.UUIDField(editable=False, unique=True, verbose_name='Clé anti-doublon')),
                ('client', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='ventes', to='clients.client', verbose_name='Client')),
                ('utilisateur', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='ventes', to=settings.AUTH_USER_MODEL, verbose_name='Vendeur')),
            ],
            options={
                'verbose_name': 'vente',
                'verbose_name_plural': 'ventes',
                'ordering': ['-date_vente'],
            },
        ),
        migrations.AddField(
            model_name='retourvente',
            name='vente',
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='retours', to='ventes.vente'),
        ),
        migrations.CreateModel(
            name='Paiement',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('mode', models.CharField(choices=[('especes', 'Espèces'), ('mobile_money', 'Mobile money'), ('carte', 'Carte bancaire'), ('autre', 'Autre moyen autorisé (chèque, virement...)')], max_length=20, verbose_name='Mode de paiement')),
                ('montant', models.DecimalField(decimal_places=2, max_digits=12, verbose_name='Montant')),
                ('statut', models.CharField(choices=[('en_attente', 'En attente de vérification'), ('confirme', 'Confirmé'), ('echoue', 'Échoué / refusé')], default='en_attente', max_length=20, verbose_name='Statut')),
                ('reference_transaction', models.CharField(blank=True, max_length=100, verbose_name='Référence de transaction')),
                ('date_paiement', models.DateTimeField(auto_now_add=True, verbose_name="Date d'enregistrement")),
                ('date_confirmation', models.DateTimeField(blank=True, null=True, verbose_name='Date de confirmation')),
                ('confirme_par', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='paiements_confirmes', to=settings.AUTH_USER_MODEL, verbose_name='Confirmé par')),
                ('utilisateur', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='paiements_enregistres', to=settings.AUTH_USER_MODEL, verbose_name='Enregistré par')),
                ('vente', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='paiements', to='ventes.vente')),
            ],
            options={
                'verbose_name': 'paiement',
                'verbose_name_plural': 'paiements',
                'ordering': ['date_paiement'],
            },
        ),
        migrations.AddField(
            model_name='lignevente',
            name='vente',
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='lignes', to='ventes.vente'),
        ),
    ]
