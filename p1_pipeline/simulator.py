import pandas as pd
import random
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

import paho.mqtt.client as mqtt
from paho.mqtt.enums import CallbackAPIVersion

from p1_pipeline.publisher import publish_message

BROKER_HOST = "127.0.0.1"
BROKER_PORT = 1883

DATA_PATH = Path(__file__).parent / "data" / "ai4i2020.csv" # get data

MACHINES = {"M1": "L", "M2": "M", "M3": "H"} # three machines with different product types

FAILURE_PRIORITY = ["TWF", "HDF", "PWF", "OSF", "RNF"] # failure causes in order of priority
REPAIR_MINUTES = {
    "TWF": (10, 20),
    "HDF": (20, 40),
    "PWF": (30, 60),
    "OSF": (15, 30),
    "RNF": (5, 15),
    "UNKNOWN": (10, 20),
} # repair time ranges for each failure cause

FAILURE_SAMPLE_RATE = 0.1 # probability of a failure occurring in a tick
PART_PROBABILITY = 0.95 # probability of producing a part in a tick
SCRAP_RATE = 0.01 # probability of producing a scrap part when the tool is not worn
SCRAP_RATE_WORN = 0.05 # probability of producing a scrap part when the tool is worn
WORN_TOOL_MIN = 200 # minimum tool wear before a part is considered worn

START_TIME = datetime(2026, 11, 30, 6, 0) # start time of the simulation
TICK = timedelta(minutes=1) # duration of each tick
NUM_TICKS = 10080 # number of ticks in the simulation
RANDOM_SEED = 18 # random seed for reproducibility

SENSOR_COLUMNS = {
    "air_temp_k": "Air temperature [K]",
    "process_temp_k": "Process temperature [K]",
    "rpm": "Rotational speed [rpm]",
    "torque_nm": "Torque [Nm]",
    "tool_wear_min": "Tool wear [min]",
} # sensor column mappings, message field names to CSV column names

def load_machine_rows(df, product_type):
    """Return all rows of one product type, sorted by tool wear, as a list of dicts."""
    rows = df[df["Type"] == product_type]
    rows = rows.sort_values("Tool wear [min]")
    return rows.to_dict("records")

def get_failure_cause(row):
    """Return the first failure type set in the row, by priority, or 'UNKNOWN'."""
    for cause in FAILURE_PRIORITY:
        if row[cause] == 1:
            return cause
    return "UNKNOWN"

class Machine:
    def __init__(self, name, product_type, rows):
        self.name = name
        self.product_type = product_type
        self.rows = rows
        self.index = 0
        self.state = "running"
        self.stopped_until = None
        self.cause = None

    def next_message(self, sim_time):
        """Update the state for this tick and return the message to publish."""
        # A failure lasts exactly one tick, then the repair (stopped) begins
        if self.state == "failure":
            self.state = "stopped"

        if self.state == "stopped":
            if sim_time < self.stopped_until:
                return self.build_message(sim_time)
            # Repair finished: back to running, continue with a new row below
            self.state = "running"
            self.cause = None

        row = self.next_row() # get the next row for this tick

        while row["Machine failure"] == 1 and random.random() >= FAILURE_SAMPLE_RATE:
            row = self.next_row() # skip this row if the failure is not sampled

        if row["Machine failure"] == 1:
            self.state = "failure"
            self.cause = get_failure_cause(row) # get the failure cause for this row
            if self.cause == "TWF":
                self.index = 0  # Reset the index to the beginning of the rows
            low, high = REPAIR_MINUTES[self.cause] # get the repair time range for this cause
            self.stopped_until = sim_time + timedelta(minutes=random.randint(low, high)) # set the time until which the machine is stopped
            return self.build_message(sim_time, row) 

        part_produced = random.random() < PART_PROBABILITY # determine if a part is produced 
        if row["Tool wear [min]"] > WORN_TOOL_MIN: # if the tool is worn, use the higher scrap rate
            scrap_rate = SCRAP_RATE_WORN
        else:
            scrap_rate = SCRAP_RATE
        part_good = part_produced and random.random() >= scrap_rate # determine if the part is good or scrap
        return self.build_message(sim_time, row, part_produced, part_good)

    def next_row(self):
        """Return the next row; start again from the first row at the end (new tool)."""
        row = self.rows[self.index]
        self.index = (self.index + 1) % len(self.rows)
        return row

    def build_message(self, sim_time, row=None, part_produced=False, part_good=False):
        """Build a message with the same fields every time; sensors are None without a row."""
        message = {
            "ts": sim_time.isoformat(),
            "machine": self.name,
            "product_type": self.product_type,
            "state": self.state,
        }
        for field, column in SENSOR_COLUMNS.items():
            message[field] = row[column] if row is not None else None
        message["failure_cause"] = self.cause
        message["part_produced"] = part_produced
        message["part_good"] = part_good
        return message

    
def main():
    df = pd.read_csv(DATA_PATH)
    random.seed(RANDOM_SEED) # set the random seed for reproducibility

    mqttc = mqtt.Client(CallbackAPIVersion.VERSION2)

    mqttc.connect(BROKER_HOST, BROKER_PORT)

    mqttc.loop_start()

    machines = [
        Machine(name, product_type, load_machine_rows(df, product_type))
        for name, product_type in MACHINES.items()
    ]

    state_counts = {machine.name: Counter() for machine in machines} # initialize a counter for each machine to track the number of ticks in each state
    sim_time = START_TIME

    for _ in range(NUM_TICKS):
        for machine in machines:
            message = machine.next_message(sim_time)
            publish_message(mqttc, message)
            state_counts[machine.name][message["state"]] += 1
            #if message["state"] == "failure":
            #    print(message)
        sim_time += TICK

    mqttc.disconnect()
    mqttc.loop_stop()

    print()
    for name, counts in state_counts.items():
        print(name, dict(counts))

if __name__ == "__main__":
    main()