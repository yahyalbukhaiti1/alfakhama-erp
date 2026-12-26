from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone

from apps.products.models import Product
from apps.sales.models import Sale
from apps.tenants.context import tenant_required


# ==========================================================
# تنسيق Excel
# ==========================================================

def style_sheet(ws):
    """تنسيق ورقة Excel."""

    header_fill = PatternFill(
        fill_type="solid",
        fgColor="198754",
    )

    header_font = Font(
        bold=True,
        color="FFFFFF",
    )

    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(
            horizontal="center",
            vertical="center",
        )

    for column_cells in ws.columns:
        max_length = 0

        column_letter = get_column_letter(
            column_cells[0].column
        )

        for cell in column_cells:
            if cell.value is not None:
                max_length = max(
                    max_length,
                    len(str(cell.value)),
                )

        ws.column_dimensions[column_letter].width = min(
            max(max_length + 3, 12),
            40,
        )

    ws.freeze_panes = "A2"


# ==========================================================
# استجابة تحميل Excel
# ==========================================================

def create_excel_response(workbook, filename):
    """إنشاء استجابة تحميل ملف Excel."""

    response = HttpResponse(
        content_type=(
            "application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet"
        )
    )

    response["Content-Disposition"] = (
        f'attachment; filename="{filename}"'
    )

    workbook.save(response)

    return response


# ==========================================================
# صفحة التصدير
# ==========================================================

@tenant_required
def export_dashboard(request):
    """صفحة التصدير إلى Excel."""

    return render(
        request,
        "import_export/dashboard.html",
    )


# ==========================================================
# تصدير المنتجات
# ==========================================================

@tenant_required
def export_products_excel(request):
    """تصدير المنتجات إلى Excel."""

    workbook = Workbook()

    ws = workbook.active
    ws.title = "المنتجات"

    headers = [
        "الرقم",
        "اسم المنتج",
        "الماركة",
        "اللون",
        "التخزين",
        "سعر الشراء",
        "سعر البيع",
        "الكمية",
        "الحالة",
        "الملاحظات",
        "تاريخ الإضافة",
    ]

    ws.append(headers)

    products = Product.objects.filter(shop=request.shop).select_related(
        "brand"
    )

    for product in products:
        ws.append([
            product.id,
            product.name,
            product.brand.name if product.brand else "",
            product.color or "",
            product.storage or "",
            product.buy_price,
            product.sell_price,
            product.quantity,
            product.condition or "",
            product.notes or "",
            (
                product.created_at.strftime(
                    "%Y-%m-%d %H:%M"
                )
                if product.created_at
                else ""
            ),
        ])

    style_sheet(ws)

    filename = (
        f"products_"
        f"{timezone.localdate().strftime('%Y-%m-%d')}.xlsx"
    )

    return create_excel_response(
        workbook,
        filename,
    )


# ==========================================================
# جميع المبيعات
# ==========================================================

@tenant_required
def export_sales_excel(request):
    """تصدير جميع المبيعات."""

    sales = Sale.objects.filter(shop=request.shop).select_related(
        "product",
        "invoice",
    ).all()

    return export_sales_filtered_excel(
        request,
        sales,
        "all_sales",
    )


# ==========================================================
# مبيعات اليوم
# ==========================================================

@tenant_required
def export_sales_today_excel(request):
    """تصدير مبيعات اليوم."""

    today = timezone.localdate()

    sales = Sale.objects.filter(shop=request.shop).select_related(
        "product",
        "invoice",
    ).filter(
        created_at__date=today,
    )

    return export_sales_filtered_excel(
        request,
        sales,
        f"sales_today_{today.strftime('%Y-%m-%d')}",
    )


# ==========================================================
# مبيعات الشهر الحالي
# ==========================================================

@tenant_required
def export_sales_month_excel(request):
    """تصدير مبيعات الشهر الحالي."""

    today = timezone.localdate()

    sales = Sale.objects.filter(shop=request.shop).select_related(
        "product",
        "invoice",
    ).filter(
        created_at__year=today.year,
        created_at__month=today.month,
    )

    return export_sales_filtered_excel(
        request,
        sales,
        f"sales_month_{today.strftime('%Y-%m')}",
    )


# ==========================================================
# مبيعات السنة الحالية
# ==========================================================

@tenant_required
def export_sales_year_excel(request):
    """تصدير مبيعات السنة الحالية."""

    today = timezone.localdate()

    sales = Sale.objects.filter(shop=request.shop).select_related(
        "product",
        "invoice",
    ).filter(
        created_at__year=today.year,
    )

    return export_sales_filtered_excel(
        request,
        sales,
        f"sales_year_{today.year}",
    )


# ==========================================================
# مبيعات بين تاريخين
# ==========================================================

@tenant_required
def export_sales_date_range_excel(request):
    """تصدير المبيعات بين تاريخين."""

    start_date = request.GET.get("start_date")
    end_date = request.GET.get("end_date")

    if not start_date or not end_date:
        return HttpResponse(
            "يجب تحديد تاريخ البداية وتاريخ النهاية.",
            status=400,
        )

    try:
        start = datetime.strptime(
            start_date,
            "%Y-%m-%d",
        ).date()

        end = datetime.strptime(
            end_date,
            "%Y-%m-%d",
        ).date()

    except ValueError:
        return HttpResponse(
            "صيغة التاريخ غير صحيحة.",
            status=400,
        )

    if start > end:
        return HttpResponse(
            "تاريخ البداية يجب أن يكون قبل تاريخ النهاية.",
            status=400,
        )

    sales = Sale.objects.filter(shop=request.shop).select_related(
        "product",
        "invoice",
    ).filter(
        created_at__date__gte=start,
        created_at__date__lte=end,
    )

    filename = (
        f"sales_"
        f"{start.strftime('%Y-%m-%d')}_"
        f"to_"
        f"{end.strftime('%Y-%m-%d')}"
    )

    return export_sales_filtered_excel(
        request,
        sales,
        filename,
    )


# ==========================================================
# إنشاء ملف مبيعات Excel
# ==========================================================

def export_sales_filtered_excel(
    request,
    sales,
    filename,
):
    """إنشاء ملف Excel للمبيعات المحددة."""

    workbook = Workbook()

    ws = workbook.active
    ws.title = "المبيعات"

    headers = [
        "الرقم",
        "الفاتورة",
        "المنتج",
        "الكمية",
        "سعر البيع",
        "سعر الشراء",
        "إجمالي البيع",
        "إجمالي التكلفة",
        "الربح",
        "التاريخ",
    ]

    ws.append(headers)

    for sale in sales:

        invoice_id = ""

        if sale.invoice:
            invoice_id = sale.invoice.pk

        product_name = ""

        if sale.product:
            product_name = sale.product.name

        ws.append([
            sale.id,
            invoice_id,
            product_name,
            sale.quantity,
            sale.unit_sale_price,
            sale.unit_buy_price,
            sale.total_sale,
            sale.total_cost,
            sale.profit,
            (
                sale.created_at.strftime(
                    "%Y-%m-%d %H:%M"
                )
                if sale.created_at
                else ""
            ),
        ])

    style_sheet(ws)

    filename = f"{filename}.xlsx"

    return create_excel_response(
        workbook,
        filename,
    )
