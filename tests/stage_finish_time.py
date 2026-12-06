"""Each method bar shows when it reached 100 % (time since scan start)."""
from pathlib import Path
import os,sys,tempfile,time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'APP'))
data=tempfile.mkdtemp(prefix='almighty-finish-')
os.environ['ALMIGHTY_DATA_ROOT']=data
import audio_core as C
C.USER_ROOT=Path(data);C.DATA=C.USER_ROOT/'Datenbank';C.OUTPUT=C.USER_ROOT/'Ergebnisse';C.LOGS=C.USER_ROOT/'Protokolle'
import almighty as S
app=S.AppGUI()
try:
    app.root.update()
    app._elapsed(True)
    app._elapsed_started=time.monotonic()-(7*60+12)
    app._notify('stage','S','running','Shazam läuft')
    app._notify('stage','G','done','')
    app._events();app.progress_panel.update();app.root.update()
    shazam=app.method_progress['S'].caption;google=app.method_progress['G'].caption
    assert google.endswith('100 % · 7:12'),google
    assert '·' in shazam and ':' not in shazam.split('·')[-1],shazam
    app._elapsed_started=time.monotonic()-(65*60+3)
    app._notify('stage','S','done','');app._events();app.progress_panel.update();app.root.update()
    assert app.method_progress['S'].caption.endswith('100 % · 1:05:03'),app.method_progress['S'].caption
    app._notify('stage','S','running','Shazam läuft wieder');app._events()
    # Offline + Google through, MIX-ID/Shazam still running: result usable.
    app.running=True
    for key in ('setup','A','B','G'):app._notify('stage',key,'done','')
    app._notify('stage','M','retrying','Anfragelimit · automatischer Wiederholungsversuch in 9 s')
    app._notify('stage','S','running','Shazam läuft');app._events();app.root.update()
    label=app.phase_label.cget('text')
    assert label=='PHASE 2 · ERKENNEN',label
    assert app._background_saved and app._ready_notice.winfo_exists()
    texts=[w.cget('text') for w in app._ready_notice.winfo_children()[0].winfo_children() if isinstance(w,S.tk.Label)]
    assert 'ERGEBNIS STEHT FEST' in texts and any('MIX-ID und Shazam arbeiten' in t for t in texts),texts
    first=app._ready_notice
    app._notify('stage','M','done','');app._events();app.progress_panel.update();app.root.update()
    assert app._ready_notice is first,'notice must appear only once per scan'
    label=texts[1][:60]
    if len(sys.argv)>1:
        app.root.geometry('1600x1050');app.root.update();time.sleep(.5);app.root.update()
        import subprocess;subprocess.run(['import','-window','root',sys.argv[1]])
    # A new run clears the finish times.
    app._notify('stage','G','waiting','');app._events();app.progress_panel.update()
    assert ':' not in app.method_progress['G'].caption,app.method_progress['G'].caption
    print('stage finish time ok',google,label)
finally:
    app.root.destroy()
