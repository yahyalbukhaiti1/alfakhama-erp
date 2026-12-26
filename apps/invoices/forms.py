from django import forms

from apps.customers.models import Customer

from .models import Invoice


class InvoiceForm(forms.ModelForm):
    customer = forms.ModelChoiceField(
        queryset=Customer.objects.none(),
        required=False,
        label='العميل المسجل',
        widget=forms.Select(attrs={'class': 'form-control'}),
    )

    class Meta:
        model = Invoice

        fields = [
            'customer',
            'customer_name',
            'payment_method',
            'total_amount',
            'paid_amount',
        ]

        labels = {
            'customer_name': 'اسم العميل',
            'payment_method': 'طريقة الدفع',
            'total_amount': 'إجمالي الفاتورة',
            'paid_amount': 'المبلغ المدفوع',
        }

        widgets = {
            'customer_name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'اسم العميل',
            }),

            'payment_method': forms.Select(attrs={
                'class': 'form-control',
            }),

            'total_amount': forms.NumberInput(attrs={
                'class': 'form-control',
                'step': '0.01',
                'min': '0',
                'readonly': 'readonly',
            }),

            'paid_amount': forms.NumberInput(attrs={
                'class': 'form-control',
                'step': '0.01',
                'min': '0',
                'placeholder': 'المبلغ المدفوع',
            }),
        }

    def clean(self):
        cleaned_data = super().clean()

        total_amount = cleaned_data.get('total_amount')
        paid_amount = cleaned_data.get('paid_amount')
        payment_method = cleaned_data.get('payment_method')

        if total_amount is not None and total_amount <= 0:
            self.add_error('total_amount', 'إجمالي الفاتورة يجب أن يكون أكبر من صفر.')

        if total_amount is not None and paid_amount is not None:

            if paid_amount < 0:
                self.add_error(
                    'paid_amount',
                    'المبلغ المدفوع لا يمكن أن يكون سالبًا.'
                )

            if paid_amount > total_amount:
                self.add_error(
                    'paid_amount',
                    'المبلغ المدفوع لا يمكن أن يكون أكبر من إجمالي الفاتورة.'
                )

            if payment_method == Invoice.PAYMENT_CASH:
                cleaned_data['paid_amount'] = total_amount

        return cleaned_data

    def __init__(self, *args, shop=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['customer'].queryset = Customer.objects.filter(
            shop=shop,
        ).order_by('name') if shop is not None else Customer.objects.none()