import sqlite3
import os

# Resolve backend/tailor_tally.db relative to this script so it works from any CWD
BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_FILE = os.path.join(BACKEND_DIR, "tailor_tally.db")

def add_column_if_not_exists(cursor, table, column, definition):
    try:
        # Check if column exists
        cursor.execute(f"SELECT {column} FROM {table} LIMIT 1")
    except sqlite3.OperationalError:
        # Column likely doesn't exist
        print(f"Adding column '{column}' to table '{table}'...")
        try:
            cursor.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
            print(f"Successfully added {column}.")
            return True
        except Exception as e:
            print(f"Error adding column {column}: {e}")
            return False
    except Exception as e:
        print(f"Error checking column {column}: {e}")
        return False
        
    return False

def create_index_if_not_exists(cursor, index_name, table, column):
    try:
        cursor.execute(f"CREATE INDEX IF NOT EXISTS {index_name} ON {table} ({column})")
        return True
    except Exception as e:
        print(f"Error creating index {index_name} on {table}({column}): {e}")
        return False

def update_database_schema(db_path=DB_FILE):
    if not os.path.exists(db_path):
        print(f"Database file '{db_path}' not found. Skipping schema update.")
        return False

    print(f"Checking for schema updates in: {db_path}")
    
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()

        # --- Safe, idempotent column additions (nullable only) ---
        # 1. orders: given_cloth (Float)
        add_column_if_not_exists(cursor, "orders", "given_cloth", "FLOAT")
        
        # 1b. orders: slip_no (String)
        add_column_if_not_exists(cursor, "orders", "slip_no", "VARCHAR")
        
        # 2. order_lines: given_cloth (Float)
        add_column_if_not_exists(cursor, "order_lines", "given_cloth", "FLOAT")
        
        # 3. order_lines: school_id (Integer)
        add_column_if_not_exists(cursor, "order_lines", "school_id", "INTEGER")

        # 4. order_lines: group_id (String)
        add_column_if_not_exists(cursor, "order_lines", "group_id", "VARCHAR")

        # 5. tailors: email (String)
        add_column_if_not_exists(cursor, "tailors", "email", "VARCHAR")

        # --- Safe, idempotent performance indexes on foreign keys & filter columns ---
        indexes = [
            ("ix_sizes_product_id", "sizes", "product_id"),
            ("ix_material_rules_size_id", "material_rules", "size_id"),
            ("ix_orders_tailor_id", "orders", "tailor_id"),
            ("ix_orders_status", "orders", "status"),
            ("ix_orders_created_at", "orders", "created_at"),
            ("ix_order_lines_order_id", "order_lines", "order_id"),
            ("ix_order_lines_product_id", "order_lines", "product_id"),
            ("ix_order_lines_size_id", "order_lines", "size_id"),
            ("ix_order_lines_school_id", "order_lines", "school_id"),
            ("ix_deliveries_order_line_id", "deliveries", "order_line_id"),
        ]
        for idx_name, tbl, col in indexes:
            create_index_if_not_exists(cursor, idx_name, tbl, col)

        conn.commit()
        conn.close()
        print("Schema check/update completed.")
        return True
        
    except Exception as e:
        print(f"An error occurred during schema update: {e}")
        return False

def main():
    update_database_schema(DB_FILE)

if __name__ == "__main__":
    main()
