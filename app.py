"""Local classroom demonstration. Run with uvicorn app:app."""
import os,json,sqlite3,csv,io,hashlib
from pathlib import Path
from datetime import datetime,timezone
from contextlib import closing
from fastapi import FastAPI,UploadFile,File,Form,HTTPException
from fastapi.responses import FileResponse,Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel,Field,PositiveInt
from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from PIL import Image,ImageOps
import fitz
from engine import SCHEMAS,read_document,analyze,normalize
from confidence import assess,settings,norm
ROOT=Path(__file__).resolve().parent
DB=Path(os.getenv('DOCMIND_DB',str(ROOT/'docmind.sqlite3')))
app=FastAPI(title='DocMind');app.mount('/static',StaticFiles(directory=ROOT/'static'),name='static')
def now(): return datetime.now(timezone.utc).isoformat()
def db():
    conn=sqlite3.connect(DB);conn.row_factory=sqlite3.Row
    conn.execute('CREATE TABLE IF NOT EXISTS documents(id INTEGER PRIMARY KEY,filename TEXT,category TEXT,fields TEXT,raw_text TEXT,source TEXT,method TEXT,warning TEXT,status TEXT,created TEXT,verified TEXT)')
    columns={r['name'] for r in conn.execute('PRAGMA table_info(documents)')}
    for name,kind in [('confidence','TEXT'),('original','BLOB'),('digest','TEXT')]:
        if name not in columns: conn.execute(f'ALTER TABLE documents ADD COLUMN {name} {kind}')
    conn.execute('CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY,doc_id INTEGER,event TEXT,created TEXT,detail TEXT)');conn.commit();return conn

def row_dict(row):
    d=dict(row); d['fields']=json.loads(d['fields']);d['confidence']=json.loads(d.get('confidence') or '{}');d.pop('original',None);return d

def event(conn,doc_id,name,detail): conn.execute('INSERT INTO audit(doc_id,event,created,detail) VALUES(?,?,?,?)',(doc_id,name,now(),json.dumps(detail)))
def get(conn,doc_id):
    r=conn.execute('SELECT * FROM documents WHERE id=?',(doc_id,)).fetchone()
    if not r: raise HTTPException(404,'Document not found.')
    return r
@app.get('/')
def home(): return FileResponse(ROOT/'static/index.html')
@app.get('/api/config')
def config():
    t,a=settings();return {'schemas':SCHEMAS,'groq_configured':bool(os.getenv('GROQ_API_KEY','').strip()),'threshold':t,'audit_rate':a}
@app.post('/api/documents')
def upload(file:UploadFile=File(...),use_ai:bool=Form(False)):
    name=Path(file.filename or '').name;ext=Path(name).suffix.lower()
    if ext not in ('.pdf','.png','.jpg','.jpeg'): raise HTTPException(400,'Choose PDF, PNG or JPG.')
    data=file.file.read(10*1024*1024+1)
    if not data or len(data)>10*1024*1024: raise HTTPException(400,'File must be between 1 byte and 10 MB.')
    try: text,source,quality=read_document(data,ext,with_quality=True)
    except Exception as e: raise HTTPException(422,str(e) if isinstance(e,ValueError) else 'Unable to read document. Check file integrity and Tesseract installation.')
    category,fields,method,warning=analyze(text,use_ai)
    digest=hashlib.sha256(data).hexdigest();t,a=settings()
    with closing(db()) as conn,conn:
        conn.execute('BEGIN IMMEDIATE')
        dup=False
        if category=='Invoice':
            for r in conn.execute("SELECT fields FROM documents WHERE category='Invoice'"):
                f=json.loads(r['fields']);dup |= bool(norm(fields['Invoice number']) and norm(f.get('Invoice number',''))==norm(fields['Invoice number']) and norm(f.get('Supplier',''))==norm(fields['Supplier']))
        c=assess(text,category,fields,quality,warning,dup,t,a,digest)
        # A repeated exact file also needs review, regardless of type.
        if conn.execute('SELECT 1 FROM documents WHERE digest=?',(digest,)).fetchone():
            c['reasons'].append('Identical file already uploaded');c['status']='Pending'
        status=c['status'];stamp=now()
        cur=conn.execute('INSERT INTO documents(filename,category,fields,raw_text,source,method,warning,status,created,verified,confidence,original,digest) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',(name,category,json.dumps(fields),text,source,method,warning,status,stamp,stamp if status=='Auto-approved' else None,json.dumps(c),data,digest))
        event(conn,cur.lastrowid,'Routed',{'status':status,'confidence':c,'category':category,'fields':fields})
        return row_dict(get(conn,cur.lastrowid))
@app.get('/api/documents')
def list_docs(q:str='',status:str='',category:str=''):
    with closing(db()) as conn:
        rows=conn.execute('SELECT id,filename,category,fields,raw_text,source,method,warning,status,created,verified,confidence,digest FROM documents ORDER BY id DESC').fetchall()
        return [d for r in rows if (d:=row_dict(r)) and (not status or d['status']==status) and (not category or d['category']==category) and (not q or q.lower() in (d['filename']+' '+d['category']+' '+json.dumps(d['fields'])).lower())]
@app.get('/api/documents/{doc_id}/source')
def source(doc_id:int,page:int=1):
    with closing(db()) as conn: r=get(conn,doc_id);data=r['original'];name=r['filename']
    if not data: raise HTTPException(404,'Original unavailable for legacy record.')
    if Path(name).suffix.lower()=='.pdf':
        with fitz.open(stream=data,filetype='pdf') as pdf:
            if not 1<=page<=len(pdf): raise HTTPException(404,'Page not found.')
            img=pdf[page-1].get_pixmap(dpi=110,alpha=False).tobytes('png'); count=len(pdf)
    else:
        if page!=1: raise HTTPException(404,'Page not found.')
        with Image.open(io.BytesIO(data)) as im:
            im=ImageOps.exif_transpose(im).convert('RGB');im.thumbnail((1400,1800));out=io.BytesIO();im.save(out,format='PNG');img=out.getvalue();count=1
    return Response(img,media_type='image/png',headers={'X-Page-Count':str(count),'Cache-Control':'no-store'})
@app.get('/api/documents/{doc_id}/audit')
def audit(doc_id:int):
    with closing(db()) as conn:
        get(conn,doc_id);return [{**dict(r),'detail':json.loads(r['detail'])} for r in conn.execute('SELECT * FROM audit WHERE doc_id=? ORDER BY id',(doc_id,))]
class Review(BaseModel):
    category:str
    fields:dict[str,str]
    note:str=''
@app.put('/api/documents/{doc_id}/verify')
def verify(doc_id:int,review:Review):
    try: fields=normalize(review.category,review.fields)
    except ValueError: raise HTTPException(400,'Invalid document category.')
    with closing(db()) as conn,conn:
        conn.execute('BEGIN IMMEDIATE');before=row_dict(get(conn,doc_id))
        if before['status']!='Pending': raise HTTPException(409,'Only pending documents can be manually verified.')
        conn.execute('UPDATE documents SET category=?,fields=?,status=?,verified=? WHERE id=?',(review.category,json.dumps(fields),'Verified',now(),doc_id))
        event(conn,doc_id,'Human verified',{'before':{'category':before['category'],'fields':before['fields']},'after':{'category':review.category,'fields':fields},'note':review.note[:1000]})
        return row_dict(get(conn,doc_id))
class DeleteSelection(BaseModel):
    ids:list[PositiveInt]=Field(min_length=1,max_length=500)

def delete_records(ids):
    ids=list(dict.fromkeys(ids));marks=','.join('?' for _ in ids)
    with closing(db()) as conn,conn:
        conn.execute('BEGIN IMMEDIATE')
        found={r['id'] for r in conn.execute(f'SELECT id FROM documents WHERE id IN ({marks})',ids)}
        if found!=set(ids): raise HTTPException(404,'One or more scans no longer exist. Refresh the list and try again.')
        conn.execute(f'DELETE FROM audit WHERE doc_id IN ({marks})',ids)
        conn.execute(f'DELETE FROM documents WHERE id IN ({marks})',ids)
    return {'deleted':ids,'count':len(ids)}

@app.delete('/api/documents/{doc_id}')
def delete_document(doc_id:PositiveInt):
    return delete_records([doc_id])

@app.post('/api/documents/delete')
def delete_selection(selection:DeleteSelection):
    return delete_records(selection.ids)

@app.get('/api/export/{fmt}')
def export(fmt:str,scope:str='approved'):
    if fmt not in ('csv','xlsx','json'): raise HTTPException(400,'Use csv, xlsx or json.')
    if scope not in ('approved','all'): raise HTTPException(400,'Use approved or all for scope.')
    where="WHERE status IN ('Verified','Auto-approved')" if scope=='approved' else ''
    # Export metadata and extracted fields without loading every original upload into memory.
    columns='id,filename,category,fields,source,method,status,created,verified,confidence'
    with closing(db()) as conn: records=[row_dict(r) for r in conn.execute(f'SELECT {columns} FROM documents {where} ORDER BY id')]
    records=[{k:v for k,v in r.items() if k not in ('raw_text','warning','digest')} for r in records]
    if fmt=='json': content=json.dumps(records,indent=2);mime='application/json'
    else:
        labels=['id','filename','category','status','created','verified']+list(dict.fromkeys(k for keys in SCHEMAS.values() for k in keys))
        def safe(v):
            s=str(v or '');return "'"+s if s.lstrip().startswith(('=','+','-','@')) else s
        rows=[[safe(r['fields'].get(k,r.get(k,''))) for k in labels] for r in records]
        if fmt=='csv':
            out=io.StringIO();writer=csv.writer(out);writer.writerow(labels);writer.writerows(rows)
            content='\ufeff'+out.getvalue();mime='text/csv'
        else:
            workbook=Workbook();sheet=workbook.active;sheet.title='Scans';sheet.append(labels)
            for row in rows:
                # Explicit text cells preserve identifiers and prevent formula execution.
                sheet.append([ILLEGAL_CHARACTERS_RE.sub('',value) for value in row])
                for cell in sheet[sheet.max_row]: cell.data_type='s'
            for cell in sheet[1]: cell.font=Font(bold=True)
            sheet.freeze_panes='A2';sheet.auto_filter.ref=sheet.dimensions
            for index,label in enumerate(labels,1): sheet.column_dimensions[get_column_letter(index)].width=min(42,max(18,len(label)+2))
            out=io.BytesIO();workbook.save(out);content=out.getvalue()
            mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    return Response(content,media_type=mime,headers={'Content-Disposition':f'attachment; filename="docmind-{scope}.{fmt}"','Cache-Control':'no-store'})
