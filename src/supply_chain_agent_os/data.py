"""Deterministic synthetic supply-chain database (labelled synthetic everywhere)."""

from __future__ import annotations

import pathlib
import random
import sqlite3

REGIONS = ["North", "Midlands", "South", "Scotland", "Wales"]
MODES = ["road", "rail", "sea", "air"]
SUPPLIERS = [
    "Alpha Components",
    "Beta Logistics",
    "Gamma Foods",
    "Delta Plastics",
    "Epsilon Metals",
    "Zeta Packaging",
]

SUPPLIER_PROFILES = [
    ("Alpha Components", "Midlands", 1, 28.5, 95.0),
    ("Beta Logistics", "North", 1, 34.0, 93.0),
    ("Gamma Foods", "South", 2, 47.5, 92.0),
    ("Delta Plastics", "Wales", 2, 52.0, 90.0),
    ("Epsilon Metals", "Scotland", 1, 41.0, 94.0),
    ("Zeta Packaging", "Midlands", 3, 61.5, 88.0),
]


def build_database(path: str | pathlib.Path) -> str:
    """Create the synthetic SQLite database at path (deterministic seed=42). Returns path string."""
    p = pathlib.Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.exists():
        p.unlink()

    rng = random.Random(42)
    con = sqlite3.connect(p)
    cur = con.cursor()
    cur.executescript(
        """
        CREATE TABLE shipments(
            id INTEGER PRIMARY KEY,
            supplier TEXT,
            region TEXT,
            mode TEXT,
            status TEXT,
            cost_gbp REAL,
            weight_kg REAL,
            lead_time_days REAL,
            late INTEGER,
            ship_month TEXT
        );
        CREATE TABLE inventory(
            sku TEXT PRIMARY KEY,
            name TEXT,
            stock INTEGER,
            reorder_point INTEGER,
            unit_cost_gbp REAL,
            annual_demand INTEGER
        );
        CREATE TABLE orders(
            id INTEGER PRIMARY KEY,
            region TEXT,
            revenue_gbp REAL,
            order_month TEXT
        );
        CREATE TABLE suppliers(
            supplier TEXT PRIMARY KEY,
            region TEXT,
            tier INTEGER,
            risk_score REAL,
            on_time_target_pct REAL
        );
        """
    )

    for i in range(1, 241):
        mode = rng.choices(MODES, weights=[70, 15, 10, 5])[0]
        lead = {
            "road": rng.uniform(1, 5),
            "rail": rng.uniform(2, 7),
            "sea": rng.uniform(14, 35),
            "air": rng.uniform(1, 3),
        }[mode]
        cur.execute(
            "INSERT INTO shipments VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                i,
                rng.choice(SUPPLIERS),
                rng.choice(REGIONS),
                mode,
                rng.choices(["delivered", "in_transit", "delayed"], weights=[75, 15, 10])[0],
                round(rng.uniform(120, 4800), 2),
                round(rng.uniform(50, 24000), 1),
                round(lead, 2),
                1 if rng.random() < 0.18 else 0,
                f"2026-{rng.randint(1, 12):02d}",
            ),
        )

    for i in range(1, 61):
        stock, rop = rng.randint(0, 900), rng.randint(80, 400)
        cur.execute(
            "INSERT INTO inventory VALUES (?,?,?,?,?,?)",
            (
                f"SKU-{i:03d}",
                f"Synthetic item {i}",
                stock,
                rop,
                round(rng.uniform(2, 180), 2),
                rng.randint(200, 9000),
            ),
        )

    for i in range(1, 181):
        cur.execute(
            "INSERT INTO orders VALUES (?,?,?,?)",
            (
                i,
                rng.choice(REGIONS),
                round(rng.uniform(200, 9500), 2),
                f"2026-{rng.randint(1, 12):02d}",
            ),
        )

    cur.executemany("INSERT INTO suppliers VALUES (?,?,?,?,?)", SUPPLIER_PROFILES)

    con.commit()
    con.close()
    return str(p)


def load_documents(sample_dir: str | pathlib.Path) -> list[tuple[str, str, str]]:
    """Load sample markdown documents as (doc_id, title, text)."""
    docs: list[tuple[str, str, str]] = []
    for p in sorted(pathlib.Path(sample_dir).glob("*.md")):
        if p.name == "README.md":
            continue
        text = p.read_text(encoding="utf-8")
        title = text.splitlines()[0].lstrip("# ").strip() if text.splitlines() else p.stem
        docs.append((p.stem, title, text))
    return docs
