"""Meeting requests -> model extracts date/time/length/topic -> validated -> checked against my .ics -> booked or a new time proposed.
Confirmation replies are drafts only; nothing is sent."""
import datetime as dt, json, os, re, sys, urllib.request
OLLAMA = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11500/api/generate"); MODEL = os.environ.get("CAL_MODEL", "qwen2.5:3b")
DAY = (dt.time(9), dt.time(17))   # working hours I'll accept bookings in

def extract(text):
    prompt = ("Extract the meeting request as JSON with keys date (YYYY-MM-DD or null), time (HH:MM 24h or null), "
              f"minutes (integer or null), topic (short string). Use null when the message doesn't say.\nMessage: {text}\nJSON:")
    r = json.load(urllib.request.urlopen(urllib.request.Request(OLLAMA, json.dumps({"model": MODEL, "prompt": prompt, "stream": False, "format": "json",
         "options": {"num_predict": 120, "temperature": 0}}).encode(), {"Content-Type": "application/json"}), timeout=600))
    return json.loads(r["response"])

def validate(x):
    try:
        start = dt.datetime.strptime(f"{x['date']} {x['time']}", "%Y-%m-%d %H:%M"); mins = int(x["minutes"] or 30)
    except Exception: return None, "missing or unclear date/time"
    if not 5 <= mins <= 240: return None, f"odd length {mins} min"
    return (start, start + dt.timedelta(minutes=mins)), None

def load_ics(path):
    evs = []
    for b in re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT", open(path).read(), re.S):
        g = lambda k: re.search(rf"{k}:(.*)", b).group(1).strip()
        evs.append((dt.datetime.strptime(g("DTSTART"), "%Y%m%dT%H%M%S"), dt.datetime.strptime(g("DTEND"), "%Y%m%dT%H%M%S"), g("SUMMARY")))
    return evs

def clash(slot, evs): return next((e for e in evs if slot[0] < e[1] and e[0] < slot[1]), None)

def next_free(slot, evs):
    length, t = slot[1] - slot[0], slot[0]
    for _ in range(64):
        t += dt.timedelta(minutes=30)
        if t.time() >= DAY[1] or (t + length).time() > DAY[1]: t = dt.datetime.combine(t.date() + dt.timedelta(days=1), DAY[0])
        if t.weekday() < 5 and not clash((t, t + length), evs): return (t, t + length)

def add_ics(path, uid, slot, summary):
    s = open(path).read().replace("END:VCALENDAR", f"BEGIN:VEVENT\nUID:{uid}@calbot\nDTSTART:{slot[0]:%Y%m%dT%H%M%S}\nDTEND:{slot[1]:%Y%m%dT%H%M%S}\nSUMMARY:{summary}\nEND:VEVENT\nEND:VCALENDAR")
    open(path, "w").write(s)

def handle(req, ics, extractor=extract):
    x = extractor(req["text"]); slot, err = validate(x); name = req["from"].split("@")[0].capitalize()
    if err: return {"id": req["id"], "extracted": x, "action": "ask", "draft": f"Hi {name}, happy to meet. Which day and time suit you, and for how long?", "why": err}
    evs = load_ics(ics); c = clash(slot, evs)
    if c or not (DAY[0] <= slot[0].time() and slot[1].time() <= DAY[1]):
        alt = next_free(slot, evs); why = f"clashes with {c[2]}" if c else "outside working hours"
        return {"id": req["id"], "extracted": x, "action": "propose", "why": why, "proposed": f"{alt[0]:%Y-%m-%d %H:%M}",
                "draft": f"Hi {name}, that time doesn't work for me. Could we do {alt[0]:%a %d %b at %H:%M} instead?"}
    add_ics(ics, req["id"], slot, f"{x.get('topic') or 'Meeting'} ({name})")
    return {"id": req["id"], "extracted": x, "action": "booked", "slot": f"{slot[0]:%Y-%m-%d %H:%M}-{slot[1]:%H:%M}",
            "draft": f"Hi {name}, booked for {slot[0]:%a %d %b at %H:%M}. See you then."}

if __name__ == "__main__":
    ics = sys.argv[2] if len(sys.argv) > 2 else "docs/calendar-after.ics"
    open(ics, "w").write(open("calendar.ics").read())
    out = [handle(r, ics) for r in json.load(open(sys.argv[1] if len(sys.argv) > 1 else "requests.json"))]
    json.dump(out, open("docs/run.json", "w"), indent=1); print(json.dumps(out, indent=1))
