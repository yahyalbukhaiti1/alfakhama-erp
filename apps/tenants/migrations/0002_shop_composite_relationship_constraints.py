from django.db import migrations


# Redundant (id, shop_id) keys let PostgreSQL enforce tenant consistency even
# when data is written outside Django's model save() methods.
FORWARD_SQL = """
ALTER TABLE products_brand ADD CONSTRAINT products_brand_id_shop_uniq UNIQUE (id, shop_id);
ALTER TABLE products_product ADD CONSTRAINT products_product_id_shop_uniq UNIQUE (id, shop_id);
ALTER TABLE accessories_accessory ADD CONSTRAINT accessories_accessory_id_shop_uniq UNIQUE (id, shop_id);
ALTER TABLE invoices_invoice ADD CONSTRAINT invoices_invoice_id_shop_uniq UNIQUE (id, shop_id);
ALTER TABLE invoices_invoiceitem ADD CONSTRAINT invoices_invoiceitem_id_shop_uniq UNIQUE (id, shop_id);
ALTER TABLE customers_customer ADD CONSTRAINT customers_customer_id_shop_uniq UNIQUE (id, shop_id);
ALTER TABLE suppliers_supplier ADD CONSTRAINT suppliers_supplier_id_shop_uniq UNIQUE (id, shop_id);
ALTER TABLE suppliers_purchase ADD CONSTRAINT suppliers_purchase_id_shop_uniq UNIQUE (id, shop_id);

ALTER TABLE products_product ADD CONSTRAINT product_brand_same_shop_fk
    FOREIGN KEY (brand_id, shop_id) REFERENCES products_brand (id, shop_id);
ALTER TABLE sales_sale ADD CONSTRAINT sale_product_same_shop_fk
    FOREIGN KEY (product_id, shop_id) REFERENCES products_product (id, shop_id);
ALTER TABLE sales_sale ADD CONSTRAINT sale_invoice_same_shop_fk
    FOREIGN KEY (invoice_id, shop_id) REFERENCES invoices_invoice (id, shop_id);
ALTER TABLE accessories_accessorysale ADD CONSTRAINT accessory_sale_item_same_shop_fk
    FOREIGN KEY (accessory_id, shop_id) REFERENCES accessories_accessory (id, shop_id);
ALTER TABLE accessories_accessorysale ADD CONSTRAINT accessory_sale_invoice_same_shop_fk
    FOREIGN KEY (invoice_id, shop_id) REFERENCES invoices_invoice (id, shop_id);
ALTER TABLE invoices_invoice ADD CONSTRAINT invoice_customer_same_shop_fk
    FOREIGN KEY (customer_id, shop_id) REFERENCES customers_customer (id, shop_id);
ALTER TABLE invoices_invoiceitem ADD CONSTRAINT invoice_item_invoice_same_shop_fk
    FOREIGN KEY (invoice_id, shop_id) REFERENCES invoices_invoice (id, shop_id);
ALTER TABLE invoices_invoiceitem ADD CONSTRAINT invoice_item_product_same_shop_fk
    FOREIGN KEY (product_id, shop_id) REFERENCES products_product (id, shop_id);
ALTER TABLE invoices_invoiceitem ADD CONSTRAINT invoice_item_accessory_same_shop_fk
    FOREIGN KEY (accessory_id, shop_id) REFERENCES accessories_accessory (id, shop_id);
ALTER TABLE suppliers_purchase ADD CONSTRAINT purchase_supplier_same_shop_fk
    FOREIGN KEY (supplier_id, shop_id) REFERENCES suppliers_supplier (id, shop_id);
ALTER TABLE suppliers_purchaseitem ADD CONSTRAINT purchase_item_purchase_same_shop_fk
    FOREIGN KEY (purchase_id, shop_id) REFERENCES suppliers_purchase (id, shop_id);
ALTER TABLE suppliers_purchaseitem ADD CONSTRAINT purchase_item_product_same_shop_fk
    FOREIGN KEY (product_id, shop_id) REFERENCES products_product (id, shop_id);
ALTER TABLE suppliers_purchaseitem ADD CONSTRAINT purchase_item_accessory_same_shop_fk
    FOREIGN KEY (accessory_id, shop_id) REFERENCES accessories_accessory (id, shop_id);
ALTER TABLE returns_return ADD CONSTRAINT return_invoice_same_shop_fk
    FOREIGN KEY (invoice_id, shop_id) REFERENCES invoices_invoice (id, shop_id);
ALTER TABLE returns_return ADD CONSTRAINT return_invoice_item_same_shop_fk
    FOREIGN KEY (invoice_item_id, shop_id) REFERENCES invoices_invoiceitem (id, shop_id);
ALTER TABLE returns_return ADD CONSTRAINT return_product_same_shop_fk
    FOREIGN KEY (product_id, shop_id) REFERENCES products_product (id, shop_id);
ALTER TABLE returns_return ADD CONSTRAINT return_accessory_same_shop_fk
    FOREIGN KEY (accessory_id, shop_id) REFERENCES accessories_accessory (id, shop_id);
"""

REVERSE_SQL = """
ALTER TABLE returns_return DROP CONSTRAINT return_accessory_same_shop_fk;
ALTER TABLE returns_return DROP CONSTRAINT return_product_same_shop_fk;
ALTER TABLE returns_return DROP CONSTRAINT return_invoice_item_same_shop_fk;
ALTER TABLE returns_return DROP CONSTRAINT return_invoice_same_shop_fk;
ALTER TABLE suppliers_purchaseitem DROP CONSTRAINT purchase_item_accessory_same_shop_fk;
ALTER TABLE suppliers_purchaseitem DROP CONSTRAINT purchase_item_product_same_shop_fk;
ALTER TABLE suppliers_purchaseitem DROP CONSTRAINT purchase_item_purchase_same_shop_fk;
ALTER TABLE suppliers_purchase DROP CONSTRAINT purchase_supplier_same_shop_fk;
ALTER TABLE invoices_invoiceitem DROP CONSTRAINT invoice_item_accessory_same_shop_fk;
ALTER TABLE invoices_invoiceitem DROP CONSTRAINT invoice_item_product_same_shop_fk;
ALTER TABLE invoices_invoiceitem DROP CONSTRAINT invoice_item_invoice_same_shop_fk;
ALTER TABLE invoices_invoice DROP CONSTRAINT invoice_customer_same_shop_fk;
ALTER TABLE accessories_accessorysale DROP CONSTRAINT accessory_sale_invoice_same_shop_fk;
ALTER TABLE accessories_accessorysale DROP CONSTRAINT accessory_sale_item_same_shop_fk;
ALTER TABLE sales_sale DROP CONSTRAINT sale_invoice_same_shop_fk;
ALTER TABLE sales_sale DROP CONSTRAINT sale_product_same_shop_fk;
ALTER TABLE products_product DROP CONSTRAINT product_brand_same_shop_fk;

ALTER TABLE suppliers_purchase DROP CONSTRAINT suppliers_purchase_id_shop_uniq;
ALTER TABLE suppliers_supplier DROP CONSTRAINT suppliers_supplier_id_shop_uniq;
ALTER TABLE customers_customer DROP CONSTRAINT customers_customer_id_shop_uniq;
ALTER TABLE invoices_invoiceitem DROP CONSTRAINT invoices_invoiceitem_id_shop_uniq;
ALTER TABLE invoices_invoice DROP CONSTRAINT invoices_invoice_id_shop_uniq;
ALTER TABLE accessories_accessory DROP CONSTRAINT accessories_accessory_id_shop_uniq;
ALTER TABLE products_product DROP CONSTRAINT products_product_id_shop_uniq;
ALTER TABLE products_brand DROP CONSTRAINT products_brand_id_shop_uniq;
"""


class Migration(migrations.Migration):
    dependencies = [
        ('tenants', '0001_initial'),
        ('products', '0006_alter_brand_shop_alter_product_shop'),
        ('accessories', '0005_alter_accessory_shop_alter_accessorysale_shop'),
        ('customers', '0003_alter_customer_shop'),
        ('expenses', '0003_alter_expense_shop'),
        ('invoices', '0005_alter_invoice_shop_alter_invoiceitem_shop'),
        ('repairs', '0004_alter_repair_shop'),
        ('returns', '0004_alter_return_shop'),
        ('sales', '0004_alter_sale_shop'),
        ('suppliers', '0004_alter_purchase_shop_alter_purchaseitem_shop_and_more'),
    ]

    operations = [
        migrations.RunSQL(FORWARD_SQL, REVERSE_SQL),
    ]
