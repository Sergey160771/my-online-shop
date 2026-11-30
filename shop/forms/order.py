from django import forms
from shop.models import Order


class OrderCreateForm(forms.ModelForm):
    class Meta:
        model = Order
        fields = [
            'first_name',
            'last_name',
            'email',
            'address',
        ]
        labels = {
            'first_name': 'Имя',
            'last_name': 'Фамилия',
            'email': 'Электронная почта',
            'address': 'Адрес доставки',
        }
        widgets = {
            'address': forms.Textarea(attrs={'rows': 3}),
        }