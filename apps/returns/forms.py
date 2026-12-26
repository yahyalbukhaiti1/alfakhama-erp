from decimal import Decimal

from django import forms

from apps.invoices.models import Invoice, InvoiceItem
from apps.accessories.models import AccessorySale

from .models import Return


class ReturnForm(forms.ModelForm):

    accessory_sale = forms.ModelChoiceField(
        queryset=AccessorySale.objects.none(), required=False,
        label='بيع إكسسوار مستقل',
        widget=forms.Select(attrs={'class': 'form-control', 'id': 'id_accessory_sale'}),
    )

    class Meta:
        model = Return

        fields = [
            'invoice',
            'invoice_item',
            'accessory_sale',
            'quantity',
            'unit_price',
            'reason',
        ]

        labels = {
            'invoice': 'الفاتورة',
            'invoice_item': 'المنتج من الفاتورة',
            'quantity': 'الكمية المرتجعة',
            'unit_price': 'سعر الوحدة',
            'reason': 'سبب الإرجاع',
        }

        widgets = {

            'invoice': forms.Select(attrs={
                'class': 'form-control',
                'id': 'id_invoice',
            }),

            'invoice_item': forms.Select(attrs={
                'class': 'form-control',
                'id': 'id_invoice_item',
            }),

            'quantity': forms.NumberInput(attrs={
                'class': 'form-control',
                'min': '1',
            }),

            'unit_price': forms.NumberInput(attrs={
                'class': 'form-control',
                'step': '0.01',
                'min': '0',
            }),

            'reason': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'اكتب سبب الإرجاع...',
            }),
        }

    def __init__(self, *args, shop=None, **kwargs):

        super().__init__(*args, **kwargs)

        self.fields['invoice'].required = False
        self.fields['invoice_item'].required = False
        self.fields['unit_price'].required = False
        self.fields['accessory_sale'].queryset = (
            AccessorySale.objects.filter(shop=shop).select_related('accessory').order_by('-created_at')
            if shop is not None else AccessorySale.objects.none()
        )

        # الفواتير مرتبة من الأحدث
        self.fields['invoice'].queryset = Invoice.objects.filter(
            shop=shop
        ).order_by('-created_at') if shop is not None else Invoice.objects.none()

        # في البداية لا نعرض أي تفاصيل
        self.fields['invoice_item'].queryset = (
            InvoiceItem.objects.none()
        )

        # إذا كان المستخدم اختار فاتورة
        # سواء في POST أو initial
        invoice_id = None

        if self.is_bound:

            invoice_id = self.data.get('invoice')

        else:

            invoice_id = self.initial.get('invoice')

            if hasattr(invoice_id, 'pk'):
                invoice_id = invoice_id.pk

        if invoice_id:

            self.fields['invoice_item'].queryset = (
                InvoiceItem.objects
                .filter(invoice_id=invoice_id, shop=shop)
                .select_related(
                    'invoice',
                    'product',
                    'accessory',
                )
                .order_by('id')
            )

    def clean(self):

        cleaned_data = super().clean()

        invoice = cleaned_data.get('invoice')
        invoice_item = cleaned_data.get('invoice_item')
        accessory_sale = cleaned_data.get('accessory_sale')
        quantity = cleaned_data.get('quantity')
        unit_price = cleaned_data.get('unit_price')

        # التأكد أن تفصيل الفاتورة تابع للفواتير المختارة
        if accessory_sale and (invoice or invoice_item):
            self.add_error(None, 'اختر بيع إكسسوار مستقل أو فاتورة، وليس كليهما.')
        elif not accessory_sale and not (invoice and invoice_item):
            self.add_error(None, 'اختر فاتورة ومنتجًا منها، أو بيع إكسسوار مستقلًا.')
        elif invoice and invoice_item:

            if invoice_item.invoice_id != invoice.id:

                self.add_error(
                    'invoice_item',
                    'المنتج المختار لا يتبع الفاتورة المحددة.'
                )

        # الكمية
        if quantity is not None:

            if quantity < 1:

                self.add_error(
                    'quantity',
                    'الكمية المرتجعة يجب أن تكون أكبر من صفر.'
                )

        # السعر
        if unit_price is not None:

            if unit_price < 0:

                self.add_error(
                    'unit_price',
                    'سعر الوحدة لا يمكن أن يكون سالبًا.'
                )

        # إذا لم يدخل المستخدم السعر،
        # نستخدم سعر المنتج الموجود في الفاتورة
        if invoice_item and unit_price is None:

            cleaned_data['unit_price'] = (
                invoice_item.unit_price
            )
        elif accessory_sale and unit_price is None:
            cleaned_data['unit_price'] = accessory_sale.unit_sale_price

        return cleaned_data
