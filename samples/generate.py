"""Generate fictional demo documents; no real personal identifiers."""
from pathlib import Path
import sys
import fitz
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from engine import SCHEMAS
ROOT=Path(__file__).parent
DATA={
'Invoice':['Northstar Demo Supplies','Harbor Example Studio','DEMO-INV-001','06 Dec 2026','20 Dec 2026','INR 10000','INR 1800','INR 11800'],
'Contract':['Example Studio','Demo Services','DEMO-CON-002','01 Dec 2026','31 Dec 2026','INR 25000','Example jurisdiction','Design services'],
'Legal notice':['Sample Legal Office','Example Recipient','DEMO-NOT-003','03 Dec 2026','17 Dec 2026','Sample contract query','Example jurisdiction','Provide written response'],
'Identity proof':['Sample Person','Fictional library card','DEMO-ID-004','01 Jan 2000','01 Dec 2026','01 Dec 2027','Example Library','Fictional address'],
'Application':['Sample Applicant','DEMO-APP-005','06 Dec 2026','Library membership','Example Administration','sample@example.invalid','Not supplied','Submitted'],
'Other':['Meeting summary','Sample Coordinator','DEMO-MEM-006','05 Dec 2026','Example Office','Planning meeting','Not applicable','Demo record'],
}
for category,values in DATA.items():
    name=category.lower().replace(' ','_'); doc=fitz.open(); page=doc.new_page(width=595,height=842)
    page.insert_text((55,65),'FICTIONAL SAMPLE - NOT AN OFFICIAL DOCUMENT',fontsize=11)
    page.insert_text((55,105),category.upper() if category!='Other' else 'MEETING SUMMARY',fontsize=21)
    for i,(k,v) in enumerate(zip(SCHEMAS[category],values)):
        page.insert_text((55,155+i*30),f'{k}: {v}',fontsize=12)
    doc.save(ROOT/(name+'.pdf'))
    if category=='Invoice':
        pix=page.get_pixmap(dpi=180); pix.save(ROOT/'invoice_scan.png'); scan=fitz.open(); p=scan.new_page(width=595,height=842); p.insert_image(p.rect,pixmap=pix); scan.save(ROOT/'invoice_scan.pdf'); scan.close()
    doc.close()
