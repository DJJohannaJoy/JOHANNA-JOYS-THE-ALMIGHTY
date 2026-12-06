"""Quick and tempo passes appear as one stage: LOKALER ABGLEICH."""
from pathlib import Path
import os,sys,tempfile,time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'APP'))
data=tempfile.mkdtemp(prefix='almighty-local-')
os.environ['ALMIGHTY_DATA_ROOT']=data
import audio_core as C
C.USER_ROOT=Path(data);C.DATA=C.USER_ROOT/'Datenbank';C.OUTPUT=C.USER_ROOT/'Ergebnisse';C.LOGS=C.USER_ROOT/'Protokolle'
import almighty as S
# Tempo steps leave no gap wider than 1.5 % up to about ±10 %.
steps=sorted([1.0,*C.DEFAULT_TEMPO_STEPS])
assert all(b-a<=.0301 for a,b in zip(steps,steps[1:])) and steps[0]<=.91 and steps[-1]>=1.09,steps
app=S.AppGUI()
try:
    app.root.update()
    assert 'B' not in app.stages and 'B' not in app.method_progress and 'E' not in app.method_progress and 'E' in app.stages
    app._local_states={};app._local_progress={}
    for key in app.stages:app._stage_ui(key,'waiting','Wartet')
    app._elapsed(True)
    n=app._notify;ev=lambda:(app._events(),app.progress_panel.update(),app.root.update())
    n('stage','A','running','x');n('stage','B','running','y')
    n('stage_progress','A',0,10,'Schnellscan · 0/10');n('stage_progress','B',0,120,'tempo 0.97× · 0/120');ev()
    n('stage_progress','A',10,10,'Schnellscan · 10/10');n('stage_progress','A',1,1,'Schnellscan abgeschlossen')
    n('stage','A','done','5 Treffer');ev()
    assert app.stage_status['A']['state']=='running',app.stage_status['A']
    pct=app.stagebar.percentages['A'];assert 10<pct<20,pct   # 20 of 140 units
    n('stage_progress','B',120,120,'fertig');n('stage_progress','B',1,1,'Tiefenscan abgeschlossen');n('stage','B','done','9 Offline-Treffer');ev()
    assert app.stage_status['A']['state']=='done' and app.stagebar.percentages['A']==100
    assert app.method_progress['A'].caption.startswith('Lokaler Abgleich · 100 %'),app.method_progress['A'].caption
    import ui_workspace as W;assert W.tr(app.method_progress['A'],app.method_progress['A'].caption).upper().startswith('LOKALER ABGLEICH')
    n('stage_progress','B/tempo/0.97',3,4,'Tiefenscan läuft');ev()
    assert 'A/tempo/0.97' in app.progress_tasks and 'Tempo-Varianten' in app.progress_tasks['A/tempo/0.97']['detail']
    assert S.shown_methods(['Schnellscan · Originaltempo','Tiefenscan · tempo 0.97×'])==['Lokaler Abgleich · Originaltempo','Lokaler Abgleich · tempo 0.97×']
    # KI waits for the other methods: say so instead of a frozen 0 %.
    app.running=True
    app._stage_ui('KI','waiting','');app._stage_ui('M','running','');app._stage_ui('A','done','');app._stage_ui('G','done','')
    app.progress_tasks['KI']={'done':0,'total':1,'percent':0,'detail':''};app.progress_panel.update()
    assert app.method_progress['KI'].caption.endswith('wartet auf Shazam'),app.method_progress['KI'].caption
    app._stage_ui('M','done','');app._stage_ui('KI','running','');app.progress_panel.update()
    assert 'wartet' not in app.method_progress['KI'].caption,app.method_progress['KI'].caption
    app.running=False
    # Overall bar: weighted by step time, ignores leftovers like 'S'/'B' from older saved sets.
    from ui_workspace import overall_value
    app.stagebar.percentages.update({'S':100,'B':100})
    for key in app.stages:app.stagebar.percentages[key]=0
    app.stagebar.skipped.clear();app.stagebar.percentages['setup']=80
    value=overall_value(app);assert value<.1,value   # setup is 1 of 15 weight units
    app.stagebar.percentages.update({'setup':100,'A':100,'G':100})
    value=overall_value(app);assert .35<value<.45,value   # 6 of 15 units, Shazam still open
    if len(sys.argv)>1:
        app.root.geometry('1600x1050');app.root.update();time.sleep(.5);app.root.update()
        import subprocess;subprocess.run(['import','-window','root',sys.argv[1]])
    print('local match merge ok')
finally:
    app.root.destroy()
