from django.urls import path
from . import views

app_name = 'shop'  # Это пространство имен, чтобы не путать URL'ы разных приложений

urlpatterns = [
    path('', views.product_list, name='product_list'),
    path('product/<slug:slug>/', views.product_detail, name='product_detail'),
    path('categories/', views.category_list, name='category_list'),
    path('category/<slug:slug>/', views.category_detail, name='category_detail'),
    path('register/', views.register, name='register'),
    path('profile/', views.profile, name='profile'),
    path('cart/add/', views.add_to_cart, name='add_to_cart'),
    path('cart/', views.cart_detail, name='cart_detail'),
    path('cart/update/<int:product_id>/', views.update_cart_quantity, name='update_cart_quantity'),
    path('order/create/', views.order_create, name='order_create'),
    path('order/<int:order_id>/success/', views.order_success, name='order_success'),
    path('order/<int:order_id>/cancel/', views.cancel_order, name='cancel_order'),
    path('email/confirm/', views.confirm_email_change, name='confirm_email_change', ),
]
