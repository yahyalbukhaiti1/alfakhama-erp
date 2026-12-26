from django.db import migrations


FORWARD_SQL = """
ALTER TABLE accounting_partypayment
    ADD CONSTRAINT accounting_party_payment_entry_same_shop_fk
    FOREIGN KEY (entry_id, shop_id)
    REFERENCES accounting_journalentry (id, shop_id);
ALTER TABLE accounting_partypayment
    ADD CONSTRAINT accounting_party_payment_customer_same_shop_fk
    FOREIGN KEY (customer_id, shop_id)
    REFERENCES customers_customer (id, shop_id);
ALTER TABLE accounting_partypayment
    ADD CONSTRAINT accounting_party_payment_supplier_same_shop_fk
    FOREIGN KEY (supplier_id, shop_id)
    REFERENCES suppliers_supplier (id, shop_id);
"""

REVERSE_SQL = """
ALTER TABLE accounting_partypayment
    DROP CONSTRAINT accounting_party_payment_supplier_same_shop_fk;
ALTER TABLE accounting_partypayment
    DROP CONSTRAINT accounting_party_payment_customer_same_shop_fk;
ALTER TABLE accounting_partypayment
    DROP CONSTRAINT accounting_party_payment_entry_same_shop_fk;
"""


class Migration(migrations.Migration):
    dependencies = [
        ('accounting', '0004_partypayment'),
        ('customers', '0003_alter_customer_shop'),
        ('suppliers', '0004_alter_purchase_shop_alter_purchaseitem_shop_and_more'),
    ]

    operations = [
        migrations.RunSQL(FORWARD_SQL, REVERSE_SQL),
    ]
