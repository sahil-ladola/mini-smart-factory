
import sqlite3

DB_PATH = "factory.db"


def create_database():
    connection = sqlite3.connect(DB_PATH)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS machine_data (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts TEXT,
            machine TEXT,
            product_type TEXT,
            state TEXT,
            air_temp_k REAL,
            process_temp_k REAL,
            rpm INTEGER,
            torque_nm REAL,
            tool_wear_min INTEGER,
            failure_cause TEXT,
            part_produced INTEGER,
            part_good INTEGER
        )
    """)

    connection.commit()
    connection.close()


if __name__ == "__main__":
    create_database()
    print("Database initialized successfully.")
