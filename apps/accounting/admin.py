from django.contrib import admin

from .models import Account, AccountingProfile, JournalEntry, JournalLine, MonthlyFinanceReport, PartyPayment


@admin.register(Account)
class AccountAdmin(admin.ModelAdmin):
    list_display = ('shop', 'code', 'name', 'account_type', 'activity', 'liquidity', 'is_active')
    list_filter = ('account_type', 'activity', 'liquidity', 'is_active')
    search_fields = ('shop__name', 'code', 'name')
    readonly_fields = ('system_key', 'is_system')


class JournalLineInline(admin.TabularInline):
    model = JournalLine
    extra = 0
    can_delete = False
    readonly_fields = ('shop', 'account', 'activity', 'debit', 'credit', 'customer', 'supplier', 'memo')


@admin.register(JournalEntry)
class JournalEntryAdmin(admin.ModelAdmin):
    list_display = ('shop', 'number', 'occurred_at', 'description', 'status', 'source_key')
    list_filter = ('status', 'occurred_at')
    search_fields = ('shop__name', 'description', 'source_key')
    readonly_fields = (
        'shop', 'number', 'source_key', 'description', 'occurred_at',
        'status', 'reversal_of', 'created_by', 'created_at',
    )
    inlines = (JournalLineInline,)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(AccountingProfile)
class AccountingProfileAdmin(admin.ModelAdmin):
    list_display = ('shop', 'opening_entry', 'initialized_at')
    readonly_fields = ('shop', 'opening_entry', 'initialized_at', 'updated_at')

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(MonthlyFinanceReport)
class MonthlyFinanceReportAdmin(admin.ModelAdmin):
    list_display = ('shop', 'period', 'generated_at')
    readonly_fields = ('shop', 'period', 'snapshot', 'excel_file', 'generated_at')

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(PartyPayment)
class PartyPaymentAdmin(admin.ModelAdmin):
    list_display = ('shop', 'kind', 'customer', 'supplier', 'amount', 'entry', 'created_at')
    list_filter = ('kind', 'created_at')
    search_fields = ('external_ref', 'customer__name', 'supplier__name')
    readonly_fields = (
        'shop', 'kind', 'customer', 'supplier', 'entry', 'external_ref',
        'amount', 'allocations', 'created_by', 'created_at',
    )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
