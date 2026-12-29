"""Deterministic synthetic supply-chain database (labelled synthetic everywhere)."""
import random, sqlite3, pathlib

REGIONS = ["North","Midlands","South","Scotland","Wales"]
MODES = ["road","rail","sea","air"]
SUPPLIERS = ["Alpha Components","Beta Logistics","Gamma Foods","Delta Plastics","Epsilon Metals","Zeta Packaging"]

def build_database(path):
    """Create the synthetic SQLite database at path (overwrites). Returns path."""
    path = pathlib.Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists(): path.unlink()
    rng = random.Random(42)
    con = sqlite3.connect(path); cur = con.cursor()
    cur.executescript("""
    CREATE TABLE shipments(id INTEGER PRIMARY KEY, supplier TEXT, region TEXT, mode TEXT,
      status TEXT, cost_gbp REAL, weight_kg REAL, lead_time_days REAL, late INTEGER, ship_month TEXT);
    CREATE TABLE inventory(sku TEXT PRIMARY KEY, name TEXT, stock INTEGER, reorder_point INTEGER,
      unit_cost_gbp REAL, annual_demand INTEGER);
    CREATE TABLE orders(id INTEGER PRIMARY KEY, region TEXT, revenue_gbp REAL, order_month TEXT);
    """)
    for i in range(1, 241):
        mode = rng.choices(MODES, weights=[70,15,10,5])[0]
        lead = {"road":rng.uniform(1,5),"rail":rng.uniform(2,7),"sea":rng.uniform(14,35),"air":rng.uniform(1,3)}[mode]
        cur.execute("INSERT INTO shipments VALUES (?,?,?,?,?,?,?,?,?,?)",
            (i, rng.choice(SUPPLIERS), rng.choice(REGIONS), mode,
             rng.choices(["delivered","in_transit","delayed"], weights=[75,15,10])[0],
             round(rng.uniform(120,4800),2), round(rng.uniform(50,24000),1),
             round(lead,2), 1 if rng.random()<0.18 else 0,
             f"2026-{rng.randint(1,12):02d}"))
    for i in range(1, 61):
        stock, rop = rng.randint(0,900), rng.randint(80,400)
        cur.execute("INSERT INTO inventory VALUES (?,?,?,?,?,?)",
            (f"SKU-{i:03d}", f"Synthetic item {i}", stock, rop,
             round(rng.uniform(2,180),2), rng.randint(200,9000)))
    for i in range(1, 181):
        cur.execute("INSERT INTO orders VALUES (?,?,?,?)",
            (i, rng.choice(REGIONS), round(rng.uniform(200,9500),2), f"2026-{rng.randint(1,12):02d}"))
    con.commit(); con.close()
    return str(path)

def load_documents(sample_dir):
    """Load sample markdown documents as (doc_id, title, text)."""
    docs = []
    for p in sorted(pathlib.Path(sample_dir).glob("*.md")):
        if p.name == "README.md": continue
        text = p.read_text()
        title = text.splitlines()[0].lstrip("# ").strip() if text.splitlines() else p.stem
        docs.append((p.stem, title, text))
    return docs
