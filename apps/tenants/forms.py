from django import forms
from django.contrib.auth import get_user_model
from django.utils.text import slugify

from .models import Shop, ShopMembership


class ShopCreateForm(forms.ModelForm):
    phone = forms.CharField(
        label='رقم الهاتف',
        max_length=50,
        required=False,
    )
    address = forms.CharField(
        label='العنوان',
        max_length=255,
        required=False,
    )
    currency = forms.CharField(
        label='اسم العملة',
        max_length=20,
        initial='ريال',
    )
    currency_code = forms.CharField(
        label='رمز العملة (3 أحرف إنجليزية)',
        max_length=3,
        initial='YER',
    )

    class Meta:
        model = Shop
        fields = ['name', 'slug', 'is_active']
        labels = {
            'name': 'اسم المحل',
            'slug': 'المعرّف الإنجليزي (Slug)',
            'is_active': 'المحل نشط',
        }
        help_texts = {
            'slug': 'مثال: alnoor-mobile (أحرف إنجليزية وأرقام وشرطة فقط).',
        }

    def clean_slug(self):
        value = slugify(self.cleaned_data['slug'])
        if not value:
            raise forms.ValidationError('أدخل معرّفاً إنجليزياً صالحاً.')
        if Shop.objects.filter(slug=value).exists():
            raise forms.ValidationError('هذا المعرّف مستخدم لمحل آخر.')
        return value

    def clean_currency_code(self):
        code = self.cleaned_data['currency_code'].strip().upper()
        if len(code) != 3 or not code.isalpha():
            raise forms.ValidationError('رمز العملة يجب أن يكون 3 أحرف إنجليزية (مثل SAR أو YER أو USD).')
        return code


class ShopMemberCreateForm(forms.Form):
    shop = forms.ModelChoiceField(
        label='المحل',
        queryset=Shop.objects.all(),
    )
    username = forms.CharField(
        label='اسم المستخدم',
        max_length=150,
    )
    password = forms.CharField(
        label='كلمة المرور (للمستخدم الجديد)',
        required=False,
        widget=forms.PasswordInput,
        help_text='اتركها فارغة إذا كان المستخدم موجوداً مسبقاً.',
    )
    role = forms.ChoiceField(
        label='الصلاحية / الدور',
        choices=ShopMembership.Role.choices,
        initial=ShopMembership.Role.OWNER,
    )

    def clean(self):
        cleaned = super().clean()
        username = cleaned.get('username', '').strip()
        password = cleaned.get('password', '')
        User = get_user_model()
        if username and not User.objects.filter(username=username).exists() and not password:
            self.add_error('password', 'كلمة المرور مطلوبة عند إنشاء مستخدم جديد.')
        return cleaned
