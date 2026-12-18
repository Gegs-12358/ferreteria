from django.db import migrations, models


class Migration(migrations.Migration):
    """La transacción deja de ser solo de Stripe: guarda el proveedor, su referencia y el pedido."""

    dependencies = [('pagos_app', '0001_initial')]

    operations = [
        migrations.RenameField('transaccionpago', 'stripe_payment_intent', 'referencia'),
        migrations.AddField('transaccionpago', 'proveedor', models.CharField(
            choices=[('stripe', 'Stripe'), ('webpay', 'Webpay')], default='stripe', max_length=10)),
        migrations.AddField('transaccionpago', 'pedido_id', models.PositiveIntegerField(blank=True, null=True)),
    ]
