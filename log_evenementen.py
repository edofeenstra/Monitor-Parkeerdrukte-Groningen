"""Publieke gemeentelijke evenementenkalender naar evenementen.json.
Vereist: requests, beautifulsoup4. Bewaart vorige export bij parse-fout.
"""
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
import requests
from bs4 import BeautifulSoup

URL = 'https://gemeente.groningen.nl/evenementenkalender'
OUT = Path('evenementen.json')
MONTHS = {'januari':1,'februari':2,'maart':3,'april':4,'mei':5,'juni':6,'juli':7,'augustus':8,'september':9,'oktober':10,'november':11,'december':12}
DAY = r'(?:ma|di|wo|do|vr|za|zo|maandag|dinsdag|woensdag|donderdag|vrijdag|zaterdag|zondag)'


def parse_date(label, year, month):
    """Best effort; meerdaagse of maandgrens-events blijven herkenbaar."""
    numbers = re.findall(r'\b(\d{1,2})\s+(januari|februari|maart|april|mei|juni|juli|augustus|september|oktober|november|december)\b',label,re.I)
    if numbers:
        d,m = numbers[0]
        first = re.search(r'\b(\d{1,2})\b', label)
        if first: d = first.group(1)
        try:return datetime(year, MONTHS[m.lower()],int(d)).date().isoformat()
        except ValueError:return None
    m = re.search(r'\b(\d{1,2})\b',label)
    if not m:return None
    try:return datetime(year,month,int(m.group(1))).date().isoformat()
    except ValueError:return None


def parse_calendar(html):
    soup = BeautifulSoup(html,'html.parser')
    main = soup.select_one('main') or soup.select_one('#main-content') or soup
    # Gebruik tekstregels van de kalender, niet navigatie en footer.
    for tag in main(['script','style','nav','footer']):tag.decompose()
    lines=[re.sub(r'\s+',' ',x).strip() for x in main.get_text('\n').splitlines()]
    lines=[x for x in lines if x]
    year=None;month=None;cancelled=False;items=[]
    for line in lines:
        if line.startswith('Geluidsdagen') and items:break
        ym=re.fullmatch(r'(20\d{2})',line)
        if ym:year=int(ym.group(1));month=None;continue
        mm=re.fullmatch(r'('+'|'.join(MONTHS)+r')\s+(20\d{2})',line,re.I)
        if mm:month=MONTHS[mm.group(1).lower()];year=int(mm.group(2));continue
        if 'Ingetrokken' in line and len(line)<40:cancelled=True;continue
        if '|' not in line or not re.match(r'^'+DAY+r'\b|^Iedere\s+',line,re.I):continue
        parts=[x.strip() for x in line.split('|')]
        if len(parts)<3 or not year or not month:continue
        date_label,name,location=parts[:3]
        start=parse_date(date_label,year,month)
        if not start:continue
        category=parts[-1] if len(parts)>4 else 'Onbekend'
        if len(category)>45:category='Onbekend'
        event={'id':hashlib.sha256((start+'|'+name+'|'+location).lower().encode()).hexdigest()[:16],
               'datum':start,'datum_tekst':date_label,'naam':name,'locatie':location,
               'tijd':parts[3] if len(parts)>3 else '',
               'op_afbouw':' | '.join(parts[4:-1]) if len(parts)>5 else '',
               'categorie':category,'status':'Ingetrokken' if cancelled else 'Aangevraagd',
               'bron':URL}
        items.append(event);cancelled=False
    return items


def main():
    response=requests.get(URL,timeout=35,headers={'User-Agent':'Mozilla/5.0 (compatible; GroningenEvenementenMonitor/1.0)'})
    response.raise_for_status()
    items=parse_calendar(response.text)
    if len(items)<5:
        raise RuntimeError(f'Parser vond slechts {len(items)} evenementen. Bestaande evenementen.json blijft behouden. Controleer paginavormgeving.')
    result={'bron':URL,'opgehaald_op':datetime.now(ZoneInfo('Europe/Amsterdam')).isoformat(timespec='seconds'),
            'opmerking':'Aangevraagde evenementenvergunningen, geen volledige agenda of gegarandeerd vergunde evenementen. Geen bezoekersprognose.',
            'aantal':len(items),'evenementen':items}
    OUT.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(f'{len(items)} evenementen opgeslagen in {OUT}')

if __name__=='__main__':main()
