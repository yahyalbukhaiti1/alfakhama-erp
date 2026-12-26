from django.db import migrations


FORWARD_SQL = """
ALTER TABLE accessories_accessorysale
    ADD CONSTRAINT accessory_sale_customer_same_shop_fk
    FOREIGN KEY (customer_id, shop_id)
    REFERENCES customers_customer (id, shop_id);
ALTER TABLE repairs_repair
    ADD CONSTRAINT repair_customer_same_shop_fk
    FOREIGN KEY (customer_id, shop_id)
    REFERENCES customers_customer (id, shop_id);
"""

REVERSE_SQL = """
ALTER TABLE repairs_repair
    DROP CONSTRAINT repair_customer_same_shop_fk;
ALTER TABLE accessories_accessorysale
    DROP CONSTRAINT accessory_sale_customer_same_shop_fk;
"""


class Migration(migrations.Migration):
    dependencies = [
        ('accounting', '0002_postgres_tenant_and_balanced_entry_constraints'),
        ('accessories', '0007_accessorysale_customer'),
        ('repairs', '0005_repair_customer_repair_is_void'),
        ('customers', '0003_alter_customer_shop'),
    ]

    operations = [
        migrations.RunSQL(FORWARD_SQL, REVERSE_SQL),
    ]
