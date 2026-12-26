from django import forms
from decimal import Decimal

from apps.customers.models import Customer

from .models import Repair


class RepairForm(forms.ModelForm):

    customer = forms.ModelChoiceField(
        queryset=Customer.objects.none(),
        required=False,
        label='العميل المسجل',
        widget=forms.Select(attrs={'class': 'form-control'}),
    )

    phone_and_problem = forms.CharField(
        label="اسم الجوال والعطل",
        required=True,
        widget=forms.Textarea(attrs={
            "class": "form-control",
            "rows": 2,
            "placeholder": "مثال: Motorola - برمجة",
        }),
    )

    class Meta:
        model = Repair
        fields = ["customer", "repair_cost", "labor_charge"]

        labels = {
            "repair_cost": "تكلفة قطع الخدمة غير المسجلة كمخزون",
            "labor_charge": "أجرة العمل",
        }

        widgets = {
            "repair_cost": forms.NumberInput(attrs={
                "class": "form-control",
                "step": "0.01",
                "min": "0",
                "placeholder": "تكلفة القطع",
            }),
            "labor_charge": forms.NumberInput(attrs={
                "class": "form-control",
                "step": "0.01",
                "min": "0",
                "placeholder": "أدخل أجرة العمل",
            }),
        }

    def __init__(self, *args, shop=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["repair_cost"].required = False
        self.fields["customer"].queryset = Customer.objects.filter(
            shop=shop,
        ).order_by("name") if shop is not None else Customer.objects.none()

        if self.instance and self.instance.pk:
            self.fields["phone_and_problem"].initial = (
                f"{self.instance.device_model} - "
                f"{self.instance.problem}"
            )

    def clean_labor_charge(self):
        amount = self.cleaned_data.get("labor_charge")

        if amount is not None and amount < 0:
            raise forms.ValidationError(
                "أجرة العمل لا يمكن أن تكون سالبة."
            )

        return amount

    def clean_repair_cost(self):
        amount = self.cleaned_data.get("repair_cost")
        if amount is not None and amount < 0:
            raise forms.ValidationError(
                "تكلفة القطع لا يمكن أن تكون سالبة."
            )
        return amount if amount is not None else Decimal("0.00")

    def save(self, commit=True):
        repair = super().save(commit=False)

        description = self.cleaned_data[
            "phone_and_problem"
        ].strip()

        if " - " in description:
            device_model, problem = description.split(" - ", 1)
        else:
            device_model = description
            problem = description

        repair.device_model = device_model.strip()
        repair.problem = problem.strip()

        if not repair.customer_name:
            repair.customer_name = "عميل"

        if not repair.device_type:
            repair.device_type = "جوال"

        # الحساب مقدم بالكامل.
        # لا نغيّر المبالغ المسجلة في الإصلاحات القديمة.
        if not repair.pk:
            repair.paid_amount = repair.repair_cost + repair.labor_charge

        if commit:
            repair.save()

        return repair