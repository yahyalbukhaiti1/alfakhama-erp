from django import forms

from .models import Customer


class CustomerForm(forms.ModelForm):
    class Meta:
        model = Customer
        fields = ('name', 'phone', 'address', 'notes')
        widgets = {
            'name': forms.TextInput(attrs={'placeholder': 'الاسم الكامل للعميل', 'required': True}),
            'phone': forms.TextInput(attrs={'placeholder': 'رقم الجوال'}),
            'address': forms.TextInput(attrs={'placeholder': 'العنوان (اختياري)'}),
            'notes': forms.Textarea(attrs={'rows': 3, 'placeholder': 'ملاحظات (اختياري)'}),
        }
