from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password


class ShopOwnerSignupForm(forms.Form):
    # Account fields
    username = forms.CharField(
        label='اسم المستخدم (للدخول)',
        max_length=150,
    )
    email = forms.EmailField(
        label='البريد الإلكتروني (اختياري)',
        required=False,
    )
    password = forms.CharField(
        label='كلمة المرور',
        widget=forms.PasswordInput,
    )
    password_confirm = forms.CharField(
        label='تأكيد كلمة المرور',
        widget=forms.PasswordInput,
    )

    # Shop details (shown on invoices)
    shop_name = forms.CharField(
        label='اسم المحل (يظهر في الفاتورة)',
        max_length=200,
    )
    phone = forms.CharField(
        label='رقم هاتف المحل (يظهر في الفاتورة)',
        max_length=50,
        required=False,
    )
    address = forms.CharField(
        label='عنوان المحل (يظهر في الفاتورة)',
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
    invoice_footer = forms.CharField(
        label='تذييل الفاتورة',
        required=False,
        initial='شكراً لتعاملكم معنا',
        widget=forms.Textarea(attrs={'rows': 2}),
    )

    def clean_username(self):
        username = self.cleaned_data['username'].strip()
        User = get_user_model()
        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError('اسم المستخدم مستخدم بالفعل، اختر اسماً آخر.')
        return username

    def clean_currency_code(self):
        code = self.cleaned_data['currency_code'].strip().upper()
        if len(code) != 3 or not code.isalpha():
            raise forms.ValidationError('رمز العملة يجب أن يكون 3 أحرف إنجليزية (مثل YER أو SAR أو USD).')
        return code

    def clean(self):
        cleaned = super().clean()
        password = cleaned.get('password')
        password_confirm = cleaned.get('password_confirm')
        if password and password_confirm and password != password_confirm:
            self.add_error('password_confirm', 'كلمتا المرور غير متطابقتين.')
        elif password:
            validate_password(password)
        return cleaned


class PasswordResetRequestForm(forms.Form):
    email = forms.EmailField(
        label='البريد الإلكتروني المسجل',
        max_length=254,
    )


class PasswordResetVerifyForm(forms.Form):
    email = forms.EmailField(
        label='البريد الإلكتروني المسجل',
        max_length=254,
    )
    code = forms.CharField(
        label='رمز التحقق (6 أرقام)',
        min_length=6,
        max_length=6,
    )
    new_password = forms.CharField(
        label='كلمة المرور الجديدة',
        widget=forms.PasswordInput,
    )
    new_password_confirm = forms.CharField(
        label='تأكيد كلمة المرور الجديدة',
        widget=forms.PasswordInput,
    )

    def clean_code(self):
        code = (self.cleaned_data.get('code') or '').strip()
        if not code.isdigit() or len(code) != 6:
            raise forms.ValidationError('أدخل رمز تحقق صحيح مكوّن من 6 أرقام.')
        return code

    def clean(self):
        cleaned = super().clean()
        p1 = cleaned.get('new_password')
        p2 = cleaned.get('new_password_confirm')
        if p1 and p2 and p1 != p2:
            self.add_error('new_password_confirm', 'كلمتا المرور غير متطابقتين.')
        elif p1:
            validate_password(p1)
        return cleaned
