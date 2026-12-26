from django import forms
from .models import Product


class ProductForm(forms.ModelForm):

    class Meta:
        model = Product

        fields = [
            'name',
            'color',
            'storage',
            'buy_price',
            'sell_price',
            'quantity',
            'condition',
            'notes',
        ]

        labels = {
            'name': 'اسم الجوال',
            'color': 'اللون',
            'storage': 'السعة',
            'buy_price': 'سعر الشراء',
            'sell_price': 'سعر البيع',
            'quantity': 'الكمية',
            'condition': 'الحالة',
            'notes': 'ملاحظات',
        }

        widgets = {
            'name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'مثال: Samsung Galaxy A14',
            }),

            'color': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'مثال: أسود',
            }),

            'storage': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'مثال: 256GB',
            }),

            'buy_price': forms.NumberInput(attrs={
                'class': 'form-control',
                'placeholder': 'سعر الشراء',
                'step': '0.01',
            }),

            'sell_price': forms.NumberInput(attrs={
                'class': 'form-control',
                'placeholder': 'سعر البيع',
                'step': '0.01',
            }),

            'quantity': forms.NumberInput(attrs={
                'class': 'form-control',
                'min': '0',
            }),

            'condition': forms.Select(attrs={
                'class': 'form-control',
            }),

            'notes': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'أي ملاحظات إضافية...',
            }),
        }