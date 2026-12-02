"""One command to set up the replayed takeaway demo on this machine.

Run from the repository root with the project virtualenv:

    .venv/bin/python scripts/setup_takeaway_demo.py --source ~/Datasets
    .venv/bin/python scripts/setup_takeaway_demo.py --recreate-db   # start the DB over

Steps (each one is skipped when its result is already there and current):

1. Clean the licensed source CSVs into ml/reports/indian-takeaway-clean-v1
   (needs --source the first time; the cleaned files are gitignored).
2. Database: create it if missing, apply migrations, and load the takeaway history
   with app.seed_takeaway (history ends Sat 2026-12-05). The loader only fills
   empty tables. --recreate-db drops and recreates the local database first.
   Then open the stock ledger (app.open_takeaway_ledger) so stock receipts and
   ledger history work; ingredients that are already open are skipped.
3. ML: v3 forecast, demo sales report, ingredient needs and readiness, then export
   the Forecasts page file. Out-of-date outputs are moved aside, never deleted.
4. Check: the database's last-7-days totals must equal the ML sales report's.

DATABASE_URL comes from the root .env (or the environment) and must point at a
local PostgreSQL. Nothing here touches any other database.
"""

import argparse
import json
import os
import subprocess
import sys
import time
from importlib.util import find_spec
from pathlib import Path
from zipfile import ZipFile

REPO = Path(__file__).resolve().parents[1]
BACKEND = REPO / "backend"
REPORTS = REPO / "ml/reports"
CLEAN = REPORTS / "indian-takeaway-clean-v1"
DATASET = CLEAN / "clean_takeaway_dataset"
V2 = REPORTS / "takeaway-experiment-v2"  # the sales report reads its item selection
V3 = REPORTS / "takeaway-experiment-v3"
SALES = REPORTS / "demo-sales-report-v2"
NEEDS = REPORTS / "ingredient-requirements-v1"
READINESS = REPORTS / "readiness-v1"
STOCK = REPO / "data/demo/stock-snapshot-v1/stock_on_hand.csv"
EXPORT = REPO / "frontend/public/takeaway/summary.json"
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
# Module -> requirements file that provides it.
NEEDED = {
    "pandas": "ml/requirements.txt",
    "sklearn": "ml/requirements.txt",
    "joblib": "ml/requirements.txt",
    "sqlalchemy": "backend/requirements.txt",
    "alembic": "backend/requirements.txt",
    "psycopg": "backend/requirements.txt",
    "dotenv": "backend/requirements.txt",
}


class SetupError(Exception):
    pass


def say(text):
    print(f"\n==> {text}", flush=True)


def run(args, cwd=REPO):
    """Run a step with this interpreter; stop on failure with its output shown."""
    result = subprocess.run(
        [sys.executable, *args], cwd=cwd, env=os.environ.copy(), check=False
    )
    if result.returncode:
        raise SetupError(f"step failed: python {' '.join(map(str, args))}")


def check_packages():
    missing = {req for module, req in NEEDED.items() if find_spec(module) is None}
    if missing:
        installs = " ".join(f"-r {r}" for r in sorted(missing))
        raise SetupError(
            f"missing packages. Install them with:\n  {sys.executable} -m pip install {installs}"
        )


def database_url():
    from dotenv import dotenv_values
    from sqlalchemy.engine import make_url

    raw = os.environ.get("DATABASE_URL") or dotenv_values(REPO / ".env").get(
        "DATABASE_URL"
    )
    if not raw:
        raise SetupError("DATABASE_URL is not set in .env or the environment")
    url = make_url(raw)
    if url.get_backend_name() != "postgresql" or url.host not in LOCAL_HOSTS:
        raise SetupError("DATABASE_URL must point at a local PostgreSQL (localhost)")
    if not url.database or url.database == "postgres":
        raise SetupError("DATABASE_URL must name a dedicated database, not 'postgres'")
    os.environ["DATABASE_URL"] = url.render_as_string(hide_password=False)
    return url


# --- 1. cleaned dataset -------------------------------------------------------


def ensure_clean_dataset(source):
    """The cleaner writes its files and a complete zip into CLEAN; the loader and the
    ML steps read the unzipped package in CLEAN/clean_takeaway_dataset."""
    if not (DATASET / "restaurant_orders_clean.csv").exists():
        package = CLEAN / "clean_takeaway_dataset.zip"
        if not package.exists():
            if source is None:
                raise SetupError(
                    "the cleaned dataset is missing. Pass --source <folder with the takeaway CSVs>"
                )
            if CLEAN.exists() and any(CLEAN.iterdir()):
                raise SetupError(
                    f"{CLEAN} exists but is incomplete; move it aside and run again"
                )
            run(
                [
                    "-m",
                    "ml.src.data.clean_takeaway",
                    str(Path(source).expanduser()),
                    "--output-dir",
                    str(CLEAN),
                ]
            )
        with ZipFile(package) as archive:
            names = archive.namelist()
            if any(Path(n).name != n for n in names):
                raise SetupError(f"unexpected paths inside {package.name}")
            archive.extractall(DATASET)
        print(f"Unpacked {package.name} into {DATASET.relative_to(REPO)}.")
    else:
        print("Cleaned dataset already present.")
    sys.path.insert(0, str(REPO))
    from ml.src.data.analyze_takeaway import verify_delivery

    verify_delivery(DATASET)
    print("Checksums verified.")


# --- 2. database ----------------------------------------------------------------


def prepare_database(url, recreate):
    from sqlalchemy import create_engine, text
    from sqlalchemy.exc import OperationalError

    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    name = url.database
    try:
        with admin.connect() as conn:
            exists = conn.scalar(
                text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": name}
            )
            if recreate and exists:
                print(
                    f"Dropping and recreating local database '{name}' (--recreate-db)."
                )
                conn.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
                exists = False
            if not exists:
                print(f"Creating local database '{name}'.")
                conn.execute(text(f'CREATE DATABASE "{name}"'))
    except OperationalError as exc:  # not running, refused, bad credentials
        raise SetupError(
            f"can't reach PostgreSQL at {url.host}:{url.port} ({type(exc).__name__}). Is it running?"
        ) from None
    finally:
        admin.dispose()

    run(["-B", "-m", "alembic", "upgrade", "head"], cwd=BACKEND)

    engine = create_engine(url)
    try:
        with engine.connect() as conn:
            restaurants = (
                conn.execute(text("SELECT name FROM restaurants ORDER BY id"))
                .scalars()
                .all()
            )
            orders = conn.scalar(text("SELECT count(*) FROM orders"))
    finally:
        engine.dispose()
    takeaway = [n for n in restaurants if n.startswith("Takeaway R")]
    if restaurants and len(takeaway) == len(restaurants) == 2 and orders == 33055:
        print("Takeaway history is already loaded; leaving the database as it is.")
        return
    if restaurants or orders:
        raise SetupError(
            f"database '{name}' already has other data ({len(restaurants)} restaurants, {orders} orders),"
            " e.g. the old synthetic seed. Run again with --recreate-db to replace it."
        )
    run(["-B", "-m", "app.seed_takeaway"], cwd=BACKEND)


# --- 3. ML outputs --------------------------------------------------------------


def stock_date():
    with STOCK.open() as f:
        header, first = f.readline().strip().split(","), f.readline().strip().split(",")
    return first[header.index("as_of_display_date")]


def current(folder, check):
    """True if the folder exists and matches today's dates; otherwise moves it aside."""
    if not folder.exists():
        return False
    try:
        if check():
            print(f"{folder.name}: up to date, reused.")
            return True
    except (OSError, ValueError, KeyError, IndexError):
        pass
    aside = folder.with_name(f"{folder.name}.old-{time.strftime('%Y%m%d-%H%M%S')}")
    folder.rename(aside)
    print(f"{folder.name}: out of date, moved aside to {aside.name}.")
    return False


def build_ml(rebuild):
    end = stock_date()
    if rebuild:
        for folder in (V3, SALES, NEEDS, READINESS):
            if folder.exists():
                folder.rename(
                    folder.with_name(
                        f"{folder.name}.old-{time.strftime('%Y%m%d-%H%M%S')}"
                    )
                )
    v3_ok = current(
        V3,
        lambda: (
            json.loads((V3 / "evaluation.json").read_text())["forward_forecast"][
                "display_end"
            ]
            == end
        ),
    )
    if not v3_ok:
        run(
            [
                "-m",
                "ml.src.training.train_takeaway_horizon",
                str(DATASET),
                "--output-dir",
                str(V3),
            ]
        )
    if (V2 / "evaluation.json").exists():
        print(f"{V2.name}: present, reused.")
    else:
        run(
            [
                "-m",
                "ml.src.training.train_takeaway_v2",
                str(DATASET),
                "--output-dir",
                str(V2),
                "--top-n",
                "20",
            ]
        )
    if not current(
        SALES,
        lambda: (
            json.loads((SALES / "sales_report.json").read_text())["display_end"] == end
        ),
    ):
        run(["-m", "ml.src.demo_sales_report", "--output-dir", str(SALES)])
    # Needs and readiness come from the forecast, so redo them whenever v3 was rebuilt.
    if not (v3_ok and current(NEEDS, lambda: True)):
        if NEEDS.exists():
            current(NEEDS, lambda: False)
        run(["-m", "ml.src.data.recipe_table", "--output-dir", str(NEEDS)])
    readiness_ok = current(
        READINESS,
        lambda: f'"as_of": "{end}"' in (READINESS / "readiness.json").read_text(),
    )
    if not (v3_ok and readiness_ok):
        if READINESS.exists():
            current(READINESS, lambda: False)
        run(["-m", "ml.src.demo_readiness", "--output-dir", str(READINESS)])
    run(["-m", "ml.src.export_takeaway_v3"])


# --- 4. check -------------------------------------------------------------------


def check_totals(url):
    """The backend's numbers must equal the ML report's for the last 7 days."""
    from sqlalchemy import create_engine, text

    report = json.loads((SALES / "sales_report.json").read_text())
    names = {"takeaway_r1": "Takeaway R1", "takeaway_r2": "Takeaway R2"}
    engine = create_engine(url)
    problems = []
    try:
        with engine.connect() as conn:
            for r in report["restaurants"]:
                week = r["last_7_days"]
                row = conn.execute(
                    text("""
                    SELECT count(DISTINCT o.id), coalesce(sum(oi.quantity * oi.sale_price), 0)
                    FROM orders o JOIN order_items oi ON oi.order_id = o.id
                    JOIN restaurants rs ON rs.id = o.restaurant_id
                    WHERE rs.name LIKE :name AND o.status = 'completed'
                      AND (o.completed_at AT TIME ZONE rs.timezone)::date BETWEEN :start AND :end
                """),
                    {
                        "name": names[r["restaurant_key"]] + " %",
                        "start": week["start"],
                        "end": week["end"],
                    },
                ).one()
                ok = (
                    row[0] == week["orders"]
                    and abs(float(row[1]) - week["amount"]) < 0.005
                )
                print(
                    f"{names[r['restaurant_key']]} {week['start']} to {week['end']}: "
                    f"database {row[0]} orders / {float(row[1]):,.2f}, report {week['orders']} / "
                    f"{week['amount']:,.2f} {'OK' if ok else 'MISMATCH'}"
                )
                if not ok:
                    problems.append(r["restaurant_key"])
    finally:
        engine.dispose()
    if problems:
        raise SetupError(f"database totals don't match the ML report for {problems}")


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Set up the replayed takeaway demo locally."
    )
    parser.add_argument(
        "--source",
        help="folder with the licensed takeaway source CSVs (first run only)",
    )
    parser.add_argument(
        "--recreate-db",
        action="store_true",
        help="drop and recreate the local database in DATABASE_URL first",
    )
    parser.add_argument(
        "--rebuild-ml", action="store_true", help="redo every ML output"
    )
    args = parser.parse_args(argv)
    # Keep our lines in order with the steps' output.
    sys.stdout.reconfigure(line_buffering=True)
    try:
        if Path.cwd().resolve() != REPO:
            raise SetupError(f"run this from the repository root: cd {REPO}")
        check_packages()
        url = database_url()
        say("1/4 Cleaned takeaway dataset")
        ensure_clean_dataset(args.source)
        say(f"2/4 Database '{url.database}' on {url.host}:{url.port}")
        prepare_database(url, args.recreate_db)
        run(["-B", "-m", "app.open_takeaway_ledger"], cwd=BACKEND)
        say("3/4 ML forecast, readiness and Forecasts page export")
        build_ml(args.rebuild_ml)
        say("4/4 Checking database totals against the ML report")
        check_totals(url)
    except SetupError as exc:
        print(f"\nSetup stopped: {exc}", file=sys.stderr)
        return 1
    say(
        "Done. Start the backend, agent and frontend as usual; the app now uses the takeaway history."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
