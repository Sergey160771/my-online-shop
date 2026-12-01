
from django.contrib import admin
from .models import Category, Product, Order, OrderItem
from django.core.mail import send_mail
from django.db import transaction


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug', 'parent')
    search_fields = ('name',)


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):

    list_display = (
        'name',
        'category',
        'price',
        'stock',
        'available',
        'created_at',
    )

    list_editable = ('stock', 'available')

    list_filter = ('available', 'category')
    search_fields = ('name', 'description')


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0



@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'first_name',
        'last_name',
        'status',
        'total_price',
        'created_at',
    )

    # Статус изменяется на странице редактирования заказа
    list_filter = ('status', 'created_at')
    search_fields = ('first_name', 'last_name', 'email')
    inlines = (OrderItemInline,)

    def save_model(self, request, obj, form, change):
        old_status = None

        # Получаем предыдущий статус заказа
        if change:
            old_status = Order.objects.filter(
                pk=obj.pk
            ).values_list('status', flat=True).first()

        super().save_model(request, obj, form, change)

        # Если статус не изменился, письмо не отправляем
        if old_status is None or old_status == obj.status:
            return

        # Используем актуальный Email покупателя
        recipient_email = (
            obj.user.email
            if obj.user_id and obj.user.email
            else obj.email
        )

        if not recipient_email:
            return

        old_status_display = dict(
            Order.STATUS_CHOICES
        ).get(old_status, old_status)

        new_status_display = obj.get_status_display()

        subject = f'Изменение статуса заказа № {obj.id}'

        message = (
            f'Здравствуйте, {obj.first_name}!\n\n'
            f'Статус вашего заказа № {obj.id} изменён.\n\n'
            f'Предыдущий статус: {old_status_display}\n'
            f'Новый статус: {new_status_display}\n\n'
            f'Спасибо, что воспользовались нашим магазином!'
        )

        # Отправляем письмо после успешного сохранения заказа
        transaction.on_commit(
            lambda: send_mail(
                subject=subject,
                message=message,
                from_email=None,
                recipient_list=[recipient_email],
                fail_silently=False,
            ),
            robust=True,
        )


admin.site.register(OrderItem)
