"""Builds data.json from AMFI's official NAV files."""
import calendar, json, re, time, urllib.request
from datetime import date, datetime, timedelta

BASE = "https://portal.amfiindia.com/"
PERIODS = ["1D","1W","1M","2M","3M","4M","5M","6M","YTD","1Y","3Y","5Y"]
YEARS = {"3Y": 3, "5Y": 5}

def get(path):
    for i in range(4):
        try:
            req = urllib.request.Request(BASE + path, headers={"User-Agent": "Mozilla/5.0"})
            return urllib.request.urlopen(req, timeout=300).read().decode("utf-8", "ignore")
        except Exception:
            if i == 3: raise
            time.sleep(20)

def rows(text):
    for line in text.splitlines():
        p = [x.strip() for x in line.split(";")]
        if len(p) >= 6 and p[0].isdigit():
            try:
                d = datetime.strptime(p[-1], "%d-%b-%Y").date(); nav = float(p[-2])
            except ValueError:
                continue
            if nav > 0: yield p, d, nav

def back(d, months):
    y, m = divmod(d.year * 12 + d.month - 1 - months, 12)
    return date(y, m + 1, min(d.day, calendar.monthrange(y, m + 1)[1]))

def target(p, d):
    if p == "1D": return d - timedelta(1)
    if p == "1W": return d - timedelta(7)
    if p == "YTD": return date(d.year - 1, 12, 31)
    return back(d, int(p[:-1]) * (12 if p[-1] == "Y" else 1))

def schemes():
    cat, out = "Other", {}
    for line in get("spages/NAVAll.txt").splitlines():
        if "Schemes" in line and "(" in line and ";" not in line:
            cat = line[line.index("(") + 1:line.rindex(")")].strip()
            continue
        for p, d, nav in rows(line):
            extra = p[4:6] if len(p) >= 8 else ["", ""]
            out[p[0]] = [p[3], extra[0], extra[1], cat, d, nav]
    latest = max(v[4] for v in out.values() if v[4] <= date.today())
    # running funds only: NAV published in the last 7 days
    return latest, {k: v for k, v in out.items() if latest - timedelta(7) <= v[4] <= latest}

def main():
    latest, funds = schemes()
    if len(funds) < 1000: raise SystemExit("AMFI file looks incomplete; keeping old data")
    result = {k: [] for k in funds}
    for p in PERIODS:
        end = target(p, latest)
        url = "DownloadNAVHistoryReport_Po.aspx?frmdt={:%d-%b-%Y}&todt={:%d-%b-%Y}".format(end - timedelta(18), end)
        hist = {}
        for r, d, nav in rows(get(url)):
            if r[0] in funds: hist.setdefault(r[0], {})[d] = nav
        if not hist: raise SystemExit("No history for " + p + "; keeping old data")
        for k, f in funds.items():
            t = target(p, f[4])
            old = [d for d in hist.get(k, {}) if t - timedelta(10) <= d <= t]
            value = None
            if old:
                ratio = f[5] / hist[k][max(old)]
                # a huge jump usually means a unit split: show blank, not a wrong %
                if p in YEARS or 0.55 < ratio < 2.5:
                    value = round((ratio ** (1 / YEARS.get(p, 1)) - 1) * 100, 2)
            result[k].append(value)
        print(p, "done")
    data = [[f[0], f[1], f[2], f[3], f[4].isoformat(), f[5], result[k]] for k, f in funds.items()]
    with open("data.json", "w") as out:
        json.dump({"asof": latest.isoformat(), "periods": PERIODS, "funds": data}, out, separators=(",", ":"))
    print(len(data), "funds saved")

if __name__ == "__main__": main()
