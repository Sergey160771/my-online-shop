
from django.db import migrations, models


def mark_old_cancelled_orders(apps, schema_editor):
    """
    Старые отменённые заказы не должны возвращать товары повторно.
    Складские остатки при миграции не изменяем.
    """
    Order = apps.get_model('shop', 'Order')

    Order.objects.filter(
        status='CANCELLED'
    ).update(
        stock_returned=True
    )


class Migration(migrations.Migration):

    dependencies = [
        ('shop', '0007_alter_order_status'),
    ]

    operations = [
        migrations.AddField(
            model_name='order',
            name='stock_returned',
            field=models.BooleanField(
                default=False,
                editable=False,
                verbose_name='Товары возвращены на склад'
            ),
        ),

        migrations.RunPython(
            mark_old_cancelled_orders,
            migrations.RunPython.noop
        ),
    ]
