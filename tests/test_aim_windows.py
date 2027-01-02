import io
import sys
import pytest
from PIL import Image,ImageDraw

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows adapter")


def test_repeat_on_foreground_only(settings,monkeypatch):
    from bro import aim_windows as aw
    from bro.server import TaskManager
    from bro.screen_windows import WindowsScreen
    from bro.screen import ScreenError

    def frame(x):
        im=Image.new("RGB",(640,360),"#3377aa")
        if x:
            draw=ImageDraw.Draw(im)
            for i,r in enumerate((27,21,15,9,4)):
                draw.ellipse((x-r,150-r,x+r,150+r),fill="white" if i%2==0 else "#3377aa")
        b=io.BytesIO()
        im.save(b,format="JPEG")
        return b.getvalue(),640,360

    frames=iter([frame(150),frame(430),frame(None)])
    clicks=[]
    target=(123,"human benchmark - aim trainer")
    monkeypatch.setenv("BRO_WINDOWS_AIM","1")
    monkeypatch.setattr(aw,"foreground",lambda point=None:target)
    monkeypatch.setattr(WindowsScreen,"_probe",lambda self:dict(ok=True,screen_width=640,screen_height=360))
    monkeypatch.setattr(WindowsScreen,"_cursor",lambda self: clicks[-1] if clicks else (50,50))
    monkeypatch.setattr(WindowsScreen,"_capture_jpeg",lambda self:next(frames))
    monkeypatch.setattr(WindowsScreen,"_click",lambda self,x,y,*args:clicks.append((x,y)))
    manager=TaskManager(settings)
    task=manager.submit("Clique repetidamente nos alvos visíveis.","live")
    manager.tasks[task["id"]].thread.join(5)
    result=manager.get(task["id"])
    assert result["status"]=="needs_user",result.get("error")
    assert len(clicks)==2 and abs(clicks[0][0]-150)<10 and abs(clicks[1][0]-430)<10
    screen=aw.AimScreen(settings)
    try:
        screen.bound=target
        screen.until=float("inf")
        monkeypatch.setattr(aw,"foreground",lambda point=None:None)
        with pytest.raises(ScreenError):
            screen._run_action("click",dict(x=50,y=50))
        assert len(clicks)==2
    finally:
        screen.close()
