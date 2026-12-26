from django import forms

from apps.customers.models import Customer

from .models import Accessory, AccessorySale


class AccessoryForm(forms.ModelForm):

    class Meta:
        model = Accessory

        fields = [
            'name',
            'buy_price',
            'sell_price',
            'quantity',
            'notes',
        ]

        labels = {
            'name': 'اسم الإكسسوار',
            'buy_price': 'سعر الشراء',
            'sell_price': 'سعر البيع',
            'quantity': 'الكمية',
            'notes': 'ملاحظات',
        }

        widgets = {
            'name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'مثال: شاحن سامسونج'
            }),

            'buy_price': forms.NumberInput(attrs={
                'class': 'form-control',
                'placeholder': 'سعر الشراء',
                'step': '0.01',
                'min': '0',
            }),

            'sell_price': forms.NumberInput(attrs={
                'class': 'form-control',
                'placeholder': 'سعر البيع',
                'step': '0.01',
                'min': '0',
            }),

            'quantity': forms.NumberInput(attrs={
                'class': 'form-control',
                'placeholder': 'الكمية',
                'min': '0',
            }),

            'notes': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'أي ملاحظات إضافية...'
            }),
        }


class AccessorySaleForm(forms.ModelForm):

    customer = forms.ModelChoiceField(
        queryset=Customer.objects.none(),
        required=False,
        label='العميل المسجل',
        widget=forms.Select(attrs={'class': 'form-control'}),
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
        model = AccessorySale

        fields = [
            'accessory',
            'quantity',
            'unit_sale_price',
        ]

        labels = {
            'accessory': 'الإكسسوار',
            'quantity': 'الكمية',
            'unit_sale_price': 'سعر البيع',
        }

        widgets = {
            'accessory': forms.Select(attrs={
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
        self.fields['payment_method'].required = True

        self.fields['customer'].queryset = Customer.objects.filter(
            shop=shop,
        ).order_by('name') if shop is not None else Customer.objects.none()

        self.fields['accessory'].queryset = Accessory.objects.filter(
            shop=shop,
            quantity__gt=0,
        ).order_by('name') if shop is not None else Accessory.objects.none()

        if not self.is_bound:

            accessory = self.initial.get('accessory')

            if accessory:

                self.initial['unit_sale_price'] = (
                    accessory.sell_price
                )

    def clean(self):

        cleaned_data = super().clean()

        accessory = cleaned_data.get('accessory')
        quantity = cleaned_data.get('quantity')
        sale_price = cleaned_data.get('unit_sale_price')

        payment_method = cleaned_data.get(
            'payment_method'
        )

        paid_amount = (
            cleaned_data.get('paid_amount')
            or 0
        )

        if accessory and quantity:

            if quantity > accessory.quantity:

                self.add_error(
                    'quantity',
                    f'الكمية المتوفرة فقط: '
                    f'{accessory.quantity}'
                )

        if sale_price is not None:

            if sale_price < 0:

                self.add_error(
                    'unit_sale_price',
                    'سعر البيع لا يمكن أن يكون سالبًا.'
                )

        if paid_amount < 0:

            self.add_error(
                'paid_amount',
                'المبلغ المدفوع لا يمكن أن يكون سالبًا.'
            )

        if (
            accessory
            and quantity
            and sale_price is not None
        ):

            total_sale = (
                sale_price * quantity
            )

            if payment_method == 'cash':

                cleaned_data['paid_amount'] = (
                    total_sale
                )

            elif paid_amount > total_sale:

                self.add_error(
                    'paid_amount',
                    'المبلغ المدفوع لا يمكن أن يكون أكبر من إجمالي البيع.'
                )

        return cleaned_data
