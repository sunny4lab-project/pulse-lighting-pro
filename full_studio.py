import tkinter as tk
from tkinter import ttk
import time
from audio_input import AudioInput
from tkinter import messagebox
from group_studio import GroupStudio
from automation import Director, SCENES, STYLE_RESPONSE

class FullStudio(GroupStudio):
    def __init__(self,root):
        super().__init__(root)
        self.director=Director()
        self.audio=AudioInput()
        self.director_look=None
        tabs=next(w for w in root.winfo_children() if isinstance(w,ttk.Notebook))
        panel=ttk.Frame(tabs,padding=20)
        tabs.add(panel,text="AI Director")
        ttk.Label(panel,text="Service director — simulation",font=("Arial",22,"bold")).pack(anchor="w")
        ttk.Label(panel,text="Offline rule-based automation for preview.").pack(anchor="w")
        self.auto_mode=tk.StringVar(value="Manual")
        self.cue=tk.StringVar(value="Sermon")
        self.energy=tk.DoubleVar(value=0)
        self.director_style=tk.StringVar(value="Balanced")
        self.director_override=tk.BooleanVar()
        for label,var,values in [("Mode",self.auto_mode,["Manual","Auto","Hybrid"]),
                                 ("Service cue",self.cue,list(SCENES)),("Style",self.director_style,list(STYLE_RESPONSE))]:
            ttk.Label(panel,text=label).pack(anchor="w")
            ttk.Combobox(panel,textvariable=var,values=values,state="readonly").pack(anchor="w")
        ttk.Checkbutton(panel,text="Manual override",variable=self.director_override).pack(anchor="w")
        ttk.Label(panel,text="Simulated audio energy").pack(anchor="w")
        ttk.Scale(panel,from_=0,to=1,variable=self.energy).pack(fill="x")
        self.preview=tk.Canvas(panel,height=220,bg="#101827")
        self.preview.pack(fill="x",pady=15)
        self.summary=ttk.Label(panel,text="")
        self.summary.pack(anchor="w")
        self.audio_status=ttk.Label(panel,text='Simulation input'); self.audio_status.pack(anchor='w')
        row=ttk.Frame(panel)
        row.pack(anchor="w")
        self.audio_device=tk.StringVar(value="System default")
        self.audio_channel=tk.IntVar(value=1)
        self.audio_choices={"System default":None}
        self.audio_selector=ttk.Combobox(row,textvariable=self.audio_device,values=list(self.audio_choices),state="readonly",width=32)
        self.audio_selector.pack(side="left")
        ttk.Label(row,text="Channel").pack(side="left")
        ttk.Spinbox(row,from_=1,to=256,textvariable=self.audio_channel,width=5).pack(side="left")
        ttk.Button(row,text='Detect inputs',command=self.detect_audio).pack(side="left")
        ttk.Button(row,text='Start audio input',command=self.start_audio).pack(side="left")
        ttk.Button(row,text='Stop audio input',command=self.audio.stop).pack(side="left")
        ttk.Button(panel,text="Decision log",command=self.show_decisions).pack(anchor="w")
        root.bind('<Destroy>',lambda e:self.audio.stop() if e.widget is root else None,add='+')
        self.auto_tick()
    def start_audio(self):
        try:self.audio.start(self.audio_choices[self.audio_device.get()],self.audio_channel.get())
        except Exception as exc:messagebox.showerror('Audio input',str(exc))
    def detect_audio(self):
        try:
            self.audio_choices={"System default":None}
            self.audio_choices.update({f"{index}: {name}":index for index,name in self.audio.devices()})
            self.audio_selector.configure(values=list(self.audio_choices))
            if self.audio_device.get() not in self.audio_choices:
                self.audio_device.set("System default")
        except Exception as exc:
            messagebox.showerror("Audio inputs",str(exc),parent=self.r)
    def show_decisions(self):
        rows=[f"{mode} · {cue} · {style}" for _,mode,cue,style in self.director.decisions]
        messagebox.showinfo("Rule-based decisions","\n".join(rows) or "No decisions recorded.",parent=self.r)
    def auto_tick(self):
        self.director.mode="Manual" if self.director_override.get() else self.auto_mode.get()
        self.director.select(self.cue.get())
        self.director.style=self.director_style.get()
        audio=self.audio.poll()
        tempo=onset=None
        if self.audio.stream is not None:
            energy=audio["energy"] if audio else 0
            tempo=audio["tempo_estimate"] if audio else None
            onset=audio["last_onset"] if audio else None
            self.audio_status.configure(text=f"Live preview | Energy {energy:.2f} | BPM {tempo:.0f}" if tempo else f"Audio preview | Energy {energy:.2f} | BPM unavailable")
        else:
            energy=self.energy.get()
            self.audio_status.configure(text="Simulation input")
        v=self.director.suggest(energy,time.monotonic(),tempo=tempo,onset=onset)
        self.director_look=v
        c=self.preview
        if not c.winfo_ismapped():
            self.r.after(100,self.auto_tick)
            return
        c.delete("all")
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
