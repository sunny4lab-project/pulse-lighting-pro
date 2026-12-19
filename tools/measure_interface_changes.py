"""Time a text-size change (150/200/100 %) and a theme change on five pages. Simulated; nothing is sent.

    xvfb-run -a -s "-screen 0 1600x1100x24" python3.12 tools/measure_interface_changes.py
"""
import os,sys,time,tempfile,json
sys.path.insert(0,os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["XDG_CONFIG_HOME"]=tempfile.mkdtemp()
import tkinter as tk
import enterprise_console, design_system as ds
root=tk.Tk(); root.geometry("1536x1024+0+0")
app=enterprise_console.EnterpriseConsole(root); root.update()
S=ds.SYSTEM
out={}
pages=[("Live",lambda: app.select_mode("Live")) if hasattr(app,"performance_deck") else ("Dashboard",lambda: app.select_workspace("Dashboard")),
       ("Programmer",lambda: app.select_workspace("Enterprise programmer","Programmer")),
       ("Hardware",lambda: app.select_workspace("Network Center","Hardware")),
       ("Fixtures",lambda: app.select_workspace("Fixtures"))]
if hasattr(app,"guided_setup"): pages.append(("Setup",lambda: app.select_mode("Setup")))
for name,go in pages:
    go(); 
    for _ in range(5): root.update(); time.sleep(.02)
    sc=[]; th=[]
    for pct in (150,200,100):
        t=time.perf_counter(); S.set_scale(pct); root.update(); sc.append(round((time.perf_counter()-t)*1000))
    for theme in ("Studio Light","Graphite","Midnight"):
        t=time.perf_counter(); S.set_theme(theme); root.update(); th.append(round((time.perf_counter()-t)*1000))
    out[name]={"scale_ms":sc,"theme_ms":th}
print(json.dumps(out))
