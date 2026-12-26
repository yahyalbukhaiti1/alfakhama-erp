from django.db import migrations


FORWARD_SQL = """
ALTER TABLE accounting_stockadjustment
    ADD CONSTRAINT accounting_stock_adjustment_entry_same_shop_fk
    FOREIGN KEY (entry_id, shop_id)
    REFERENCES accounting_journalentry (id, shop_id);

CREATE FUNCTION accounting_protect_stock_adjustment()
RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'Stock adjustments are immutable audit records';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER accounting_stock_adjustment_immutable
BEFORE UPDATE OR DELETE ON accounting_stockadjustment
FOR EACH ROW
EXECUTE FUNCTION accounting_protect_stock_adjustment();
"""

REVERSE_SQL = """
DROP TRIGGER accounting_stock_adjustment_immutable ON accounting_stockadjustment;
DROP FUNCTION accounting_protect_stock_adjustment();
ALTER TABLE accounting_stockadjustment
    DROP CONSTRAINT accounting_stock_adjustment_entry_same_shop_fk;
"""


class Migration(migrations.Migration):
    dependencies = [
        ('accounting', '0007_stockadjustment'),
    ]

    operations = [
        migrations.RunSQL(FORWARD_SQL, REVERSE_SQL),
    ]
