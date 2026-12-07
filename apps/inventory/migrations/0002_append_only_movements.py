from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("inventory", "0001_initial")]

    operations = [
        migrations.RunSQL(
            sql="""
                CREATE FUNCTION stokku_reject_movement_mutation() RETURNS trigger
                LANGUAGE plpgsql AS $$
                BEGIN
                    RAISE EXCEPTION 'Riwayat pergerakan stok tidak dapat diubah atau dihapus.'
                        USING ERRCODE = '23514';
                END;
                $$;
                CREATE TRIGGER stock_movement_append_only
                BEFORE UPDATE OR DELETE ON inventory_stockmovement
                FOR EACH ROW EXECUTE FUNCTION stokku_reject_movement_mutation();
            """,
            reverse_sql="""
                DROP TRIGGER stock_movement_append_only ON inventory_stockmovement;
                DROP FUNCTION stokku_reject_movement_mutation();
            """,
        )
    ]
