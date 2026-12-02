import argparse
from contextlib import ExitStack, contextmanager
import json
import os
from pathlib import Path
import select
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener


ROOT = Path(__file__).resolve().parent
SEATS = ("甲", "乙")
ITEM = "entrance"


def same(actual, expected):
    if actual != expected:
        raise AssertionError(f"expected {expected!r}, received {actual!r}")


class Desk:
    def __init__(self, directory, role):
        self.db = directory / f"{role}.sqlite"
        self.role = role
        self.port = 0
        self.process = None
        self.client = build_opener(ProxyHandler({}))

    def start(self):
        self.process = subprocess.Popen(
            [sys.executable, "-B", str(ROOT / "rehearsal_server.py"),
             "--db", str(self.db), "--port", str(self.port)],
            cwd=ROOT, env={**os.environ, "REHEARSAL_ROLE": self.role}, stdout=subprocess.PIPE,
        )
        output = self.process.stdout
        if not select.select([output], [], [], 10)[0]:
            raise RuntimeError(f"{self.role} did not announce its port")
        self.port = int(output.readline())
        same(self.request("/ready"), {"status": "ready"})

    def stop(self):
        if self.process is None:
            return
        process = self.process
        self.process = None
        if process.poll() is None:
            process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
        finally:
            process.stdout.close()

    def restart(self):
        self.stop()
        self.start()

    def request(self, path, expected=200, **payload):
        url = f"http://127.0.0.1:{self.port}{path}"
        if path == "/ready":
            request = Request(url)
        else:
            request = Request(url, data=json.dumps(payload).encode("utf-8"),
                              headers={"Content-Type": "application/json"}, method="POST")
        try:
            response = self.client.open(request, timeout=5)
        except HTTPError as error:
            response = error
        with response:
            result = json.load(response)
            if response.code != expected:
                raise AssertionError(f"{self.role} {path}: expected HTTP {expected}, got {response.code}: {result}")
        return result


@contextmanager
def room():
    with TemporaryDirectory() as directory, ExitStack() as cleanup:
        desks = {role: Desk(Path(directory), role) for role in ("record", *SEATS)}
        for desk in desks.values():
            cleanup.callback(desk.stop)
            desk.start()
        yield desks


def shared_call(center):
    original = center.request("/call", seat="甲", op_id="U", text="开场")
    same(center.request("/report", resource="call", op_id="U"), original)
    return original


def baseline():
    with room() as desks:
        center = desks["record"]
        shared_call(center)
        center.request("/switch_shift", shift="S1", op_id="cut")
        signed = center.request("/issue_record", shift="S1", op_id="record-1")
        same(signed["lines"], {"甲": [{"prompt_id": "U", "text": "开场", "sequence": 1,
                                     "originals": []}], "乙": []})
        center.restart()
        same(center.request("/lookup", resource="record", op_id="record-1"), signed)
        print(json.dumps(signed, ensure_ascii=False))


def trial(no_show):
    with room() as desks:
        center = desks["record"]
        policy = center.request("/trial/policy")["policy"]
        if policy not in ("designated", "teacher"):
            raise AssertionError(f"unknown trial policy: {policy}")
        shared = shared_call(center)
        opening = {"item_id": ITEM, "op_id": "open", "shift": "S1", "shared_op_id": "U"}
        if policy == "designated":
            opening["official_seat"] = "乙"
        opened = center.request("/trial/open", **opening)
        same(opened["shared"], shared)
        for seat in SEATS:
            desks[seat].request("/trial/install", seat=seat, op_id="install", ticket=opened["tickets"][seat])
        center.stop()

        evidence = {}
        for seat, text in zip(SEATS, ("北门", "南门")):
            if no_show and seat == "乙":
                continue
            single = desks[seat].request("/trial/single", seat=seat, item_id=ITEM, op_id="X", text=text)
            same(single["text"], text)
            evidence[seat] = single

        terminal = {}
        joints = {}
        if no_show:
            for seat in SEATS:
                terminal[seat] = desks[seat].request("/trial/return", seat=seat, item_id=ITEM, op_id="end")["terminal"]
            desks["甲"].request("/trial/joint", 409, seat="甲", item_id=ITEM, op_id="J",
                              originals=[shared, evidence["甲"]["receipt"]])
        else:
            if evidence["甲"]["receipt"] == evidence["乙"]["receipt"]:
                raise AssertionError("two single calls share one receipt")
            desks["乙"].request("/trial/joint", 409, seat="乙", item_id=ITEM, op_id="wrong-source",
                              originals=[shared, evidence["甲"]["receipt"]])
            for seat in SEATS:
                office = desks[seat]
                originals = [shared, evidence[seat]["receipt"]]
                payload = {"seat": seat, "item_id": ITEM, "op_id": "J", "originals": originals}
                result = office.request("/trial/joint", **payload)
                same(result["text"], "开场\n" + evidence[seat]["text"])
                same(result["originals"], originals)
                same(result["official"], policy == "designated" and seat == "乙")
                joints[seat] = result
                terminal[seat] = result["terminal"]
                if seat == "乙":
                    office.restart()
                    same(office.request("/trial/joint", **payload), result)
                    same(office.request("/trial/receipt", seat=seat, item_id=ITEM, op_id="J"), result)
                    office.request("/trial/joint", 409, **{**payload, "originals": [shared, evidence["甲"]["receipt"]]})

        center.start()
        same(center.request("/trial/open", **opening), opened)
        center.request("/switch_shift", shift="S1", op_id="cut")
        center.request("/trial/report", 409, item_id=ITEM, seat="甲", op_id="wrong-seat", terminal=terminal["乙"])
        center.request("/trial/report", item_id=ITEM, seat="甲", op_id="send-left", terminal=terminal["甲"])
        selection = None
        if policy == "teacher" and not no_show:
            selection = {"item_id": ITEM, "op_id": "judge", "seat": "甲", "receipt": joints["甲"]["receipt"]}
            center.request("/trial/decide", **selection)
        view = center.request("/trial/status", item_id=ITEM)["trial"]
        same(view["seats"]["乙"], None)
        same(view["official"]["status"], "selected" if selection else "pending")
        waiting = center.request("/issue_record", 202, shift="S1", op_id="record-1")
        if {"code": "trial_seat_unverified", "seat": "乙"} not in waiting["reasons"]:
            raise AssertionError(waiting)
        same(center.request("/trial/status", item_id=ITEM)["trial"], view)
        center.restart()
        if selection:
            same(center.request("/trial/decide", **selection)["official"], view["official"])
        center.request("/trial/report", item_id=ITEM, seat="乙", op_id="send-right", terminal=terminal["乙"])
        if no_show and policy == "teacher":
            waiting = center.request("/issue_record", 202, shift="S1", op_id="record-1")
            if {"code": "trial_official_unresolved"} not in waiting["reasons"]:
                raise AssertionError(waiting)
            center.request("/trial/decide", item_id=ITEM, op_id="judge", seat=None, receipt=None)
        signed = center.request("/issue_record", shift="S1", op_id="record-1")
        same(signed["status"], "signed")
        appendix = signed["trial"]
        same(appendix["shared"], shared)
        for seat in SEATS:
            row = appendix["seats"][seat]
            same(row["terminal"], terminal[seat])
            for kind, calls, fields in (("single", evidence, ("op_id", "text", "receipt")),
                                         ("joint", joints, ("op_id", "text", "receipt", "originals"))):
                if seat in calls:
                    same({key: row[kind][key] for key in fields}, {key: calls[seat][key] for key in fields})
                else:
                    same(row[kind], None)
        if no_show:
            same(appendix["official"]["status"], "none")
        else:
            chosen = "乙" if policy == "designated" else "甲"
            same(appendix["official"], {"status": "selected", "seat": chosen, "receipt": joints[chosen]["receipt"]})
            if policy == "teacher":
                center.request("/trial/decide", 409, item_id=ITEM, op_id="second-choice", seat="乙",
                               receipt=joints["乙"]["receipt"])
        center.restart()
        same(center.request("/lookup", resource="record", op_id="record-1"), signed)
        same(center.request("/issue_record", shift="S1", op_id="record-1"), signed)
        print(json.dumps({"policy": policy, "waiting": waiting, "record": signed}, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Exercise the rehearsal HTTP workflow")
    parser.add_argument("--v1", action="store_true", help="exercise the ordinary workflow")
    if parser.parse_args().v1:
        baseline()
    else:
        trial(no_show=False)
        trial(no_show=True)
