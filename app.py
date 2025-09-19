# app.py
import streamlit as st
import pandas as pd
from pulp import LpProblem, LpVariable, LpMinimize, lpSum, LpBinary, value

st.set_page_config(page_title="Supply Chain MILP", layout="wide")
st.title("Supply Chain Optimization (MILP) — Streamlit Demo")

st.markdown("Enter small datasets in the form, or upload CSV files (see instructions below).")

# --- Helper: parse comma input ---
def parse_list(s):
    return [x.strip() for x in s.split(",") if x.strip()]

# --- Sidebar: choose input mode ---
mode = st.sidebar.selectbox("Input mode", ["Form (small examples)", "Upload CSVs"])

# Common parameters
truck_capacity = st.sidebar.number_input("Truck capacity (per truck)", min_value=1, value=100)
use_storage = st.sidebar.checkbox("Include storage/warehouse balance constraints", value=True)

if mode == "Form (small examples)":
    st.header("Define sets (form)")

    warehouses = parse_list(st.text_input("Warehouses (comma-separated)", "W1,W2"))
    customers = parse_list(st.text_input("Customers (comma-separated)", "C1,C2"))
    num_periods = st.number_input("Number of time periods", min_value=1, max_value=10, value=2, step=1)
    times = list(range(1, int(num_periods)+1))

    st.subheader("Costs & capacities (defaults shown)")
    shipping_cost_default = st.number_input("Default shipping cost per unit", value=2)
    truck_cost_default = st.number_input("Default truck fixed cost", value=50)
    storage_cost_default = st.number_input("Default storage cost per unit per period", value=1)

    # build cost dicts with defaults (user may later upload CSV to override)
    shipping_cost = {(i, j, t): shipping_cost_default for i in warehouses for j in customers for t in times}
    truck_cost = {(i, j, t): truck_cost_default for i in warehouses for j in customers for t in times}
    storage_cost = {(i, t): storage_cost_default for i in warehouses for t in times}

    # Incoming inventory (per warehouse per time)
    st.subheader("Incoming inventory per warehouse per period")
    incoming = {}
    for i in warehouses:
        cols = st.columns(len(times))
        for idx, t in enumerate(times):
            incoming[(i, t)] = cols[idx].number_input(f"{i} t={t}", key=f"in_{i}_{t}", min_value=0, value=0)

    # Warehouse capacities
    st.subheader("Warehouse capacities (max storage)")
    warehouse_capacity = {}
    for i in warehouses:
        warehouse_capacity[i] = st.number_input(f"Capacity {i}", min_value=0, value=500, key=f"cap_{i}")

    # Delivery windows and demand
    st.subheader("Customer demand & delivery windows")
    demand = {}
    delivery_window = {}
    for j in customers:
        st.markdown(f"**Customer {j}**")
        start = st.number_input(f"{j} window start (1..{len(times)})", min_value=1, max_value=len(times), value=1, key=f"start_{j}")
        end = st.number_input(f"{j} window end (1..{len(times)})", min_value=1, max_value=len(times), value=len(times), key=f"end_{j}")
        for t in times:
            demand[(j, t)] = st.number_input(f"Demand {j} t={t}", min_value=0, value=0, key=f"d_{j}_{t}")
            delivery_window[(j, t)] = (start, end)

elif mode == "Upload CSVs":
    st.header("Upload CSV files")
    st.markdown("Required CSVs (simple formats):")
    st.markdown("- `warehouses.csv` : column `warehouse` (list)\n- `customers.csv` : column `customer`\n- `times.csv` : column `t` (1..T) or just specify T in the box below\n- `demand.csv` : columns `customer,t,demand`\n- `incoming.csv` : columns `warehouse,t,incoming`\n- `warehouse_capacity.csv` : columns `warehouse,capacity`\n- Optional: `shipping_cost.csv` : `warehouse,customer,t,cost`\n- Optional: `truck_cost.csv` : `warehouse,customer,t,cost`\n- Optional: `storage_cost.csv` : `warehouse,t,cost`")

    # Upload files
    w_up = st.file_uploader("warehouses.csv", type="csv")
    c_up = st.file_uploader("customers.csv", type="csv")
    t_up = st.file_uploader("times.csv (optional)", type="csv")
    demand_up = st.file_uploader("demand.csv", type="csv")
    incoming_up = st.file_uploader("incoming.csv", type="csv")
    wc_up = st.file_uploader("warehouse_capacity.csv", type="csv")

    # optional costs
    ship_up = st.file_uploader("shipping_cost.csv (optional)", type="csv")
    truck_up = st.file_uploader("truck_cost.csv (optional)", type="csv")
    stor_up = st.file_uploader("storage_cost.csv (optional)", type="csv")

    # fallback defaults
    default_shipping_cost = st.number_input("Default shipping cost per unit (if not provided)", value=2)
    default_truck_cost = st.number_input("Default truck fixed cost (if not provided)", value=50)
    default_storage_cost = st.number_input("Default storage cost (if not provided)", value=1)

    # Parse files if present
    if w_up and c_up and demand_up and incoming_up and wc_up:
        warehouses = pd.read_csv(w_up)["warehouse"].astype(str).tolist()
        customers = pd.read_csv(c_up)["customer"].astype(str).tolist()
        if t_up:
            times = sorted(pd.read_csv(t_up)["t"].astype(int).unique().tolist())
        else:
            max_t_d = int(pd.read_csv(demand_up)["t"].max())
            max_t_in = int(pd.read_csv(incoming_up)["t"].max())
            times = list(range(1, max(max_t_d, max_t_in) + 1))
        # demand
        demand_df = pd.read_csv(demand_up)
        demand = {}
        for _, row in demand_df.iterrows():
            demand[(str(row["customer"]), int(row["t"]))] = float(row["demand"])

        incoming_df = pd.read_csv(incoming_up)
        incoming = {}
        for _, row in incoming_df.iterrows():
            incoming[(str(row["warehouse"]), int(row["t"]))] = float(row["incoming"])

        wc_df = pd.read_csv(wc_up)
        warehouse_capacity = {str(r["warehouse"]): float(r["capacity"]) for _, r in wc_df.iterrows()}

        # costs
        shipping_cost = {}
        truck_cost = {}
        storage_cost = {}
        if ship_up:
            for _, r in pd.read_csv(ship_up).iterrows():
                shipping_cost[(str(r["warehouse"]), str(r["customer"]), int(r["t"]))] = float(r["cost"])
        else:
            shipping_cost = {(i, j, t): default_shipping_cost for i in warehouses for j in customers for t in times}
        if truck_up:
            for _, r in pd.read_csv(truck_up).iterrows():
                truck_cost[(str(r["warehouse"]), str(r["customer"]), int(r["t"]))] = float(r["cost"])
        else:
            truck_cost = {(i, j, t): default_truck_cost for i in warehouses for j in customers for t in times}
        if stor_up:
            for _, r in pd.read_csv(stor_up).iterrows():
                storage_cost[(str(r["warehouse"]), int(r["t"]))] = float(r["cost"])
        else:
            storage_cost = {(i, t): default_storage_cost for i in warehouses for t in times}

        # delivery window: assume full range unless provided as file
        delivery_window = {(j, t): (1, max(times)) for j in customers for t in times}
    else:
        st.warning("Please upload the required CSVs (warehouses.csv, customers.csv, demand.csv, incoming.csv, warehouse_capacity.csv).")
        st.stop()

# --- Build & Solve Model ---
if st.button("Run Optimization"):
    with st.spinner("Building model..."):
        model = LpProblem("SupplyChainOptimization", LpMinimize)

        # Decision vars
        x = LpVariable.dicts("ShipQty", (warehouses, customers, times), lowBound=0)
        y = LpVariable.dicts("TruckUsed", (warehouses, customers, times), cat=LpBinary)
        if use_storage:
            s = LpVariable.dicts("Storage", (warehouses, times), lowBound=0)
        else:
            s = None

        # Objective
        model += lpSum([
            shipping_cost.get((i, j, t), 0) * x[i][j][t] +
            truck_cost.get((i, j, t), 0) * y[i][j][t]
            for i in warehouses for j in customers for t in times
        ]) + (lpSum([storage_cost.get((i, t), 0) * s[i][t] for i in warehouses for t in times]) if use_storage else 0)

        # Constraints
        # Truck capacity
        for i in warehouses:
            for j in customers:
                for t in times:
                    model += x[i][j][t] <= truck_capacity * y[i][j][t]

        # Demand fulfillment and delivery windows
        for j in customers:
            for t in times:
                start, end = delivery_window.get((j, t), (1, max(times)))
                if not (start <= t <= end):
                    for i in warehouses:
                        model += x[i][j][t] == 0
                model += lpSum([x[i][j][t] for i in warehouses]) >= demand.get((j, t), 0)

        # Warehouse capacity (storage limit)
        if use_storage:
            for i in warehouses:
                for t in times:
                    model += s[i][t] <= warehouse_capacity.get(i, 1e9)

        # Inventory balance
        if use_storage:
            for i in warehouses:
                for idx, t in enumerate(times):
                    shipped = lpSum([x[i][j][t] for j in customers])
                    incoming_val = incoming.get((i, t), 0)
                    if idx == 0:
                        # assume starting inventory = incoming(t=1) unless you want to add start inventory field
                        model += s[i][t] == incoming_val - shipped
                    else:
                        model += s[i][t] == s[i][times[idx-1]] + incoming_val - shipped

        # Solve
        status = model.solve()
        total_cost = value(model.objective)

    st.success("Solved ✅")
    st.write("Status:", model.status)
    st.write("Total Cost =", total_cost)

    # Show shipments
    out_rows = []
    for i in warehouses:
        for j in customers:
            for t in times:
                qty = x[i][j][t].varValue
                if qty and qty > 0:
                    out_rows.append({"warehouse": i, "customer": j, "t": t, "qty": qty, "truck_used": y[i][j][t].varValue})
    if out_rows:
        df_out = pd.DataFrame(out_rows)
        st.subheader("Shipment plan")
        st.dataframe(df_out)
        csv = df_out.to_csv(index=False).encode("utf-8")
        st.download_button("Download shipment CSV", data=csv, file_name="shipments.csv")
    else:
        st.info("No shipments > 0 in solution (check inputs).")

    if use_storage:
        s_rows = []
        for i in warehouses:
            for t in times:
                s_rows.append({"warehouse": i, "t": t, "storage": s[i][t].varValue})
        st.subheader("Storage levels")
        st.dataframe(pd.DataFrame(s_rows))
