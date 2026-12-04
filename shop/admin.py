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
        # Запоминаем прежний статус для обработки отмены
        obj._previous_status = old_status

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


    def save_related(self, request, form, formsets, change):
        previous_status = getattr(
            form.instance,
            '_previous_status',
            None
        )

        should_return_stock = (
            change
            and previous_status != 'CANCELLED'
            and form.instance.status == 'CANCELLED'
        )

        items_to_return = None

        with transaction.atomic():

            # Сначала запоминаем исходные позиции заказа
            if should_return_stock:
                order = Order.objects.select_for_update().get(
                    pk=form.instance.pk
                )

                if not order.stock_returned:
                    items_to_return = list(
                        OrderItem.objects.filter(
                            order=order
                        ).values_list('product_id', 'quantity')
                    )

            # Сохраняем связанные позиции заказа
            super().save_related(
                request, form, formsets, change
            )

            # Если возврат не требуется, завершаем обработку
            if items_to_return is None:
                return

            # Повторно проверяем отметку возврата
            order = Order.objects.select_for_update().get(
                pk=form.instance.pk
            )

            if order.stock_returned:
                return

            # Получаем идентификаторы товаров
            product_ids = sorted({
                product_id
                for product_id, quantity in items_to_return
            })

            # Блокируем товары на складе
            products = Product.objects.select_for_update().filter(
                id__in=product_ids
            ).order_by('id')

            products_by_id = {
                product.id: product
                for product in products
            }

            # Проверяем наличие всех товаров
            missing_ids = set(product_ids) - set(products_by_id)

            if missing_ids:
                raise ValueError(
                    f'Не найдены товары для возврата: {sorted(missing_ids)}'
                )

            # Возвращаем первоначальное количество товаров
            for product_id, quantity in items_to_return:
                product = products_by_id[product_id]
                product.stock += quantity

            # Сохраняем остатки
            for product in products_by_id.values():
                product.save(update_fields=['stock'])

            # Фиксируем завершённый возврат
            order.stock_returned = True
            order.save(update_fields=['stock_returned'])

            form.instance.stock_returned = True




admin.site.register(OrderItem)
