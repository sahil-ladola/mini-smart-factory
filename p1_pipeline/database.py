
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent / "factory.db"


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

def insert_message(message):
    connection = sqlite3.connect(DB_PATH)

    connection.execute(
        """
        INSERT INTO machine_data (
            ts, machine, product_type, state,
            air_temp_k, process_temp_k, rpm, torque_nm,
            tool_wear_min, failure_cause, part_produced, part_good
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            message["ts"],
            message["machine"],
            message["product_type"],
            message["state"],
            message["air_temp_k"],
            message["process_temp_k"],
            message["rpm"],
            message["torque_nm"],
            message["tool_wear_min"],
            message["failure_cause"],
            message["part_produced"],
            message["part_good"]
        )
    )
    connection.commit()
    connection.close()

if __name__ == "__main__":
    create_database()
    print("Database initialized successfully.")
