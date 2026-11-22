from django.shortcuts import render, get_object_or_404, redirect
from .models import Category, Product
import json
from django.http import HttpResponse


def product_list(request):
    """
    Главная страница: вывод всех доступных товаров.
    """
    # Получаем все товары, которые есть в наличии, отсортированные по дате создания
    products = Product.objects.filter(available=True).order_by('-created_at')
    context = {
        'products': products,
        'page_title': 'Главная'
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
    """Добавляет товар в корзину через HTMX."""

    if request.method == "POST":
        product_id = request.POST.get('product_id')

        try:
            product = Product.objects.get(
                id=product_id,
                available=True
            )

            cart = request.session.get('cart', {})

            item_key = str(product.id)

            if item_key in cart:
                cart[item_key]['quantity'] += 1
            else:
                cart[item_key] = {
                    "id": product.id,
                    "name": product.name,
                    "price": float(product.price),
                    "quantity": 1
                }

            request.session['cart'] = cart

            count = sum(
                item['quantity'] for item in cart.values()
            )

            return HttpResponse(
                f"<span>Добавлено в корзину! Товаров: {count}</span>"
            )

        except Product.DoesNotExist:
            return HttpResponse(
                "Товар не найден или отсутствует в наличии.",
                status=404
            )

    return HttpResponse(status=400)


def cart_detail(request):
    """Показывает содержимое корзины."""

    cart = request.session.get('cart', {})
    cart_items = list(cart.values())

    total_price = sum(
        item['price'] * item['quantity']
        for item in cart_items
    )

    context = {
        'cart_items': cart_items,
        'total_price': total_price,
    }

    return render(request, 'shop/cart/detail.html', context)



def remove_from_cart(request, product_id):
    """Уменьшает количество товара в корзине на 1."""

    if request.method == 'POST':
        cart = request.session.get('cart', {})
        item_key = str(product_id)

        if item_key in cart:
            if cart[item_key]['quantity'] > 1:
                cart[item_key]['quantity'] -= 1
            else:
                del cart[item_key]

        request.session['cart'] = cart

    return redirect('shop:cart_detail')
