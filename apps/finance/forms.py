from django import forms
from django.utils import timezone
import uuid

from apps.accounting.models import Account
from apps.customers.models import Customer
from apps.suppliers.models import Supplier

from .models import (
    FinanceAccount,
    IndependentFinanceAccount,
    IndependentMovement,
    OwnerWithdrawal,
)


class LedgerWithdrawalForm(forms.Form):
    SOURCE_CHOICES = [
        ('phones', 'رأس مال الجوالات'),
        ('accessories', 'رأس مال الإكسسوارات'),
        ('profit', 'الأرباح'),
    ]

    source = forms.ChoiceField(
        choices=SOURCE_CHOICES,
        label='مصدر السحب',
        widget=forms.Select(attrs={'class': 'form-control'}),
    )
    amount = forms.DecimalField(
        label='المبلغ',
        min_value=0.01,
        max_digits=14,
        decimal_places=2,
        widget=forms.NumberInput(attrs={
            'class': 'form-control',
            'step': '0.01',
            'min': '0.01',
            'inputmode': 'decimal',
        }),
    )
    reason = forms.CharField(
        label='سبب السحب',
        max_length=255,
        widget=forms.TextInput(attrs={'class': 'form-control', 'maxlength': '255'}),
    )
    request_id = forms.CharField(required=False, max_length=64, widget=forms.HiddenInput())

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.is_bound:
            self.initial['request_id'] = uuid.uuid4().hex


class LedgerReimbursementForm(forms.Form):
    source = forms.ChoiceField(
        choices=[
            ('phones', 'رأس مال الجوالات'),
            ('accessories', 'رأس مال الإكسسوارات'),
        ],
        label='رأس المال',
        widget=forms.Select(attrs={'class': 'form-control'}),
    )
    amount = forms.DecimalField(
        label='مبلغ التعويض',
        min_value=0.01,
        max_digits=14,
        decimal_places=2,
        widget=forms.NumberInput(attrs={
            'class': 'form-control',
            'step': '0.01',
            'min': '0.01',
            'inputmode': 'decimal',
        }),
    )
    request_id = forms.CharField(required=False, max_length=64, widget=forms.HiddenInput())

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.is_bound:
            self.initial['request_id'] = uuid.uuid4().hex


class LiquidityTransferForm(forms.Form):
    source = forms.ModelChoiceField(
        queryset=Account.objects.none(),
        label='من الحساب',
        widget=forms.Select(attrs={'class': 'form-control'}),
    )
    destination = forms.ModelChoiceField(
        queryset=Account.objects.none(),
        label='إلى الحساب',
        widget=forms.Select(attrs={'class': 'form-control'}),
    )
    amount = forms.DecimalField(
        label='المبلغ',
        min_value=0.01,
        max_digits=14,
        decimal_places=2,
        widget=forms.NumberInput(attrs={
            'class': 'form-control',
            'step': '0.01',
            'min': '0.01',
            'inputmode': 'decimal',
        }),
    )
    reason = forms.CharField(
        label='السبب',
        max_length=255,
        widget=forms.TextInput(attrs={'class': 'form-control', 'maxlength': '255'}),
    )
    request_id = forms.CharField(required=False, max_length=64, widget=forms.HiddenInput())

    def __init__(self, *args, shop=None, **kwargs):
        super().__init__(*args, **kwargs)
        queryset = Account.objects.filter(
            shop=shop,
            is_active=True,
            liquidity__in=(Account.Liquidity.CASH, Account.Liquidity.BANK),
        ).order_by('code') if shop else Account.objects.none()
        self.fields['source'].queryset = queryset
        self.fields['destination'].queryset = queryset
        if not self.is_bound:
            self.initial['request_id'] = uuid.uuid4().hex


class CustomerReceiptForm(forms.Form):
    customer = forms.ModelChoiceField(
        queryset=Customer.objects.none(),
        label='العميل',
        widget=forms.Select(attrs={'class': 'form-control'}),
    )
    amount = forms.DecimalField(
        label='المبلغ المحصل',
        min_value=0.01,
        max_digits=14,
        decimal_places=2,
        widget=forms.NumberInput(attrs={
            'class': 'form-control',
            'step': '0.01',
            'min': '0.01',
            'inputmode': 'decimal',
        }),
    )
    request_id = forms.CharField(required=False, max_length=64, widget=forms.HiddenInput())

    def __init__(self, *args, shop=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['customer'].queryset = Customer.objects.filter(
            shop=shop,
        ).order_by('name') if shop else Customer.objects.none()
        if not self.is_bound:
            self.initial['request_id'] = uuid.uuid4().hex


class SupplierPaymentForm(forms.Form):
    supplier = forms.ModelChoiceField(
        queryset=Supplier.objects.none(),
        label='المورد',
        widget=forms.Select(attrs={'class': 'form-control'}),
    )
    amount = forms.DecimalField(
        label='المبلغ المدفوع',
        min_value=0.01,
        max_digits=14,
        decimal_places=2,
        widget=forms.NumberInput(attrs={
            'class': 'form-control',
            'step': '0.01',
            'min': '0.01',
            'inputmode': 'decimal',
        }),
    )
    request_id = forms.CharField(required=False, max_length=64, widget=forms.HiddenInput())

    def __init__(self, *args, shop=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['supplier'].queryset = Supplier.objects.filter(
            shop=shop,
        ).order_by('name') if shop else Supplier.objects.none()
        if not self.is_bound:
            self.initial['request_id'] = uuid.uuid4().hex


class ServiceCostPaymentForm(forms.Form):
    source_account = forms.ChoiceField(
        choices=[('cash', 'الصندوق النقدي'), ('bank', 'الحساب البنكي')],
        label='حساب السداد',
        widget=forms.Select(attrs={'class': 'form-control'}),
    )
    amount = forms.DecimalField(
        label='المبلغ',
        min_value=0.01,
        max_digits=14,
        decimal_places=2,
        widget=forms.NumberInput(attrs={
            'class': 'form-control',
            'step': '0.01',
            'min': '0.01',
            'inputmode': 'decimal',
        }),
    )
    request_id = forms.CharField(required=False, max_length=64, widget=forms.HiddenInput())

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.is_bound:
            self.initial['request_id'] = uuid.uuid4().hex


class FinancialStatementFilterForm(forms.Form):
    PERIOD_CHOICES = (
        ('year', 'سنوي'),
        ('month', 'شهري'),
    )

    period = forms.ChoiceField(
        choices=PERIOD_CHOICES,
        label='نوع التقرير',
        widget=forms.Select(attrs={'class': 'form-control'}),
    )
    year = forms.IntegerField(
        min_value=1900,
        max_value=9999,
        label='السنة',
        widget=forms.NumberInput(attrs={'class': 'form-control', 'min': '1900', 'max': '9999'}),
    )
    month = forms.IntegerField(
        min_value=1,
        max_value=12,
        required=False,
        label='الشهر',
        widget=forms.NumberInput(attrs={'class': 'form-control', 'min': '1', 'max': '12'}),
    )

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get('period') == 'month' and not cleaned_data.get('month'):
            self.add_error('month', 'اختر الشهر للتقرير الشهري.')
        return cleaned_data


class FinanceAccountForm(forms.ModelForm):
    legacy_reconciled = forms.BooleanField(
        required=False,
        label='راجعت الحركات القديمة وأدخلت أرصدة الإقفال الصحيحة أعلاه',
        widget=forms.CheckboxInput(attrs={'class': 'form-control'}),
    )

    class Meta:
        model = FinanceAccount
        fields = ['phone_capital_opening', 'accessory_capital_opening', 'cash_opening_balance']
        labels = {
            'phone_capital_opening': 'رأس مال الجوالات الافتتاحي',
            'accessory_capital_opening': 'رأس مال الإكسسوارات الافتتاحي',
            'cash_opening_balance': 'رصيد الصندوق الافتتاحي',
        }
        widgets = {name: forms.NumberInput(attrs={'step': '0.01', 'min': '0', 'class': 'form-control'}) for name in fields}


class OwnerWithdrawalForm(forms.ModelForm):
    class Meta:
        model = OwnerWithdrawal
        fields = ['source', 'amount', 'note']
        labels = {'source': 'مصدر السحب', 'amount': 'المبلغ', 'note': 'ملاحظة (اختيارية)'}
        widgets = {
            'source': forms.Select(attrs={'class': 'form-control'}),
            'amount': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': '0.01', 'inputmode': 'decimal'}),
            'note': forms.TextInput(attrs={'class': 'form-control', 'maxlength': '255'}),
        }


class IndependentMovementForm(forms.ModelForm):
    request_id = forms.CharField(
        required=False,
        widget=forms.HiddenInput(),
        max_length=64,
    )
    occurred_at = forms.DateTimeField(
        initial=timezone.now,
        label='التاريخ والوقت',
        widget=forms.DateTimeInput(
            attrs={'class': 'form-control', 'type': 'datetime-local'},
            format='%Y-%m-%dT%H:%M',
        ),
    )

    class Meta:
        model = IndependentMovement
        fields = ['kind', 'source', 'destination', 'amount', 'occurred_at', 'note']
        labels = {
            'kind': 'تصنيف الحركة',
            'source': 'المصدر',
            'destination': 'الوجهة',
            'amount': 'المبلغ',
            'note': 'ملاحظة',
        }
        widgets = {
            'kind': forms.Select(attrs={'class': 'form-control'}),
            'source': forms.Select(attrs={'class': 'form-control'}),
            'destination': forms.Select(attrs={'class': 'form-control'}),
            'amount': forms.NumberInput(
                attrs={
                    'class': 'form-control',
                    'step': '0.01',
                    'min': '0.01',
                    'inputmode': 'decimal',
                }
            ),
            'note': forms.TextInput(attrs={'class': 'form-control', 'maxlength': '255'}),
        }

    def __init__(self, *args, shop=None, **kwargs):
        super().__init__(*args, **kwargs)
        from apps.suppliers.models import Supplier
        from apps.products.models import Product
        from apps.accessories.models import Accessory

        self.fields['supplier'] = forms.ModelChoiceField(
            queryset=Supplier.objects.filter(shop=shop).order_by('name') if shop else Supplier.objects.none(),
            required=False,
            label='المورد',
            widget=forms.Select(attrs={'class': 'form-control'}),
        )
        self.fields['item_type'] = forms.ChoiceField(
            choices=[('', 'اختر نوع البضاعة'), ('phone', 'جوالات'), ('accessory', 'إكسسوارات')],
            required=False,
            label='نوع البضاعة',
            widget=forms.Select(attrs={'class': 'form-control'}),
        )
        self.fields['product'] = forms.ModelChoiceField(
            queryset=Product.objects.filter(shop=shop).order_by('name') if shop else Product.objects.none(),
            required=False,
            label='الجوال',
            widget=forms.Select(attrs={'class': 'form-control'}),
        )
        self.fields['accessory'] = forms.ModelChoiceField(
            queryset=Accessory.objects.filter(shop=shop).order_by('name') if shop else Accessory.objects.none(),
            required=False,
            label='الإكسسوار',
            widget=forms.Select(attrs={'class': 'form-control'}),
        )
        self.fields['quantity'] = forms.IntegerField(
            required=False,
            min_value=1,
            label='الكمية',
            widget=forms.NumberInput(attrs={'class': 'form-control', 'min': '1'}),
        )
        self.fields['unit_cost'] = forms.DecimalField(
            required=False,
            min_value=0,
            decimal_places=2,
            max_digits=10,
            label='سعر الشراء للوحدة',
            widget=forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': '0'}),
        )
        if not self.is_bound:
            self.initial['request_id'] = uuid.uuid4().hex


class IndependentFinanceAccountForm(forms.ModelForm):
    class Meta:
        model = IndependentFinanceAccount
        fields = [
            'phone_capital_opening',
            'accessory_capital_opening',
            'maintenance_capital_opening',
            'software_capital_opening',
            'cash_opening_balance',
        ]
        labels = {
            'phone_capital_opening': 'رأس مال الجوالات الافتتاحي',
            'accessory_capital_opening': 'رأس مال الإكسسوارات الافتتاحي',
            'maintenance_capital_opening': 'رأس مال الصيانة الافتتاحي',
            'software_capital_opening': 'رأس مال البرمجة الافتتاحي',
            'cash_opening_balance': 'رصيد الصندوق الافتتاحي',
        }
        widgets = {
            name: forms.NumberInput(
                attrs={
                    'step': '0.01',
                    'min': '0',
                    'class': 'form-control',
                }
            )
            for name in fields
        }


class CapitalWithdrawalForm(forms.Form):
    capital = forms.ChoiceField(
        label='رأس المال',
        choices=[
            ('phone_capital', 'رأس مال الجوالات'),
            ('accessory_capital', 'رأس مال الإكسسوارات'),
            ('maintenance_capital', 'رأس مال الصيانة'),
            ('software_capital', 'رأس مال البرمجة'),
        ],
        widget=forms.Select(attrs={'class': 'form-control'}),
    )
    amount = forms.DecimalField(
        label='المبلغ المسحوب',
        min_value=0.01,
        decimal_places=2,
        max_digits=14,
        widget=forms.NumberInput(
            attrs={
                'class': 'form-control',
                'step': '0.01',
                'min': '0.01',
            }
        ),
    )
    reason = forms.CharField(
        label='سبب السحب',
        max_length=255,
        widget=forms.TextInput(
            attrs={
                'class': 'form-control',
                'placeholder': 'اكتب سبب السحب',
            }
        ),
    )
    request_id = forms.CharField(
        required=False,
        widget=forms.HiddenInput(),
        max_length=64,
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.is_bound:
            self.initial['request_id'] = uuid.uuid4().hex


class CapitalReturnForm(forms.Form):
    capital = forms.ChoiceField(
        label='رأس المال',
        choices=[
            ('phone_capital', 'رأس مال الجوالات'),
            ('accessory_capital', 'رأس مال الإكسسوارات'),
            ('maintenance_capital', 'رأس مال الصيانة'),
            ('software_capital', 'رأس مال البرمجة'),
        ],
        widget=forms.Select(attrs={'class': 'form-control'}),
    )
    amount = forms.DecimalField(
        label='المبلغ الذي أرجعته',
        min_value=0.01,
        decimal_places=2,
        max_digits=14,
        widget=forms.NumberInput(
            attrs={
                'class': 'form-control',
                'step': '0.01',
                'min': '0.01',
            }
        ),
    )
    request_id = forms.CharField(
        required=False,
        widget=forms.HiddenInput(),
        max_length=64,
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.is_bound:
            self.initial['request_id'] = uuid.uuid4().hex


class ProfitDistributionForm(forms.Form):
    source = forms.ChoiceField(
        label='مصدر الربح',
        choices=IndependentMovement.PROFIT_SOURCE_CHOICES,
        widget=forms.Select(attrs={'class': 'form-control'}),
    )
    amount = forms.DecimalField(
        label='المبلغ',
        min_value=0.01,
        decimal_places=2,
        max_digits=14,
        widget=forms.NumberInput(
            attrs={
                'class': 'form-control',
                'step': '0.01',
                'min': '0.01',
                'inputmode': 'decimal',
            }
        ),
    )
    destination = forms.ChoiceField(
        label='وجهة المبلغ',
        choices=IndependentMovement.PROFIT_DISTRIBUTION_DESTINATIONS,
        widget=forms.Select(attrs={'class': 'form-control'}),
    )
    reason = forms.CharField(
        label='السبب',
        max_length=255,
        widget=forms.TextInput(
            attrs={
                'class': 'form-control',
                'placeholder': 'اكتب سبب التوزيع أو الاستخدام',
            }
        ),
    )
    occurred_at = forms.DateTimeField(
        label='التاريخ والوقت',
        initial=timezone.now,
        input_formats=['%Y-%m-%dT%H:%M'],
        widget=forms.DateTimeInput(
            attrs={'class': 'form-control', 'type': 'datetime-local'},
            format='%Y-%m-%dT%H:%M',
        ),
    )
    request_id = forms.CharField(
        required=False,
        widget=forms.HiddenInput(),
        max_length=64,
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.is_bound:
            self.initial['request_id'] = uuid.uuid4().hex
