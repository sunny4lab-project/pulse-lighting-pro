import tkinter as tk
from tkinter import ttk, filedialog
from pathlib import Path
import time
from audio_input import AudioInput
from wave_reference import WaveReference
from sync_clock import SyncClock
from director_audio_routing import choose_metrics
from enterprise_theme import scroll_column
from tkinter import messagebox
from group_studio import GroupStudio
from automation import Director, SCENES, STYLE_RESPONSE


def set_text(widget,text):
    """Configure a label only when its text changes: on macOS every configure of a visible widget
    can make Tk re-lay out and repaint its window, even with the same value."""
    if str(widget.cget("text"))!=text:
        widget.configure(text=text)

class FullStudio(GroupStudio):
    def __init__(self,root):
        super().__init__(root)
        self.director=Director()
        self.audio=AudioInput()
        self.sync=SyncClock()
        self.detected_bpm=None
        self.wave_reference=WaveReference()
        self.director_look=None
        tabs=next(w for w in root.winfo_children() if isinstance(w,ttk.Notebook))
        panel=ttk.Frame(tabs,padding=20)
        tabs.add(panel,text="AI Director")
        shell,panel=scroll_column(panel,"top",850,allow_horizontal=True)
        shell.pack_configure(fill="both",expand=True)
        ttk.Label(panel,text="Service director — simulation",font=("Arial",22,"bold")).pack(anchor="w")
        ttk.Label(panel,text="Offline rule-based automation for preview.").pack(anchor="w")
        self.auto_mode=tk.StringVar(value="Manual")
        self.cue=tk.StringVar(value="Sermon")
        self.energy=tk.DoubleVar(value=0)
        self.director_style=tk.StringVar(value="Balanced")
        self.director_override=tk.BooleanVar()
        self.director_group=tk.StringVar(value="All preview groups")
        for label,var,values in [("Mode",self.auto_mode,["Manual","Auto","Hybrid"]),
                                 ("Service cue",self.cue,list(SCENES)),("Style",self.director_style,list(STYLE_RESPONSE))]:
            ttk.Label(panel,text=label).pack(anchor="w")
            ttk.Combobox(panel,textvariable=var,values=values,state="readonly").pack(anchor="w")
        ttk.Checkbutton(panel,text="Manual override",variable=self.director_override).pack(anchor="w")
        ttk.Label(panel,text="Director fixture group").pack(anchor="w")
        self.director_group_picker=ttk.Combobox(panel,textvariable=self.director_group,
                    values=("All preview groups",),state="readonly")
        self.director_group_picker.pack(anchor="w")
        ttk.Label(panel,text="Simulated audio energy").pack(anchor="w")
        ttk.Scale(panel,from_=0,to=1,variable=self.energy).pack(fill="x")
        self.preview=tk.Canvas(panel,height=160,bg="#101827")
        self.preview.pack(fill="x",pady=15)
        self.summary=ttk.Label(panel,text="")
        self.summary.pack(anchor="w")
        self.audio_status=ttk.Label(panel,text='Simulation input',wraplength=680); self.audio_status.pack(anchor='w')
        row=ttk.Frame(panel)
        row.pack(anchor="w")
        self.audio_device=tk.StringVar(value="System default")
        self.audio_channel=tk.IntVar(value=1)
        self.capture_channels=tk.StringVar()
        self.capture_rate=tk.StringVar()
        self.capture_buffer=tk.StringVar(value="1024")
        self.audio_behavior_channels=[tk.StringVar(value="0") for _ in range(3)]
        self.audio_routing=(0,0,0)
        ltc_channel=tk.IntVar(value=0)
        ltc_rate=tk.StringVar(value="30")
        self.audio_choices={"System default":None}
        self.audio_selector=ttk.Combobox(row,textvariable=self.audio_device,values=list(self.audio_choices),state="readonly",width=32)
        self.audio_selector.pack(side="left")
        ttk.Label(row,text="Channel").pack(side="left")
        ttk.Spinbox(row,from_=1,to=256,textvariable=self.audio_channel,width=5).pack(side="left")
        ttk.Button(row,text='Detect inputs',command=self.detect_audio).pack(side="left")
        ttk.Button(row,text='Start audio input',command=self.start_audio).pack(side="left")
        ttk.Button(row,text='Stop audio input',command=self.audio.stop).pack(side="left")
        settings=ttk.Frame(panel)
        settings.pack(anchor="w",pady=3)
        for label,var in (("Channels (comma-separated)",self.capture_channels),
                          ("Rate (blank = native)",self.capture_rate),("Buffer",self.capture_buffer)):
            ttk.Label(settings,text=label).pack(side="left")
            ttk.Entry(settings,textvariable=var,width=8).pack(side="left",padx=(3,8))
        ttk.Button(settings,text="Reconnect audio",command=self.reconnect_audio).pack(side="left")
        routing=ttk.Frame(panel)
        routing.pack(anchor="w",pady=3)
        for label,var in zip(("Energy ch", "BPM ch", "Onset ch"),self.audio_behavior_channels):
            ttk.Label(routing,text=label).pack(side="left")
            ttk.Spinbox(routing,from_=0,to=256,textvariable=var,width=5).pack(side="left",padx=(2,6))
        ttk.Button(routing,text="Apply routing",command=self.apply_audio_routing).pack(side="left")
        ttk.Label(routing,text="0 = first captured channel").pack(side="left",padx=5)
        timecode=ttk.Frame(panel)
        timecode.pack(anchor="w",pady=2)
        ttk.Label(timecode,text="LTC channel (0 = off)").pack(side="left")
        ttk.Spinbox(timecode,from_=0,to=256,width=5,textvariable=ltc_channel).pack(side="left")
        ttk.Combobox(timecode,textvariable=ltc_rate,values=("24","25","29.97 drop","30"),
                     state="readonly",width=10).pack(side="left")
        def apply_ltc():
            try:
                self.audio.configure_ltc(ltc_channel.get(),ltc_rate.get())
            except (ValueError,tk.TclError) as exc:
                messagebox.showerror("LTC input",str(exc),parent=self.r)
        ttk.Button(timecode,text="Apply LTC",command=apply_ltc).pack(side="left")
        sensitivity=tk.DoubleVar(value=1.0)
        ttk.Label(timecode,text="Sensitivity").pack(side="left",padx=(8,2))
        ttk.Spinbox(timecode,from_=.25,to=4,increment=.25,textvariable=sensitivity,width=5).pack(side="left")
        def apply_sensitivity():
            try: self.audio.configure_sensitivity(sensitivity.get())
            except (ValueError,tk.TclError) as exc:
                messagebox.showerror("Audio sensitivity",str(exc),parent=self.r)
        ttk.Button(timecode,text="Apply sensitivity",command=apply_sensitivity).pack(side="left")
        file_row=ttk.Frame(panel)
        file_row.pack(anchor="w",pady=4)
        ttk.Button(file_row,text="Analyze Pulse Studio WAV",command=self.start_wave_reference).pack(side="left")
        ttk.Button(file_row,text="Stop WAV",command=self.wave_reference.stop).pack(side="left")
        ttk.Button(file_row,text="Decision log",command=self.show_decisions).pack(side="left")
        root.bind('<Destroy>',lambda e:self.close_audio() if e.widget is root else None,add='+')
        self.auto_tick()
    def close_audio(self):
        try:self.audio.stop()
        finally:self.wave_reference.stop()
    def start_wave_reference(self):
        path=filedialog.askopenfilename(parent=self.r,filetypes=[("PCM WAV audio","*.wav")])
        if path:
            try:
                self.wave_reference.start(path,self.audio_channel.get())
                self.audio.stop()
            except Exception as exc:
                self.wave_reference.stop()
                messagebox.showerror("WAV reference",str(exc),parent=self.r)
    def start_audio(self):
        try:
            raw=self.capture_channels.get().strip()
            channels=tuple(int(part) for part in raw.split(",")) if raw else None
            rate=int(self.capture_rate.get()) if self.capture_rate.get().strip() else None
            self.audio.start(self.audio_choices[self.audio_device.get()],self.audio_channel.get(),
                             channels=channels,rate=rate,blocksize=int(self.capture_buffer.get()))
            self.wave_reference.stop()
        except Exception as exc:messagebox.showerror('Audio input',str(exc))
    def reconnect_audio(self):
        try:
            self.audio.reconnect()
            self.wave_reference.stop()
        except Exception as exc:
            messagebox.showerror("Audio input",str(exc),parent=self.r)
    def apply_audio_routing(self):
        try:
            channels=tuple(int(value.get()) for value in self.audio_behavior_channels)
            if not all(0<=channel<=256 for channel in channels):
                raise ValueError("Behavior channels must be 0–256")
            if self.audio.stream is not None and any(channel and channel not in self.audio.settings.channels
                                                       for channel in channels):
                raise ValueError("Behavior channels must be selected for capture")
            self.audio_routing=channels
        except ValueError as exc:
            messagebox.showerror("Audio routing",str(exc),parent=self.r)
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
        tempo=onset=None
        if self.wave_reference.stream is not None:
            try: audio=self.wave_reference.poll()
            except (OSError,ValueError,EOFError) as exc:
                self.wave_reference.stop()
                self.audio_status.configure(text=f"WAV stopped · {exc}")
                audio=None
            energy=audio["energy"] if audio else 0
            tempo=audio["tempo_estimate"] if audio else None
            onset=audio["last_onset"] if audio else None
            if self.wave_reference.stream is not None:
                label="WAV finished" if self.wave_reference.finished else f"Energy {energy:.2f}"
                set_text(self.audio_status,f"{Path(self.wave_reference.name).name[:36]} · {label}")
        elif self.audio.stream is not None:
            audio=self.audio.poll()
            if not audio:
                self.director.mode="Manual"
            energy,tempo,onset=choose_metrics(audio,*self.audio_routing)
            peaks=" ".join(f'{ch}:{meter["peak"]:.2f}' for ch,meter in (audio or {}).get("channels",{}).items())
            metrics=audio or {}
            detail=(f" · Bass {metrics['bass']:.2f} · Vocal est. {metrics['vocal_activity']:.2f}"
                    + "".join(f" · {label}" for key,label in (("kick","Kick"),("onset","Onset"),("section_change","Section change"))
                              if metrics[key])) if metrics else ""
            set_text(self.audio_status,f"{self.audio.connection()} · {self.audio.rate:g} Hz · Peak {peaks or '—'}{detail}")
        else:
            energy=self.energy.get()
            set_text(self.audio_status,"Simulation input")
        self.detected_bpm=tempo
        tempo,phase=self.sync.sample(tempo,onset)
        shifted_onset=onset+self.sync.offset if onset is not None else None
        v=self.director.suggest(energy,time.monotonic()-self.sync.offset if shifted_onset is None else time.monotonic(),
                                tempo=tempo,onset=shifted_onset,phase=phase)
        self.director_look=v
        c=self.preview
        # winfo_viewable, not winfo_ismapped: a canvas on a hidden notebook page still reports
        # mapped, and redrawing it ten times a second cost ~20 % CPU on the Mac Mini (stippled
        # polygons are slow in Tk Aqua). Unchanged looks are not redrawn either.
        if not c.winfo_viewable():
            self.r.after(100,self.auto_tick)
            return
        key=(tuple(sorted(v.items())) if v else None,c.winfo_width(),c.winfo_height())
        if key!=getattr(self,"_auto_drawn",None):
            self._auto_drawn=key
            c.delete("all")
            if v:
                color="#%02x%02x%02x"%tuple(v[k] for k in ("Red","Green","Blue"))
                w=max(320,c.winfo_width())
                for i in range(16):
                    x=(i+.5)*w/16
                    dx=(v["Pan"]-128)*2
                    bottom=max(20,c.winfo_height()-20)
                    c.create_polygon(x,10,x+dx-18,bottom,x+dx+18,bottom,fill=color,stipple="gray50")
        set_text(self.summary,str(v) if v else "Automation inactive")
        self.r.after(100,self.auto_tick)

if __name__=="__main__":
    root=tk.Tk()
    FullStudio(root)
    root.mainloop()
