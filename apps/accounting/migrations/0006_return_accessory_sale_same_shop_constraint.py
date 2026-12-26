from django.db import migrations


FORWARD_SQL = """
ALTER TABLE accessories_accessorysale
    ADD CONSTRAINT accessory_sale_id_shop_uniq UNIQUE (id, shop_id);
ALTER TABLE returns_return
    ADD CONSTRAINT return_accessory_sale_same_shop_fk
    FOREIGN KEY (accessory_sale_id, shop_id)
    REFERENCES accessories_accessorysale (id, shop_id);
"""

REVERSE_SQL = """
ALTER TABLE returns_return
    DROP CONSTRAINT return_accessory_sale_same_shop_fk;
ALTER TABLE accessories_accessorysale
    DROP CONSTRAINT accessory_sale_id_shop_uniq;
"""


class Migration(migrations.Migration):
    dependencies = [
        ('accounting', '0005_party_payment_same_shop_constraints'),
        ('accessories', '0007_accessorysale_customer'),
        ('returns', '0005_return_accessory_sale_return_cash_refund_and_more'),
    ]

    operations = [
        migrations.RunSQL(FORWARD_SQL, REVERSE_SQL),
    ]
