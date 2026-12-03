import datetime as dt, os, sys, shutil
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import calbot as cb
STUB = {"m1": {"date": "2026-12-08", "time": "10:00", "minutes": 45, "topic": "logo review"},
        "m2": {"date": "2026-12-08", "time": "14:30", "minutes": 30, "topic": "contract"},
        "m4": {"date": None, "time": None, "minutes": None, "topic": "outage call"},
        "m5": {"date": "2026-12-08", "time": "16:45", "minutes": 60, "topic": "late"}}

def run(tmp_path, rid):
    ics = tmp_path / "c.ics"
    if not ics.exists(): shutil.copy("calendar.ics", ics)
    return cb.handle({"id": rid, "from": "x@y", "text": ""}, str(ics), lambda t: STUB[rid]), ics

def test_book_clash_ask_and_hours(tmp_path):
    a, ics = run(tmp_path, "m1"); assert a["action"] == "booked" and "UID:m1@calbot" in open(ics).read()
    b, _ = run(tmp_path, "m2"); assert b["action"] == "propose" and "Dentist" in b["why"] and b["proposed"] == "2026-12-08 15:00"
    c, _ = run(tmp_path, "m4"); assert c["action"] == "ask"
    d, _ = run(tmp_path, "m5"); assert d["action"] == "propose" and d["why"] == "outside working hours" and d["proposed"] == "2026-12-09 10:00"
    assert open(ics).read().count("BEGIN:VEVENT") == 3   # only m1 was written

def test_validate_rejects_odd_lengths():
    assert cb.validate({"date": "2026-12-08", "time": "10:00", "minutes": 600})[1].startswith("odd length")
