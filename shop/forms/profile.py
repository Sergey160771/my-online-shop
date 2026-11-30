
from django import forms
from django.contrib.auth.models import User


class ProfileUpdateForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ['first_name', 'last_name']

        labels = {
            'first_name': 'Имя',
            'last_name': 'Фамилия',
        }

        widgets = {
            'first_name': forms.TextInput(attrs={
                'class': 'w-full border border-gray-300 rounded-lg px-4 py-2',
                'placeholder': 'Введите имя',
            }),
            'last_name': forms.TextInput(attrs={
                'class': 'w-full border border-gray-300 rounded-lg px-4 py-2',
                'placeholder': 'Введите фамилию',
            }),
        }


class EmailChangeRequestForm(forms.Form):
    email = forms.EmailField(
        label='Новый адрес электронной почты',
        required=True,
        widget=forms.EmailInput(attrs={
            'class': 'w-full border border-gray-300 rounded-lg px-4 py-2',
            'placeholder': 'Введите новый Email',
        })
    )

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()

        if self.user and email == self.user.email.lower():
            raise forms.ValidationError(
                'Этот Email уже указан в вашем профиле.'
            )

        if User.objects.filter(email__iexact=email).exclude(
            pk=self.user.pk if self.user else None
        ).exists():
            raise forms.ValidationError(
                'Этот Email уже используется другим пользователем.'
            )

        return email
