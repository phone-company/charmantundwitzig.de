#!/usr/bin/env python3
"""Liest den Podcast-Feed und schreibt die Folgen in sendungen.html (zwischen die FOLGEN-Marken)."""
import html, re, sys, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from zoneinfo import ZoneInfo

FEED = "https://anchor.fm/s/102b9ca64/podcast/rss"
SEITE = "sendungen.html"
ITUNES = "{http://www.itunes.com/dtds/podcast-1.0.dtd}"


class Absaetze(HTMLParser):
    """Macht aus der Feed-Beschreibung reine Textabsätze."""
    def __init__(self):
        super().__init__()
        self.teile = [""]

    def handle_starttag(self, tag, attrs):
        if tag in ("p", "br", "li", "div"):
            self.teile.append("")

    def handle_endtag(self, tag):
        if tag in ("p", "li", "div"):
            self.teile.append("")

    def handle_data(self, data):
        self.teile[-1] += data


def dauer(text):
    try:
        sek = 0
        for teil in text.split(":"):
            sek = sek * 60 + int(float(teil))
    except ValueError:
        return ""
    minuten = max(1, round(sek / 60))
    h, m = divmod(minuten, 60)
    return f"{h} Std. {m} Min." if h else f"{m} Min."


def folge(item):
    titel = (item.findtext("title") or "").strip()
    ton = item.find("enclosure")
    url = ton.get("url", "") if ton is not None else ""
    info = []
    if item.findtext("pubDate"):
        tag = parsedate_to_datetime(item.findtext("pubDate")).astimezone(ZoneInfo("Europe/Berlin"))
        info.append(tag.strftime("%d.%m.%Y"))
    if dauer(item.findtext(ITUNES + "duration") or ""):
        info.append(dauer(item.findtext(ITUNES + "duration")))
    p = Absaetze()
    p.feed(item.findtext("description") or "")
    p.close()
    text = "".join(f"<p>{html.escape(t.strip())}</p>" for t in p.teile if t.strip())
    player = (f'<audio controls preload="none" src="{html.escape(url)}"></audio>'
              if url.startswith("https://") else "")
    return (f'<article class="folge"><h2>{html.escape(titel)}</h2>'
            f'<p class="info">{" · ".join(info)}</p>{text}{player}</article>')


COUNTDOWN = """<div class="countdown" hidden data-ziel="ZIEL"><span><b></b><small>Tage</small></span><span><b></b><small>Stunden</small></span><span><b></b><small>Minuten</small></span><span><b></b><small>Sekunden</small></span></div>
<script>
(function () {
  var kasten = document.querySelector(".countdown"), ziel = Date.parse(kasten.dataset.ziel), takt;
  var felder = kasten.querySelectorAll("span"), namen = ["Tag", "Stunde", "Minute", "Sekunde"];
  function lauf() {
    var s = Math.floor((ziel - Date.now()) / 1000);
    kasten.hidden = false;
    if (s <= 0) { kasten.textContent = "Es ist so weit!"; kasten.className = "countdown fertig"; clearInterval(takt); return; }
    [s / 86400, s / 3600 % 24, s / 60 % 60, s % 60].forEach(function (wert, i) {
      var n = Math.floor(wert);
      felder[i].querySelector("b").textContent = String(n).padStart(2, "0");
      felder[i].querySelector("small").textContent = namen[i] + (n === 1 ? "" : (i ? "n" : "e"));
    });
  }
  takt = setInterval(lauf, 1000);
  lauf();
})();
</script>"""


def naechste_folge():
    """Schreibt den Kasten "Nächste Folge" in index.html, Inhalt aus naechste-folge.txt."""
    werte, text, im_text = {"datum": "", "titel": ""}, [], False
    for zeile in open("naechste-folge.txt", encoding="utf-8-sig").read().splitlines():
        if zeile.startswith("#"):
            continue
        name, _, wert = zeile.partition(":")
        if not im_text and name.strip().lower() in werte:
            werte[name.strip().lower()] = wert.strip()
        elif not im_text and name.strip().lower() == "text":
            im_text = True
            text.append(wert.strip())
        elif im_text:
            text.append(zeile.strip())
    tag, uhr, bald = None, None, werte["datum"].lower() == "demnächst"
    if werte["datum"] and not bald:
        angabe = werte["datum"].lower().replace("uhr", " ").replace(",", " ").split()
        try:
            tag = datetime.strptime(angabe[0], "%d.%m.%Y").date()
            if len(angabe) > 1:
                uhr = datetime.strptime(angabe[1], "%H:%M").time()
        except (ValueError, IndexError):
            print("::warning::Datum bitte als TT.MM.JJJJ HH:MM schreiben, z. B. 05.01.2027 18:00")
    heute = datetime.now(ZoneInfo("Europe/Berlin")).date()
    if werte["titel"] and not (tag and tag < heute):
        absaetze = "\n".join(text).strip()
        kasten = f'<h3>{html.escape(werte["titel"])}</h3>'
        if tag:
            um = f" um\u00a0{uhr:%H:%M}\u00a0Uhr" if uhr else ""
            kasten += f'<p class="info">Erscheint am {tag:%d.%m.%Y}{um}</p>'
            ziel = datetime.combine(tag, uhr or datetime.min.time(), ZoneInfo("Europe/Berlin"))
            kasten += COUNTDOWN.replace("ZIEL", ziel.isoformat())
        elif bald:
            kasten += '<p class="info">Erscheint demnächst</p>'
        kasten += "".join(f"<p>{html.escape(a.strip())}</p>"
                          for a in re.split(r"\n\s*\n", absaetze) if a.strip())
    else:
        kasten = "<p>Die nächste Folge ist in Arbeit. Schau bald wieder rein!</p>"
    seite = open("index.html", encoding="utf-8").read()
    neu, treffer = re.subn(r"(<!--NAECHSTE:START-->).*?(<!--NAECHSTE:ENDE-->)",
                           lambda m: m[1] + "\n" + kasten + "\n" + m[2], seite, flags=re.S)
    if not treffer:
        sys.exit("NAECHSTE-Marken fehlen in index.html")
    open("index.html", "w", encoding="utf-8").write(neu)


def main():
    naechste_folge()
    try:
        if len(sys.argv) > 1:
            daten = open(sys.argv[1], "rb").read()
        else:
            anfrage = urllib.request.Request(FEED, headers={"User-Agent": "charmantundwitzig.de"})
            daten = urllib.request.urlopen(anfrage, timeout=30).read()
        folgen = [folge(i) for i in ET.fromstring(daten).iter("item")]
        if not folgen:
            raise ValueError("keine Folgen im Feed")
    except Exception as fehler:  # alte Liste behalten, Seite trotzdem veröffentlichen
        print(f"::warning::Feed nicht gelesen, Folgenliste bleibt unverändert: {fehler}")
        return
    seite = open(SEITE, encoding="utf-8").read()
    neu, treffer = re.subn(r"(<!--FOLGEN:START-->).*?(<!--FOLGEN:ENDE-->)",
                           lambda m: m[1] + "\n" + "\n".join(folgen) + "\n" + m[2], seite, flags=re.S)
    if not treffer:
        sys.exit("FOLGEN-Marken fehlen in " + SEITE)
    open(SEITE, "w", encoding="utf-8").write(neu)
    print(f"{len(folgen)} Folgen eingetragen")


if __name__ == "__main__":
    main()
