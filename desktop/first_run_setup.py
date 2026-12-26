"""First-run setup script for الفخامة موبايل (fresh customer installations).

Runs Django migrations on PostgreSQL and creates the initial Shop,
owner account, ShopMembership, and chart of accounts without touching
any existing data if already initialized.
"""
import getpass
import os
from pathlib import Path
import sys

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')


def main():
    import django
    django.setup()

    from django.contrib.auth import get_user_model
    from django.core.management import call_command
    from apps.tenants.models import Shop, ShopMembership, ShopSettings
    from apps.accounting.services import ensure_chart_of_accounts

    print('=== معالج الإعداد الأولي — نظام الفخامة ===')
    call_command('migrate', interactive=False)

    if Shop.objects.exists():
        print('تم إعداد المتجر مسبقًا؛ لا حاجة لإعادة الإنشاء.')
        return

    shop_name = input('اسم المتجر: ').strip() or 'الفخامة موبايل'
    username = input('اسم مستخدم المالك: ').strip() or 'admin'
    password = getpass.getpass('كلمة مرور المالك: ').strip()
    if len(password) < 8:
        print('كلمة المرور يجب أن لا تقل عن 8 أحرف.')
        sys.exit(1)

    User = get_user_model()
    user, created = User.objects.get_or_create(
        username=username,
        defaults={'is_staff': True, 'is_superuser': True},
    )
    if created:
        user.set_password(password)
        user.save()

    shop = Shop.objects.create(name=shop_name)
    ShopSettings.objects.get_or_create(shop=shop)
    ShopMembership.objects.get_or_create(
        user=user,
        shop=shop,
        defaults={'role': 'owner', 'is_active': True},
    )
    ensure_chart_of_accounts(shop)
    print(f'تم إنشاء المتجر "{shop.name}" وحساب المالك "{user.username}" ودليل الحسابات بنجاح.')


if __name__ == '__main__':
    main()
