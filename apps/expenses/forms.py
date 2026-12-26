from django import forms

from .models import Expense


class ExpenseForm(forms.ModelForm):

    class Meta:
        model = Expense

        fields = [
            'name',
            'expense_type',
            'funding_source',
            'amount',
            'notes',
        ]

        labels = {
            'name': 'اسم المصروف',
            'expense_type': 'نوع المصروف',
            'funding_source': 'مصدر المبلغ',
            'amount': 'المبلغ',
            'notes': 'ملاحظات',
        }

        widgets = {

            'name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'مثال: فاتورة كهرباء',
            }),

            'expense_type': forms.Select(attrs={
                'class': 'form-control',
            }),

            'funding_source': forms.Select(attrs={
                'class': 'form-control',
            }),

            'amount': forms.NumberInput(attrs={
                'class': 'form-control',
                'step': '0.01',
                'min': '0',
                'placeholder': 'المبلغ',
            }),

            'notes': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'أي ملاحظات إضافية...',
            }),
        }

    def clean_amount(self):

        amount = self.cleaned_data.get('amount')

        if amount is None:
            raise forms.ValidationError(
                'يجب إدخال مبلغ المصروف.'
            )

        if amount < 0:
            raise forms.ValidationError(
                'مبلغ المصروف لا يمكن أن يكون سالبًا.'
            )

        return amount