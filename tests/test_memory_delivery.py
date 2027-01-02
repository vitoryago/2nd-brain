import sys

import pytest
from bro.memory import Memory
from bro.delivery import missing, request_goal
from bro.agent import Agent
from bro.screen import FakeScreen
from conftest import RecordingPlanner


@pytest.mark.skipif(sys.platform!="win32", reason="DPAPI")
def test_encrypted_resume_and_reset(tmp_path):
    p=tmp_path/"conversation.dpapi"
    m=Memory(p)
    m.begin("Liste 3 frutas","live")
    m.progress("running",1,"Lendo a página",["Abriu a página"])
    assert b"frutas" not in p.read_bytes()
    other=Memory(p)
    assert other.data["state"]=="interrompida"
    ctx=other.begin("kd?","live")
    assert request_goal("kd?",ctx)=="Liste 3 frutas"
    assert "Abriu a página" in ctx
    other.finish("done","1. Uva\n2. Manga\n3. Caju")
    assert "Caju" in Memory(p).begin("continue","live")
    other.clear()
    assert not p.exists() and not Memory(p).data["turns"]


def test_context_size():
    m=Memory(None)
    for i in range(30):
        m.begin("Questão "+str(i)+" senha=secreto","live")
        m.finish("done","Texto "*900)
    c=m.begin("kd?","live")
    assert len(c)<=4000 and "Questão 29" in c
    assert "secreto" not in str(m.data) and len(m.data["turns"])<=24


def test_delivery_retry(settings,monkeypatch):
    monkeypatch.setenv("BRO_DELIVERY_CHECK","1")
    replies=["Vou conferir as datas e montar a lista.","1. Uva\n2. Manga","1. Uva\n2. Manga\n3. Caju"]
    planner=RecordingPlanner([dict(done=True,actions=[],say=x) for x in replies])
    m=Memory(None)
    m.begin("Liste 3 frutas","live")
    m.finish("needs_user","Entrega pendente")
    agent=Agent(FakeScreen(settings),planner,settings)
    result=agent.run("kd?",mode="live",context=m.begin("kd?","live"))
    assert result.status=="done" and result.say==replies[-1]
    assert len(planner.calls)==3 and "Liste 3 frutas" in planner.calls[0]["task"]
    assert "Entrega rejeitada" in str(planner.calls[-1]["history"])
    agent.close()


def test_cannot_complete_on_promise(settings,monkeypatch):
    monkeypatch.setenv("BRO_DELIVERY_CHECK","1")
    planner=RecordingPlanner([dict(done=True,actions=[],say="Vou conferir.")]*3)
    agent=Agent(FakeScreen(settings),planner,settings)
    result=agent.run("Liste 3 frutas",mode="live")
    assert result.status=="needs_user" and "pendente" in result.say
    agent.close()


def test_review_unavailable():
    class Review:
        provider="opendesign"
        model="test"
        def _request(self,*args):
            raise TimeoutError()
    assert "indisponível" in missing("Qual a cor?", "Azul",Review())
