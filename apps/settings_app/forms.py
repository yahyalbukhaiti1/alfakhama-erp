from django import forms

from apps.tenants.models import ShopSettings


class ShopSettingsForm(forms.ModelForm):

    class Meta:

        model = ShopSettings

        fields = [
            "shop_name",
            "phone",
            "address",
            "email",
            "currency",
            "currency_code",
            "timezone",
            "invoice_footer",
        ]

        widgets = {

            "shop_name": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "اسم المحل"
                }
            ),

            "phone": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "رقم الهاتف"
                }
            ),

            "address": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "عنوان المحل"
                }
            ),

            "email": forms.EmailInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "البريد الإلكتروني"
                }
            ),

            "currency": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "ريال"
                }
            ),

            "currency_code": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "SAR",
                    "maxlength": 3,
                }
            ),

            "timezone": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "Asia/Riyadh",
                }
            ),

            "invoice_footer": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 4,
                    "placeholder": "النص الذي يظهر أسفل الفاتورة"
                }
            ),
        }
