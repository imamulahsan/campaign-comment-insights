
import csv


def import_products(connection, delivery_folder):
    file_path = delivery_folder / "products.csv"

    if not file_path.exists():
        print("No products.csv found. Using existing products.")
        return

    with file_path.open(
        "r", encoding="utf-8-sig", newline=""
    ) as file:
        reader = csv.DictReader(file)

        for row in reader:
            connection.execute("""
                INSERT INTO products (
                    product_id,
                    product_name,
                    category,
                    form,
                    active_ingredient,
                    launch_date
                )
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(product_id) DO UPDATE SET
                    product_name = excluded.product_name,
                    category = excluded.category,
                    form = excluded.form,
                    active_ingredient = excluded.active_ingredient,
                    launch_date = excluded.launch_date
            """, (
                row["product_id"],
                row["product_name"],
                row["category"],
                row["form"],
                row["active_ingredient"],
                row["launch_date"]
            ))

    print("Products imported successfully.")
