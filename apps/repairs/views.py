from decimal import Decimal

from django.contrib import messages
from django.db import transaction
from django.db.models import Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST
from apps.tenants.context import tenant_required
from apps.accessories.models import Accessory
from apps.accounting.models import JournalEntry
from apps.accounting.services import post_repair, post_stock_adjustment, reverse_journal_entry

from .forms import RepairForm
from .models import Repair, RepairPart


@tenant_required
def repair_list(request):
    repairs = Repair.objects.filter(shop=request.shop, is_void=False)

    search = request.GET.get('search', '').strip()
    status = request.GET.get('status', '').strip()

    # البحث باسم الجوال أو العطل أو بيانات العميل القديمة.
    if search:
        repairs = repairs.filter(
            Q(customer_name__icontains=search)
            | Q(customer_phone__icontains=search)
            | Q(device_type__icontains=search)
            | Q(device_model__icontains=search)
            | Q(problem__icontains=search)
        )

    if status:
        repairs = repairs.filter(status=status)

    # تحديد بداية الشهر الحالي ونهايته.
    today = timezone.localdate()
    month_start = today.replace(day=1)

    if today.month == 12:
        next_month = today.replace(
            year=today.year + 1,
            month=1,
            day=1,
        )
    else:
        next_month = today.replace(
            month=today.month + 1,
            day=1,
        )

    # إجمالي المدفوع خلال الشهر الحالي.
    monthly_repairs = Repair.objects.filter(
        shop=request.shop,
        is_void=False,
        received_at__date__gte=month_start,
        received_at__date__lt=next_month,
    )

    monthly_paid = (
        monthly_repairs.aggregate(
            total=Sum('paid_amount')
        )['total']
        or Decimal('0.00')
    )

    context = {
        'repairs': repairs,
        'search': search,
        'selected_status': status,
        'status_choices': Repair.STATUS_CHOICES,

        'total_repairs': repairs.count(),

        'total_cost': (
            repairs.aggregate(
                total=Sum('repair_cost')
            )['total']
            or Decimal('0.00')
        ),

        'total_paid': (
            repairs.aggregate(
                total=Sum('paid_amount')
            )['total']
            or Decimal('0.00')
        ),

        'total_remaining': (
            repairs.aggregate(
                total=Sum('remaining_amount')
            )['total']
            or Decimal('0.00')
        ),

        'monthly_paid': monthly_paid,
        'current_month': today.strftime('%m/%Y'),
    }

    return render(
        request,
        'repairs/repair_list.html',
        context,
    )


@tenant_required
def repair_create(request):
    if request.method == 'POST':
        form = RepairForm(request.POST, shop=request.shop)

        if form.is_valid():
            with transaction.atomic():
                form.instance.shop = request.shop
                repair = form.save()
                post_repair(
                    shop=request.shop,
                    repair=repair,
                    created_by=request.user,
                    source_key=f'repair:{repair.pk}:v1',
                )

            messages.success(
                request,
                f'تم تسجيل إصلاح الجهاز {repair.device_model} بنجاح.',
            )

            return redirect(
                'repairs:detail',
                pk=repair.pk,
            )

    else:
        form = RepairForm(shop=request.shop)

    return render(
        request,
        'repairs/repair_form.html',
        {
            'form': form,
            'title': 'إضافة إصلاح جديد',
            'button_text': 'تسجيل الإصلاح',
        },
    )


@tenant_required
def repair_detail(request, pk):
    repair = get_object_or_404(
        Repair.objects.filter(shop=request.shop, is_void=False),
        pk=pk,
    )
    parts = repair.parts.select_related('accessory').order_by('-created_at')
    accessories = Accessory.objects.filter(shop=request.shop, quantity__gt=0).order_by('name')

    return render(
        request,
        'repairs/repair_detail.html',
        {
            'repair': repair,
            'parts': parts,
            'accessories': accessories,
        },
    )


@tenant_required
@require_POST
def repair_add_part(request, pk):
    repair = get_object_or_404(
        Repair.objects.filter(shop=request.shop, is_void=False),
        pk=pk,
    )
    accessory_id = request.POST.get('accessory_id', '').strip()
    quantity_raw = request.POST.get('quantity', '1').strip()
    try:
        quantity = int(quantity_raw)
        if quantity <= 0:
            raise ValueError
    except ValueError:
        messages.error(request, 'الكمية يجب أن تكون رقمًا صحيحًا أكبر من صفر.')
        return redirect('repairs:detail', pk=repair.pk)

    with transaction.atomic():
        accessory = get_object_or_404(
            Accessory.objects.select_for_update().filter(shop=request.shop),
            pk=accessory_id,
        )
        if quantity > accessory.quantity:
            messages.error(
                request,
                f'الكمية المطلوبة ({quantity}) أكبر من المتاح في المخزون ({accessory.quantity}).',
            )
            return redirect('repairs:detail', pk=repair.pk)

        qty_before = accessory.quantity
        qty_after = qty_before - quantity
        unit_cost = accessory.buy_price
        total_cost = unit_cost * quantity

        RepairPart.objects.create(
            shop=request.shop,
            repair=repair,
            accessory=accessory,
            quantity=quantity,
            unit_cost=unit_cost,
            total_cost=total_cost,
        )
        accessory.quantity = qty_after
        accessory.save(update_fields=('quantity',))

        post_stock_adjustment(
            shop=request.shop,
            item_type='accessories',
            item_id=accessory.pk,
            item_name=accessory.name,
            quantity_before=qty_before,
            quantity_after=qty_after,
            unit_cost=unit_cost,
            created_by=request.user,
            reason=f'استخدام قطعة غيار في صيانة #{repair.pk}',
        )

        parts_total = (
            repair.parts.filter(is_returned=False).aggregate(total=Sum('total_cost'))['total']
            or Decimal('0.00')
        )
        repair.repair_cost = parts_total
        repair.save()

    messages.success(request, f'تم خصم {quantity} × "{accessory.name}" من المخزون وإضافتها لأمر الصيانة.')
    return redirect('repairs:detail', pk=repair.pk)


@tenant_required
@require_POST
def repair_return_part(request, pk, part_pk):
    repair = get_object_or_404(
        Repair.objects.filter(shop=request.shop, is_void=False),
        pk=pk,
    )
    with transaction.atomic():
        part = get_object_or_404(
            RepairPart.objects.select_for_update().filter(shop=request.shop, repair=repair, is_returned=False),
            pk=part_pk,
        )
        accessory = Accessory.objects.select_for_update().get(pk=part.accessory_id, shop=request.shop)
        qty_before = accessory.quantity
        qty_after = qty_before + part.quantity

        accessory.quantity = qty_after
        accessory.save(update_fields=('quantity',))
        part.is_returned = True
        part.save(update_fields=('is_returned',))

        post_stock_adjustment(
            shop=request.shop,
            item_type='accessories',
            item_id=accessory.pk,
            item_name=accessory.name,
            quantity_before=qty_before,
            quantity_after=qty_after,
            unit_cost=part.unit_cost,
            created_by=request.user,
            reason=f'إرجاع قطعة غيار من صيانة #{repair.pk}',
        )

        parts_total = (
            repair.parts.filter(is_returned=False).aggregate(total=Sum('total_cost'))['total']
            or Decimal('0.00')
        )
        repair.repair_cost = parts_total
        repair.save()

    messages.success(request, f'تم إرجاع {part.quantity} × "{accessory.name}" إلى المخزون وتحديث تكلفة الصيانة.')
    return redirect('repairs:detail', pk=repair.pk)


@tenant_required
def repair_update(request, pk):
    repair = get_object_or_404(
        Repair.objects.filter(shop=request.shop, is_void=False),
        pk=pk,
    )

    if request.method == 'POST':
        form = RepairForm(
            request.POST,
            instance=repair,
            shop=request.shop,
        )

        if form.is_valid():
            with transaction.atomic():
                original = JournalEntry.objects.filter(
                    shop=request.shop,
                    source_key__startswith=f'repair:{repair.pk}:v',
                    status=JournalEntry.Status.POSTED,
                ).order_by('-number').first()
                next_version = JournalEntry.objects.filter(
                    shop=request.shop,
                    source_key__startswith=f'repair:{repair.pk}:v',
                ).count() + 1
                if original:
                    reverse_journal_entry(
                        entry=original,
                        created_by=request.user,
                        reason='تعديل عملية الصيانة',
                    )
                repair = form.save()
                post_repair(
                    shop=request.shop,
                    repair=repair,
                    created_by=request.user,
                    source_key=f'repair:{repair.pk}:v{next_version}',
                )

            messages.success(
                request,
                'تم تعديل بيانات الإصلاح بنجاح.',
            )

            return redirect(
                'repairs:detail',
                pk=repair.pk,
            )

    else:
        form = RepairForm(
            instance=repair,
            shop=request.shop,
        )

    return render(
        request,
        'repairs/repair_form.html',
        {
            'form': form,
            'title': 'تعديل الإصلاح',
            'button_text': 'حفظ التعديلات',
            'repair': repair,
        },
    )


@tenant_required
def repair_delete(request, pk):
    repair = get_object_or_404(
        Repair.objects.filter(shop=request.shop, is_void=False),
        pk=pk,
    )

    if request.method == 'POST':
        with transaction.atomic():
            original = JournalEntry.objects.filter(
                shop=request.shop,
                source_key__startswith=f'repair:{repair.pk}:v',
                status=JournalEntry.Status.POSTED,
            ).order_by('-number').first()
            if original:
                reverse_journal_entry(
                    entry=original,
                    created_by=request.user,
                    reason='إلغاء عملية الصيانة',
                )
            repair.is_void = True
            repair.save(update_fields=('is_void',))

        messages.success(
            request,
            'تم حذف الإصلاح بنجاح.',
        )

        return redirect('repairs:list')

    return render(
        request,
        'repairs/repair_confirm_delete.html',
        {
            'repair': repair,
        },
  
    )
