from pathlib import Path
import pandas as pd

DATA_PATH = Path(__file__).parent / "data" / "ai4i2020.csv"

MACHINES = {"M1": "L", "M2": "M", "M3": "H"}

def load_machine_rows(df, product_type):
    """Return all rows of one product type, sorted by tool wear, as a list of dicts."""
    rows = df[df["Type"] == product_type]
    rows = rows.sort_values("Tool wear [min]")
    return rows.to_dict("records")

def main():
    df = pd.read_csv(DATA_PATH)

    for machine, product_type in MACHINES.items():
        rows = load_machine_rows(df, product_type)
        failures = sum(1 for row in rows if row["Machine failure"] == 1)

        print(f"{machine} (type {product_type}): {len(rows)} rows, {failures} failures")
        print("  first row:", rows[0])
        print("  second row:", rows[1])
        print()
        
if __name__ == "__main__":
    main()