"""Capture official NFL results and atomically refresh the local playoff dashboard."""

import argparse
import fcntl
from gzip import open as gzip_open
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from dashboard import build_dashboard, write_dashboard
from schedule import PT, capture, digest, timestamp, utc_now, write_json
from simulator import ENGINE, QB_FILE

ROOT = Path(__file__).resolve().parent
TRIALS = 100_000
SEED = 2026


def active_season(at):
    local = at.astimezone(PT)
    if local.month >= 9:
        return local.year
    return local.year - 1 if local.month == 1 else None


def build_engine():
    source = ROOT / "seeding.cpp"
    if ENGINE.is_file() and ENGINE.stat().st_mtime_ns >= source.stat().st_mtime_ns:
        return
    ENGINE.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=ENGINE.parent) as staging:
        binary = Path(staging) / ENGINE.name
        subprocess.run(["c++", "-std=c++17", "-O3", "-Wall", "-Wextra", "-Werror",
                        str(source), "-o", str(binary)], check=True)
        binary.replace(ENGINE)


def archive_pages(snapshot_dir):
    for page in snapshot_dir.glob("week-*.html"):
        compressed = page.with_suffix(".html.gz")
        with page.open("rb") as original, gzip_open(compressed, "wb") as archive:
            shutil.copyfileobj(original, archive)
        page.unlink()


def refresh(root, season, now):
    output = root / "outputs"
    output.mkdir(parents=True, exist_ok=True)
    target = output / "playoff_dashboard.html"
    manifest = output / "dashboard_refresh.json"
    with (output / ".dashboard-refresh.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        previous = json.loads(manifest.read_text()) if manifest.exists() else None
        if (previous and previous["season"] == season and not previous["remaining_games"]
                and target.exists() and digest(target) == previous["dashboard_sha256"]):
            return f"The {season} regular season is complete. The final dashboard is current."

        build_engine()
        stamp = now.strftime("%Y%m%dT%H%M%S%fZ")
        snapshot_dir = root / "data" / "raw" / "dashboard" / str(season) / stamp
        capture(season, snapshot_dir)
        snapshot = snapshot_dir / "snapshot.json"
        captured = json.loads(snapshot.read_text())
        finals = {key for key, game in captured["games"].items() if game["status"] == "final"}
        if previous and previous["season"] == season:
            last_snapshot = json.loads((root / previous["snapshot"]).read_text())
            last_finals = {key for key, game in last_snapshot["games"].items() if game["status"] == "final"}
            if not last_finals <= finals or timestamp(captured["cutoff"]) <= timestamp(previous["cutoff"]):
                raise ValueError("The new capture predates the last dashboard or lost a confirmed final")

        data = build_dashboard(season, snapshot_dir / "games.csv", snapshot, ENGINE, TRIALS, SEED)
        archive_pages(snapshot_dir)
        with TemporaryDirectory(dir=output) as staging:
            draft = Path(staging) / target.name
            record = Path(staging) / manifest.name
            write_dashboard(draft, data)
            write_json(record, {
                "cutoff": data["cutoff"],
                "dashboard_sha256": digest(draft),
                "engine_sha256": digest(ENGINE),
                "confirmed_finals": len(finals),
                "model": data["model"],
                "qb_penalty": data["qb_penalty"],
                "qb_file_sha256": digest(QB_FILE) if QB_FILE.exists() else None,
                "remaining_games": len(data["games"]),
                "season": season,
                "snapshot": str(snapshot.relative_to(root)),
                "trials": TRIALS,
                "seed": SEED,
            })
            draft.replace(target)
            record.replace(manifest)
        return (f"Updated {target.relative_to(root)} as of {data['cutoff']} "
                f"with {len(finals)} confirmed finals, {len(data['games'])} unsettled games, "
                f"and {TRIALS:,} simulations for {len(data['teams'])} teams.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--season", type=int, help="Override automatic NFL season selection")
    args = parser.parse_args()
    now = utc_now()
    season = args.season if args.season is not None else active_season(now)
    if season is None:
        print("NFL regular-season dashboard is on its offseason pause.")
        return
    print(refresh(ROOT, season, now))


if __name__ == "__main__":
    main()
