import re
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo
from urllib.parse import urlencode
import aiohttp
from bs4 import BeautifulSoup

BASE = 'https://zkh-center.ru'
LOGIN = BASE + '/moscow/samolet/'
METERS = BASE + '/metering_devices'

class AuthError(Exception): pass
class ParseError(Exception): pass
class SubmissionError(Exception): pass

def parse_date(text):
    try: return datetime.strptime(text, '%d.%m.%Y').date()
    except ValueError: return None

def decimal(text):
    return Decimal(text.replace(' ', '').replace('\xa0', '').replace(',', '.').replace('−', '-'))

def parse(html):
    soup = BeautifulSoup(html, 'html.parser')
    if soup.select_one('input[name=lc_or_login]'): raise AuthError('Login page returned')
    form = soup.select_one('form.myform input[name=act][value=add_meters]')
    if not form: raise ParseError('Meter form missing')
    metadata = {}
    meters = {}
    for row in soup.select('tr'):
        cells = [c.get_text(' ', strip=True) for c in row.find_all('td', recursive=False)]
        if len(cells) == 7 and parse_date(cells[5]):
            metadata[cells[1]] = dict(model=cells[4], installed=parse_date(cells[5]), verification=parse_date(cells[6]), digits=cells[3])
        inp = row.select_one('.meters[data-id]')
        if inp and len(cells) >= 5:
            try: reading = decimal(cells[4]) if cells[4] else None
            except ArithmeticError: reading = None
            meters[str(inp['data-id'])] = dict(serial=cells[1], kind=cells[2], date=parse_date(cells[3]), reading=reading)
    if not meters: raise ParseError('No meter input rows found')
    for m in meters.values(): m.update(metadata.get(m['serial'], {}))
    for tag in soup(['script','style']): tag.decompose()
    plain = soup.get_text(' ', strip=True)
    balance = re.search(r'ЗАДОЛЖЕННОСТЬ\s*:?\s*([+\-−]?\s*[\d\s.,]+)\s*(?:руб|₽)', plain, re.I)
    period = re.search(r'с\s+(\d{1,2})\s+по\s+(\d{1,2})\s+число', plain, re.I)
    day = datetime.now(ZoneInfo('Europe/Moscow')).day
    allowed = bool(period and int(period[1]) <= day <= int(period[2]) and not re.search(r'не можете вводить|разрешенный период.{0,80}(?:не наступил|закончился)', plain, re.I))
    return dict(meters=meters, balance=decimal(balance[1]) if balance else None, allowed=allowed, period=period.group(0) if period else None)

class Client:
    def __init__(self, session, login, password):
        self.session, self.login, self.password = session, login, password
        self.authenticated = False
    async def request(self, method, url, **kwargs):
        async with self.session.request(method, url, **kwargs) as r:
            r.raise_for_status()
            return await r.text(encoding='utf-8')
    async def authenticate(self):
        await self.request('GET', LOGIN)
        body = dict(id_region='15', region='moscow', sel='г.Москва и Московская обл', id_city='41', city='samolet', sel_city='ООО ', lc_or_login=self.login, password=self.password, act='login')
        await self.request('POST', LOGIN, data=urlencode(body), headers={'Content-Type':'application/x-www-form-urlencoded; charset=UTF-8','Origin':BASE,'Referer':LOGIN})
        self.authenticated = True
    async def read(self):
        if not self.authenticated: await self.authenticate()
        try: return parse(await self.request('GET', METERS))
        except AuthError:
            await self.authenticate()
            return parse(await self.request('GET', METERS))
    async def submit(self, meter_id, value):
        current = await self.read()
        meter = current['meters'].get(meter_id)
        if not current['allowed']: raise SubmissionError('Outside allowed submission period')
        if not meter or meter['reading'] is None: raise SubmissionError('Previous reading unavailable')
        if not value.is_finite() or value <= meter['reading']: raise SubmissionError('Reading must exceed previous reading')
        if value != value.quantize(Decimal('0.001')): raise SubmissionError('Maximum three decimal places')
        # Preserve the website's observed comma decimal convention. Never retry a write.
        await self.request('POST', BASE+'/', data={'act':'add_meters','measures':f'{meter_id}:{format(value,"f").replace(".",",")}', 'scroll':'438'}, headers={'Origin':BASE,'Referer':METERS})
        result = await self.read()
        if result['meters'].get(meter_id, {}).get('reading') != value:
            raise SubmissionError('Submission not confirmed by readback; do not retry blindly')
        return result
