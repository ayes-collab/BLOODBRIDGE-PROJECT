import os, sqlite3, uuid, bcrypt
from datetime import datetime, timezone
from pathlib import Path
from functools import wraps
from flask import Flask, request, jsonify, g
from flask_cors import CORS
from flask_jwt_extended import JWTManager, create_access_token, jwt_required, get_jwt_identity, get_jwt
from dotenv import load_dotenv
load_dotenv(Path(__file__).resolve().parents[1]/".env")
DB=os.getenv("DATABASE_PATH",str(Path(__file__).parent/"blood_bridge.db"))
GROUPS=["A+","A-","B+","B-","AB+","AB-","O+","O-"]
def stamp(): return datetime.now(timezone.utc).isoformat()
def conn():
    if "db" not in g:
        g.db=sqlite3.connect(DB); g.db.row_factory=sqlite3.Row; g.db.execute("PRAGMA foreign_keys=ON")
    return g.db
def init():
    Path(DB).parent.mkdir(parents=True,exist_ok=True)
    c=sqlite3.connect(DB)
    c.executescript("""
    CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY,name TEXT,email TEXT UNIQUE,password TEXT,role TEXT,phone TEXT,city TEXT,blood_group TEXT,available INTEGER,created TEXT);
    CREATE TABLE IF NOT EXISTS requests(id TEXT PRIMARY KEY,patient_id TEXT,patient_name TEXT,blood_group TEXT,units INTEGER,hospital TEXT,city TEXT,phone TEXT,required_date TEXT,request_type TEXT,notes TEXT,status TEXT,created TEXT);
    CREATE TABLE IF NOT EXISTS inventory(id TEXT PRIMARY KEY,hospital_id TEXT,hospital_name TEXT,blood_group TEXT,available INTEGER,reserved INTEGER,issued INTEGER,updated TEXT,UNIQUE(hospital_id,blood_group));
    CREATE TABLE IF NOT EXISTS notifications(id TEXT PRIMARY KEY,user_id TEXT,message TEXT,read INTEGER,created TEXT);
    """); c.commit(); c.close()
def safe(r):
    d=dict(r); d.pop("password",None); d["available"]=bool(d.get("available",0)); return d
def roles(*allowed):
    def dec(fn):
        @wraps(fn)
        @jwt_required()
        def run(*a,**k):
            if get_jwt().get("role") not in allowed:return jsonify(error="Forbidden for this role"),403
            return fn(*a,**k)
        return run
    return dec
app=Flask(__name__); app.config["JWT_SECRET_KEY"]=os.getenv("JWT_SECRET_KEY","dev-secret-change-me")
app.config["SECRET_KEY"]=os.getenv("SECRET_KEY","dev-secret-change-me")
app.config["JWT_ACCESS_TOKEN_EXPIRES"]=3600
CORS(app,origins=os.getenv("CORS_ORIGINS","http://localhost:5173").split(",")); JWTManager(app)
@app.teardown_appcontext
def close(e):
    c=g.pop("db",None)
    if c:c.close()
@app.get("/api/health")
def health():return jsonify(status="ok",database="sqlite")
@app.post("/api/auth/register")
def register():
    d=request.get_json() or {}; role=d.get("role")
    if not all(d.get(x) for x in ["name","email","password","role"]):return jsonify(error="Complete all required fields"),400
    if role not in ["donor","patient","hospital"]:return jsonify(error="Invalid role"),400
    if len(d["password"])<8:return jsonify(error="Password must be at least 8 characters"),400
    if role=="donor" and d.get("blood_group") not in GROUPS:return jsonify(error="Select a valid blood group"),400
    try:
        uid=str(uuid.uuid4()); hashed=bcrypt.hashpw(d["password"].encode(),bcrypt.gensalt()).decode()
        conn().execute("INSERT INTO users VALUES(?,?,?,?,?,?,?,?,?,?)",(uid,d["name"],d["email"].lower(),hashed,role,d.get("phone",""),d.get("city",""),d.get("blood_group",""),1,stamp()));conn().commit()
        return jsonify(message="Registration successful",id=uid),201
    except sqlite3.IntegrityError:return jsonify(error="Email already registered"),409
@app.post("/api/auth/login")
def login():
    d=request.get_json() or {}; r=conn().execute("SELECT * FROM users WHERE email=?",(d.get("email","").lower(),)).fetchone()
    if not r or not bcrypt.checkpw(d.get("password","").encode(),r["password"]):return jsonify(error="Invalid email or password"),401
    token=create_access_token(identity=r["id"],additional_claims={"role":r["role"],"name":r["name"]})
    return jsonify(access_token=token,user=safe(r))
@app.post("/api/auth/logout")
@jwt_required()
def logout():return jsonify(message="Logged out; clear the token in the client")
@app.get("/api/me")
@jwt_required()
def me():return jsonify(user=safe(conn().execute("SELECT * FROM users WHERE id=?",(get_jwt_identity(),)).fetchone()))
@app.get("/api/stats")
def stats():
    c=conn()
    return jsonify(donors=c.execute("SELECT count(*) FROM users WHERE role='donor'").fetchone()[0],requests=c.execute("SELECT count(*) FROM requests").fetchone()[0],fulfilled=c.execute("SELECT count(*) FROM requests WHERE status='Fulfilled'").fetchone()[0],blood_banks=c.execute("SELECT count(*) FROM users WHERE role='hospital'").fetchone()[0])
@app.get("/api/donors")
def donors():
    sql="SELECT id,name,city,blood_group,available FROM users WHERE role='donor'"; p=[]
    if request.args.get("blood_group"):sql+=" AND blood_group=?";p.append(request.args["blood_group"])
    if request.args.get("city"):sql+=" AND lower(city) LIKE ?";p.append("%"+request.args["city"].lower()+"%")
    return jsonify(donors=[safe(x) for x in conn().execute(sql+" ORDER BY available DESC,name",p)])
@app.put("/api/donors/<uid>")
@jwt_required()
def donor_update(uid):
    if get_jwt_identity()!=uid and get_jwt().get("role")!="admin":return jsonify(error="Forbidden"),403
    d=request.get_json() or {}
    for k in ["phone","city","blood_group","available"]:
        if k in d:
            if k=="blood_group" and d[k] not in GROUPS:return jsonify(error="Invalid blood group"),400
            conn().execute(f"UPDATE users SET {k}=? WHERE id=? AND role='donor'",(int(bool(d[k])) if k=="available" else d[k],uid))
    conn().commit();return jsonify(message="Donor profile updated")
@app.post("/api/requests")
@jwt_required()
def create_request():
    d=request.get_json() or {}
    if not all(d.get(k) for k in ["blood_group","units","hospital","city","phone"]):return jsonify(error="Complete required request details"),400
    try:n=int(d["units"])
    except:return jsonify(error="Units must be a number"),400
    if d["blood_group"] not in GROUPS or not 1<=n<=50:return jsonify(error="Invalid blood group or units"),400
    u=conn().execute("SELECT name FROM users WHERE id=?",(get_jwt_identity(),)).fetchone(); rid=str(uuid.uuid4())
    typ="Emergency" if d.get("request_type")=="Emergency" else "Normal"
    conn().execute("INSERT INTO requests VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",(rid,get_jwt_identity(),u["name"],d["blood_group"],n,d["hospital"],d["city"],d["phone"],d.get("required_date",""),typ,d.get("notes",""),"Pending",stamp()))
    for h in conn().execute("SELECT id FROM users WHERE role='hospital'").fetchall():
        conn().execute("INSERT INTO notifications VALUES(?,?,?,?,?)",(str(uuid.uuid4()),h["id"],f"{typ} request: {d['blood_group']} · {n} units · {d['city']}",0,stamp()))
    conn().commit();return jsonify(message="Request submitted",id=rid),201
@app.get("/api/requests")
@jwt_required()
def requests():
    role=get_jwt().get("role"); uid=get_jwt_identity()
    if role=="patient": rows=conn().execute("SELECT * FROM requests WHERE patient_id=? ORDER BY created DESC",(uid,)).fetchall()
    elif role in ["hospital","admin"]:rows=conn().execute("SELECT * FROM requests ORDER BY CASE request_type WHEN 'Emergency' THEN 0 ELSE 1 END,created DESC").fetchall()
    else:rows=[]
    return jsonify(requests=[dict(x) for x in rows])
@app.put("/api/requests/<rid>")
@jwt_required()
def request_update(rid):
    d=request.get_json() or {}; role=get_jwt().get("role"); row=conn().execute("SELECT * FROM requests WHERE id=?",(rid,)).fetchone()
    if not row:return jsonify(error="Request not found"),404
    status=d.get("status")
    if role=="patient":
        if row["patient_id"]!=get_jwt_identity() or status!="Cancelled":return jsonify(error="Forbidden"),403
    elif role=="hospital":
        if status not in ["Approved","Rejected","Fulfilled"]:return jsonify(error="Invalid status"),400
    elif role!="admin":return jsonify(error="Forbidden"),403
    if status not in ["Pending","Approved","Rejected","Fulfilled","Cancelled"]:return jsonify(error="Invalid status"),400
    if status=="Fulfilled" and row["status"]!="Fulfilled":
        inv=conn().execute("SELECT * FROM inventory WHERE hospital_id=? AND blood_group=?",(get_jwt_identity(),row["blood_group"])).fetchone()
        if role!="hospital" or not inv or inv["available"]<row["units"]:return jsonify(error="Insufficient inventory"),409
        conn().execute("UPDATE inventory SET available=available-?,issued=issued+?,updated=? WHERE id=?",(row["units"],row["units"],stamp(),inv["id"]))
    conn().execute("UPDATE requests SET status=? WHERE id=?",(status,rid))
    conn().execute("INSERT INTO notifications VALUES(?,?,?,?,?)",(str(uuid.uuid4()),row["patient_id"],"Your request status is "+status,0,stamp()))
    conn().commit();return jsonify(message="Status updated")
@app.get("/api/inventory")
@roles("hospital","admin")
def inventory():
    if get_jwt().get("role")=="hospital":rows=conn().execute("SELECT * FROM inventory WHERE hospital_id=?",(get_jwt_identity(),)).fetchall()
    else:rows=conn().execute("SELECT * FROM inventory").fetchall()
    return jsonify(inventory=[dict(x) for x in rows])
@app.post("/api/inventory")
@roles("hospital","admin")
def inventory_save():
    d=request.get_json() or {}; group=d.get("blood_group")
    try:n=int(d.get("available"))
    except:return jsonify(error="Enter a whole number of units"),400
    if group not in GROUPS or n<0:return jsonify(error="Invalid blood group or negative units"),400
    hid=get_jwt_identity()
    if get_jwt().get("role")=="admin" and d.get("hospital_id"):hid=d["hospital_id"]
    h=conn().execute("SELECT name FROM users WHERE id=? AND role='hospital'",(hid,)).fetchone()
    if not h:return jsonify(error="Hospital not found"),404
    old=conn().execute("SELECT id FROM inventory WHERE hospital_id=? AND blood_group=?",(hid,group)).fetchone()
    if old:conn().execute("UPDATE inventory SET available=?,updated=? WHERE id=?",(n,stamp(),old["id"]))
    else:conn().execute("INSERT INTO inventory VALUES(?,?,?,?,?,?,?,?)",(str(uuid.uuid4()),hid,h["name"],group,n,0,0,stamp()))
    conn().commit();return jsonify(message="Inventory saved")
@app.get("/api/notifications")
@jwt_required()
def notifications():
    rows=conn().execute("SELECT * FROM notifications WHERE user_id=? ORDER BY created DESC",(get_jwt_identity(),)).fetchall()
    return jsonify(notifications=[dict(x) for x in rows])
@app.put("/api/notifications/<nid>")
@jwt_required()
def notification_read(nid):
    conn().execute("UPDATE notifications SET read=1 WHERE id=? AND user_id=?",(nid,get_jwt_identity()));conn().commit();return jsonify(message="Read")
@app.get("/api/admin/summary")
@roles("admin")
def admin_summary():
    c=conn()
    return jsonify(users=c.execute("SELECT count(*) FROM users").fetchone()[0],donors=c.execute("SELECT count(*) FROM users WHERE role='donor'").fetchone()[0],patients=c.execute("SELECT count(*) FROM users WHERE role='patient'").fetchone()[0],hospitals=c.execute("SELECT count(*) FROM users WHERE role='hospital'").fetchone()[0],requests=c.execute("SELECT count(*) FROM requests").fetchone()[0],emergency=c.execute("SELECT count(*) FROM requests WHERE request_type='Emergency' AND status='Pending'").fetchone()[0])
def seed():
    if os.getenv("SEED_DEMO","false").lower()!="true":return
    for email,name,role,blood,pw in [("admin@bloodbridge.local","Admin","admin","","Admin123!"),("hospital@bloodbridge.local","Demo Blood Bank","hospital","","Hospital123!"),("donor@bloodbridge.local","Demo Donor","donor","O+","Donor123!"),("patient@bloodbridge.local","Demo Patient","patient","","Patient123!")]:
        if not conn().execute("SELECT id FROM users WHERE email=?",(email,)).fetchone():
            conn().execute("INSERT INTO users VALUES(?,?,?,?,?,?,?,?,?,?)",(str(uuid.uuid4()),name,email,bcrypt.hashpw(pw.encode(),bcrypt.gensalt()).decode(),role,"","Hyderabad",blood,1,stamp()))
    conn().commit()
init()
with app.app_context():seed()
if __name__=="__main__":app.run(host="0.0.0.0",port=5000,debug=True)
