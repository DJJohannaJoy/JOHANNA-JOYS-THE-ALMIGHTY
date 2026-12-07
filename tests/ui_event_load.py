"""Many simultaneous worker events must neither freeze nor stop the window loop."""
from pathlib import Path
import os
import sys
import tempfile
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'APP'))
data=tempfile.mkdtemp(prefix='almighty-ui-load-')
os.environ['ALMIGHTY_DATA_ROOT']=data
import audio_core as C
C.USER_ROOT=Path(data);C.DATA=C.USER_ROOT/'Datenbank';C.OUTPUT=C.USER_ROOT/'Ergebnisse';C.LOGS=C.USER_ROOT/'Protokolle'
import almighty as S

app=S.AppGUI()
try:
    app.root.update()
    # A burst like several methods reporting at once: hits, logs, progress,
    # and one malformed hit that used to stop all later window updates.
    for i in range(1500):
        app._notify('hits',[{'title':f'Track {i%120}','artist':f'Artist {i%40}','time':float(i*7%5400),
                             'source':('mix-id','ShazamIO','Google')[i%3]}])
        app._notify('log',f'Protokollzeile {i}')
        app._notify('stage_progress','M',i,1500,f'MIX-ID · {i}/1500')
    app._notify('track_metadata','missing',None,None)
    app._notify('stage','M','failed','Testfehler')
    longest=0.;started=time.monotonic()
    while not app.events.empty() and time.monotonic()-started<60:
        tick=time.perf_counter();app._events();longest=max(longest,time.perf_counter()-tick);app.root.update()
    assert app.events.empty(),'event queue not drained'
    # One tick must stay short; the table is rebuilt per tick, not per hit.
    assert longest<.6,longest
    assert len(app.current_hits)>=40,len(app.current_hits)
    # The loop survived a broken event and keeps processing later ones.
    app._notify('hits',{'not':'a list'})
    app._notify('log','nach dem Fehler')
    app._events();app.root.update()
    assert 'nach dem Fehler' in app.logbox.get('1.0','end')
    errors=(C.LOGS/'fehler.log').read_text(encoding='utf-8')
    assert 'ALM-M-' in errors and 'ALM-UI-' in errors,errors
    assert 'Fehlercode ALM-M-' in app.stage_status['M']['detail']
    # Running time is visible while a job runs and kept afterwards.
    app._running(True);app._elapsed_started-=65;app._elapsed(True)
    assert app.elapsed_label.cget('text').startswith('LAUFZEIT 00:01:0'),app.elapsed_label.cget('text')
    app._running(False)
    assert app.elapsed_label.cget('text').endswith('· fertig'),app.elapsed_label.cget('text')
    print('ui event load ok · longest tick %.2f s'%longest)
finally:
    app.root.destroy()
