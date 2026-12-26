from django.db import migrations


FORWARD_SQL = """
ALTER TABLE accounting_journalline
    ADD CONSTRAINT accounting_line_entry_same_shop_fk
    FOREIGN KEY (entry_id, shop_id)
    REFERENCES accounting_journalentry (id, shop_id);
ALTER TABLE accounting_journalline
    ADD CONSTRAINT accounting_line_account_same_shop_fk
    FOREIGN KEY (account_id, shop_id)
    REFERENCES accounting_account (id, shop_id);
ALTER TABLE accounting_journalline
    ADD CONSTRAINT accounting_line_customer_same_shop_fk
    FOREIGN KEY (customer_id, shop_id)
    REFERENCES customers_customer (id, shop_id);
ALTER TABLE accounting_journalline
    ADD CONSTRAINT accounting_line_supplier_same_shop_fk
    FOREIGN KEY (supplier_id, shop_id)
    REFERENCES suppliers_supplier (id, shop_id);
ALTER TABLE accounting_journalentry
    ADD CONSTRAINT accounting_reversal_same_shop_fk
    FOREIGN KEY (reversal_of_id, shop_id)
    REFERENCES accounting_journalentry (id, shop_id);
ALTER TABLE accounting_accountingprofile
    ADD CONSTRAINT accounting_profile_opening_same_shop_fk
    FOREIGN KEY (opening_entry_id, shop_id)
    REFERENCES accounting_journalentry (id, shop_id);

CREATE FUNCTION accounting_assert_journal_balanced(target_entry_id bigint)
RETURNS void AS $$
DECLARE
    entry_status varchar(8);
    line_count bigint;
    debit_total numeric;
    credit_total numeric;
BEGIN
    SELECT status INTO entry_status
    FROM accounting_journalentry
    WHERE id = target_entry_id;

    IF NOT FOUND OR entry_status <> 'posted' THEN
        RETURN;
    END IF;

    SELECT COUNT(*), COALESCE(SUM(debit), 0), COALESCE(SUM(credit), 0)
    INTO line_count, debit_total, credit_total
    FROM accounting_journalline
    WHERE entry_id = target_entry_id;

    IF line_count < 2 OR debit_total <> credit_total THEN
        RAISE EXCEPTION 'Posted journal entry % must have at least two balanced lines', target_entry_id;
    END IF;
END;
$$ LANGUAGE plpgsql;

CREATE FUNCTION accounting_check_entry_balance_trigger()
RETURNS trigger AS $$
BEGIN
    PERFORM accounting_assert_journal_balanced(NEW.id);
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

CREATE CONSTRAINT TRIGGER accounting_entry_must_balance
AFTER INSERT OR UPDATE ON accounting_journalentry
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW
EXECUTE FUNCTION accounting_check_entry_balance_trigger();

CREATE FUNCTION accounting_check_line_balance_trigger()
RETURNS trigger AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        PERFORM accounting_assert_journal_balanced(OLD.entry_id);
        RETURN NULL;
    END IF;

    PERFORM accounting_assert_journal_balanced(NEW.entry_id);
    IF TG_OP = 'UPDATE' AND OLD.entry_id <> NEW.entry_id THEN
        PERFORM accounting_assert_journal_balanced(OLD.entry_id);
    END IF;
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

CREATE CONSTRAINT TRIGGER accounting_lines_must_balance
AFTER INSERT OR UPDATE OR DELETE ON accounting_journalline
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW
EXECUTE FUNCTION accounting_check_line_balance_trigger();

CREATE FUNCTION accounting_protect_posted_entry()
RETURNS trigger AS $$
BEGIN
    IF OLD.status = 'posted' THEN
        RAISE EXCEPTION 'Posted journal entries are immutable; create a reversal instead';
    END IF;
    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER accounting_posted_entry_immutable
BEFORE UPDATE OR DELETE ON accounting_journalentry
FOR EACH ROW
EXECUTE FUNCTION accounting_protect_posted_entry();

CREATE FUNCTION accounting_protect_posted_line()
RETURNS trigger AS $$
DECLARE
    target_entry_id bigint;
BEGIN
    IF TG_OP = 'DELETE' THEN
        target_entry_id := OLD.entry_id;
    ELSE
        target_entry_id := NEW.entry_id;
    END IF;

    IF EXISTS (
        SELECT 1 FROM accounting_journalentry
        WHERE id = target_entry_id AND status = 'posted'
    ) OR (
        TG_OP = 'UPDATE' AND EXISTS (
            SELECT 1 FROM accounting_journalentry
            WHERE id = OLD.entry_id AND status = 'posted'
        )
    ) THEN
        RAISE EXCEPTION 'Lines of posted journal entries are immutable; create a reversal instead';
    END IF;

    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER accounting_posted_line_immutable
BEFORE INSERT OR UPDATE OR DELETE ON accounting_journalline
FOR EACH ROW
EXECUTE FUNCTION accounting_protect_posted_line();
"""

REVERSE_SQL = """
DROP TRIGGER accounting_lines_must_balance ON accounting_journalline;
DROP TRIGGER accounting_entry_must_balance ON accounting_journalentry;
DROP FUNCTION accounting_check_line_balance_trigger();
DROP FUNCTION accounting_check_entry_balance_trigger();
DROP FUNCTION accounting_assert_journal_balanced(bigint);
DROP TRIGGER accounting_posted_line_immutable ON accounting_journalline;
DROP TRIGGER accounting_posted_entry_immutable ON accounting_journalentry;
DROP FUNCTION accounting_protect_posted_line();
DROP FUNCTION accounting_protect_posted_entry();
ALTER TABLE accounting_accountingprofile
    DROP CONSTRAINT accounting_profile_opening_same_shop_fk;
ALTER TABLE accounting_journalentry
    DROP CONSTRAINT accounting_reversal_same_shop_fk;
ALTER TABLE accounting_journalline
    DROP CONSTRAINT accounting_line_supplier_same_shop_fk;
ALTER TABLE accounting_journalline
    DROP CONSTRAINT accounting_line_customer_same_shop_fk;
ALTER TABLE accounting_journalline
    DROP CONSTRAINT accounting_line_account_same_shop_fk;
ALTER TABLE accounting_journalline
    DROP CONSTRAINT accounting_line_entry_same_shop_fk;
"""


class Migration(migrations.Migration):
    dependencies = [
        ('accounting', '0001_initial'),
        ('customers', '0003_alter_customer_shop'),
        ('suppliers', '0004_alter_purchase_shop_alter_purchaseitem_shop_and_more'),
        ('tenants', '0002_shop_composite_relationship_constraints'),
    ]

    operations = [
        migrations.RunSQL(FORWARD_SQL, REVERSE_SQL),
    ]
