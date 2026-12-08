import sys
from pathlib import Path
import pymupdf as fitz
from PySide6.QtCore import Qt, QSettings, QTimer
from PySide6.QtGui import QImage,QPixmap,QIcon
from PySide6.QtWidgets import *
from engine import detect, rotated_page, export, check_source

class Preview(QScrollArea):
    def __init__(self, zoom, resized):
        super().__init__()
        self.zoom_callback=zoom; self.resized_callback=resized; self.drag_pos=None
        self.setAlignment(Qt.AlignCenter)
        self.setWidgetResizable(False)
        self.setMinimumSize(100,100)
        self.setStyleSheet('QScrollArea{background:#191e24;border:1px solid #3d4854;border-radius:6px;}')
        self.viewport().setStyleSheet('background:#191e24;')
        self.image=QLabel(); self.image.setAlignment(Qt.AlignCenter)
        self.image.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.image.setStyleSheet('background:transparent;')
        self.setWidget(self.image); self.image.resize(1,1)
        self.viewport().setCursor(Qt.OpenHandCursor)
    def wheelEvent(self,e):
        if e.modifiers() & Qt.ControlModifier:
            delta=e.angleDelta().y() or e.pixelDelta().y()
            if delta: self.zoom_callback(1 if delta>0 else -1)
            e.accept()
        else: super().wheelEvent(e)
    def mousePressEvent(self,e):
        if e.button()==Qt.LeftButton:
            self.drag_pos=e.position(); self.viewport().setCursor(Qt.ClosedHandCursor); e.accept()
        else: super().mousePressEvent(e)
    def mouseMoveEvent(self,e):
        if self.drag_pos is not None:
            d=e.position()-self.drag_pos; self.drag_pos=e.position()
            h=self.horizontalScrollBar(); v=self.verticalScrollBar()
            h.setValue(h.value()-round(d.x())); v.setValue(v.value()-round(d.y())); e.accept()
        else: super().mouseMoveEvent(e)
    def mouseReleaseEvent(self,e):
        if e.button()==Qt.LeftButton:
            self.drag_pos=None; self.viewport().setCursor(Qt.OpenHandCursor); e.accept()
        else: super().mouseReleaseEvent(e)
    def resizeEvent(self,e):
        super().resizeEvent(e); self.resized_callback()

class Window(QMainWindow):
    def __init__(self):
        super().__init__(); self.setWindowTitle('PDF Straightener'); self.resize(1250,800); self.setAcceptDrops(True)
        self.docs={}; self.current=None; self.index=0
        self.zoom=100; self.fit_mode=True; self.syncing=False
        self.resize_timer=QTimer(self); self.resize_timer.setSingleShot(True); self.resize_timer.setInterval(120); self.resize_timer.timeout.connect(self.refresh)
        root=QWidget(); self.setCentralWidget(root); layout=QVBoxLayout(root)
        bar=QHBoxLayout(); layout.addLayout(bar)
        for name,fn in [('＋ Add PDFs',self.add),('Auto detect all',self.auto),('Reset page',self.reset),('Save as…',self.save),('Save all…',self.batch),('Replace original…',self.replace)]:
            b=QPushButton(name); b.clicked.connect(fn); bar.addWidget(b)
        bar.addStretch()
        self.settings=QSettings('PDF Straightener','PDF Straightener')
        self.backup=QCheckBox('Keep backup')
        self.backup.setToolTip('Keep a .pdf.bak copy when replacing an original PDF.')
        self.backup.setChecked(self.settings.value('keep_backup',False,type=bool))
        self.backup.toggled.connect(lambda checked: self.settings.setValue('keep_backup',checked))
        bar.addWidget(self.backup)
        splitter=QSplitter(); layout.addWidget(splitter,1)
        self.files=QListWidget(); self.files.setMinimumWidth(200); self.files.currentItemChanged.connect(self.select); splitter.addWidget(self.files)
        right=QWidget(); rv=QVBoxLayout(right); splitter.addWidget(right); splitter.setSizes([230,1000])
        nav=QHBoxLayout(); rv.addLayout(nav)
        for text,delta in [('◀',-1),('▶',1)]:
            b=QPushButton(text); b.clicked.connect(lambda checked=False,d=delta:self.move(d)); nav.addWidget(b)
        self.page=QLabel('Drop PDFs to begin'); nav.addWidget(self.page); nav.addStretch()
        nav.addWidget(QLabel('Correction angle:')); self.angle=QDoubleSpinBox(); self.angle.setRange(-15,15); self.angle.setDecimals(2); self.angle.setSingleStep(.1); self.angle.setSuffix('°'); self.angle.valueChanged.connect(self.change); nav.addWidget(self.angle)
        b=QPushButton('Auto page'); b.clicked.connect(self.auto_page); nav.addWidget(b)
        zoom_bar=QHBoxLayout(); rv.addLayout(zoom_bar); zoom_bar.addStretch()
        for text,step in [('−',-1),('+',1)]:
            if step==1:
                self.zoom_label=QLabel('Fit page'); self.zoom_label.setAlignment(Qt.AlignCenter); self.zoom_label.setMinimumWidth(70); zoom_bar.addWidget(self.zoom_label)
            button=QPushButton(text); button.setFixedWidth(34); button.clicked.connect(lambda checked=False,d=step:self.adjust_zoom(d)); zoom_bar.addWidget(button)
        fit=QPushButton('Fit page'); fit.clicked.connect(self.fit_page); zoom_bar.addWidget(fit)
        self.sync_scroll=QCheckBox('Sync scrolling'); self.sync_scroll.setChecked(True); self.sync_scroll.toggled.connect(self.sync_toggled); zoom_bar.addWidget(self.sync_scroll); zoom_bar.addStretch()
        previews=QHBoxLayout(); rv.addLayout(previews,1); self.views=[]
        for title in ['ORIGINAL','STRAIGHTENED']:
            col=QVBoxLayout(); previews.addLayout(col,1); label=QLabel(title); label.setAlignment(Qt.AlignCenter); col.addWidget(label)
            view=Preview(self.adjust_zoom,self.schedule_resize); col.addWidget(view,1); self.views.append(view)
        for i,view in enumerate(self.views):
            for axis,bar in enumerate((view.horizontalScrollBar(),view.verticalScrollBar())):
                bar.valueChanged.connect(lambda value,i=i,axis=axis:self.sync_position(i,axis))
        self.statusBar().showMessage('Local processing • Original files remain untouched unless explicitly replaced')
        self.setStyleSheet('QWidget{background:#242a31;color:#e6e9ed;font-size:13px} QPushButton{background:#38454b;border:1px solid #52645e;border-radius:5px;padding:8px} QPushButton:hover{background:#286c50} QListWidget,QDoubleSpinBox{background:#1a2026;border:1px solid #46515a;padding:5px} QListWidget::item:selected{background:#286c50} QCheckBox::indicator{width:16px;height:16px;border:2px solid #9aa7ad;border-radius:3px;background:#1a2026} QCheckBox::indicator:checked{background:#29a36c;border:2px solid #b3ebce} QSplitter::handle{background:#46515a;width:3px}')
    def error(self,e): QMessageBox.warning(self,'PDF Straightener',str(e))
    def dragEnterEvent(self,e):
        if e.mimeData().hasUrls(): e.acceptProposedAction()
    def dropEvent(self,e): self.load([u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()])
    def add(self): self.load(QFileDialog.getOpenFileNames(self,'Open PDFs','','PDF (*.pdf)')[0])
    def load(self,paths):
        for path in paths:
            path=str(Path(path).resolve())
            if not path.lower().endswith('.pdf') or path in self.docs: continue
            try:
                with fitz.open(path) as d: check_source(d); self.docs[path]=[0.0]*len(d)
                item=QListWidgetItem(Path(path).name); item.setToolTip(path); item.setData(Qt.UserRole,path); self.files.addItem(item); self.files.setCurrentItem(item)
            except Exception as e: self.error(e)
    def select(self,item,old):
        if item: self.current=item.data(Qt.UserRole); self.index=0; self.refresh()
    def move(self,d):
        if self.current: self.index=max(0,min(len(self.docs[self.current])-1,self.index+d)); self.refresh()
    def schedule_resize(self):
        if hasattr(self,'views') and not self.syncing: self.resize_timer.start()
    def adjust_zoom(self,step):
        levels=[25,50,75,100,125,150,200,250,300,350,400]
        if self.fit_mode:
            self.fit_mode=False; self.zoom=100
            # Percentages are relative to fit-page size, not physical PDF points.
        self.zoom=next((x for x in levels if x>self.zoom),400) if step>0 else next((x for x in reversed(levels) if x<self.zoom),25)
        self.refresh()
    def fit_page(self):
        self.fit_mode=True; self.zoom=100; self.refresh()
    def sync_toggled(self,checked):
        if checked and len(self.views)==2:
            self.sync_position(0,0); self.sync_position(0,1)
    def sync_position(self,i,axis):
        if self.syncing or not self.sync_scroll.isChecked() or len(self.views)!=2:return
        self.syncing=True
        try:
            getter='horizontalScrollBar' if axis==0 else 'verticalScrollBar'
            a=getattr(self.views[i],getter)(); b=getattr(self.views[1-i],getter)()
            if a.maximum()>0: b.setValue(round(a.value()/a.maximum()*b.maximum()))
        finally:self.syncing=False
    def refresh(self):
        self.zoom_label.setText('Fit page' if self.fit_mode else f'{self.zoom}%')
        if not self.current:return
        angles=self.docs[self.current]; self.page.setText(f'Page {self.index+1} / {len(angles)}'); self.angle.blockSignals(True); self.angle.setValue(angles[self.index]); self.angle.blockSignals(False)
        self.zoom_label.setText('Fit page' if self.fit_mode else f'{self.zoom}%')
        centers=[]
        for view in self.views:
            centers.append([(bar.value()+bar.pageStep()/2)/(bar.maximum()+bar.pageStep()) if bar.maximum()>0 else .5 for bar in (view.horizontalScrollBar(),view.verticalScrollBar())])
        self.syncing=True
        try:
            with fitz.open(self.current) as doc, fitz.open() as out:
                rotated_page(out,doc,self.index,angles[self.index])
                pages=(doc[self.index],out[0])
                # Same pixels-per-point for both panes, based on available full viewport size.
                base=min(min(max(1,v.maximumViewportSize().width()-4)/p.rect.width,max(1,v.maximumViewportSize().height()-4)/p.rect.height) for v,p in zip(self.views,pages))
                for view,page in zip(self.views,pages): self.render(view,page,base*self.zoom/100)
            for view,center in zip(self.views,centers):
                for bar,f in zip((view.horizontalScrollBar(),view.verticalScrollBar()),center):
                    bar.setValue(round(f*(bar.maximum()+bar.pageStep())-bar.pageStep()/2))
        except Exception as e: self.statusBar().showMessage(str(e))
        finally:self.syncing=False
    def render(self,view,page,scale):
        # Limit raster memory on unusually large pages or high-resolution displays.
        scale=min(max(.01,scale), (24000000/(page.rect.width*page.rect.height))**.5)
        p=page.get_pixmap(matrix=fitz.Matrix(scale,scale),colorspace=fitz.csRGB,alpha=False)
        im=QImage(p.samples,p.width,p.height,p.stride,QImage.Format_RGB888).copy()
        view.image.setPixmap(QPixmap.fromImage(im)); view.image.resize(p.width,p.height)
    def change(self,a):
        if self.current: self.docs[self.current][self.index]=a; self.refresh()
    def reset(self): self.change(0)
    def auto_page(self):
        if self.current:
            try:
                with fitz.open(self.current) as d: self.change(detect(d[self.index]))
            except Exception as e: self.error(e)
    def auto(self):
        total=sum(map(len,self.docs.values())); progress=QProgressDialog('Detecting skew…','Cancel',0,total,self); progress.setWindowModality(Qt.WindowModal); n=0
        try:
            for path,angles in self.docs.items():
                with fitz.open(path) as d:
                    for i in range(len(d)):
                        if progress.wasCanceled(): return
                        angles[i]=detect(d[i]); n+=1; progress.setValue(n); QApplication.processEvents()
        except Exception as e: self.error(e)
        finally: progress.close(); self.refresh()
    def save(self):
        if not self.current:return
        p=Path(self.current); dest=QFileDialog.getSaveFileName(self,'Save corrected PDF',str(p.with_name(p.stem+'-straightened.pdf')),'PDF (*.pdf)')[0]
        if dest:
            if str(Path(dest).resolve()) in self.docs: self.error("Choose a destination other than a loaded original PDF."); return
            try: export(p,dest,self.docs[self.current]); self.statusBar().showMessage('Saved '+dest)
            except Exception as e:self.error(e)
    def batch(self):
        if not self.docs:return
        folder=QFileDialog.getExistingDirectory(self,'Output folder')
        if not folder:return
        errors=[]; count=0
        for path,angles in self.docs.items():
            dest=Path(folder)/(Path(path).stem+'-straightened.pdf'); i=2
            while dest.exists(): dest=Path(folder)/(Path(path).stem+f'-straightened-{i}.pdf'); i+=1
            try: export(path,dest,angles); count+=1
            except Exception as e: errors.append(f'{Path(path).name}: {e}')
        QMessageBox.information(self,'Batch results',f'Saved {count} PDF(s).\n'+'\n'.join(errors))
    def replace(self):
        if not self.current:return
        keep=self.backup.isChecked()
        message='Replace this PDF? '+('A .pdf.bak copy will be retained.' if keep else 'No new backup will be created. The original cannot be restored by this app.')
        if QMessageBox.question(self,'Replace original',message,QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
        try: export(self.current,self.current,self.docs[self.current],replace=True,keep_backup=keep); self.docs[self.current]=[0.0]*len(self.docs[self.current]); self.refresh(); self.statusBar().showMessage('Replaced original; '+('backup retained.' if keep else 'no new backup created.'))
        except Exception as e:self.error(e)
if __name__=='__main__':
    app = QApplication(sys.argv)
    icon_path = Path(__file__).resolve().parent / 'app.ico'
    if icon_path.is_file():
        app.setWindowIcon(QIcon(str(icon_path)))
    w = Window()
    w.setWindowIcon(app.windowIcon())
    w.show()
    sys.exit(app.exec())
