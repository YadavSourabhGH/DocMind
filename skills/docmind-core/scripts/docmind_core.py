"""Text extraction, local baseline and optional Groq inference."""
import os, re, json, io
import pymupdf as fitz
from PIL import Image, ImageOps
import pytesseract
SCHEMAS = {
    'Invoice': ['Supplier','Customer','Invoice number','Invoice date','Due date','Subtotal','Tax','Total amount'],
    'Contract': ['Party A','Party B','Contract number','Effective date','End date','Contract value','Jurisdiction','Subject'],
    'Legal notice': ['Sender','Recipient','Reference number','Notice date','Response deadline','Subject','Jurisdiction','Requested action'],
    'Identity proof': ['Name','Document type','Document number','Date of birth','Issue date','Expiry date','Issuing authority','Address'],
    'Application': ['Applicant','Application number','Application date','Purpose','Department','Email','Phone','Status'],
    'Other': ['Title','Name','Reference number','Date','Organisation','Subject','Amount','Notes'],
}
KEYWORDS = {'Invoice':['invoice','subtotal','tax','total amount'], 'Contract':['contract','party a','party b','effective date'], 'Legal notice':['legal notice','response deadline','requested action'], 'Identity proof':['identity proof','date of birth','issuing authority'], 'Application':['application','applicant','department']}
MAX_PAGES=15
MAX_CHARS=40000

def ocr(image):
    image=ImageOps.exif_transpose(image)
    if image.width*image.height>25_000_000: raise ValueError('Image exceeds 25 megapixels.')
    data=pytesseract.image_to_data(ImageOps.grayscale(image),lang='eng',timeout=35,output_type=pytesseract.Output.DICT)
    lines={}; conf=[]
    for i,word in enumerate(data['text']):
        if not word.strip(): continue
        key=tuple(data[k][i] for k in ('block_num','par_num','line_num'))
        lines.setdefault(key,[]).append(word)
        score=float(data['conf'][i])
        if score>=0: conf.append(score)
    return '\n'.join(' '.join(words) for words in lines.values()), (sum(conf)/len(conf) if conf else 0)

def read_document(data, suffix, with_quality=False):
    parts=[]; methods=set(); qualities=[]
    if suffix=='.pdf':
        with fitz.open(stream=data,filetype='pdf') as doc:
            if doc.needs_pass: raise ValueError('Password-protected PDF is not supported.')
            if len(doc)>MAX_PAGES: raise ValueError('Maximum 15 PDF pages per document.')
            for page in doc:
                text=page.get_text().strip()
                if len(text)<40:
                    pix=page.get_pixmap(dpi=180,alpha=False)
                    text,quality=ocr(Image.open(io.BytesIO(pix.tobytes('png')))); qualities.append(quality); methods.add('OCR')
                else: methods.add('PDF text')
                parts.append(text)
    else:
        with Image.open(io.BytesIO(data)) as img:
            text,quality=ocr(img); parts.append(text); qualities.append(quality); methods.add('OCR')
    text='\n'.join(parts).strip()
    if not text: raise ValueError('No readable text found. Try a clearer document.')
    if len(text)>MAX_CHARS: raise ValueError('Document text exceeds the 40,000-character demo limit.')
    result=(text, ' + '.join(sorted(methods)))
    return (*result, min(qualities) if qualities else None) if with_quality else result

def baseline(text):
    lower=text.lower(); scores={k:sum(w in lower for w in words) for k,words in KEYWORDS.items()}
    category=max(scores,key=scores.get)
    if not scores[category]: category='Other'
    fields={}
    for label in SCHEMAS[category]:
        match=re.search(r'^\s*'+re.escape(label)+r'\s*[:=]\s*(.+)$',text,re.I|re.M)
        fields[label]=match.group(1).strip() if match else ''
    return category,fields

def normalize(category,fields):
    if category not in SCHEMAS or not isinstance(fields,dict): raise ValueError('Invalid model response')
    return {k: str(fields[k])[:1000] if isinstance(fields.get(k),(str,int,float)) and not isinstance(fields.get(k),bool) else '' for k in SCHEMAS[category]}

"""Conservative routing heuristics, not calibrated probabilities."""
import re, hashlib, os
from datetime import datetime
from decimal import Decimal, InvalidOperation

CRITICAL={'Contract','Legal notice','Identity proof','Other'}
MISSING={'','not supplied','not applicable','unknown','n/a','none','null','-'}
def norm(value): return ' '.join(str(value).casefold().split())
def date(value):
    for fmt in ('%d %b %Y','%d %B %Y','%Y-%m-%d','%d/%m/%Y','%d-%m-%Y'):
        try: return datetime.strptime(value.strip(),fmt).date()
        except ValueError: pass
    return None

def money(value):
    cleaned=re.sub(r'(?i)\b(?:INR|USD|EUR|GBP|Rs\.?)(?=\s|\d|$)|[₹$€,£]','',value).strip()
    try:
        n=Decimal(cleaned)
        return n if n.is_finite() and n>=0 else None
    except InvalidOperation: return None

def settings():
    def num(key,default,lo,hi):
        try: return max(lo,min(hi,int(os.getenv(key,str(default)))))
        except ValueError: return default
    return num('DOCMIND_THRESHOLD',90,90,100),num('DOCMIND_AUDIT_RATE',5,0,100)

def assess(text,category,fields,ocr_quality=None,warning='',duplicate=False,threshold=90,audit_rate=5,digest=''):
    source=norm(text); local,labels=baseline(text); scores={}; issues={}; reasons=[]
    hits={k:sum(w in text.lower() for w in words) for k,words in KEYWORDS.items()}
    top=hits.get(category,0); rival=max((v for k,v in hits.items() if k!=category),default=0)
    classification=98 if local==category and top>=3 and top>rival else 78 if local==category and category!='Other' else 55
    cap=100 if ocr_quality is None else max(0,min(100,round(ocr_quality)))
    classification=min(classification,cap)
    def flag(k,msg): issues.setdefault(k,[]).append(msg)
    for k,v in fields.items():
        n=norm(v)
        if n in MISSING: score=0; flag(k,'Missing or unavailable value')
        elif local==category and norm(labels.get(k,''))==n: score=98
        elif n in source: score=85; flag(k,'Value appears in text but label association is uncertain')
        else: score=35; flag(k,'Value not found verbatim in extracted source')
        scores[k]=min(score,cap)
        if 'date' in k.lower() or k=='Response deadline':
            if n not in MISSING and not date(v): flag(k,'Unrecognized date format')
    def order(a,b):
        x,y=date(fields[a]),date(fields[b])
        if x and y and y<x: flag(b,f'Must not precede {a}')
    if category=='Invoice':
        order('Invoice date','Due date')
        vals=[money(fields[k]) for k in ('Subtotal','Tax','Total amount')]
        for k,v in zip(('Subtotal','Tax','Total amount'),vals):
            if v is None: flag(k,'Invalid nonnegative amount')
        if all(v is not None for v in vals) and abs(vals[0]+vals[1]-vals[2])>Decimal('0.01'): flag('Total amount','Subtotal plus tax does not equal total')
        if duplicate: flag('Invoice number','Possible duplicate invoice for this supplier')
    if category=='Contract': order('Effective date','End date')
    if category=='Legal notice': order('Notice date','Response deadline')
    if category=='Identity proof': order('Issue date','Expiry date')
    if category=='Application' and not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',fields['Email']): flag('Email','Invalid email format')
    for k in issues: scores[k]=min(scores[k],89)
    if classification<threshold: reasons.append('Classification below threshold')
    if any(v<threshold for v in scores.values()): reasons.append('One or more fields below threshold')
    if issues: reasons.append('Field validation or evidence checks failed')
    if category in CRITICAL: reasons.append('Mandatory review: sensitive or ambiguous category')
    if warning: reasons.append('Processing fallback or warning')
    audit=not reasons and int(hashlib.sha256(digest.encode()).hexdigest()[:8],16)%100<audit_rate
    if audit: reasons.append('Sampled for quality audit before release')
    return {'classification':classification,'fields':scores,'overall':min([classification]+list(scores.values())), 'issues':issues,'reasons':reasons,'threshold':threshold,'audit_sample':audit,'ocr_quality':ocr_quality,'status':'Pending' if reasons else 'Auto-approved'}

# Standalone agent entrypoint: no sibling package imports or network requests.
def main():
    import argparse,sys
    from pathlib import Path
    parser=argparse.ArgumentParser(description='DocMind Core: read one document locally and return checked fields as JSON.')
    parser.add_argument('file',type=Path)
    parser.add_argument('--output',type=Path,help='New JSON file; existing files are never overwritten.')
    args=parser.parse_args()
    try:
        if args.file.suffix.lower() not in ('.pdf','.png','.jpg','.jpeg'): raise ValueError('Choose PDF, PNG or JPEG.')
        with args.file.open('rb') as handle: data=handle.read(10*1024*1024+1)
        if not data or len(data)>10*1024*1024: raise ValueError('File must be between 1 byte and 10 MB.')
        text,source,quality=read_document(data,args.file.suffix.lower(),True)
        category,fields=baseline(text)
        confidence=assess(text,category,fields,quality,audit_rate=0)
        result={'filename':args.file.name,'category':category,'fields':fields,'source':source,'method':'Local rules','status':confidence['status'],'confidence':confidence}
        content=json.dumps(result,indent=2,ensure_ascii=False)
        if args.output:
            with args.output.open('x',encoding='utf-8') as handle: handle.write(content+'\n')
        print(content)
    except Exception as exc:
        print(json.dumps({'error':str(exc)},ensure_ascii=False),file=sys.stderr);return 1
    return 0

if __name__=='__main__': raise SystemExit(main())
