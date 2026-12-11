from fastapi import FastAPI, UploadFile, File, HTTPException, Request, Response, Depends
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from pathlib import Path
import sqlite3, uuid, re, shutil
import os, json, time, hmac, hashlib, secrets, base64
from datetime import datetime, date, timedelta

BASE = Path(__file__).resolve().parent
DB = BASE / 'waste_guide.db'
UPLOADS = BASE / 'uploads'
UPLOADS.mkdir(exist_ok=True)
app = FastAPI(title='Smart Local Waste & Recycling Guide', version='1.0.0')
app.mount('/static', StaticFiles(directory=BASE/'static'), name='static')
app.mount('/uploads', StaticFiles(directory=UPLOADS), name='uploads')

# Admin authentication settings. Configure these in CMD before starting the server.
ADMIN_USERNAME = os.getenv('ECOTRACK_ADMIN_USERNAME', '').strip()
ADMIN_PASSWORD = os.getenv('ECOTRACK_ADMIN_PASSWORD', '')
SESSION_SECRET = os.getenv('ECOTRACK_SESSION_SECRET', '')
SESSION_COOKIE = 'ecotrack_admin_session'
SESSION_TTL_SECONDS = 8 * 60 * 60  # 8 hours


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode('ascii').rstrip('=')


def _session_signature(payload: str) -> str:
    if not SESSION_SECRET:
        raise HTTPException(503, 'Admin session secret is not configured.')
    digest = hmac.new(SESSION_SECRET.encode('utf-8'), payload.encode('ascii'), hashlib.sha256).digest()
    return _b64url(digest)


def _make_session(username: str) -> str:
    payload = _b64url(json.dumps({'sub': username, 'exp': int(time.time()) + SESSION_TTL_SECONDS}, separators=(',', ':')).encode('utf-8'))
    return payload + '.' + _session_signature(payload)


def require_admin(request: Request):
    token = request.cookies.get(SESSION_COOKIE, '')
    try:
        payload, supplied_signature = token.split('.', 1)
        expected_signature = _session_signature(payload)
        if not hmac.compare_digest(supplied_signature, expected_signature):
            raise ValueError('Invalid signature')
        padded = payload + '=' * (-len(payload) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded.encode('ascii')))
        if data.get('sub') != ADMIN_USERNAME or int(data.get('exp', 0)) < int(time.time()):
            raise ValueError('Expired session')
        if not ADMIN_USERNAME or not ADMIN_PASSWORD:
            raise ValueError('Admin credentials are not configured')
        return data['sub']
    except Exception:
        raise HTTPException(status_code=401, detail='Admin login required.')

ITEMS = [
('Plastic water bottle','Plastic','Empty, rinse and dry. Put in the dry recyclable stream where accepted.','Remove cap if local rules require it.'),
('Plastic food container','Plastic','Rinse and dry. Recycle only if marked/accepted by your local collector.','Greasy or food-contaminated containers may be rejected.'),
('Plastic carry bag','Plastic','Reuse where possible; otherwise use a designated plastic collection point.','Do not mix loose bags into curbside recycling.'),
('PET bottle','Plastic','Empty, rinse, flatten if requested and send to dry-waste collection.','Keep separate from wet waste.'),
('Glass bottle','Glass','Empty and rinse. Take to a glass collection point if curbside glass is unavailable.','Wrap broken glass and label it clearly.'),
('Glass jar','Glass','Rinse and place in glass recycling if accepted locally.','Remove food residue.'),
('Newspaper','Paper','Keep clean and dry; bundle with paper recyclables.','Wet or oily paper is usually not recyclable.'),
('Cardboard box','Paper','Flatten and keep dry for paper/cardboard collection.','Remove tape and food contamination where practical.'),
('Office paper','Paper','Keep clean and dry; add to paper recycling.','Shredded paper may need a separate collection.'),
('Pizza box','Paper','Recycle clean sections; put greasy sections in wet/organic waste where available.','Food-soiled cardboard contaminates paper recycling.'),
('Aluminium can','Metal','Empty, rinse and place with metal recyclables.','Sharp edges: handle carefully.'),
('Steel food can','Metal','Rinse and put with metal recyclables if accepted.','Do not leave food residue.'),
('Metal foil','Metal','Clean foil can be recycled where accepted; bundle into a ball.','Food-soiled foil belongs in residual waste.'),
('Food scraps','Organic','Use a home/community compost system or wet-waste collection.','Avoid plastic bags in compost.'),
('Vegetable peels','Organic','Compost or place in the designated wet-waste bin.','Keep separate from dry recyclables.'),
('Tea leaves','Organic','Compost or wet-waste collection.','Remove staples and tea-bag plastics.'),
('Garden leaves','Organic','Compost or use municipal green-waste collection.','Do not burn leaves.'),
('Batteries','Hazardous','Store safely and take to an authorised battery/e-waste collection point.','Never put loose batteries in household bins.'),
('Lithium-ion battery','Hazardous','Tape exposed terminals and take to an authorised e-waste/battery handler.','Do not puncture, crush or place in fire.'),
('Mobile phone','E-waste','Wipe personal data and hand over to an authorised e-waste collection centre.','Do not put in household waste.'),
('Laptop','E-waste','Back up and erase personal data; use an authorised e-waste recycler.','Remove batteries only if designed to be user-removable.'),
('Charger and cables','E-waste','Collect separately and deliver to an authorised e-waste handler.','Do not burn cables.'),
('Television','E-waste','Arrange authorised e-waste collection or retailer take-back.','Contains components needing specialist handling.'),
('Light bulb','Special','Keep intact and check local collection instructions; CFL/tube lights need special handling.','Do not crush fluorescent lamps.'),
('CFL tube light','Hazardous','Take intact to an authorised hazardous/e-waste collection point.','May contain mercury; do not break.'),
('Expired medicine','Medical','Return to a pharmacy or authorised medicine take-back point where available.','Do not flush medicines or mix with recyclables.'),
('Syringe','Medical','Place immediately in a puncture-resistant sharps container and follow authorised biomedical-waste guidance.','Never place loose sharps in household bins.'),
('Medical dressing','Medical','Follow healthcare-provider/local biomedical-waste instructions.','Do not recycle contaminated medical waste.'),
('Paint','Hazardous','Keep sealed and use an authorised household hazardous-waste collection service.','Do not pour into drains or soil.'),
('Used engine oil','Hazardous','Store in a sealed labelled container and return to an authorised collection point.','Never pour into drains or ground.'),
('Tyre','Special','Return to a tyre dealer or authorised tyre recycler.','Do not dump or burn.'),
('Clothes','Textile','Donate wearable items; use a textile collection/reuse point for damaged fabric.','Keep textiles clean and dry.'),
('Shoes','Textile','Donate usable pairs or use a textile/shoe collection programme.','Tie pairs together.'),
('Wood','Special','Reuse or contact a local bulky-waste/reuse service.','Painted/treated wood may need special handling.'),
('Ceramic mug','Residual','Reuse or donate if intact; otherwise wrap safely and use residual waste.','Not accepted in ordinary glass recycling.'),
('Thermocol','Plastic','Check for a dedicated foam-plastic collection point; otherwise follow local residual-waste rules.','Do not assume it is accepted with plastic bottles.'),
('Sanitary waste','Sanitary','Wrap securely and place in the designated sanitary/residual stream per local rules.','Never place loose in recycling.'),
('Diaper','Sanitary','Wrap securely and place in residual waste according to local collection rules.','Not recyclable in normal household streams.'),
('Used cooking oil','Special','Cool, store in a sealed bottle and hand to an authorised used-oil collector if available.','Never pour into drains.'),
('Coconut shell','Organic','Reuse or compost/chip where facilities accept it; otherwise use local green-waste guidance.','Large shells may need separate collection.'),
('Eggshells','Organic','Compost or place in wet waste where accepted.','Crush before composting.'),
('Milk carton','Composite','Empty and rinse; check whether local collectors accept multilayer cartons.','Not all paper recyclers accept composite packs.'),
('Juice carton','Composite','Empty, rinse and take to a dedicated carton collection point if available.','Keep out of paper stream unless accepted.'),
('Aerosol can','Hazardous','Use fully according to label and follow local hazardous-container collection rules.','Do not puncture, crush or burn.'),
('Pesticide container','Hazardous','Follow product label and authorised agricultural hazardous-waste return guidance.','Never reuse for food or water.'),
('Broken mirror','Residual','Wrap securely, label as sharp and follow residual-waste instructions.','Mirrors are not accepted as bottle glass.'),
('Scrap iron','Metal','Sell or deliver to a reputable scrap-metal collector.','Keep sharp pieces safely contained.'),
('Books','Paper','Donate reusable books; recycle damaged books if local paper collectors accept them.','Remove non-paper covers if required.'),
('Face mask','Sanitary','Place in a closed bag and follow local residual/sanitary waste rules.','Do not put in recycling.'),
('Disposable gloves','Sanitary','If uncontaminated, follow local residual rules; if medically contaminated, follow biomedical-waste instructions.','Do not recycle used gloves.'),
]

# All schedules below are illustrative demo data, not verified municipal timings.
SCHEDULES = [
('Wet waste','Daily','7:00 AM – 10:00 AM','Keep food scraps in a covered container. DEMO schedule — verify locally.'),
('Dry waste','Wednesday & Saturday','8:00 AM – 12:00 PM','Keep paper, plastic and metal clean and dry. DEMO schedule — verify locally.'),
('E-waste drop-off drive','First Sunday of month','10:00 AM – 2:00 PM','Sample event only; confirm before travelling.'),
('Garden waste','Friday','7:00 AM – 11:00 AM','Bundle branches and leaves. DEMO schedule — verify locally.'),
('Plastic and packaging','Tuesday','9:00 AM – 12:00 PM','Rinse and dry accepted packaging. DEMO schedule — verify locally.'),
('Bulky waste','Second Saturday of month','9:00 AM – 1:00 PM','Arrange collection before placing bulky items outside. DEMO schedule — verify locally.'),
('Textile reuse drive','Last Sunday of month','11:00 AM – 3:00 PM','Donate clean wearable clothes. Sample event only; confirm before travelling.'),
]

# These are fictional map markers around the demo map centre, not real facilities.
DROP_OFFS = [
('Demo Dry Waste Collection Point','Dry waste / paper / plastic',26.5900,74.8600,'DEMO LOCATION — not an official facility listing.'),
('Demo E-waste Collection Point','Batteries / electronics',26.5850,74.8750,'DEMO LOCATION — verify an authorised handler before visiting.'),
('Demo Scrap & Metal Recycler','Metal / glass',26.6000,74.8500,'DEMO LOCATION — sample marker only.'),
('Demo Community Recycling Hub','Paper / cardboard',26.5950,74.8680,'DEMO LOCATION — sample marker only.'),
('Demo Organic Waste Centre','Organic / garden waste',26.5820,74.8580,'DEMO LOCATION — sample marker only.'),
('Demo Plastic Collection Point','Plastic packaging',26.6030,74.8660,'DEMO LOCATION — sample marker only.'),
('Demo Textile Donation Point','Clothes / shoes',26.5880,74.8470,'DEMO LOCATION — sample marker only.'),
('Demo Battery Return Point','Household batteries',26.5980,74.8780,'DEMO LOCATION — do not leave batteries without an authorised operator.'),
('Demo Glass Collection Point','Glass bottles / jars',26.5790,74.8700,'DEMO LOCATION — sample marker only.'),
('Demo Reuse and Repair Hub','Reusable household items',26.6070,74.8530,'DEMO LOCATION — sample marker only.'),
]

def connect():
    con=sqlite3.connect(DB); con.row_factory=sqlite3.Row; return con

def init_db():
    with connect() as c:
        c.execute('''CREATE TABLE IF NOT EXISTS items(id INTEGER PRIMARY KEY, name TEXT UNIQUE, category TEXT, instructions TEXT, note TEXT)''')
        c.execute('''CREATE TABLE IF NOT EXISTS reports(id TEXT PRIMARY KEY, type TEXT, description TEXT, lat REAL, lng REAL, image TEXT, status TEXT DEFAULT 'Received', created_at TEXT)''')
        c.execute('''CREATE TABLE IF NOT EXISTS feedback(id INTEGER PRIMARY KEY AUTOINCREMENT, item TEXT, correct INTEGER, comment TEXT, created_at TEXT)''')
        c.execute('''CREATE TABLE IF NOT EXISTS pickup_requests(
            id TEXT PRIMARY KEY, waste_type TEXT NOT NULL, preferred_date TEXT NOT NULL,
            address TEXT NOT NULL, contact TEXT NOT NULL, notes TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'Requested', created_at TEXT NOT NULL
        )''')
        c.executemany('INSERT OR IGNORE INTO items(name,category,instructions,note) VALUES(?,?,?,?)', ITEMS)

        # Seed clearly labelled demo activity once. INSERT OR IGNORE keeps restarts safe.
        demo_pickups = [
            ('DEMO-PK-001','Plastic',1,'Sector 1, Demo Colony','9000000001','Bottles and containers','Requested'),
            ('DEMO-PK-002','Organic',2,'Sector 2, Demo Colony','9000000002','Kitchen waste','Scheduled'),
            ('DEMO-PK-003','Paper',3,'Sector 3, Demo Colony','9000000003','Old newspapers','Collected'),
            ('DEMO-PK-004','E-waste',4,'Sector 4, Demo Colony','9000000004','Old keyboard and cables','Requested'),
            ('DEMO-PK-005','Glass',5,'Sector 5, Demo Colony','9000000005','Glass jars','Scheduled'),
            ('DEMO-PK-006','Metal',6,'Sector 6, Demo Colony','9000000006','Aluminium cans','Collected'),
            ('DEMO-PK-007','Plastic',7,'Sector 7, Demo Colony','9000000007','Clean plastic packaging','Requested'),
            ('DEMO-PK-008','Organic',8,'Sector 8, Demo Colony','9000000008','Garden leaves','Scheduled'),
            ('DEMO-PK-009','Paper',9,'Sector 9, Demo Colony','9000000009','Cardboard boxes','Collected'),
            ('DEMO-PK-010','Hazardous',10,'Sector 10, Demo Colony','9000000010','Used batteries — authorised handling only','Requested'),
            ('DEMO-PK-011','Textile',11,'Sector 11, Demo Colony','9000000011','Reusable clothes','Scheduled'),
            ('DEMO-PK-012','E-waste',12,'Sector 12, Demo Colony','9000000012','Old mobile phone','Collected'),
            ('DEMO-PK-013','Plastic',13,'Sector 13, Demo Colony','9000000013','PET bottles','Requested'),
            ('DEMO-PK-014','Organic',14,'Sector 14, Demo Colony','9000000014','Vegetable peels','Scheduled'),
            ('DEMO-PK-015','Metal',15,'Sector 15, Demo Colony','9000000015','Scrap metal','Collected'),
            ('DEMO-PK-016','Paper',16,'Sector 16, Demo Colony','9000000016','Office paper','Requested'),
            ('DEMO-PK-017','Glass',17,'Sector 17, Demo Colony','9000000017','Glass bottles','Scheduled'),
            ('DEMO-PK-018','Sanitary',18,'Sector 18, Demo Colony','9000000018','Sealed sanitary waste — follow local rules','Requested'),
            ('DEMO-PK-019','Plastic',19,'Sector 19, Demo Colony','9000000019','Food containers','Collected'),
            ('DEMO-PK-020','Organic',20,'Sector 20, Demo Colony','9000000020','Compostable food scraps','Requested'),
        ]
        today = date.today()
        now = datetime.now()
        c.executemany('''INSERT OR IGNORE INTO pickup_requests
            (id,waste_type,preferred_date,address,contact,notes,status,created_at)
            VALUES(?,?,?,?,?,?,?,?)''', [
                (rid,waste,(today+timedelta(days=offset)).isoformat(),address,contact,notes,status,
                 (now-timedelta(days=offset % 14, hours=offset % 8)).isoformat(timespec='minutes'))
                for rid,waste,offset,address,contact,notes,status in demo_pickups
            ])

        demo_reports = [
            ('DEMO-RP-001','Overflowing bin','DEMO: Public bin needs attention near the market.',26.5900,74.8600,'Received'),
            ('DEMO-RP-002','Missed collection','DEMO: Dry-waste collection was missed.',26.5850,74.8750,'Under Review'),
            ('DEMO-RP-003','Illegal dumping','DEMO: Mixed waste dumped beside an empty plot.',26.6000,74.8500,'Received'),
            ('DEMO-RP-004','Hazardous waste','DEMO: Discarded battery reported; specialist handling needed.',26.5920,74.8660,'Under Review'),
            ('DEMO-RP-005','Overflowing bin','DEMO: Community bin is almost full.',26.5880,74.8550,'Resolved'),
            ('DEMO-RP-006','Missed collection','DEMO: Organic waste pickup did not arrive on sample day.',26.5960,74.8620,'Received'),
            ('DEMO-RP-007','Illegal dumping','DEMO: Construction debris reported on the roadside.',26.6020,74.8580,'Under Review'),
            ('DEMO-RP-008','Other','DEMO: Recycling sign is damaged and hard to read.',26.5810,74.8680,'Resolved'),
            ('DEMO-RP-009','Overflowing bin','DEMO: Dry-waste container needs emptying.',26.5940,74.8520,'Received'),
            ('DEMO-RP-010','Missed collection','DEMO: Cardboard collection was missed.',26.6040,74.8720,'Rejected'),
            ('DEMO-RP-011','Hazardous waste','DEMO: Unknown container needs safe assessment; do not touch.',26.5860,74.8610,'Received'),
            ('DEMO-RP-012','Illegal dumping','DEMO: Bags of mixed waste left in a public area.',26.5980,74.8780,'Under Review'),
            ('DEMO-RP-013','Other','DEMO: Public recycling point needs clearer labels.',26.5830,74.8500,'Resolved'),
            ('DEMO-RP-014','Overflowing bin','DEMO: Litter around the collection point.',26.6070,74.8650,'Received'),
            ('DEMO-RP-015','Missed collection','DEMO: Sample pickup schedule needs confirmation.',26.5890,74.8790,'Under Review'),
        ]
        c.executemany('''INSERT OR IGNORE INTO reports
            (id,type,description,lat,lng,image,status,created_at)
            VALUES(?,?,?,?,?,?,?,?)''', [
                (rid,kind,description,lat,lng,None,status,
                 (now-timedelta(days=offset % 12, hours=offset % 6)).isoformat(timespec='minutes'))
                for offset,(rid,kind,description,lat,lng,status) in enumerate(demo_reports, start=1)
            ])
init_db()

class ReportIn(BaseModel):
    type: str = Field(min_length=3, max_length=80)
    description: str = Field(min_length=5, max_length=500)
    lat: float
    lng: float

class FeedbackIn(BaseModel):
    item: str
    correct: bool
    comment: str = ''

class PickupRequestIn(BaseModel):
    waste_type: str = Field(min_length=2, max_length=80)
    preferred_date: date
    address: str = Field(min_length=5, max_length=300)
    contact: str = Field(min_length=5, max_length=40)
    notes: str = Field(default='', max_length=500)

class PickupStatusIn(BaseModel):
    status: str

class ReportStatusIn(BaseModel):
    status: str


class AdminLoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=200)

@app.post('/api/admin/login')
def admin_login(data: AdminLoginIn, request: Request, response: Response):
    if not ADMIN_USERNAME or not ADMIN_PASSWORD or not SESSION_SECRET:
        raise HTTPException(503, 'Admin credentials/session secret are not configured. Set the ECOTRACK environment variables and restart the server.')
    username_ok = hmac.compare_digest(data.username.strip(), ADMIN_USERNAME)
    password_ok = hmac.compare_digest(data.password, ADMIN_PASSWORD)
    if not (username_ok and password_ok):
        raise HTTPException(401, 'Incorrect username or password.')
    response.set_cookie(
        key=SESSION_COOKIE,
        value=_make_session(ADMIN_USERNAME),
        max_age=SESSION_TTL_SECONDS,
        httponly=True,
        secure=request.url.scheme == 'https',
        samesite='lax',
        path='/'
    )
    return {'ok': True, 'username': ADMIN_USERNAME, 'expires_in': SESSION_TTL_SECONDS}


@app.post('/api/admin/logout')
def admin_logout(response: Response):
    response.delete_cookie(key=SESSION_COOKIE, path='/', httponly=True, samesite='lax')
    return {'ok': True, 'message': 'Admin logged out.'}


@app.get('/api/admin/me')
def admin_me(username: str = Depends(require_admin)):
    return {'authenticated': True, 'username': username}


@app.get('/', response_class=HTMLResponse)
def home(): return (BASE/'static'/'index.html').read_text(encoding='utf-8')

@app.get('/api/health')
def health(): return {'status':'ok','service':'Smart Waste Guide API','items_seeded':len(ITEMS)}

@app.get('/api/items')
def get_items(q: str = '', category: str = ''):
    with connect() as c:
        sql='SELECT * FROM items WHERE 1=1'; args=[]
        if q:
            sql+=' AND (name LIKE ? OR category LIKE ? OR instructions LIKE ?)'; term=f'%{q}%'; args += [term,term,term]
        if category and category!='All': sql+=' AND category=?'; args.append(category)
        sql+=' ORDER BY name LIMIT 100'
        rows=c.execute(sql,args).fetchall()
    return [dict(r) for r in rows]

@app.get('/api/categories')
def categories(): return ['All'] + sorted(set(x[1] for x in ITEMS))

@app.get('/api/schedule')
def schedule():
    return [{'waste_type':a,'days':b,'time':d,'details':e} for a,b,d,e in SCHEDULES]

@app.get('/api/dropoffs')
def dropoffs():
    return [{'id':i,'name':n,'type':t,'lat':lat,'lng':lng,'note':note} for i,(n,t,lat,lng,note) in enumerate(DROP_OFFS,1)]

@app.get('/api/reports')
def reports():
    with connect() as c: rows=c.execute('SELECT * FROM reports ORDER BY created_at DESC LIMIT 100').fetchall()
    return [dict(r) for r in rows]

@app.post('/api/reports')
def create_report(data: ReportIn):
    rid=str(uuid.uuid4())[:8]
    with connect() as c:
        c.execute('INSERT INTO reports(id,type,description,lat,lng,status,created_at) VALUES(?,?,?,?,?,?,?)',
                  (rid,data.type,data.description,data.lat,data.lng,'Received',datetime.now().isoformat(timespec='minutes')))
    return {'ok':True,'id':rid,'message':'Report submitted. A local moderator can review it.'}

@app.post('/api/feedback')
def feedback(data: FeedbackIn):
    with connect() as c: c.execute('INSERT INTO feedback(item,correct,comment,created_at) VALUES(?,?,?,?)',(data.item,int(data.correct),data.comment,datetime.now().isoformat()))
    return {'ok':True}

@app.post('/api/classify')
async def classify(file: UploadFile = File(...)):
    if not file.content_type or not file.content_type.startswith('image/'): raise HTTPException(400,'Please upload an image file.')
    ext=Path(file.filename or 'photo.jpg').suffix.lower()
    if ext not in ['.jpg','.jpeg','.png','.webp']: ext='.jpg'
    name=f'{uuid.uuid4().hex}{ext}'; dest=UPLOADS/name
    with dest.open('wb') as out: shutil.copyfileobj(file.file,out)
    # Transparent demo fallback: filename matching only; no trained visual model is bundled.
    stem=re.sub(r'[^a-z0-9 ]',' ',Path(file.filename or '').stem.lower())
    match=None
    with connect() as c:
        rows=c.execute('SELECT * FROM items').fetchall()
        for row in rows:
            tokens=[x for x in re.split(r'[^a-z0-9]+',row['name'].lower()) if len(x)>2]
            if tokens and any(tok in stem for tok in tokens): match=dict(row); break
    if match:
        return {'image_url':f'/uploads/{name}','recognized':False,'confidence':0.35,'needs_confirmation':True,'item':match,'message':'Low-confidence demo match based on the filename, not visual AI. Please verify using search.'}
    return {'image_url':f'/uploads/{name}','recognized':False,'confidence':0.0,'needs_confirmation':True,'item':None,'message':'No trained visual classifier is installed yet. Use the waste search below to identify this item.'}

@app.get('/api/stats')
def stats():
    with connect() as c:
        total=c.execute('SELECT COUNT(*) n FROM items').fetchone()['n']
        reports=c.execute('SELECT COUNT(*) n FROM reports').fetchone()['n']
        pending=c.execute("SELECT COUNT(*) n FROM reports WHERE status='Received'").fetchone()['n']
        cats=c.execute('SELECT category,COUNT(*) count FROM items GROUP BY category').fetchall()
        pickup_total=c.execute('SELECT COUNT(*) n FROM pickup_requests').fetchone()['n']
        pickup_pending=c.execute("SELECT COUNT(*) n FROM pickup_requests WHERE status IN ('Requested','Scheduled')").fetchone()['n']
    return {'items':total,'reports':reports,'pending':pending,'categories':[dict(x) for x in cats],
            'pickup_requests':pickup_total,'pending_pickups':pickup_pending}

@app.get('/api/admin/summary')
def admin_summary(_: str = Depends(require_admin)):
    with connect() as c:
        counts = {
            'total_pickups': c.execute('SELECT COUNT(*) n FROM pickup_requests').fetchone()['n'],
            'requested_pickups': c.execute("SELECT COUNT(*) n FROM pickup_requests WHERE status='Requested'").fetchone()['n'],
            'scheduled_pickups': c.execute("SELECT COUNT(*) n FROM pickup_requests WHERE status='Scheduled'").fetchone()['n'],
            'collected_pickups': c.execute("SELECT COUNT(*) n FROM pickup_requests WHERE status='Collected'").fetchone()['n'],
            'total_reports': c.execute('SELECT COUNT(*) n FROM reports').fetchone()['n'],
            'open_reports': c.execute("SELECT COUNT(*) n FROM reports WHERE status IN ('Received','Under Review')").fetchone()['n'],
            'guide_items': c.execute('SELECT COUNT(*) n FROM items').fetchone()['n']
        }
        pickups = c.execute('SELECT * FROM pickup_requests ORDER BY created_at DESC LIMIT 100').fetchall()
        reports = c.execute('SELECT * FROM reports ORDER BY created_at DESC LIMIT 100').fetchall()
        waste_breakdown = c.execute('SELECT waste_type, COUNT(*) count FROM pickup_requests GROUP BY waste_type ORDER BY count DESC').fetchall()
    return {'counts': counts, 'pickups': [dict(x) for x in pickups], 'reports': [dict(x) for x in reports],
            'waste_breakdown': [dict(x) for x in waste_breakdown]}

@app.patch('/api/reports/{report_id}/status')
def update_report_status(report_id: str, data: ReportStatusIn, _: str = Depends(require_admin)):
    allowed = {'Received', 'Under Review', 'Resolved', 'Rejected'}
    if data.status not in allowed:
        raise HTTPException(400, 'Status must be Received, Under Review, Resolved, or Rejected.')
    with connect() as c:
        cur = c.execute('UPDATE reports SET status=? WHERE id=?', (data.status, report_id.strip()))
        if cur.rowcount == 0:
            raise HTTPException(404, 'Community report not found.')
        row = c.execute('SELECT * FROM reports WHERE id=?', (report_id.strip(),)).fetchone()
    return dict(row)


@app.post('/api/pickup-requests')
def create_pickup_request(data: PickupRequestIn):
    if data.preferred_date < date.today():
        raise HTTPException(400, 'Preferred date cannot be in the past.')
    request_id = 'PK-' + uuid.uuid4().hex[:8].upper()
    created_at = datetime.now().isoformat(timespec='minutes')
    with connect() as c:
        c.execute('''INSERT INTO pickup_requests
            (id,waste_type,preferred_date,address,contact,notes,status,created_at)
            VALUES(?,?,?,?,?,?,?,?)''',
            (request_id, data.waste_type, data.preferred_date.isoformat(),
             data.address, data.contact, data.notes, 'Requested', created_at))
    return {'ok': True, 'request_id': request_id, 'id': request_id,
            'status': 'Requested', 'message': 'Demo pickup request created.'}

@app.get('/api/pickup-requests')
def get_pickup_requests(contact: str = '', _: str = Depends(require_admin)):
    # Listing every request exposes customer contact details; only admins may do that.
    with connect() as c:
        if contact.strip():
            rows = c.execute('''SELECT * FROM pickup_requests WHERE contact=?
                ORDER BY created_at DESC LIMIT 100''', (contact.strip(),)).fetchall()
        else:
            rows = c.execute('SELECT * FROM pickup_requests ORDER BY created_at DESC LIMIT 100').fetchall()
    return [dict(r) for r in rows]

@app.get('/api/pickup-requests/{request_id}')
def get_pickup_request(request_id: str):
    with connect() as c:
        row = c.execute('SELECT * FROM pickup_requests WHERE id=?', (request_id.strip().upper(),)).fetchone()
    if not row:
        raise HTTPException(404, 'Pickup request not found. Check the tracking ID.')
    return dict(row)

@app.patch('/api/pickup-requests/{request_id}/status')
def update_pickup_status(request_id: str, data: PickupStatusIn, _: str = Depends(require_admin)):
    allowed = {'Requested', 'Scheduled', 'Collected', 'Cancelled'}
    if data.status not in allowed:
        raise HTTPException(400, 'Status must be Requested, Scheduled, Collected, or Cancelled.')
    with connect() as c:
        cur = c.execute('UPDATE pickup_requests SET status=? WHERE id=?',
                        (data.status, request_id.strip().upper()))
        if cur.rowcount == 0:
            raise HTTPException(404, 'Pickup request not found.')
        row = c.execute('SELECT * FROM pickup_requests WHERE id=?',
                        (request_id.strip().upper(),)).fetchone()
    return dict(row)
