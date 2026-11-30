import tkinter as tk
from tkinter import ttk
import time
from audio_input import AudioInput
from tkinter import messagebox
from group_studio import GroupStudio
from automation import Director, SCENES

class FullStudio(GroupStudio):
    def __init__(self,root):
        super().__init__(root)
        self.director=Director()
        self.audio=AudioInput()
        tabs=next(w for w in root.winfo_children() if isinstance(w,ttk.Notebook))
        panel=ttk.Frame(tabs,padding=20)
        tabs.add(panel,text="Auto lighting")
        ttk.Label(panel,text="Service director — simulation",font=("Arial",22,"bold")).pack(anchor="w")
        ttk.Label(panel,text="Rule-based preview; no live audio input or physical output.").pack(anchor="w")
        self.auto_mode=tk.StringVar(value="Manual")
        self.cue=tk.StringVar(value="Sermon")
        self.energy=tk.DoubleVar(value=0)
        for label,var,values in [("Mode",self.auto_mode,["Manual","Auto","Hybrid"]),("Service cue",self.cue,list(SCENES))]:
            ttk.Label(panel,text=label).pack(anchor="w")
            ttk.Combobox(panel,textvariable=var,values=values,state="readonly").pack(anchor="w")
        ttk.Label(panel,text="Simulated audio energy").pack(anchor="w")
        ttk.Scale(panel,from_=0,to=1,variable=self.energy).pack(fill="x")
        self.preview=tk.Canvas(panel,height=220,bg="#101827")
        self.preview.pack(fill="x",pady=15)
        self.summary=ttk.Label(panel,text="")
        self.summary.pack(anchor="w")
        self.audio_status=ttk.Label(panel,text='Simulation input'); self.audio_status.pack(anchor='w')
        ttk.Button(panel,text='Start default audio input (preview)',command=self.start_audio).pack(anchor='w')
        ttk.Button(panel,text='Stop audio input',command=self.audio.stop).pack(anchor='w')
        root.bind('<Destroy>',lambda e:self.audio.stop() if e.widget is root else None,add='+')
        self.auto_tick()
    def start_audio(self):
        try:self.audio.start()
        except Exception as exc:messagebox.showerror('Audio input',str(exc))
    def auto_tick(self):
        self.director.mode=self.auto_mode.get()
        self.director.select(self.cue.get())
        audio=self.audio.poll()
        if self.audio.stream is not None:
            energy=audio["energy"] if audio else 0
            tempo=audio["tempo_estimate"] if audio else None
            self.audio_status.configure(text=f"Live preview | Energy {energy:.2f} | BPM {tempo:.0f}" if tempo else f"Audio preview | Energy {energy:.2f} | BPM unavailable")
        else:
            energy=self.energy.get()
            self.audio_status.configure(text="Simulation input")
        v=self.director.suggest(energy,time.monotonic())
        c=self.preview;c.delete("all")
        if v:
            color="#%02x%02x%02x"%tuple(v[k] for k in ("Red","Green","Blue"))
            w=max(320,c.winfo_width())
            for i in range(16):
                x=(i+.5)*w/16
                dx=(v["Pan"]-128)*2
                c.create_polygon(x,10,x+dx-18,190,x+dx+18,190,fill=color,stipple="gray50")
            self.summary.configure(text=str(v))
        else:self.summary.configure(text="Manual mode — automation inactive")
        self.r.after(100,self.auto_tick)

if __name__=="__main__":
    root=tk.Tk()
    FullStudio(root)
    root.mainloop()
