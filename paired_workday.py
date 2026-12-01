import argparse
import json
import subprocess
import sys
import tempfile
from contextlib import ExitStack, contextmanager
from pathlib import Path
from select import select

from workshop_http import exchange

STATIONS = {"left": "P1", "right": "P2"}
REGIONS = {"A": [1], "B": [2], "C": [1, 2], "D": [1, 2], "E": [1, 2]}
COVERS = {frozenset(walk) for walk in ("AB", "C", "D", "E")}


def expect(actual, expected):
    if actual != expected:
        raise AssertionError(f"expected {expected!r}, got {actual!r}")


@contextmanager
def listener(module, db, peer_arg, peer, *options):
    command = [sys.executable, "-B", "-m", module, "--db", str(db),
               "--port", "0", peer_arg, peer, *options]
    with subprocess.Popen(command, stdout=subprocess.PIPE, text=True) as process:
        try:
            if not select([process.stdout], [], [], 10)[0]:
                raise RuntimeError(f"{module} did not announce its address")
            url = process.stdout.readline().strip()
            if not url.startswith("http://127.0.0.1:"):
                raise RuntimeError(f"{module} failed to start: {url!r}")
            yield url
        finally:
            if process.poll() is None:
                process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def proof_at(directory):
    return listener("proof.http", directory / "proof.db", "--press", "http://127.0.0.1:1")


def press_at(directory, proof, station, paired):
    options = ("--station-id", station) if paired else ()
    return listener("press.http", directory / f"{station}.db", "--proof", proof, *options)


def request(url, path, expected_status, body=None):
    status, result = exchange(url, path, body)
    if status != expected_status:
        raise AssertionError(f"{path}: expected {expected_status}, got {status} {result!r}")
    return result


def issue_layout(proof):
    revision = request(proof, "/revisions", 201, {
        "artwork_id": "trial", "target": [1, 2],
        "plates": [{"plate_id": plate, "regions": regions} for plate, regions in REGIONS.items()],
    })
    return request(proof, "/layouts", 201, {"revision_id": revision["revision_id"]})["issue_id"]


def mount_data(station, issue, **extra):
    return {"station_id": station, "sheet_id": STATIONS[station], "issue_id": issue, **extra}


def impress(url, station, plate, status=201):
    return request(url, "/impressions", status, {"sheet_id": STATIONS[station], "plate_id": plate})


def ordinary(directory):
    with proof_at(directory) as proof, ExitStack() as presses:
        issue = issue_layout(proof)
        urls = {station: presses.enter_context(press_at(directory, proof, station, False))
                for station in STATIONS}
        receipts = {}
        for station, url in urls.items():
            request(url, "/mounts", 201, mount_data(station, issue))
            receipt = impress(url, station, "A")
            sheet = request(url, f"/sheets/{STATIONS[station]}", 200)
            expect((receipt["plate_id"], receipt["sequence"], sheet["impressions"]), ("A", 1, [receipt]))
            receipts[station] = receipt
        print(json.dumps({"ordinary_first_impressions": receipts}, sort_keys=True))


def lot(issue, lot_id, **overrides):
    stock = dict.fromkeys(REGIONS, 1)
    stock.update(overrides)
    suffix = "" if lot_id == "show" else f"-{lot_id}"
    return {"lot_id": lot_id, "issue_id": issue, "stock": stock,
            "sheets": [{"station_id": station, "sheet_id": sheet + suffix}
                       for station, sheet in STATIONS.items()]}


def ticket_path(lot_id, station):
    return f"/paired-runs/{lot_id}/tickets/{station}"


def check_tickets(proof, data):
    signed = request(proof, "/paired-runs", 201, data)
    policy = signed["policy"]
    materials, plans = {}, {}
    expect(len(signed["tickets"]), 2)
    for binding in data["sheets"]:
        station = binding["station_id"]
        ticket = request(proof, ticket_path(data["lot_id"], station), 200)
        expect(ticket in signed["tickets"], True)
        expected = dict(binding, issue_id=data["issue_id"], lot_id=data["lot_id"],
                        pair_id=signed["pair_id"], policy=policy)
        for field, value in expected.items():
            expect(ticket[field], value)
        if policy == "allocated":
            materials[station] = set(ticket["plate_ids"])
            plans[station] = {walk for walk in COVERS if walk <= materials[station]}
        else:
            expect(policy, "listed")
            plans[station] = {frozenset(walk) for walk in ticket["plans"]}
            materials[station] = set().union(*plans[station])
        expect(plans[station] <= COVERS and len(plans[station]) >= 2, True)
        expect(materials[station] <= set(data["stock"]), True)
    for plate, units in data["stock"].items():
        expect(sum(plate in values for values in materials.values()) <= units, True)
    return signed, plans


def paired(directory, use_single_plate):
    with proof_at(directory) as proof:
        issue = issue_layout(proof)
        request(proof, "/paired-runs", 409, lot(issue, "short", E=0))
        for station in STATIONS:
            request(proof, ticket_path("short", station), 404)
        check_tickets(proof, lot(issue, "shared", A=2, B=2, E=0))
        data = lot(issue, "show")
        signed, plans = check_tickets(proof, data)
    with proof_at(directory) as proof, ExitStack() as presses:
        expect(request(proof, "/paired-runs", 200, data), signed)
        request(proof, "/paired-runs", 409, {**data, "stock": {**data["stock"], "A": 2}})
        wrong_issue = issue_layout(proof)
        for station in STATIONS:
            url = presses.enter_context(press_at(directory, proof, station, True))
            other = next(name for name in STATIONS if name != station)
            request(url, "/mounts", 409, mount_data(other, issue, lot_id="show"))
            request(url, "/mounts", 409, mount_data(station, issue, lot_id="show", sheet_id="other"))
            request(url, "/mounts", 409, mount_data(station, wrong_issue, lot_id="show"))
            request(url, "/mounts", 201, mount_data(station, issue, lot_id="show"))
    orders = {}
    for station, walks in plans.items():
        sheet_id = STATIONS[station]
        sheet_path = f"/sheets/{sheet_id}"
        starts = set().union(*walks)
        choices = sorted(starts & {"C", "D", "E"})
        if "A" in starts and not use_single_plate:
            first = "A"
        elif use_single_plate:
            first = choices[-1]
        else:
            first = choices[0]
        with press_at(directory, proof, station, True) as url:
            blank = request(url, sheet_path, 200)
            expect((blank["pair_id"], blank["next_plates"], blank["impressions"]),
                   (signed["pair_id"], sorted(starts), []))
            forbidden = sorted(set(REGIONS) - starts)[0]
            impress(url, station, forbidden, 409)
            expect(request(url, sheet_path, 200), blank)
            head = impress(url, station, first)
        with press_at(directory, proof, station, True) as url:
            resumed = request(url, sheet_path, 200)
            expect((resumed["next_plates"], resumed["impressions"]),
                   (["B"] if first == "A" else [], [head]))
            if first == "A":
                impress(url, station, choices[0], 409)
                expect(request(url, sheet_path, 200), resumed)
                impress(url, station, "B")
            final = request(url, sheet_path, 200)
            expect((final["next_plates"], final["surface"]["remaining"]), ([], []))
            with listener("finish.http", directory / f"{station}-finish.db", "--press", url) as desk:
                product = request(desk, "/products", 201, {"sheet_id": sheet_id})
                expect(product["impressions"], final["impressions"])
                expect(product["issue_id"], issue)
                product_id = product["product_id"]
                expect(request(desk, f"/products/{product_id}", 200), product)
            orders[station] = [row["plate_id"] for row in final["impressions"]]
    print(json.dumps({"pair_id": signed["pair_id"], "policy": signed["policy"],
                      "actual_impressions": orders}, sort_keys=True))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--paired", action="store_true", help="exercise the new paired endpoints")
    if parser.parse_args().paired:
        for use_single_plate in (False, True):
            with tempfile.TemporaryDirectory(prefix="paired-press-") as directory:
                paired(Path(directory), use_single_plate)
    else:
        with tempfile.TemporaryDirectory(prefix="ordinary-press-") as directory:
            ordinary(Path(directory))


if __name__ == "__main__":
    main()
