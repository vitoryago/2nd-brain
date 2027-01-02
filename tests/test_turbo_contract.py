from threading import Event
from bro.task_graph import compile_graph
from bro.perception import resolve
from bro.anticipate import Prefetch
from bro.scene import signature

def test_real_controls_contract():
    nodes=compile_graph('Abra os links "História" e "Obras" em abas em segundo plano usando Ctrl+clique, nessa ordem.',4)
    assert [n['name'] for n in nodes]==['História','Obras']
    assert nodes[0]['depends']==[] and nodes[1]['depends']==[0]
    items=[dict(name=name,x=x,y=240,role='Link',visible=True,enabled=True) for name,x in [('Obras',960),('História',320)]]
    actions=resolve(nodes,items,1280,720)
    assert [(a['type'],round(a['x']),round(a['y']),a['modifiers']) for a in actions]==[('click',250,333,['ctrl']),('click',750,333,['ctrl'])]
    assert not resolve(nodes,items+[dict(items[0],x=120)],1280,720)
    items[1]['enabled']=False
    assert not resolve(nodes,items,1280,720)

def test_stale_prediction_never_delivered():
    key=signature(b'one','A')
    assert key!=signature(b'one','B') and key!=signature(b'two','A')
    started,release=Event(),Event()
    def work():
        started.set()
        release.wait(2)
        return 'old'
    p=Prefetch()
    try:
        p.start(key,work)
        assert started.wait(1)
        p.cancel()
        release.set()
        assert p.take(key) is None
    finally:
        release.set()
        p.close()
