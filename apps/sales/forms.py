from django import forms

from .models import Sale
from apps.products.models import Product
from apps.customers.models import Customer


class SaleForm(forms.ModelForm):

    customer = forms.ModelChoiceField(
        queryset=Customer.objects.none(),
        required=False,
        label='العميل المسجل',
        widget=forms.Select(attrs={'class': 'form-control'}),
    )

    customer_name = forms.CharField(
        label='اسم العميل',
        max_length=200,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'اسم العميل',
        })
    )

    payment_method = forms.ChoiceField(
        label='طريقة الدفع',
        choices=[
            ('cash', 'نقدًا'),
            ('credit', 'آجل'),
        ],
        initial='cash',
        widget=forms.Select(attrs={
            'class': 'form-control',
        })
    )

    paid_amount = forms.DecimalField(
        label='المبلغ المدفوع',
        min_value=0,
        decimal_places=2,
        max_digits=12,
        required=False,
        widget=forms.NumberInput(attrs={
            'class': 'form-control',
            'step': '0.01',
            'min': '0',
            'placeholder': 'المبلغ المدفوع',
        })
    )

    class Meta:
        model = Sale

        fields = [
            'product',
            'quantity',
            'unit_sale_price',
        ]

        labels = {
            'product': 'الجوال',
            'quantity': 'الكمية',
            'unit_sale_price': 'سعر البيع',
        }

        widgets = {
            'product': forms.Select(attrs={
                'class': 'form-control',
            }),

            'quantity': forms.NumberInput(attrs={
                'class': 'form-control',
                'min': '1',
            }),

            'unit_sale_price': forms.NumberInput(attrs={
                'class': 'form-control',
                'step': '0.01',
                'min': '0',
            }),
        }

    def __init__(self, *args, shop=None, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields['customer'].queryset = Customer.objects.filter(
            shop=shop,
        ).order_by('name') if shop is not None else Customer.objects.none()
        self.fields['product'].queryset = (Product.objects
            .filter(shop=shop, quantity__gt=0)
            .select_related('brand')
            .order_by('name')
        ) if shop is not None else Product.objects.none()

    def clean(self):

        cleaned_data = super().clean()

        product = cleaned_data.get('product')
        quantity = cleaned_data.get('quantity')
        sale_price = cleaned_data.get('unit_sale_price')
        payment_method = cleaned_data.get('payment_method')
        paid_amount = cleaned_data.get('paid_amount')

        if product and quantity:

            if quantity > product.quantity:
                self.add_error(
                    'quantity',
                    f'الكمية المتوفرة فقط: {product.quantity}'
                )

        if sale_price is not None and sale_price < 0:

            self.add_error(
                'unit_sale_price',
                'سعر البيع لا يمكن أن يكون سالبًا.'
            )

        if paid_amount is None:
            paid_amount = 0

        if paid_amount < 0:

            self.add_error(
                'paid_amount',
                'المبلغ المدفوع لا يمكن أن يكون سالبًا.'
            )

        if payment_method == 'cash':

            cleaned_data['paid_amount'] = (
                sale_price * quantity
                if sale_price is not None and quantity
                else 0
            )

        elif (
            sale_price is not None
            and quantity
            and paid_amount > sale_price * quantity
        ):

            self.add_error(
                'paid_amount',
                'المبلغ المدفوع لا يمكن أن يكون أكبر من إجمالي البيع.'
            )

        return cleaned_data
