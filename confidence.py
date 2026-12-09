"""Conservative routing heuristics, not calibrated probabilities."""
import re, hashlib, os
from datetime import datetime
from decimal import Decimal, InvalidOperation
from engine import SCHEMAS, KEYWORDS, baseline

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
