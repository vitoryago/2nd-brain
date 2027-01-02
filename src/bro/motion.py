"""Local UI Automation hit testing and visible native mouse travel."""
import ctypes
from ctypes import wintypes as w
import math
import time
from .screen import PlanExecutionError

user=ctypes.windll.user32
user.GetForegroundWindow.restype=w.HWND
user.WindowFromPoint.argtypes=[w.POINT]
user.WindowFromPoint.restype=w.HWND
user.GetAncestor.argtypes=[w.HWND,w.UINT]
user.GetAncestor.restype=w.HWND


def control(x,y):
    try:
        import uiautomation as ui
        with ui.UIAutomationInitializerInThread():
            c=ui.ControlFromPoint(round(x),round(y))
            for _ in range(3):
                if not c or c.IsPassword or not c.IsEnabled:
                    return None
                if c.ControlTypeName in ('ButtonControl','HyperlinkControl','EditControl','TabItemControl','CheckBoxControl','RadioButtonControl','MenuItemControl','ListItemControl'):
                    r=c.BoundingRectangle
                    return (c.ControlTypeName,c.AutomationId,c.Name[:100],r.left,r.top,r.right,r.bottom)
                if c.ControlTypeName not in ('TextControl','ImageControl','PaneControl','CustomControl'):
                    break
                c=c.GetParentControl()
    except Exception:
        return None


def check(screen,x=None,y=None):
    if user.GetAsyncKeyState(27)&32768 or getattr(screen,'cancelled',lambda:False)():
        raise PlanExecutionError('Movimento interrompido.')
    hwnd=user.GetForegroundWindow()
    if not hwnd or hwnd!=screen.motion_window:
        raise PlanExecutionError('A janela ativa mudou. Lote interrompido.')
    if x is not None:
        child=user.WindowFromPoint(w.POINT(round(x),round(y)))
        if not child or user.GetAncestor(child,2)!=hwnd:
            raise PlanExecutionError('Outro aplicativo cobre o ponto de clique.')


def prepare(screen,actions,width,height,stop):
    screen.motion_window=getattr(screen,"observed_window",None) or user.GetForegroundWindow()
    screen.cancelled=stop
    screen.targets={}
    if getattr(screen,'allow_local_repeat',False):
        return
    from .screen import to_native_actions
    for a in to_native_actions(actions,width,height):
        if a['type']=='click':
            xy=(round(a['x']),round(a['y']))
            screen.targets[xy]=control(*xy)
            if a.get('link_label') and (not screen.targets[xy] or screen.targets[xy][0]!='HyperlinkControl' or screen.targets[xy][2]!=a['link_label']):
                raise PlanExecutionError('O link mudou antes da execução.')
            if a.get('uia_id') and (not screen.targets[xy] or screen.targets[xy][1]!=a['uia_id']):
                raise PlanExecutionError('O controle mudou. Refaça a leitura.')


def glide(screen,x,y):
    x,y=round(x),round(y)
    if not getattr(screen,'motion_window',None):
        screen.motion_window=getattr(screen,"observed_window",None) or user.GetForegroundWindow()
    check(screen,x,y)
    original=getattr(screen,'targets',{}).get((x,y))
    observed = control(x,y) if original else None
    if original and observed!=original and not (original[0]=='HyperlinkControl' and observed is None):
        raise PlanExecutionError('O controle mudou antes do clique.')
    sx,sy=screen.cursor()
    dist=math.hypot(x-sx,y-sy)
    duration=min(.16,.075+dist/13000)
    if getattr(screen,'allow_local_repeat',False):
        duration=.058
    start=time.perf_counter()
    prev=(sx,sy)
    while True:
        check(screen)
        if math.dist(screen.cursor(),prev)>10:
            raise PlanExecutionError('Controle devolvido ao usuário.')
        t=min(1,(time.perf_counter()-start)/duration)
        f=t*t*(3-2*t)
        bend=math.sin(math.pi*f)*.045
        prev=(round(sx+(x-sx)*f-(y-sy)*bend),round(sy+(y-sy)*f+(x-sx)*bend))
        if not user.SetCursorPos(*prev):
            raise PlanExecutionError('Falha ao movimentar o cursor.')
        if t>=1: break
        time.sleep(.008)
    check(screen,x,y)
    if original and original[0]=='HyperlinkControl':
        for attempt in range(4):
            check(screen,x,y)
            current=control(x,y)
            if current==original:
                break
            if current is None and original[1]:
                # Chromium may expose only the window while opening a tab.
                # Require a fresh unique link with identical id and geometry.
                bounds=tuple(original[3:])
                try:
                    at_point=[r for r in visible_links(screen) if
                              r['bounds'][0]<=x<r['bounds'][2] and r['bounds'][1]<=y<r['bounds'][3]]
                except Exception:
                    at_point=[]
                if (len(at_point)==1 and at_point[0]['name']==original[2]
                        and at_point[0]['bounds']==bounds and at_point[0]['id']==original[1]):
                    check(screen,x,y)
                    break
            if current is not None or attempt==3:
                raise PlanExecutionError('O link mudou durante o movimento.')
            time.sleep(.025)
        if math.dist(screen.cursor(),(x,y))>3:
            raise PlanExecutionError('O usuário moveu o cursor.')


def named_buttons(task,frame,cap,screen=None):
    """Resolve explicit, unambiguous button names on the current native window."""
    import re
    from .fastpath import fold
    from .models import Plan
    text=fold(task)
    if re.search(r'\b(nao clique|nunca|exceto|se|senha|pagar|excluir|comprar)\b',text):
        return None
    # Extract the imperative only. Unknown additional actions use the planner.
    text=re.sub(r'^(?:no|na) [\w ]+,\s*','',text)
    if re.search(r'\b(?:apague|digite agora|pressione|envie|clique novamente|confirme|salve|abra|feche|execute)\b',text):
        return None
    first=text.split('.')[0]
    match=re.fullmatch(r'clique (?:com o mouse )?(?:no|nos) (?:botao|botoes) (.+)',first)
    if match:
        order,_,goal=match[1].partition(' para formar ')
        keys=re.split(r'(?:,\s*| e )(?:depois )?(?:no )?(?:botao )?',order)
        if not all(re.fullmatch(r'\d',k) for k in keys):return None
        if goal and goal!=''.join(keys):return None
    else:
        tool=re.fullmatch(r'clique (?:na|no) (?:ferramenta de |botao |ferramenta )([a-z]+)(?: representad[oa] por .+)?',first)
        if not tool:return None
        keys=[tool[1]]
    if len(keys)>cap:return None
    if screen is not None and getattr(screen,'keypad',None) and all(k.isdigit() for k in keys):
        wanted=['num'+k+'Button' for k in keys]
        if all(k in screen.keypad for k in wanted):
            return Plan(actions=[dict(type='click',x=screen.keypad[k][1]*1000/frame.screen_width,
                          y=screen.keypad[k][2]*1000/frame.screen_height,uia_id=k)
                          for k in wanted],source='uia')
    try:
        import uiautomation as ui
        with ui.UIAutomationInitializerInThread():
            hwnd=user.GetForegroundWindow()
            root=ui.ControlFromHandle(hwnd)
            if root.ClassName in ('Chrome_WidgetWin_1','MozillaWindowClass'):return None
            hits={k:[] for k in keys}
            start=time.monotonic()
            for c,depth in ui.WalkControl(root,maxDepth=14):
                if time.monotonic()-start>1.6:return None
                if c.ControlTypeName!='ButtonControl':continue
                for k in hits:
                    if fold(c.Name)!=k and not (k.isdigit() and c.AutomationId=='num'+k+'Button'):continue
                    if not c.IsEnabled or c.IsOffscreen:continue
                    r=c.BoundingRectangle
                    x,y=(r.left+r.right)/2,(r.top+r.bottom)/2
                    if 0<x<frame.screen_width and 0<y<frame.screen_height:
                        hits[k].append(dict(type='click',x=round(x*1000/frame.screen_width),y=round(y*1000/frame.screen_height)))
            if user.GetForegroundWindow()==hwnd and all(len(v)==1 for v in hits.values()):
                return Plan(actions=[hits[k][0] for k in keys],source='uia',done=False)
    except Exception:
        return None
    return None


def keypad_snapshot(screen):
    # Only opt into this adapter when a numeric keypad and its result field
    # are both visible. Other applications retain screenshot planning.
    from .fastpath import fold
    screen.keypad = {}
    hwnd = user.GetForegroundWindow()
    title = ctypes.create_unicode_buffer(256)
    user.GetWindowTextW(w.HWND(hwnd), title, 256)
    if fold(title.value) not in ('calculadora', 'calculator'):
        return {}
    import uiautomation as ui
    with ui.UIAutomationInitializerInThread():
        root = ui.ControlFromHandle(hwnd)
        buttons, labels = {}, {}
        for c, depth in ui.WalkControl(root, maxDepth=14):
            kind = c.ControlTypeName
            if kind not in ('ButtonControl','TextControl') or c.IsPassword or c.IsOffscreen:
                continue
            ident = c.AutomationId
            if kind == 'TextControl' and ident in ('CalculatorExpression','CalculatorResults','NormalOutput'):
                labels[ident] = c.Name
            if kind != 'ButtonControl' or not c.IsEnabled or not ident:
                continue
            if ident in ('Close','Maximize','Minimize','TogglePaneButton','BackButton') or 'memory' in ident.lower():
                continue
            r = c.BoundingRectangle
            x,y = round((r.left+r.right)/2), round((r.top+r.bottom)/2)
            if 0 < x < user.GetSystemMetrics(0) and 0 < y < user.GetSystemMetrics(1):
                buttons[ident] = (c.Name,x,y)
        if not labels.get('NormalOutput') or not all(f'num{i}Button' in buttons for i in range(10)) or hwnd!=user.GetForegroundWindow():
            return {}
        screen.observed_window = hwnd
        screen.keypad = buttons
        screen.display_text = labels['NormalOutput']
        elements = [dict(id=1,name='Visor atual',value=labels['NormalOutput'],role='StaticText'),
                    dict(id=2,name='Expressão',value=labels.get('CalculatorExpression',''),role='StaticText')]
        screen.button_ids = {}
        for i,ident in enumerate(sorted(buttons),10):
            label,x,y = buttons[ident]
            screen.button_ids[i] = ident
            elements.append(dict(id=i,role='Button',name=label,pressable=True,enabled=True))
        return dict(ok=True,app=title.value,window=title.value,elements=elements)


def bind_keypad(screen, actions, width, height):
    bound = []
    for action in actions:
        if action.get('type')!='ax_press':
            bound.append(action)
            continue
        ident=screen.button_ids[action['id']]
        name,x,y=screen.keypad[ident]
        if name!=action.get('name',name) or action.get('label',name)!=name:
            raise PlanExecutionError('O nome do botão mudou.')
        bound.append(dict(type='click',x=x*1000/width,y=y*1000/height,
                          why=name,button='left',clicks=1,modifiers=[],uia_id=ident))
    return bound


def visible_links(screen):
    # Query the focused window only. Do not inspect other tabs or text fields.
    import uiautomation as ui
    from uiautomation.uiautomation import _AutomationClient
    hwnd = user.GetForegroundWindow()
    if hwnd != screen.observed_window:
        return []
    result=[]
    with ui.UIAutomationInitializerInThread():
        client=_AutomationClient.instance().IUIAutomation
        root=ui.ControlFromHandle(hwnd)
        cond=client.CreatePropertyCondition(ui.PropertyId.ControlTypeProperty,ui.ControlType.HyperlinkControl)
        visible=client.CreatePropertyCondition(ui.PropertyId.IsOffscreenProperty,False)
        cache=client.CreateCacheRequest()
        for prop in (30001,30005,30010,30019,30011):
            cache.AddProperty(prop)
        elements=root.Element.FindAllBuildCache(4,client.CreateAndCondition(cond,visible),cache)
        if elements.Length > 300:
            return []
        for index in range(elements.Length):
            c=elements.GetElement(index)
            if not c.CachedIsEnabled or c.CachedIsPassword or not c.CachedName:
                continue
            r=c.CachedBoundingRectangle
            x,y=round((r.left+r.right)/2),round((r.top+r.bottom)/2)
            if r.right>r.left and r.bottom>r.top and 0<x<screen.screen_width and 0<y<screen.screen_height:
                result.append(dict(role='Link',name=c.CachedName,visible=True,enabled=True,x=x,y=y,id=c.CachedAutomationId,bounds=(r.left,r.top,r.right,r.bottom)))
    return result if user.GetForegroundWindow()==hwnd else []


def active_title(screen):
    if user.GetForegroundWindow()!=screen.observed_window:
        return ""
    buf=ctypes.create_unicode_buffer(200)
    user.GetWindowTextW(w.HWND(screen.observed_window),buf,200)
    return buf.value.replace("\n"," ")
