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
    app._notify('stage','M','running','Shazam läuft')
    app._notify('stage','G','done','')
    app._events();app.progress_panel.update();app.root.update()
    shazam=app.method_progress['M'].caption;google=app.method_progress['G'].caption
    assert google.endswith('100 % · 7:12'),google
    assert '·' in shazam and ':' not in shazam.split('·')[-1],shazam
    app._elapsed_started=time.monotonic()-(65*60+3)
    app._notify('stage','M','done','');app._events();app.progress_panel.update();app.root.update()
    assert app.method_progress['M'].caption.endswith('100 % · 1:05:03'),app.method_progress['M'].caption
    app._notify('stage','M','running','Shazam läuft wieder');app._events()
    # Offline + Google through, MIX-ID/Shazam still running: result usable.
    app.running=True
    for key in ('setup','A','B','G'):app._notify('stage',key,'done','')
    app._notify('stage','M','retrying','Anfragelimit · automatischer Wiederholungsversuch in 9 s');app._events();app.root.update()
    label=app.phase_label.cget('text')
    assert label=='PHASE 2 · ERKENNEN',label
    assert app._background_saved and app._ready_notice.winfo_exists()
    texts=[w.cget('text') for w in app._ready_notice.winfo_children()[0].winfo_children() if isinstance(w,S.tk.Label)]
    assert 'ERGEBNIS STEHT FEST' in texts and any('Shazam arbeitet im Hintergrund' in t for t in texts),texts
    first=app._ready_notice
    app._notify('stage','M','done','');app._events();app.progress_panel.update();app.root.update()
    assert app._ready_notice is first,'notice must appear only once per scan'
    label=texts[1][:60]
    if len(sys.argv)>1:
        app.root.geometry('1600x1050');app.root.update();time.sleep(.5);app.root.update()
        import subprocess;subprocess.run(['import','-window','root',sys.argv[1]])
    # ShazamIO is retired and MIX-ID is shown as Shazam.
    assert 'S' not in app.method_progress and 'S' not in app.stages,'ShazamIO still visible'
    assert app.method_progress['M'].caption.startswith('Shazam'),app.method_progress['M'].caption
    assert 'shazam' not in app.statuses and "'shazam':False" in open(S.__file__,encoding='utf-8').read()
    assert S.shown_methods(['Google','mix-id','ShazamIO'])==['Google','Shazam','ShazamIO']
    assert S.shown_sources(['Shazam-Katalog · mix-id','Google Song Search · Google-Katalog'])==['Shazam-Katalog','Google Song Search · Google-Katalog']
    # A new run clears the finish times.
    app._notify('stage','G','waiting','');app._events();app.progress_panel.update()
    assert ':' not in app.method_progress['G'].caption,app.method_progress['G'].caption
    print('stage finish time ok',google,label)
finally:
    app.root.destroy()
