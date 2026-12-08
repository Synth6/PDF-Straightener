import os, tempfile, shutil
from pathlib import Path
import cv2
import numpy as np
import pymupdf as fitz

def detect(page):
    pix = page.get_pixmap(matrix=fitz.Matrix(1.5,1.5), colorspace=fitz.csGRAY, alpha=False)
    gray = np.frombuffer(pix.samples,np.uint8).reshape(pix.height,pix.width)
    edges = cv2.Canny(gray, 50, 150)
    lines = cv2.HoughLinesP(edges,1,np.pi/1800, threshold=55,minLineLength=max(35,pix.width//15),maxLineGap=12)
    if lines is None: return 0.0
    angles=[]; weights=[]
    for x1,y1,x2,y2 in lines[:,0]:
        a=np.degrees(np.arctan2(y2-y1,x2-x1)); a=(a+90)%180-90
        if abs(a)<=15:
            angles.append(a); weights.append(np.hypot(x2-x1,y2-y1))
    if len(angles)<4: return 0.0
    a=np.array(angles); w=np.array(weights); order=np.argsort(a)
    median=a[order][np.searchsorted(np.cumsum(w[order]),w.sum()/2)]
    near=abs(a-median)<1.0
    if w[near].sum()<w.sum()*0.45: return 0.0
    val=float(np.average(a[near],weights=w[near]))
    return round(val,2) if abs(val)>=0.15 else 0.0

def rotated_page(out, source, index, angle):
    p=source[index]; r=p.rect
    if abs(angle)<0.01:
        out.insert_pdf(source,from_page=index,to_page=index); return
    # Expand canvas to avoid clipping; vector/text/image content stays intact.
    rad=np.radians(angle); c=abs(np.cos(rad)); s=abs(np.sin(rad))
    w=r.width*c+r.height*s; h=r.width*s+r.height*c
    target=out.new_page(width=w,height=h)
    target.show_pdf_page(target.rect,source,index,rotate=angle,keep_proportion=True)

def check_source(doc):
    if doc.needs_pass: raise ValueError('Password-protected PDF is not supported.')
    if doc.get_sigflags()>0: raise ValueError('Signed or signature-enabled PDF: correction could invalidate signatures.')
    if doc.is_form_pdf: raise ValueError('Interactive PDF forms are not supported.')
    if doc.embfile_count(): raise ValueError('PDF contains attachments; export is blocked to prevent loss.')

def export(source_path, dest_path, angles, replace=False, keep_backup=True):
    source_path=Path(source_path); dest_path=Path(dest_path)
    if source_path.resolve()==dest_path.resolve() and not replace: raise ValueError('Use Replace original explicitly.')
    fd,tmp=tempfile.mkstemp(suffix='.pdf',dir=dest_path.parent); os.close(fd)
    try:
        with fitz.open(source_path) as src, fitz.open() as out:
            check_source(src)
            if len(angles)!=len(src): raise ValueError('Page count changed; reopen the PDF.')
            for i,a in enumerate(angles):
                p=src[i]
                if abs(a)>=0.01 and (p.first_annot or p.first_widget or p.get_links()):
                    raise ValueError(f'Page {i+1} contains annotations, forms or links; correction blocked to prevent loss.')
                rotated_page(out,src,i,a)
            out.set_metadata(src.metadata)
            toc=src.get_toc()
            if toc: out.set_toc(toc)
            out.save(tmp,garbage=4,deflate=True)
        with fitz.open(tmp) as verify:
            if len(verify)!=len(angles): raise ValueError('Output verification failed.')
            for p in verify: p.get_pixmap(matrix=fitz.Matrix(.25,.25))
        if replace and keep_backup:
            backup=source_path.with_name(source_path.name+'.bak')
            if backup.exists(): raise FileExistsError(f'Backup already exists: {backup}. Move it before replacing again.')
            shutil.copy2(source_path,backup)
        os.replace(tmp,dest_path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)
