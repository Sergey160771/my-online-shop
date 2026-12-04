from django.shortcuts import render, get_object_or_404
from .models import Category, Product, Order, OrderItem
from django.http import HttpResponse
from django.shortcuts import redirect
from .forms.register import RegisterForm
from .forms.order import OrderCreateForm
from decimal import Decimal, InvalidOperation
from django.core.paginator import Paginator
from django.db import transaction
from django.core.mail import send_mail
from .forms.profile import (ProfileUpdateForm, EmailChangeRequestForm,)
from urllib.parse import urlencode
from django.core import signing
from django.urls import reverse
from django.contrib.auth import get_user_model
from django.http import HttpResponseForbidden


def product_list(request):
    """Главная страница: товары с поиском, фильтром и пагинацией."""

    query = request.GET.get('q', '').strip()
    min_price = request.GET.get('min_price', '').strip()
    max_price = request.GET.get('max_price', '').strip()

    products = Product.objects.all().order_by('-created_at')

    # Поиск по названию
    if query:
        products = products.filter(name__icontains=query)

    # Фильтр по минимальной цене
    if min_price:
        try:
            products = products.filter(price__gte=Decimal(min_price))
        except InvalidOperation:
            min_price = ''

    # Фильтр по максимальной цене
    if max_price:
        try:
            products = products.filter(price__lte=Decimal(max_price))
        except InvalidOperation:
            max_price = ''

    # Сортировка
    sort_by = request.GET.get('sort') or 'date_desc'

    if sort_by == 'date_desc':
        products = products.order_by('-created_at')
    elif sort_by == 'price_asc':
        products = products.order_by('price')
    elif sort_by == 'price_desc':
        products = products.order_by('-price')

    # Пагинация: 8 товаров на странице
    paginator = Paginator(products, 8)
    page_obj = paginator.get_page(request.GET.get('page'))

    # Сохраняем параметры поиска и фильтрации
    query_params = request.GET.copy()
    query_params.pop('page', None)

    context = {
        'products': page_obj.object_list,
        'page_obj': page_obj,
        'query_params': query_params.urlencode(),
        'page_title': 'Главная',
        'search_query': query,
        'min_price': min_price,
        'max_price': max_price,
        'sort_by': sort_by,
    }

    return render(request, 'shop/product/list.html', context)


def product_detail(request, slug):
    """
    Страница конкретного товара.
    """
    # get_object_or_404 — если товара с таким адресом нет, сервер выдаст красивую страницу 404
    product = get_object_or_404(Product, slug=slug)
    context = {
        'product': product,
        'page_title': product.name
    }
    return render(request, 'shop/product/detail.html', context)


def category_list(request):
    """
    Страница со списком всех категорий (карта сайта).
    """
    categories = Category.objects.all()
    context = {
        'categories': categories,
        'page_title': 'Категории'
    }
    return render(request, 'shop/category/list.html', context)


def category_detail(request, slug):
    """
    Страница конкретной категории со списком её товаров.
    """
    category = get_object_or_404(Category, slug=slug)
    # Достаем товары именно этой категории через связь related_name
    products = category.products.filter(available=True).order_by('-created_at')
    context = {
        'category': category,
        'products': products,
        'page_title': category.name
    }
    return render(request, 'shop/category/detail.html', context)


def add_to_cart(request):
    """Добавляет выбранное количество товара в корзину с проверкой остатков."""

    if request.method == "POST":
        product_id = request.POST.get('product_id')

        # Проверяем указанное количество
        try:
            quantity = int(request.POST.get('quantity', 1))

            if quantity < 1:
                return HttpResponse(
                    "Количество должно быть не меньше 1.",
                    status=400
                )

        except (TypeError, ValueError):
            return HttpResponse(
                "Укажите корректное количество товара.",
                status=400
            )

        try:
            product = Product.objects.get(
                id=product_id,
                available=True
            )

            cart = request.session.get('cart', {})
            item_key = str(product.id)

            # Узнаём, сколько товара уже находится в корзине
            current_quantity = int(
                cart.get(item_key, {}).get('quantity', 0)
            )

            # Проверяем остаток на складе
            available_to_add = product.stock - current_quantity

            if quantity > available_to_add:
                return HttpResponse(
                    f"Недостаточно товара на складе. "
                    f"Можно добавить не более {max(available_to_add, 0)} шт."
                )

            # Добавляем товар в корзину
            if item_key in cart:
                cart[item_key]['quantity'] += quantity
            else:
                cart[item_key] = {
                    "id": product.id,
                    "name": product.name,
                    "price": float(product.price),
                    "quantity": quantity
                }

            request.session['cart'] = cart

            # Считаем общее количество товаров
            count = sum(
                item['quantity'] for item in cart.values()
            )

            return HttpResponse(
                f"<span>Добавлено в корзину! Товаров: {count}</span>"
            )

        except (Product.DoesNotExist, ValueError, TypeError):
            return HttpResponse(
                "Товар не найден или отсутствует в наличии.",
                status=404
            )

    return HttpResponse(status=400)


def cart_detail(request):
    """Показывает содержимое корзины."""

    cart = request.session.get('cart', {})

    # Создаём копии товаров, не изменяя данные сессии
    cart_items = [
        dict(item) for item in cart.values()
    ]

    # Рассчитываем стоимость каждого товара
    for item in cart_items:
        item['item_total'] = (
                Decimal(str(item['price'])) * int(item['quantity'])
        )

    # Рассчитываем общую сумму корзины
    total_price = sum(
        (item['item_total'] for item in cart_items),
        Decimal('0.00')
    )

    context = {
        'cart_items': cart_items,
        'total_price': total_price,
        'cart_message': request.session.pop('cart_message', ''),
    }

    return render(request, 'shop/cart/detail.html', context)


def update_cart_quantity(request, product_id):
    """Изменяет количество товара с проверкой остатков."""

    if request.method == 'POST':
        cart = request.session.get('cart', {})
        item_key = str(product_id)
        action = request.POST.get('action')

        if item_key in cart:

            if action == 'increase':
                try:
                    product = Product.objects.get(
                        id=product_id,
                        available=True
                    )

                    current_quantity = cart[item_key]['quantity']

                    if current_quantity < product.stock:
                        cart[item_key]['quantity'] += 1
                        request.session.pop('cart_message', None)
                    else:
                        request.session['cart_message'] = (
                            f"На складе доступно не более "
                            f"{product.stock} шт. "
                            f"Вы уже добавили {current_quantity} шт."
                        )

                except Product.DoesNotExist:
                    request.session['cart_message'] = (
                        "Товар больше недоступен."
                    )

            elif action == 'decrease':
                if cart[item_key]['quantity'] > 1:
                    cart[item_key]['quantity'] -= 1
                else:
                    del cart[item_key]

                request.session.pop('cart_message', None)

        request.session['cart'] = cart

    return redirect('shop:cart_detail')


def register(request):
    if request.method == 'POST':
        form = RegisterForm(request.POST)

        if form.is_valid():
            form.save()
            return redirect('login')
    else:
        form = RegisterForm()

    return render(request, 'registration/register.html', {
        'form': form
    })





def profile(request):
    if not request.user.is_authenticated:
        return redirect('login')

    profile_form = ProfileUpdateForm(instance=request.user)
    email_form = EmailChangeRequestForm(user=request.user)

    if request.method == 'POST':

        # Сохранение имени и фамилии
        if 'save_profile' in request.POST:
            profile_form = ProfileUpdateForm(
                request.POST,
                instance=request.user
            )

            if profile_form.is_valid():
                profile_form.save()

                request.session['profile_message'] = (
                    'Личные данные успешно обновлены.'
                )

                return redirect('shop:profile')

        # Запрос на изменение Email
        elif 'request_email_change' in request.POST:
            email_form = EmailChangeRequestForm(
                request.POST,
                user=request.user
            )

            if email_form.is_valid():
                new_email = email_form.cleaned_data['email']

                token = signing.dumps(
                    {
                        'user_id': request.user.id,
                        'old_email': request.user.email,
                        'new_email': new_email,
                    },
                    salt='shop.email-change'
                )

                confirm_url = request.build_absolute_uri(
                    f"{reverse('shop:confirm_email_change')}?"
                    f"{urlencode({'token': token})}"
                )

                send_mail(
                    subject='Подтверждение нового Email',
                    message=(
                        'Здравствуйте!\n\n'
                        'Вы запросили изменение адреса электронной почты '
                        'в нашем интернет-магазине.\n\n'
                        'Для подтверждения нового адреса перейдите по ссылке:\n'
                        f'{confirm_url}\n\n'
                        'Ссылка действительна в течение одного часа.\n'
                        'Если вы не запрашивали изменение Email, '
                        'просто проигнорируйте это письмо.'
                    ),
                    from_email=None,
                    recipient_list=[new_email],
                    fail_silently=False,
                )

                request.session['profile_message'] = (
                    f'Ссылка подтверждения отправлена на {new_email}.'
                )

                return redirect('shop:profile')

    orders = list(
        Order.objects.filter(
            user=request.user
        ).prefetch_related('items__product')
    )

    cancellable_order_ids = [
        order.id
        for order in orders
        if order.status == 'NEW'
    ]

    context = {
        'profile_user': request.user,
        'orders': orders,
        'cancellable_order_ids': cancellable_order_ids,
        'profile_message': request.session.pop(
            'profile_message', ''
        ),
        'profile_form': profile_form,
        'email_form': email_form,
    }

    return render(request, 'shop/profile.html', context)




def confirm_email_change(request):
    if request.method not in ('GET', 'POST'):
        from django.http import HttpResponseNotAllowed
        return HttpResponseNotAllowed(['GET', 'POST'])

    token = (
        request.POST.get('token', '')
        if request.method == 'POST'
        else request.GET.get('token', '')
    )

    try:
        data = signing.loads(
            token,
            salt='shop.email-change',
            max_age=3600
        )

        user_id = data['user_id']
        old_email = data['old_email']
        new_email = data['new_email']

    except (signing.BadSignature, KeyError, TypeError, ValueError):
        request.session['profile_message'] = (
            'Ссылка подтверждения недействительна или устарела.'
        )
        return redirect(
            'shop:profile' if request.user.is_authenticated else 'login'
        )

    User = get_user_model()

    user = User.objects.filter(
        pk=user_id,
        email=old_email
    ).first()

    if user is None:
        request.session['profile_message'] = (
            'Профиль изменился или ссылка уже использована.'
        )
        return redirect(
            'shop:profile' if request.user.is_authenticated else 'login'
        )

    if (
        request.user.is_authenticated
        and request.user.pk != user.pk
    ):
        return HttpResponseForbidden(
            'Эта ссылка предназначена для другого аккаунта.'
        )

    if User.objects.filter(
        email__iexact=new_email
    ).exclude(pk=user.pk).exists():

        request.session['profile_message'] = (
            'Этот Email уже используется другим пользователем.'
        )
        return redirect(
            'shop:profile' if request.user.is_authenticated else 'login'
        )

    # При GET только показываем страницу подтверждения.
    # Изменение Email выполняется исключительно через POST.
    if request.method == 'GET':
        return render(
            request,
            'shop/email/confirm.html',
            {
                'new_email': new_email,
                'token': token,
            }
        )

    # Сохраняем новый Email только после нажатия кнопки.
    user.email = new_email
    user.save(update_fields=['email'])

    request.session['profile_message'] = (
        'Адрес электронной почты успешно изменён!'
    )

    return redirect(
        'shop:profile' if request.user.is_authenticated else 'login'
    )



def order_create(request):
    """Оформляет заказ и списывает товары со склада."""

    cart = request.session.get('cart', {})

    if not cart:
        return redirect('shop:cart_detail')

    if request.method == 'POST':
        form = OrderCreateForm(request.POST)

        if form.is_valid():

            # Получаем товары и количество из корзины
            cart_lines = [
                (int(item['id']), int(item['quantity']))
                for item in cart.values()
            ]

            problems = []

            # Атомарная операция: проверка и списание остатков
            with transaction.atomic():

                product_ids = sorted({
                    product_id for product_id, quantity in cart_lines
                })

                products = Product.objects.select_for_update().filter(
                    id__in=product_ids
                ).order_by('id')

                products_by_id = {
                    product.id: product for product in products
                }

                # Проверяем наличие каждого товара
                for product_id, quantity in cart_lines:

                    product = products_by_id.get(product_id)

                    if product is None:
                        problems.append(
                            f"Товар с номером {product_id} больше не существует."
                        )

                    elif not product.available:
                        problems.append(
                            f"Товар «{product.name}» больше недоступен."
                        )

                    elif quantity > product.stock:
                        problems.append(
                            f"Товар «{product.name}»: "
                            f"в наличии {product.stock} шт., "
                            f"в корзине {quantity} шт."
                        )

                    elif quantity < 1:
                        problems.append(
                            f"Некорректное количество товара «{product.name}»."
                        )

                # Создаём заказ только при достаточном количестве товаров
                if not problems:

                    order = form.save(commit=False)

                    order.user = (
                        request.user
                        if request.user.is_authenticated
                        else None
                    )

                    # Для авторизованного покупателя используем
                    # актуальный Email из личного кабинета
                    if request.user.is_authenticated and request.user.email:
                        order.email = request.user.email

                    # Для авторизованного покупателя используем
                    # актуальный Email из личного кабинета
                    if request.user.is_authenticated and request.user.email:
                        order.email = request.user.email

                    order.total_price = sum(
                        (
                            products_by_id[product_id].price * quantity
                            for product_id, quantity in cart_lines
                        ),
                        Decimal('0.00')
                    )

                    order.save()

                    # Создаём позиции заказа и списываем остатки
                    for product_id, quantity in cart_lines:
                        product = products_by_id[product_id]

                        OrderItem.objects.create(
                            order=order,
                            product=product,
                            quantity=quantity,
                            price=product.price
                        )

                        product.stock -= quantity
                        product.save(update_fields=['stock'])

            # Если обнаружена нехватка товаров
            if problems:
                request.session['cart_message'] = (
                        "Заказ не оформлен! "
                        + " ".join(problems)
                        + " Измените количество в корзине и повторите попытку."
                )

                return redirect('shop:cart_detail')
            # Формируем список товаров в заказе
            items_text = "\n".join(
                f"{item.product.name} — "
                f"{item.quantity} шт. × "
                f"{item.price:.2f} ₽ = "
                f"{item.cost:.2f} ₽"
                for item in order.items.select_related('product')
            )

            # Отправляем письмо покупателю
            send_mail(
                subject=f"Ваш заказ № {order.id} оформлен",
                message=(
                    f"Здравствуйте, {order.first_name}!\n\n"
                    f"Ваш заказ № {order.id} успешно оформлен.\n\n"
                    f"Состав заказа:\n"
                    f"{items_text}\n\n"
                    f"Итоговая сумма: {order.total_price:.2f} ₽\n\n"
                    f"Спасибо за покупку!"
                ),
                from_email=None,
                recipient_list=[order.email],
            )
            # Очищаем корзину после успешного оформления
            request.session['cart'] = {}

            # Запоминаем последний заказ для гостевого покупателя
            request.session['last_order_id'] = order.id

            # Переходим на страницу подтверждения заказа
            return redirect(
                'shop:order_success',
                order_id=order.id
            )

    else:
        form = OrderCreateForm()

    return render(
        request,
        'shop/order/create.html',
        {'form': form}
    )


def order_success(request, order_id):
    """Показывает страницу успешно оформленного заказа."""

    try:
        order = Order.objects.prefetch_related(
            'items__product'
        ).get(id=order_id)

    except Order.DoesNotExist:
        return redirect('shop:product_list')

    # Проверяем, что заказ принадлежит текущему покупателю
    if order.user_id is not None:
        if not request.user.is_authenticated:
            return redirect('shop:product_list')

        if order.user_id != request.user.id:
            return redirect('shop:product_list')

    else:
        # Для гостевого заказа проверяем сессию
        if request.session.get('last_order_id') != order.id:
            return redirect('shop:product_list')

    context = {
        'order': order,
        'order_items': order.items.all(),
    }

    return render(
        request,
        'shop/order/success.html',
        context
    )


def cancel_order(request, order_id):
    """Отменяет новый заказ и возвращает товары на склад."""

    if not request.user.is_authenticated:
        return redirect('login')

    if request.method != 'POST':
        return redirect('shop:profile')

    with transaction.atomic():

        # Находим заказ текущего пользователя и блокируем его
        order = Order.objects.select_for_update().filter(
            id=order_id,
            user=request.user
        ).first()

        if order is None:
            return redirect('shop:profile')

        # Отменять можно только новые заказы
        if order.status != 'NEW':
            return redirect('shop:profile')

        # Получаем позиции заказа
        order_items = list(order.items.all())

        # Блокируем товары на складе
        product_ids = sorted({
            item.product_id for item in order_items
        })

        products = Product.objects.select_for_update().filter(
            id__in=product_ids
        ).order_by('id')

        products_by_id = {
            product.id: product for product in products
        }

        # Возвращаем товары на склад
        for item in order_items:
            product = products_by_id[item.product_id]
            product.stock += item.quantity
            product.save(update_fields=['stock'])


        # Меняем статус заказа и отмечаем возврат товаров
        order.status = 'CANCELLED'
        order.stock_returned = True

        order.save(
            update_fields=['status', 'stock_returned']
        )

    # Используем актуальный Email из профиля покупателя
    # Если он не указан, используем Email из заказа
    recipient_email = request.user.email or order.email

        # Отправляем письмо об отмене заказа
    send_mail(
        subject=f'Заказ № {order.id} отменён',
        message=(
            f'Здравствуйте, {order.first_name}!\n\n'
            f'Ваш заказ № {order.id} отменён.\n'
            f'Сумма заказа: {order.total_price:.2f} ₽.\n\n'
            f'Товары возвращены на склад.\n\n'
            f'Спасибо, что воспользовались нашим магазином!'
        ),
        from_email=None,
        recipient_list=[recipient_email],
    )

    # Показываем сообщение в личном кабинете
    request.session['profile_message'] = (
        f'Заказ № {order.id} успешно отменён. '
        'Товары возвращены на склад.'
    )

    return redirect('shop:profile')