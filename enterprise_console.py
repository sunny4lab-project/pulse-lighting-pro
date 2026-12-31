from group_paths import all_groups, master_of
import sqlite3
import tkinter as tk
import fluid_text
from tkinter import ttk, messagebox, filedialog, simpledialog
import json
import colorsys
import memory_watch
import math
from collections import deque
from pathlib import Path
from full_studio import FullStudio
from integration_core import CommandQueue
from integration_profiles import IntegrationProfiles
from cue_routes import validate_route
import os
import time
import weakref
from workspace_panels import install_workspaces
from show_project import save_show, load_show, validate_cue_name
from show_recovery import recovery_directory, save_snapshot, snapshots
from operator_preferences import load_preferences, save_preferences, preferences_path
from local_operators import LocalOperators, ROLE_PERMISSIONS
from show_engine import MOVEMENT_PATTERNS, movement_positions
from programmer import ProgrammerHistory, apply_attributes, crossfade
from programming_panel import install_programming
from automation import preview_overlay
from enterprise_theme import horizontal_strip, install_chrome, scroll_column, scroll_workspace
from enterprise_controls import AttributePanel, FixturePool, OutputMonitor, build_deck
from fixture_attributes import set_position, set_attributes
from playback_mix import mix_levels
from virtual_beams import DEFAULT_CALIBRATION, aim_angles, beam_color, beam_state, calibration, draw_effects, optical_profile
import stage3d
import stage_glyphs
import gpu_stage
import large_stage
from stage_layout import DEFAULT_DIMENSIONS, dimensions, mounting, viewport

class EnterpriseConsole(FullStudio):
    # The Programmer page's quick colour/intensity effect: an Effects Engine layer (one generator).
    @property
    def preview_effect_name(self):
        return self.__dict__.get("_preview_effect_name")
    @preview_effect_name.setter
    def preview_effect_name(self,value):
        self.__dict__["_preview_effect_name"]=value
        self.sync_quick_effect()
    def sync_quick_effect(self):
        if self.__dict__.get("_quick_syncing",True) or not hasattr(self,"effect_phase"):
            return
        import cue_playback
        self._quick_syncing=True
        try:
            cue_playback.sync_quick_effect(self)
        except tk.TclError:
            pass
        finally:
            self._quick_syncing=False
    def adopt_quick_effect(self):
        """Point the quick-effect controls at loaded layers (show open, undo) without re-syncing."""
        import cue_playback
        cue_playback.adopt_quick_layers(self)
        self._quick_syncing=True
        try:
            movement=self.effects.get(self.quick_layer_ids.get("movement"))
            self.pattern.set(movement.shape if movement else "Static")
            look=self.effects.get(self.quick_layer_ids.get("look"))
            from effect_layers import QUICK_LOOKS
            names=[name for name,(shape,_s) in QUICK_LOOKS.items() if look is not None and shape==look.shape]
            self.__dict__["_preview_effect_name"]=(names[0] if names else None)
        finally:
            self._quick_syncing=False
    def __init__(self, root):
        # The design system goes in before any widget exists, so every page inherits the selected
        # theme and type scale (design_system.py).
        import design_system
        from operator_preferences import load_preferences
        saved=load_preferences()
        import leftovers
        for folder in (preferences_path().parent,preferences_path().parent/"fixture_profiles"):
            leftovers.clean(folder)              # unfinished files of a run that was killed
        self.design=design_system.install(root,saved.get("theme"),saved.get("ui_scale",100))
        self.operators=LocalOperators(preferences_path().with_name("operators.sqlite3"))
        try:
            self.operators.restore()         # trusted workstation: the remembered operator, no password
        except (OSError,sqlite3.Error):
            pass
        super().__init__(root)
        edition=os.environ.get("PULSE_EDITION","")            # a trial package says what it is (packaging/trial_settings.py)
        root.title("Pulse Lighting Pro | Enterprise"+(f" | {edition}" if edition else ""))
        self.cues={}
        self.cue_names={}
        self.show_name=tk.StringVar(value="Unsaved show")
        self.stage_rate=tk.StringVar(value="PREVIEW")
        self.stage_frames=deque(maxlen=90)
        self.faders={}
        self.flashes=set()
        self.group_masters={}
        self.transition=None
        self.hold_started=None
        self.palettes={}
        self.history=ProgrammerHistory()
        self.fade_seconds=tk.DoubleVar(value=2.0)
        self.fade_out_seconds=tk.DoubleVar(value=2.0)
        self.commands=CommandQueue()
        self.control_profiles=IntegrationProfiles(self.commands)
        self.integration_routes={}
        self.service_template=None           # the show's service template (None: the defaults)
        self.pattern=tk.StringVar(value='Static')
        self.effect_start=time.monotonic()
        from effect_layers import EffectEngine
        self.effects=EffectEngine()
        # Cue playback (cue_playback.py): per-cue effects and timing, the recalled baseline that
        # defines Programmer overrides, delayed effect recall and follow.
        self.cue_effects,self.cue_timing,self.cue_baseline,self.manual_overrides={}, {}, None, {}
        self.playback_stack=0
        self.stack_positions,self.fired_by={}, None
        self.timeline_loop,self.timeline_snap=False,1.0
        self.quick_layer_ids,self.pending_effects,self.follow_at={}, None, None
        self._quick_syncing=False
        self.preview_effect_name=None
        self.effect_rate=tk.DoubleVar(value=.5)
        self.effect_depth=tk.IntVar(value=32)
        self.effect_spread=tk.IntVar(value=360)
        self.effect_phase=tk.IntVar(value=0)
        for var in (self.pattern,self.effect_rate,self.effect_depth,self.effect_spread,self.effect_phase):
            var.trace_add("write",lambda *_:self.sync_quick_effect())
        self.bank=tk.IntVar(value=1)
        self.master=tk.IntVar(value=100)
        self.target=tk.StringVar(value="All")
        self.active_cue=None
        self.next_readout=0
        self.syncing_faders=False
        self.live_vars=[tk.IntVar(value=0) for _ in range(10)]
        self.executor_labels=[[] for _ in self.live_vars]
        for slot,var in enumerate(self.live_vars):
            var.trace_add("write",lambda *_,slot=slot,v=var:self.set_fader(slot,v.get()))
        tabs=next(w for w in root.winfo_children() if isinstance(w,ttk.Notebook))
        panel_page=ttk.Frame(tabs)
        tabs.insert(0,panel_page,text="Enterprise programmer")
        tabs.select(panel_page)
        # Fills the window; scrolls only where a very low window (large text) could not show the stage at all.
        from workspace_layout import FitScroll
        panel_scroll=self.programmer_scroll=FitScroll(panel_page,min_height=360,sideways=False)
        panel_scroll.shell.pack(fill="both",expand=True)
        panel=ttk.Frame(panel_scroll.content,padding=10); panel.pack(fill="both",expand=True)
        # Figma 85:1348: heading with the selection state, Release programmer and Store cue.
        from enterprise_theme import workspace_header
        heading=ttk.Frame(panel); heading.grid(row=0,column=0,sticky="ew")
        actions=workspace_header(heading,"Program / programmer","Programmer",
                                 "Select fixtures, set attributes, store cues")
        self.programmer_subtitle=actions.master.winfo_children()[0].winfo_children()[2]
        ttk.Button(actions,text="Store cue",style="Primary.Compact.TButton",
                   command=self.store_next_cue).pack(side="right")
        ttk.Button(actions,text="Release programmer",style="Compact.TButton",
                   command=lambda:self.programmer_message(self.release_overrides())).pack(side="right",padx=(0,8))
        def aim_and_colour():
            from aim_colour import open_window
            open_window(self)
        ttk.Button(actions,text="Aim & colour",style="Compact.TButton",command=aim_and_colour).pack(side="right",padx=(0,8))
        self.programmer_heading=heading
        self.programmer_actions=actions                       # "Simple view" of the Nocturne look stands here (nocturne_programming)
        actions_crumb=actions.master.winfo_children()[0].winfo_children()[0]
        panel.rowconfigure(1,weight=1)
        panel.columnconfigure(0,weight=1)
        import ui_kit
        body=ttk.Frame(panel); body.grid(row=1,column=0,sticky="nsew")
        left_column=ui_kit.Panel(body,text="Groups & fixtures",padding=(8,8))
        left_column.pack(side="left",fill="y",padx=4)
        _shell,left=scroll_column(left_column,"left",276)
        self.groups=ttk.Combobox(left,textvariable=self.target,values=["All"],state="readonly")
        self.groups.pack(fill="x",pady=(0,4))
        self.fixture_pool=FixturePool(left,self)
        self.fixture_pool.pack(fill="x",pady=(2,5))
        # Choosing in the list is the same as pressing the group's button: lights picked before are let go. (It did nothing then.)
        self.groups.bind("<<ComboboxSelected>>",lambda _event:self.fixture_pool.group(self.target.get()))
        ttk.Label(left,text="Movement preview",style="Section.TLabel").pack(anchor="w",pady=(8,4))
        ttk.Combobox(left,textvariable=self.pattern,values=MOVEMENT_PATTERNS,state="readonly").pack(fill="x")
        for label,var,maximum in [("Rate",self.effect_rate,4),("Depth",self.effect_depth,127),("Spread",self.effect_spread,360)]:
            ui_kit.slider(left,label,var,0,maximum,.1 if label=="Rate" else 1)
        self.monitor=ttk.Label(left,text="No fixtures patched"); self.monitor.pack(anchor="w")
        stage_panel=self.stage_card=ui_kit.Panel(body,text="Stage preview")
        toolbar=ttk.Frame(stage_panel)
        toolbar.pack(fill="x",pady=(0,8))
        camera_bar=ttk.Frame(stage_panel)
        camera_bar.pack(side="bottom",fill="x",pady=(8,0))     # before the stage, which gives way on a short window
        self.stage=tk.Canvas(stage_panel,bg="#0d151f",highlightthickness=0,height=170)
        self.stage.pack(fill="both",expand=True)
        stage_panel.pack(side="left",fill="both",expand=True,padx=4)
        self.positions={}
        self.stage_dims=DEFAULT_DIMENSIONS
        self.mounts={}
        self.stage_calibrations={}
        self.stage_optics={}
        self.stage_render_key=None
        self.stage_geometry_key=None
        self.stage_plots={}                                   # canvas -> stage_plot.Plot
        self.stage_markers={}
        self.stage_view=tk.StringVar(value='3D')
        self.stage_grid=tk.BooleanVar(value=True)
        self.stage_snap=tk.BooleanVar(value=False)
        self.stage_zoom=1.0
        self.stage_offset=(0,0)
        self.stage_pan_start=None
        self.stage_orbit=stage3d.DEFAULT_ORBIT
        self.stage_orbit_start=None
        self.stage_hidden_groups=set()
        self.stage_show_room=tk.BooleanVar(value=True)
        self.stage_show_beams=tk.BooleanVar(value=True)
        self.stage_canvas_override={}
        self.beam_pools=weakref.WeakKeyDictionary()
        import design_system
        def redraw_stage(kind):
            # A theme change maps every item of a canvas, beams too: draw the stage afresh in the light's own colours.
            if kind!="scale": self.stage_geometry_key=self.stage_render_key=None
        design_system.SYSTEM.listeners.append(redraw_stage)
        self.stage_renderer=tk.StringVar(value="Auto")
        self.stage_detail=tk.StringVar(value=load_preferences().get("stage_detail","Automatic"))
        self.color_mixing=tk.StringVar(value=load_preferences().get("color_mixing","Automatic"))
        self.large_stages=weakref.WeakKeyDictionary()     # canvas -> large_stage.LargeStage, for more than 64 lights
        self.stage_box_start=None
        self.stage_screen_image=None
        # Check for a graphics card once the console has settled, off the UI thread.
        self.r.after(200,gpu_stage.probe_async)         # known before anybody can start output
        self.gpu_images=weakref.WeakKeyDictionary()
        self.gpu_frames=weakref.WeakKeyDictionary()
        self.stage_views=[]
        self.room_front=(0.0,0.0)      # where the stage begins in the room, and its height (room3d.py)
        self.pixel_looks={"looks":[],"cues":{}}      # pixel_looks.py: saved looks, and which cue begins which
        self.pixel_player=self.pixel_layer=None
        self.part_transition,self.part_baseline=False,None    # scene_part: the running fade is only the automatic's own lights; its effects
        from music_deck import MusicDeck
        self.music=MusicDeck(self)     # listening, proposals and light with the music; off until a person turns it on
        if not hasattr(self,"operator_preferences"):
            self.operator_preferences=load_preferences()
        from joystick import Joystick
        self.joystick=Joystick(self)   # aims the chosen lights; off until a person switches it on
        self.cues_started=0            # so that the same cue taken twice is told twice (signal_output)
        from sync_desk import SyncDesk
        self.sync_desk=SyncDesk(self)  # linked keys, signals to other programs, profiles; opens nothing by itself
        self.stage_layers={}           # fixture -> stage layer (Fixtures inspector); unset = "Main stage"
        self.stage_targets={}          # position preset targets: name -> (plan x, plan y, height m)
        self.reviewed_ranges=None      # Installation Output review: name -> attribute -> [low, high]
        self.inspected_fixture=None
        self.install_stage_toolbar(toolbar,camera_bar)
        ttk.Checkbutton(left,text='Snap to grid',variable=self.stage_snap).pack(anchor='w')
        navigation=ttk.Frame(left)
        navigation.pack(anchor='w')
        ttk.Button(navigation,text='−',width=3,command=lambda:self.zoom_stage(1/1.25)).pack(side='left')
        ttk.Button(navigation,text='+',width=3,command=lambda:self.zoom_stage(1.25)).pack(side='left')
        self.stage.bind('<ButtonPress-2>',self.start_stage_pan)
        self.stage.bind('<B2-Motion>',self.pan_stage)
        self.stage.bind('<Shift-ButtonPress-1>',self.start_stage_pan)
        self.stage.bind('<Shift-B1-Motion>',self.pan_stage)
        ttk.Button(left,text='Stage configuration',command=self.configure_stage).pack(anchor='w')
        for key in ("Control","Command") if self.r.tk.call("tk","windowingsystem")=="aqua" else ("Control",):
            self.stage.bind(f'<{key}-ButtonPress-1>',self.start_stage_box)
            self.stage.bind(f'<{key}-B1-Motion>',self.drag_stage_box)
            self.stage.bind(f'<{key}-ButtonRelease-1>',self.end_stage_box)
        self.stage.bind('<Double-Button-1>',self.configure_mount)
        self.fixture_menu=tk.Menu(self.stage,tearoff=False)
        self.stage.bind('<Button-3>',self.stage_fixture_menu)
        self.stage_hits=[]
        self.drag_fixture=None
        self.stage_page=tk.IntVar(value=1)
        self.animate_strobe=tk.BooleanVar(value=False)
        self.stage_fps=tk.StringVar(value='Adaptive')
        self.next_stage_frame=0.0
        self.stage_idle_frames=0
        ttk.Combobox(left,textvariable=self.stage_fps,values=['Adaptive','10','20','30'],state='readonly',width=9).pack(anchor='w')
        ttk.Checkbutton(left,text="Animate slow strobe preview",variable=self.animate_strobe).pack(anchor="w")
        ttk.Label(left,text="Stage page (64 fixtures)").pack(anchor="w")
        ttk.Spinbox(left,from_=1,to=2048,textvariable=self.stage_page,width=6).pack(anchor="w")
        self.stage.bind("<Button-1>",self.press_stage)
        self.stage.bind("<B1-Motion>",self.move_fixture)
        self.stage.bind("<ButtonRelease-1>",self.release_stage)
        for sequence in ("<MouseWheel>","<Button-4>","<Button-5>"):
            self.stage.bind(sequence,self.wheel_stage)
        from visualizer_panels import VisualizerPanels
        self.visualizer_panels=VisualizerPanels(self,body,stage_panel.shell,camera_bar)
        right_column=ui_kit.Panel(body,text="Attributes",padding=(8,8))
        right_column.pack(side="right",fill="y",padx=4,before=stage_panel)
        _shell,right=scroll_column(right_column,"right",336)
        self.attributes={}
        self.movement_limits={}
        self.attribute_panel=AttributePanel(right,self)
        self.attribute_panel.pack(fill="x")
        advanced=ttk.Frame(right)
        def toggle_advanced():
            if advanced.winfo_manager():
                advanced.pack_forget()
            else:
                advanced.pack(fill="x")
        ttk.Button(right,text="Exact DMX values",style="Compact.TButton",command=toggle_advanced).pack(anchor="w")
        for channel in ("Dimmer","Pan","Tilt","Red","Green","Blue","Zoom","Focus","Gobo","Prism","Shutter","White","Iris","Frost","Strobe","ColorWheel","GoboRotation"):
            row=ttk.Frame(advanced); row.pack(fill="x")
            ttk.Label(row,text=channel,width=9).pack(side="left")
            v=tk.IntVar(value=0); self.attributes[channel]=v
            tk.Scale(row,from_=0,to=65535 if channel in ("Pan","Tilt") else 255,orient="horizontal",variable=v,length=105).pack(side="left")
            ttk.Button(row,text="Set",command=lambda k=channel:self.apply_attribute(k)).pack(side="left")
        restore=ttk.Frame(right)
        restore.pack(fill="x",pady=2)
        ttk.Button(restore,text="Preview blackout",style="Compact.TButton",command=lambda:self.set_black(True)).pack(side="left")
        ttk.Button(restore,text="Restore preview",style="Compact.TButton",command=lambda:self.set_black(False)).pack(side="left")
        # Figma 85:1348: the executor card (bank, master, fade, ten strips) beside the cue stack / output monitor.
        lower=ttk.Frame(panel)
        lower.grid(row=2,column=0,sticky="ew",padx=4,pady=(12,4))
        lower.columnconfigure(0,weight=1)
        lower._own_layout=True
        executor_card=ui_kit.Panel(lower,text="Executors")
        executor_card.grid(row=0,column=0,sticky="nsew")
        # Bank, master and fade share the card's title line: the stage and the attributes get that height.
        bottom=ttk.Frame(executor_card.head); bottom.pack(side="left",fill="x",expand=True,padx=(20,0))
        ttk.Label(bottom,text="Bank",style="Muted.TLabel").pack(side="left",padx=(0,6))
        ttk.Spinbox(bottom,from_=1,to=9999,textvariable=self.bank,width=5).pack(side="left")
        ttk.Label(bottom,text="Grand master",style="Muted.TLabel").pack(side="left",padx=(14,6))
        ttk.Spinbox(bottom,from_=0,to=100,textvariable=self.master,width=4,state="readonly").pack(side="left")
        playback=ttk.Frame(executor_card)
        playback.pack(fill="x")
        executor_shell,self.executor=horizontal_strip(playback)
        self.executor_shell=executor_shell
        executor_shell.pack(fill="x")
        self.programmer_faders=build_deck(self.executor,self,compact=True)
        self.output_monitor=OutputMonitor(lower,self)
        self.output_monitor.grid(row=0,column=1,sticky="nsew",padx=(12,0))
        # Executors (review frame 87:1186): heading, one "Executor bank" card, ten strips.
        live_page=ttk.Frame(tabs,padding=(12,8))
        tabs.add(live_page,text="Live Console")
        # Fills the window; scrolls only where the ten strips and their keys would not be whole (large text, small screen).
        from workspace_layout import FitScroll
        bank_scroll=self.bank_scroll=FitScroll(live_page,min_height=330,sideways=False)
        bank_scroll.shell.pack(fill="both",expand=True)
        live=ttk.Frame(bank_scroll.content); live.pack(fill="both",expand=True)
        from enterprise_theme import workspace_header
        from fixture_console import card as panel_card
        actions=workspace_header(live,"Playback / executors","Executors",
                                 "Independent cue playback per bank · faders are cue masters")
        self.executor_subtitle=actions.master.winfo_children()[0].winfo_children()[2]
        ttk.Button(actions,text="HOLD / Resume",style="Compact.TButton",command=self.hold_cue).pack(side="right")
        ttk.Button(actions,text="Restore preview",style="Compact.TButton",
                   command=lambda:self.set_black(False)).pack(side="right",padx=(0,8))
        bank_card=panel_card(live,"Executor bank")
        bank_card.pack(fill="both",expand=True,padx=8,pady=(0,8))
        body=bank_card.body
        bar=ttk.Frame(body); bar.pack(fill="x",pady=(0,8))
        def step_bank(change):
            try: self.bank.set(max(1,min(9999,self.bank.get()+change)))
            except tk.TclError: self.bank.set(1)
        ttk.Button(bar,text="‹",width=3,style="Compact.TButton",command=lambda:step_bank(-1)).pack(side="left")
        bank_box=ttk.Frame(bar); bank_box.pack(side="left",padx=6)
        ttk.Label(bank_box,text="Bank").pack(side="left",padx=(0,4))
        ttk.Spinbox(bank_box,from_=1,to=9999,textvariable=self.bank,width=5).pack(side="left")
        ttk.Button(bar,text="›",width=3,style="Compact.TButton",command=lambda:step_bank(1)).pack(side="left")
        ttk.Label(bar,text="Grand master").pack(side="left",padx=(16,4))
        ttk.Scale(bar,from_=0,to=100,variable=self.master,length=180,
                  command=lambda raw:self.master.set(round(float(raw)))).pack(side="left",padx=(0,8))
        ttk.Label(bar,textvariable=self.master,width=4,style="FactValue.TLabel").pack(side="left",padx=(0,10))
        self.executor_blackout=ttk.Button(bar,text="BLACKOUT",style="Blackout.TButton",
                                          command=lambda:self.set_black(True))
        self.executor_blackout.pack(side="left")
        import fluid_text
        fluid_text.flow(bar)                  # a narrow page continues the bar on a second line
        from enterprise_theme import wrap_in
        bank_hint=wrap_in(ttk.Label(body,text="Executor assignments follow the selected cue bank. Double-click a name to rename the cue.",
                                    style="Muted.TLabel",justify="left"),body)
        bank_hint.pack(side="bottom",anchor="w",pady=(8,0))
        strip=ttk.Frame(body)
        strip.pack(fill="both",expand=True)
        from enterprise_controls import build_bank
        self.live_faders=build_bank(strip,self,on_rows=lambda rows:bank_scroll.set_minimum(330 if rows==1 else 600))
        def fit_bank_height(event):
            # A short window (1280x720 at 125 %): the hint and the subtitle give their lines to the
            # strips, so a two-line cue name and the fader keep their room. Nothing else changes.
            import design_system as ds
            if event.widget is not live:
                return
            short=event.height<540*max(1.0,ds.SYSTEM.scale)
            strip.short(event.height<470*max(1.0,ds.SYSTEM.scale))
            for widget,options in ((bank_hint,{"side":"bottom","anchor":"w","pady":(8,0)}),
                                   (self.executor_subtitle,{"anchor":"w"})):
                try:
                    if short and widget.winfo_manager():
                        widget._fit_pack=widget.pack_info(); widget.pack_forget()
                    elif not short and not widget.winfo_manager() and hasattr(widget,"_fit_pack"):
                        info={k:v for k,v in widget._fit_pack.items() if k!="in"}
                        widget.pack(in_=widget._fit_pack["in"],**info)
                except tk.TclError:
                    pass
        live.bind("<Configure>",fit_bank_height,add="+")
        def bank_caption(*_):
            try: number=self.bank.get()
            except tk.TclError: return
            self.executor_subtitle.configure(text=f"Bank {number} · independent cue playback · faders are cue masters")
        self.bank.trace_add("write",bank_caption)
        bank_caption()
        self.bank.trace_add("write",self.sync_faders)
        root.bind("<FocusOut>",lambda event:self.flashes.clear(),add="+")
        install_workspaces(self,tabs)
        install_programming(self,tabs)
        self.target.trace_add("write",lambda *_:self.fixture_pool.refresh())
        self.programmer_selected.trace_add("write",lambda *_:self.refresh_programmer_widgets())
        shows=scroll_workspace(tabs,"Show Manager")
        self.build_show_manager(shows)
        self.autosave_due=0
        self.session_due=0
        self.memory_watch=memory_watch.Watch()
        self.master.trace_add("write",lambda *_:self.by_hand("the master was moved"))
        self.r.after(1500,self.music_tick)
        self.r.after(1500,self.joystick_tick)
        self.r.after(1500,self.sync_tick)
        self.r.after(800,self.offer_unsaved_session)
        self.autosave_seconds.trace_add("write",lambda *_:setattr(self,"autosave_due",0))
        self.r.after(1000,self.autosave_tick)
        ttk.Label(bottom,text='Fade',style="Muted.TLabel").pack(side='left',padx=(14,6))
        ttk.Spinbox(bottom,from_=0,to=60,increment=.5,textvariable=self.fade_seconds,width=4).pack(side='left')
        stage_only=False
        attributes_visible=None
        executors_visible=None              # None: follow the window height
        def adjust_panels(_event=None):
            import design_system as ds
            scale=max(1.0,ds.SYSTEM.scale)
            # Thresholds in design pixels: at 125-200 % text a 1280x720 window is a small screen.
            narrow=panel.winfo_width()<1000*scale
            short=panel.winfo_height()<620*scale          # Figma 85:1684: folded on a 1280 x 720 screen
            tight=short                                   # no breadcrumb there either, so the stage keeps its room
            if tight!=getattr(self,"_programmer_tight",None):
                self._programmer_tight=tight
                crumb=actions_crumb
                if tight: crumb.pack_forget()
                else: crumb.pack(anchor="w",before=crumb.master.winfo_children()[1])
            show_executors=not stage_only and (not short if executors_visible is None else executors_visible)
            if show_executors and not playback.winfo_manager():
                playback.pack(fill="x")
            elif not show_executors and playback.winfo_manager():
                playback.pack_forget()
            try:
                executors_button.configure(text="▾ Executors" if show_executors else "▸ Executors")
            except (NameError,tk.TclError):
                pass
            show_attributes=not stage_only and (not narrow if attributes_visible is None else attributes_visible)
            show_pool=not stage_only and (not narrow or not show_attributes)
            for widget,show,edge in ((left_column,show_pool,"left"),(right_column,show_attributes,"right")):
                if show and not widget.winfo_manager():
                    widget.pack(side=edge,fill="y",padx=4,before=stage_panel)
                elif not show and widget.winfo_manager():
                    widget.pack_forget()
            if narrow or not show_executors:
                self.output_monitor.grid_remove()
            else:
                self.output_monitor.grid()
        def toggle_executors():
            nonlocal executors_visible
            executors_visible=not bool(playback.winfo_manager())
            adjust_panels()
        def toggle_attributes():
            nonlocal attributes_visible
            attributes_visible=not bool(right_column.winfo_manager())
            adjust_panels()
        def focus_stage(enabled):
            nonlocal stage_only,attributes_visible
            stage_only=enabled
            attributes_visible=None
            self.visualizer_panels.show(enabled)
            panel_scroll.set_minimum(480 if enabled else 360)
            stage_panel.title.configure(text="Stage view" if enabled else "Stage preview")
            if enabled:
                executor_shell.pack_forget()
                lower.grid_remove()
                heading.grid_remove()          # the Visualizer is its own page, not "Programmer"
            else:
                executor_shell.pack(fill="x")
                lower.grid()
                heading.grid()
            adjust_panels()
        ttk.Button(bottom,text="Attributes / fixtures",style="Compact.TButton",command=toggle_attributes).pack(side="right")
        # On a short window (1280x720 at 125 %) the executor strip would squeeze the programmer
        # panels to nothing; it folds away here and stays one click away (and on Executors).
        executors_button=ttk.Button(bottom,text="▾ Executors",style="Compact.TButton",command=toggle_executors)
        executors_button.pack(side="right",padx=(0,6))
        import fluid_text
        fluid_text.flow(bottom)               # continues on a second line when the window is narrow
        panel.bind("<Configure>",adjust_panels,add="+")
        install_chrome(self,tabs,str(panel_page),focus_stage)
        # Every table: headings at least as wide as their text at the current text size.
        from enterprise_theme import fit_tree_headings
        def all_trees(widget):
            for child in widget.winfo_children():
                if isinstance(child,ttk.Treeview) and not getattr(child,"_headings_fitted",False):
                    child._headings_fitted=True
                    yield child
                yield from all_trees(child)
        for tree in list(all_trees(root)):
            fit_tree_headings(tree)
        self.preview_tick()
    def open_easy_mode(self):
        from rehearsal_controls import open_rehearsal
        open_rehearsal(self)
    def save_operator_preferences(self):
        try:
            quality=getattr(getattr(self,"reference_dashboard",None),"quality",
                            self.operator_preferences["stage_quality"])
            values={**self.operator_preferences,"stage_quality":quality,"stage_detail":self.stage_detail.get(),"color_mixing":self.color_mixing.get(),"autosave_seconds":self.autosave_seconds.get(),
                    "autosave_versions":self.autosave_versions.get(),"audio_device":self.audio_device.get()}
            if self.r.state()=="normal" and not self.r.attributes("-fullscreen"):
                values["window"]=(self.r.winfo_width(),self.r.winfo_height(),self.r.winfo_x(),self.r.winfo_y())
            save_preferences(values)
            self.operator_preferences=load_preferences()
            messagebox.showinfo("Operator preferences","Saved local preview preferences.",parent=self.r)
        except (OSError,tk.TclError) as exc:
            messagebox.showerror("Operator preferences",str(exc),parent=self.r)
    def set_black(self,value,*,bench_confirmed=False):
        self.by_hand("blackout was pressed" if value else "blackout was released")
        if value:
            # Emergency path (button, Esc, faults): a failing disarm must never stop the console's
            # own blackout. Each stop is tried; failures are recorded and shown, not raised.
            failures=[]
            live=getattr(self,"live_output",None)
            if live is not None and live.running:
                try:
                    live.blackout_now()           # output keeps running and sends the home frame
                except Exception as exc:  # noqa: BLE001
                    failures.append(f"live output blackout failed: {exc}")
                    live.stop("Blackout failed")
            live_running=live is not None and live.running
            for name in ("installation_stop","commissioning_stop"):
                stop=getattr(self,name,None)
                if name=="installation_stop" and live_running:
                    continue                      # live output owns the ports; it is already dark
                if stop and (name=="installation_stop" or getattr(self,"commissioning_active",False)):
                    try:
                        stop()
                    except Exception as exc:  # noqa: BLE001 - blackout must still happen
                        failures.append(f"{name.replace('_',' ')} failed: {exc}")
            if failures:
                # Shown as COMMUNICATION FAULT and pauses GO until the crew acknowledges it.
                self.installation_fault=" · ".join(failures)
        elif getattr(self,"commissioning_active",False):
            return
        if not value and self.bench_connected and not bench_confirmed:
            return
        live=getattr(self,"live_output",None)
        if not value and live is not None and getattr(live,"waiting",False):
            # Communication fault: blackout stays latched (button, keys, remote, cues) until the
            # interface is back; output then reopens dark and the operator releases it there.
            self.blackout_refused=getattr(self,"blackout_refused",0)+1
            live.message=(f"Output interrupted: {live.interrupted} · reconnecting · Blackout stays on "
                          "until the interface is back")
            return
        if not value and not self.command_allowed("play"):
            return
        if value and hasattr(self,"blackout_bench"):
            self.blackout_bench()
        super().set_black(value)
    def command_allowed(self,command,*,notify=True,audit=True):
        if command=="patch" and (self.armed or self.bench_connected or getattr(self,"commissioning_active",False)
                                 or getattr(self,"installation_active",False)):
            if notify:
                messagebox.showerror("Patch locked","Black out and disconnect physical output before editing the patch.",
                                     parent=self.r)
            return False
        import sqlite3
        try:
            allowed=self.operators.allows(command,simulation=self.patch.simulation_only,audit=audit)
        except (OSError,sqlite3.Error):
            allowed=False
        if not allowed and notify:
            operators=self.operators
            if operators.enabled and operators.session is not None and operators.needs_step_up(command) \
                    and command in ROLE_PERMISSIONS.get(operators.session[1],()):
                self.sign_in(reason="Enter an Administrator password for this change. It is not asked "
                                    "again for five minutes.",step_up=True)
            elif operators.enabled and not operators.signed_in:
                self.sign_in(reason="Sign in to continue. Blackout and Output OFF work without signing in.")
            elif not operators.enabled:
                self.sign_in()                                         # the first account, then try again
            else:
                messagebox.showerror("Operator permission",
                                     "This account is not permitted to perform this action.",parent=self.r)
        return allowed
    def sign_in(self,on_success=None,reason="Sign in",step_up=False):
        """One small window (user name and password) instead of an error box and a trip to Hardware >
        Local operator accounts. Signing in never blacks out or stops playback: a show running
        through an operator change keeps running. ``step_up`` asks for an Administrator password
        for a restricted change instead of switching the signed-in operator."""
        import sqlite3
        if not self.operators.enabled:
            from operator_form import open_create_account
            return open_create_account(self,on_success).window         # nobody can sign in yet: make the first account here
        existing=getattr(self,"sign_in_window",None)
        if existing is not None:
            try:
                if existing.winfo_exists():
                    existing.lift(); return existing
            except tk.TclError:
                pass
        window=tk.Toplevel(self.r); window.title("Sign in"); window.transient(self.r); window.resizable(False,False)
        self.sign_in_window=window
        frame=ttk.Frame(window,padding=14); frame.pack(fill="both",expand=True)
        ttk.Label(frame,text=reason,style="Muted.TLabel",wraplength=300).grid(row=0,column=0,columnspan=2,sticky="w",pady=(0,8))
        name,password,status=tk.StringVar(),tk.StringVar(),tk.StringVar()
        name.set(self.operators.settings.get("remembered_name","") if not step_up else
                 (self.operators.session[0] if self.operators.session else ""))
        ttk.Label(frame,text="User name").grid(row=1,column=0,sticky="w")
        name_entry=ttk.Entry(frame,textvariable=name,width=24); name_entry.grid(row=1,column=1,pady=2)
        ttk.Label(frame,text="Password").grid(row=2,column=0,sticky="w")
        ttk.Entry(frame,textvariable=password,show="*",width=24).grid(row=2,column=1,pady=2)
        from operator_form import KEEP_WORDS
        keep=tk.BooleanVar(window,self.operators.trusted)
        if not step_up:
            ttk.Checkbutton(frame,text=KEEP_WORDS,variable=keep).grid(row=3,column=0,columnspan=2,sticky="w",pady=(6,0))
        ttk.Label(frame,textvariable=status,style="Muted.TLabel",wraplength=300,justify="left").grid(
            row=4,column=0,columnspan=2,sticky="w",pady=(4,0))
        def done(_event=None):
            window.destroy(); self.sign_in_window=None
            self.paint_session()
            if on_success:
                self.r.after_idle(on_success)
        def submit(_event=None):
            try:
                ok=(self.operators.step_up(name.get(),password.get()) if step_up
                    else self.operators.login(name.get(),password.get(),keep=keep.get()))
            except (OSError,sqlite3.Error) as exc:
                status.set(f"Sign-in failed: {exc}"); return
            password.set("")
            if not ok:
                status.set("Sign-in failed. Wait briefly before retrying."); return
            if not step_up and keep.get() and not self.operators.stays:
                # Signed in, but only until Pulse closes: say so instead of asking for a password tomorrow without a word.
                status.set("You are signed in. "+("This computer could not store the sign-in, so Pulse asks again after a restart."
                           if self.operators.trusted else "To stay signed in, an Administrator has to sign in once with this box ticked."))
                enter.configure(text="Go on",command=done); window.bind("<Return>",done)
                window.protocol("WM_DELETE_WINDOW",done); leave.destroy(); self.paint_session()
                return
            done()
        def cancel(_event=None):
            window.destroy(); self.sign_in_window=None
        buttons=ttk.Frame(frame); buttons.grid(row=5,column=0,columnspan=2,sticky="e",pady=(10,0))
        leave=ttk.Button(buttons,text="Cancel",command=cancel); leave.pack(side="right")
        enter=ttk.Button(buttons,text="Sign in",style="Go.TButton",command=submit); enter.pack(side="right",padx=6)
        window.bind("<Return>",submit); window.bind("<Escape>",lambda e:(self.set_black(True),cancel()))
        if name.get():
            window.after_idle(lambda: frame.grid_slaves(row=2,column=1)[0].focus_set())
        window.protocol("WM_DELETE_WINDOW",cancel)
        if not name.get():
            name_entry.focus_set()
        return window
    def session_text(self):
        """Footer text for the operator session."""
        operators=self.operators
        if not operators.enabled:
            return "No operator accounts"
        place="Trusted workstation" if operators.trusted else "Shared console"
        if operators.signed_in:
            name,role,_=operators.session
            return f"{place} · {name} ({role})"
        return f"{place} · Locked: Blackout and Output OFF available"
    def lock_console(self):
        """Lock: ordinary controls need a password again. Playback, follow, the Timeline and DMX output
        keep running; Blackout and Output OFF stay available."""
        self.operators.lock()
        self.paint_session()
    def switch_operator(self):
        self.operators.lock()
        self.paint_session()
        if self.operators.enabled:
            self.sign_in(on_success=self.paint_session,reason="Switch operator. The show keeps running.")
    def paint_session(self):
        painter=getattr(self,"session_painter",None)
        if painter is not None:
            painter()
    def operator_activity(self,_event=None):
        # Clicks and keys keep the operator's session alive; an idle console still locks after 15 min.
        try:
            self.operators.touch()
        except AttributeError:
            pass
    def operator_accounts(self):
        from operator_form import open_accounts
        return open_accounts(self)
    def output_caption(self):
        if getattr(self, "installation_fault", None):
            return "COMMUNICATION FAULT"
        if getattr(self, "live_output_active", False):
            return "OUTPUT LIVE · BLACKOUT" if self.patch.blackout else "OUTPUT LIVE"
        if getattr(self, "installation_active", False):
            return "OUTPUT ARMED / BLACKOUT" if self.patch.blackout else "OUTPUT ACTIVE"
        if self.bench_connected:
            return "USB BENCH CONNECTED"
        if getattr(self, "commissioning_active", False):
            return "COMMISSIONING SESSION"
        if self.armed:
            return "OUTPUT ARMED"
        if getattr(self, "installation_configured", False):
            return "CONFIGURED / OUTPUT DISARMED"
        return "OUTPUT DISARMED"

    def open_dashboard(self):
        self.select_workspace("Dashboard", "Dashboard")

    def open_stage_view(self):
        """Open the full-window stage view.

        It hosts fixture positioning, mounting and yaw, backdrops, render
        quality and fullscreen stage. Reachable from the Dashboard and F12.
        """
        dashboard=getattr(self,"reference_dashboard",None)
        if dashboard is None:
            from reference_dashboard import ReferenceDashboard
            tabs=next(w for w in self.r.winfo_children() if isinstance(w,ttk.Notebook))
            dashboard=self.reference_dashboard=ReferenceDashboard(self,tabs)
        else:
            dashboard.show()

    # Retained name for existing acceptance scripts.
    open_reference_dashboard_for_testing = open_stage_view

    def preview_effect(self,values,level,index,elapsed):
        """One fixture through the authoritative effect formulas (used by the Effects graph)."""
        from lighting_state import COLOR_EFFECTS,INTENSITY_EFFECTS,color_effect,intensity_effect
        effect=self.preview_effect_name
        rate=self.effect_rate.get()
        if effect in INTENSITY_EFFECTS:
            return values,intensity_effect(effect,level,elapsed*rate,index,max(4,len(self.patch.fixtures)))
        if effect in COLOR_EFFECTS:
            values={**values,**color_effect(effect,rate,index,elapsed)}
        return values,level
    def set_fader(self,i,value):
        if self.syncing_faders or not self.command_allowed("play",notify=False,audit=False):
            return
        try: self.faders[(self.bank.get(),i)]=int(float(value))
        except (ValueError,tk.TclError): pass
    def sync_faders(self,*args):
        self.flashes.clear()
        try: bank=self.bank.get()
        except tk.TclError: return
        self.syncing_faders=True
        try:
            for i,v in enumerate(self.live_vars):
                v.set(self.faders.get((bank,i),0))
        finally:
            self.syncing_faders=False
        self.refresh_executor_labels()
    def flash_on(self,i):
        if not self.command_allowed("play",notify=False):
            return
        try: self.flashes.add((self.bank.get(),i))
        except tk.TclError: pass
    def refresh_groups(self):
        choices=["All"]+[g for g in all_groups(self.patch.fixtures.values()) if g!="All"]
        if tuple(choices)!=tuple(self.groups.cget("values")):
            self.groups.configure(values=choices)
        if self.target.get() not in choices:
            self.target.set("All")
        scope=("All preview groups",*choices[1:])
        if tuple(self.director_group_picker.cget("values"))!=scope:
            self.director_group_picker.configure(values=scope)
    def refresh_table(self):
        super().refresh_table()
        if hasattr(self,"groups"):
            self.refresh_groups()
        if hasattr(self,"programmer_selected"):
            self.refresh_programmer_widgets()
    def refresh_programmer_widgets(self):
        self.fixture_pool.refresh()
        self.attribute_panel.refresh()
        if hasattr(self, "refresh_fixture_console"):
            self.refresh_fixture_console()
    def choose_programmer_fixture(self,name,toggle=False):
        if name not in self.patch.fixtures:
            return
        order=list(self.programmer_targets()) if toggle and self.programmer_selected.get() else []
        if name in order:
            order.remove(name)
        else:
            order.append(name)
        self.set_selection(order)
    def set_selection(self,ordered):
        """Select fixtures in this order (selection tools and effects follow the order)."""
        ordered=[name for name in dict.fromkeys(ordered) if name in self.patch.fixtures]
        self.selection_order=ordered
        self.group_selection=set(ordered)
        try:
            self.table.selection_set([name for name in ordered if self.table.exists(name)])
        except tk.TclError:
            pass
        if self.programmer_selected.get()!=bool(ordered):
            self.programmer_selected.set(bool(ordered))
        else:
            self.refresh_programmer_widgets()
    def apply_attribute(self,k):
        self.program_attributes({k:self.attributes[k].get()})
    def program_attributes(self,values,names=None):
        if not self.command_allowed("play"):
            return
        names=self.programmer_targets() if names is None else tuple(names)
        if not any(key in self.patch.levels[name] for name in names for key in values):
            return
        before=self.programmer_state()
        import cue_playback
        self.dynamic_playback=None
        cue_playback.edit_begins(self)
        for axis in ("Pan","Tilt"):
            if axis in values:
                set_position(self.patch,names,axis,values[axis],self.movement_limits)
        set_attributes(self.patch,names,{key:value for key,value in values.items() if key not in ("Pan","Tilt")})
        cue_playback.mark_overrides(self,names,values)
        self.history.record(before,self.programmer_state())
        self.refresh_table()
    def program_colour(self,rgb,names=None):
        """A colour, (r, g, b) 0-255, on the chosen lights: each makes it with the lamps it has (color_mix). One undo step."""
        import color_mix
        names=self.programmer_targets() if names is None else tuple(names)
        mode=self.color_mixing.get()
        levels=self.patch.levels
        rows={name:color_mix.mix(levels[name],rgb,mode) for name in names if color_mix.mixes(levels[name],mode)}
        plain=dict(zip(("Red","Green","Blue"),rgb))
        if not rows:
            self.program_attributes(plain,names)
            return
        rows.update({name:{key:value for key,value in plain.items() if key in levels[name]} for name in names if name not in rows})
        rows={name:row for name,row in rows.items() if row}
        if not rows or not self.command_allowed("play"):
            return
        before=self.programmer_state()
        import cue_playback
        self.dynamic_playback=None
        cue_playback.edit_begins(self)
        for name,row in rows.items():
            set_attributes(self.patch,[name],row)
            cue_playback.mark_overrides(self,[name],row)
        self.history.record(before,self.programmer_state())
        self.refresh_table()
    def program_fixture_positions(self,values):
        """Per-fixture 16-bit pan/tilt (position presets), through the programmer's permission,
        movement limits and undo, like program_attributes."""
        if not self.command_allowed("play"):
            return
        before=self.programmer_state()
        import cue_playback
        self.dynamic_playback=None
        cue_playback.edit_begins(self)
        for name,(pan,tilt) in values.items():
            if name in self.patch.fixtures:
                set_position(self.patch,[name],"Pan",pan,self.movement_limits)
                set_position(self.patch,[name],"Tilt",tilt,self.movement_limits)
        cue_playback.mark_overrides(self,list(values),("Pan","Tilt"))
        self.history.record(before,self.programmer_state())
        self.refresh_table()
    def program_palette(self,category,name,only=None):
        """Recall a stored palette on every fixture it holds (Live › Presets): each fixture gets its own
        values, through the programmer's permission, movement limits and one undo step. Returns the names."""
        stored=(self.palettes.get(category,{}) or {}).get(name) or {}
        rows={fixture:values for fixture,values in stored.items()
              if (only is None or fixture in only) and any(key in self.patch.levels.get(fixture,{}) for key in values)}
        if not rows or not self.command_allowed("play"):
            return []
        before=self.programmer_state()
        import cue_playback
        self.dynamic_playback=None
        cue_playback.edit_begins(self)
        for fixture,values in rows.items():
            for axis in ("Pan","Tilt"):
                if axis in values:
                    fine=values.get(axis+"Fine")
                    exact=values[axis]*257 if fine is None else values[axis]*256+fine
                    set_position(self.patch,[fixture],axis,exact,self.movement_limits)
            set_attributes(self.patch,[fixture],{key:value for key,value in values.items()
                                                 if key not in ("Pan","PanFine","Tilt","TiltFine")})
            cue_playback.mark_overrides(self,[fixture],values)
        self.history.record(before,self.programmer_state())
        self.refresh_table()
        return list(rows)
    def programmer_targets(self):
        if self.programmer_selected.get():
            selected=self.group_selection if self.group_selection is not None else self.table.selection()
            # Picking order first (selection tools and effect spread follow it), then patch order.
            order={name:index for index,name in enumerate(getattr(self,"selection_order",()))}
            fixtures=self.patch.fixtures
            return tuple(sorted((n for n in selected if n in fixtures),
                                key=lambda n:(order.get(n,len(order)),fixtures[n].universe,fixtures[n].address,n)))
        return self.patch.group(self.target.get())
    def programmer_state(self):
        from programmer import ShowSnapshot
        import cue_playback
        return (cue_playback.settled_levels(self),dict(self.group_masters),
                self.effects.to_data(),
                ShowSnapshot(self.cues,self.cue_effects,self.cue_timing,self.cue_names,self.cue_stack,
                             self.timeline_settings()))
    def timeline_settings(self):
        return (("loop",bool(getattr(self,"timeline_loop",False))),
                ("snap",float(getattr(self,"timeline_snap",1.0))))
    def edit_show(self,change,*,permission="record"):
        """Run a cue / Timeline edit as one undo step (record, update, delete, reorder, timing)."""
        if not self.command_allowed(permission):
            return None                       # refused: nothing changed
        before=self.programmer_state()
        result=change()
        self.history.record(before,self.programmer_state())
        return True if result is None else result
    def undo_programming(self,_event=None):
        if self._typing(_event) or not self.command_allowed("play",notify=False,audit=False):
            return None
        self.restore_programmer(self.history.undo(self.programmer_state()))
        return "break"
    def redo_programming(self,_event=None):
        if self._typing(_event) or not self.command_allowed("play",notify=False,audit=False):
            return None
        self.restore_programmer(self.history.redo(self.programmer_state()))
        return "break"
    def select_all_fixtures(self,_event=None):
        if self._typing(_event):
            return None
        from selection import patch_order
        self.set_selection(patch_order(self.patch))
        return "break"
    @staticmethod
    def _typing(event):
        """Keyboard shortcuts leave text fields (their own undo and select-all) alone."""
        widget=getattr(event,"widget",None)
        return isinstance(widget,(tk.Entry,ttk.Entry,tk.Text,tk.Spinbox,ttk.Spinbox,ttk.Combobox))
    def restore_programmer(self, state):
        if state is not None:
            self.transition=None
            self.hold_started=None
            apply_attributes(self.patch,state[0])
            self.group_masters=dict(state[1])
            if len(state)>2:
                self.effects.load(state[2],keep_runtime=True)   # running layers keep their phase
                self.adopt_quick_effect()
            if len(state)>3:
                show=state[3]
                self.cues,self.cue_effects,self.cue_timing=dict(show.cues),dict(show.cue_effects),dict(show.cue_timing)
                self.cue_names,self.cue_stack=dict(show.cue_names),list(show.cue_stack)
                settings=dict(show.timeline)
                self.timeline_loop,self.timeline_snap=settings.get("loop",False),settings.get("snap",1.0)
                if self.active_cue not in self.cues:
                    self.active_cue=None
                self.refresh_executor_labels()
                if hasattr(self,"timeline_refresh"):
                    self.timeline_refresh()
            self.refresh_table()
    def build_show_manager(self,shows):
        """Shows (review frame 87:1399): current show, recovery, autosave preferences, file details."""
        from enterprise_theme import workspace_header,wrap_in
        from fixture_console import card
        actions=workspace_header(shows,"System / shows","Shows","Manage show files, autosave and recovery")
        ttk.Button(actions,text="Save show",style="Primary.Compact.TButton",command=self.save_show).pack(side="right")
        ttk.Button(actions,text="Open show",style="Compact.TButton",command=self.open_project).pack(side="right",padx=(0,8))
        grid=ttk.Frame(shows); grid.pack(fill="both",expand=True,padx=8,pady=(0,8))
        for column in (0,1): grid.columnconfigure(column,weight=1,uniform="shows")
        current=card(grid,"Current show"); current.grid(row=0,column=0,sticky="nsew",padx=(0,6),pady=(0,8))
        body=current.body
        self.show_title=ttk.Label(body,text="Unsaved show",style="Metric.TLabel"); self.show_title.pack(anchor="w")
        self.show_state=ttk.Label(body,text="Not saved yet",style="ShowState.Warn.TLabel"); self.show_state.pack(anchor="w",pady=(2,8))
        self.show_summary=ttk.Label(body,style="FactValue.TLabel"); self.show_summary.pack(anchor="w",pady=(0,4))
        self.show_status=ttk.Label(body,text='Unsaved local show')       # full path and messages, for tools
        def file_facts(parent,names):
            # width=1: a long name or folder wraps in its card instead of pushing the cards into one column
            table=ttk.Frame(parent); table.pack(fill="x",pady=(2,4)); table.columnconfigure(1,weight=1)
            made={}
            for row,name in enumerate(names):
                ttk.Label(table,text=name,style="Fact.TLabel").grid(row=row,column=0,sticky="nw",pady=3)
                value=ttk.Label(table,style="FactValue.TLabel",justify="left",width=1)
                value.grid(row=row,column=1,sticky="ew",padx=(16,0),pady=3)
                value.bind("<Configure>",lambda e:str(e.widget.cget("wraplength"))==str(max(80,e.width-4)) or
                           e.widget.configure(wraplength=max(80,e.width-4)))
                made[name]=value
            return made
        self.show_file=file_facts(body,("File","Folder","Last saved"))
        row=ttk.Frame(body); row.pack(anchor="w",pady=(8,0))
        ttk.Button(row,text="Save show",style="Active.Compact.TButton",command=self.save_show).pack(side="left")
        ttk.Button(row,text="Save show as…",style="Compact.TButton",command=self.save_project).pack(side="left",padx=6)
        ttk.Button(row,text="Save a copy…",style="Compact.TButton",command=self.save_copy).pack(side="left")
        recovery_card=card(grid,"Recovery"); recovery_card.grid(row=0,column=1,sticky="nsew",pady=(0,8))
        body=recovery_card.body
        self.recovery_status=wrap_in(ttk.Label(body,text="Autosave starts after saving or opening a show.",
                                               justify="left"),body)
        self.recovery_status.pack(anchor="w",fill="x")
        self.show_file.update(file_facts(body,("Autosaves","Newest","Previous file")))
        ttk.Button(body,text="Recover an autosave",style="Active.Compact.TButton",
                   command=self.recover_project).pack(fill="x",pady=8,ipady=3)
        ttk.Label(body,text="Recovered shows open with Output OFF and blackout on.",style="Muted.TLabel").pack(anchor="w")
        self.autosave_project=None
        self.operator_preferences=load_preferences()
        self.autosave_seconds=tk.IntVar(value=self.operator_preferences["autosave_seconds"])
        self.autosave_versions=tk.IntVar(value=self.operator_preferences["autosave_versions"])
        self.audio_device.set(self.operator_preferences["audio_device"])
        prefs=card(grid,"Autosave preferences"); prefs.grid(row=1,column=0,sticky="nsew",padx=(0,6))
        body=prefs.body
        ttk.Label(body,text="Interval in seconds (0 turns autosave off)",style="Muted.TLabel").pack(anchor="w")
        ttk.Spinbox(body,from_=0,to=3600,width=8,textvariable=self.autosave_seconds).pack(anchor="w",pady=(2,8))
        ttk.Label(body,text="Retained versions",style="Muted.TLabel").pack(anchor="w")
        ttk.Spinbox(body,from_=1,to=20,width=8,textvariable=self.autosave_versions).pack(anchor="w",pady=(2,8))
        ttk.Label(body,text="Every Save keeps the previous file as .bak next to the show.",style="Muted.TLabel").pack(anchor="w")
        details=card(grid,"Show file details"); details.grid(row=1,column=1,sticky="nsew")
        self.show_details={}
        for row,name in enumerate(("Format","Fixtures","Universes","Cues","Effect layers","Output")):
            ttk.Label(details.body,text=name,style="Muted.TLabel").grid(row=row,column=0,sticky="w",pady=2)
            value=ttk.Label(details.body); value.grid(row=row,column=1,sticky="w",padx=(16,0),pady=2)
            self.show_details[name]=value
        self.show_details["Format"].configure(text="Pulse show JSON")
        self.r.after(1500,self.refresh_show_manager)

    def refresh_show_manager(self):
        try:
            name=Path(self.autosave_project).stem if self.autosave_project else (
                self.show_name.get() if hasattr(self,"show_name") else "Unsaved show")
            fixtures=len(self.patch.fixtures); universes=len({f.universe for f in self.patch.fixtures.values()})
            layers=len(self.effects.layers)
            if self.show_title.cget("text")!=name: self.show_title.configure(text=name)
            summary=f"{fixtures} fixtures · {len(self.cues)} cues · {layers} effect layer{'s' if layers!=1 else ''}"
            if self.show_summary.cget("text")!=summary: self.show_summary.configure(text=summary)
            live=getattr(self,"live_output",None)
            values={"Fixtures":str(fixtures),"Universes":str(universes),"Cues":str(len(self.cues)),
                    "Effect layers":str(layers),"Output":"Live" if live is not None and live.running else "Off"}
            for key,value in values.items():
                if self.show_details[key].cget("text")!=value: self.show_details[key].configure(text=value)
            if self.show_title.winfo_viewable(): self.refresh_show_file()
        except (tk.TclError,AttributeError):
            pass
        try: self.r.after(1500,self.refresh_show_manager)
        except tk.TclError: pass

    def mark_saved(self):
        """Remember the show as it is now (just opened or saved), to tell later whether it changed."""
        import show_status
        self.saved_fingerprint=show_status.fingerprint(self)
        self.saved_checked=0
    def refresh_show_file(self):
        """Shows page: file, folder, saved or changed, previous file and autosaves (from the disk)."""
        import show_status
        found=show_status.facts(self.autosave_project)
        live=getattr(self,"live_output",None)
        now=time.monotonic()
        # Comparing writes the show to a temporary file: every 4 s, only on this page, never while lights run.
        if self.autosave_project and now>=getattr(self,"saved_checked",0) and not (live is not None and live.running):
            self.saved_checked=now+4
            self.show_changed=show_status.fingerprint(self)!=getattr(self,"saved_fingerprint",None)
        if not self.autosave_project:
            state,style=("●  Not saved yet: choose Save show","Warn") if self.patch.fixtures else ("New show","Warn")
        elif getattr(self,"show_changed",False):
            state,style="●  Changes not saved","Warn"
        else:
            state,style="●  All changes saved","Good"
        if self.show_state.cget("text")!=state:
            self.show_state.configure(text=state,style=f"ShowState.{style}.TLabel")
        versions=found["versions"]
        texts={"File":found["file"] or "No file yet","Folder":found["folder"] or "—",
               "Last saved":found["saved"] or "Never","Autosaves":f"{versions} kept" if versions else "None yet",
               "Newest":found["newest"] or "—",
               "Previous file":f"Kept, from {found['backup']}" if found["backup"] else "None yet"}
        for name,text in texts.items():
            if self.show_file[name].cget("text")!=text: self.show_file[name].configure(text=text)

    def store_next_cue(self):
        """Store cue (Programmer heading): record into the first empty executor of this bank."""
        try: bank=self.bank.get()
        except tk.TclError: return None
        free=next((i for i in range(len(self.live_vars)) if (bank,i) not in self.cues),None)
        if free is None:
            self.programmer_message(None,f"Bank {bank} is full: store on an executor to replace a cue")
            return None
        if not self.command_allowed("record"):
            return None
        self.store(free)
        self.sync_faders()
        self.programmer_message(None,f"Stored cue {free+1:02d} in bank {bank}")
        return free

    def programmer_message(self,count=None,text=None):
        if text is None:
            text=f"Released {count} override{'s' if count!=1 else ''} to the cue" if count else "Nothing to release"
        label=getattr(self,"programmer_subtitle",None)
        if label is not None:
            label.configure(text=text)

    def store(self,i):
        # Recording a cue is programming, not patching: it is allowed while output is live.
        if not self.command_allowed("record"):
            return
        try: bank=self.bank.get()
        except tk.TclError: return
        if 1<=bank<=9999:
            before=self.programmer_state()
            self._record_cue(bank,i)
            self.history.record(before,self.programmer_state())     # recording is undoable
    def _record_cue(self,bank,i):
        import cue_playback
        key=(bank,i)
        self.cues[key]={n:dict(v) for n,v in self.patch.levels.items()}
        self.cue_effects[key]=cue_playback.recorded_effects(self)     # layers, targets, state, order
        self.patch.dynamic_cues.pop(key,None)
        # The recorded look is now the cue on stage: nothing is an override any more.
        self.active_cue,self.cue_baseline,self.part_baseline=key,{n:dict(v) for n,v in self.cues[key].items()},None
        self.stack_positions[self.stack_of(key)]=key
        import pixel_looks
        pixel_looks.recorded(self,key)
        self.manual_overrides={}
        self.refresh_executor_labels()
    def store_dynamic(self,slot,config):
        from dynamic_cues import validate_effect
        if (not self.command_allowed("patch",notify=False) or not self.patch.simulation_only
                or self.armed or self.bench_connected):
            raise PermissionError("Dynamic effects require a disarmed simulation-only show")
        bank=self.bank.get()
        if not 1<=bank<=9999 or type(slot) is not int or not 0<=slot<10:
            raise ValueError("Select a valid executor")
        validated=validate_effect(config,self.patch.fixtures)
        self.store(slot)
        self.patch.dynamic_cues[bank,slot]=validated
    def refresh_executor_labels(self):
        try: bank=self.bank.get()
        except tk.TclError: return
        for slot,labels in enumerate(self.executor_labels):
            key=(bank,slot)
            name=self.cue_names.get(key,"Stored" if key in self.cues else "Empty")
            state=name if len(name)<=13 else name[:12]+"…"
            for label in labels:
                if label.cget("text")!=state:
                    label.configure(text=state)
                    fit=getattr(label.master.master,"_fit_words",None)
                    if fit:
                        fit()
                label.configure(style="Active.Executor.TLabel" if key==self.active_cue else "Executor.TLabel")
    def rename_cue(self,slot):
        try: key=self.bank.get(),slot
        except tk.TclError: return
        if key not in self.cues:
            return
        label=simpledialog.askstring("Cue name","Name for this stored executor",parent=self.r,
                                     initialvalue=self.cue_names.get(key,""))
        if label is None:
            return
        try:
            if label.strip():
                self.cue_names[key]=validate_cue_name(label)
            else:
                self.cue_names.pop(key,None)
        except ValueError as exc:
            messagebox.showerror("Cue name",str(exc),parent=self.r)
        self.refresh_executor_labels()
    def session_path(self):
        from operator_preferences import preferences_path
        return preferences_path().with_name("unsaved-session.json")
    def save_unsaved_session(self):
        """Keep the current unsaved show (never a virtual demo) so it can be restored next start."""
        if self.autosave_project is not None or self.patch.simulation_only or not self.patch.fixtures:
            return False
        try:
            path=self.session_path()
            path.parent.mkdir(parents=True,exist_ok=True)
            self.write_project(path)
            return True
        except (OSError,ValueError,TypeError):
            return False
    def retire_unsaved_session(self,reason="saved"):
        path=self.session_path()
        try:
            if path.exists():
                os.replace(path,path.with_name(f"unsaved-session-{reason}-{time.strftime('%Y%m%d-%H%M%S')}.json"))
        except OSError:
            pass
    def offer_unsaved_session(self):
        """At start, offer the unsaved show the last session left behind. Never arms anything."""
        path=self.session_path()
        if self.patch.fixtures or not path.exists():
            return
        try:
            from show_project import load_show
            count=len(load_show(path)[0].fixtures)
        except Exception:
            self.retire_unsaved_session("unreadable")
            return
        stamp=time.strftime("%d %b %H:%M",time.localtime(path.stat().st_mtime))
        if messagebox.askyesno("Unsaved show",
                f"Pulse kept the unsaved show from your last session ({count} fixtures, {stamp}).\n\n"
                "Restore it? Output stays disarmed. Save it as a show afterwards to keep it.",parent=self.r):
            if self.restore_project(str(path),recovery=True,confirm=False):
                self.show_name.set("Restored session")
                return
        self.retire_unsaved_session("declined")
    def save_show(self,_event=None):
        """Save: to the open show's file (keeping the previous file as .bak), or ask where if the show
        has never been saved."""
        if self._typing(_event):
            return None
        path=self.autosave_project
        if path is None:
            self.save_project()
            return "break"
        try:
            self.write_project(str(path),backup=True)
            self.retire_unsaved_session("saved")
            self.autosave_due=0
            self.show_status.configure(text=f"{path} · saved {time.strftime('%H:%M:%S')}")
            self.mark_saved()
            self.show_message=f"Saved {Path(path).name} at {time.strftime('%H:%M')}"
        except Exception as exc:
            messagebox.showerror("Save show",str(exc),parent=self.r)
        return "break"
    def save_copy(self):
        """Save a copy: write the show to another file and keep working on the open one."""
        path=filedialog.asksaveasfilename(title="Save a copy of the show",defaultextension=".json",
                                          filetypes=[("Pulse show","*.json")],parent=self.r)
        if not path:
            return None
        if self.autosave_project is not None and Path(path).resolve()==Path(self.autosave_project).resolve():
            messagebox.showerror("Save a copy","Choose another file name for the copy.",parent=self.r)
            return None
        try:
            self.write_project(path,backup=True)
        except Exception as exc:
            messagebox.showerror("Save a copy",str(exc),parent=self.r)
            return None
        self.show_message=f"Copy saved as {Path(path).name}; you are still working on {self.show_name.get()}"
        return path
    def save_project(self,_event=None):
        """Save As: choose a file; it becomes the open show (autosave follows it)."""
        if self._typing(_event):
            return None
        path=filedialog.asksaveasfilename(defaultextension=".json",filetypes=[("Pulse show","*.json")])
        if path:
            try:
                self.write_project(path,backup=True)
                self.autosave_project=Path(path)
                self.retire_unsaved_session("saved")
                self.autosave_due=0
                self.show_name.set(Path(path).stem[:30])
                self.show_status.configure(text=path)
                self.mark_saved()
            except Exception as exc: messagebox.showerror("Save show",str(exc))
    def write_project(self,path,backup=False):
        save_show(path,self.patch,self.cues,self.positions,stage_dimensions=self.stage_dims,
                  mounts=self.mounts,calibrations=self.stage_calibrations,optics=self.stage_optics,
                  palettes=self.palettes,timeline=self.cue_stack,cue_names=self.cue_names,
                  integration_routes=self.integration_routes,stage_views=self.stage_views,
                  screen_image=self.stage_screen_image,stage_targets=self.stage_targets,
                  stage_layers=self.stage_layers,effects=self.effects.to_data(),
                  cue_effects=dict(self.cue_effects),cue_timing=dict(self.cue_timing),
                  timeline_settings=dict(self.timeline_settings()),
                  service=getattr(self,"service_template",None),backup=backup,
                  studio=getattr(self,"studio_layout",None),alive=self.output_alive,pixel_looks=self.pixel_looks,music=self.music.settings,
                  room_front=self.room_front)
    def output_alive(self):
        """Long work on this thread: the output keeps its last frame and is told that the program lives."""
        live=getattr(self,"live_output",None)
        if live is not None:
            live.keepalive()
    def physical_session_active(self):
        return (self.armed or self.bench_connected or getattr(self, "installation_active", False)
                or getattr(self, "commissioning_active", False))

    def open_project(self):
        if self.physical_session_active():
            messagebox.showerror("Open show","Disarm and close physical output before opening a show.",parent=self.r)
            return
        path=filedialog.askopenfilename(filetypes=[("Pulse show","*.json")])
        self.restore_project(path,recovery=False)
    def recover_project(self):
        if self.physical_session_active():
            messagebox.showerror("Recover show","Disarm and close physical output before recovering a show.",parent=self.r)
            return
        project=filedialog.askopenfilename(title="Choose the original saved show",
                                           filetypes=[("Pulse show","*.json")],parent=self.r)
        if not project:
            return
        directory=recovery_directory(project)
        try:
            versions=snapshots(directory)
        except OSError:
            versions=[]
        if not versions:
            messagebox.showinfo("Recover show","No completed autosaves found for this show.",parent=self.r)
            return
        path=filedialog.askopenfilename(title="Choose a recovery version",initialdir=directory,
                                        initialfile=versions[0].name,filetypes=[("Pulse autosave","snapshot-*.json")],parent=self.r)
        if path and Path(path).resolve() in {p.resolve() for p in versions}:
            self.restore_project(path,recovery=True)
    def show_in_progress(self):
        """Live output is on, or the cue timeline is running."""
        live=getattr(self,"live_output",None)
        if live is not None and getattr(live,"running",False):
            return True
        status=getattr(self,"timeline_status",None)
        try:
            return bool(status and status()["running"])
        except (KeyError,TypeError,tk.TclError):
            return False
    def keep_session_during_show(self):
        """The idle lock never interrupts a running show: while output is live or the timeline
        runs, the signed-in operator's session is kept alive (it still ends on Lock console or
        Switch operator, and the idle timer starts again when the show stops)."""
        operators=getattr(self,"operators",None)
        if operators is None or not operators.enabled or not operators.signed_in:
            return False
        if self.show_in_progress():
            operators.touch()
            return True
        return False
    def joystick_tick(self):
        """25 times a second while a joystick is switched on, else it only looks whether it was."""
        stick,wait=self.joystick,500
        try:
            stick.tick()
            if stick.on:
                wait=40
        except (ValueError,KeyError,AttributeError,TypeError,tk.TclError) as exc:
            stick.push=None                               # whatever happens there, the lights stay where they are and the console goes on
            stick.settings={**stick.settings,"pad":False,"midi_on":False,"usb_on":False}
            stick.words=f"Switched off after a fault: {type(exc).__name__}"
        try:
            self.r.after(wait,self.joystick_tick)
        except tk.TclError:
            pass
    def music_tick(self):
        """Ten times a second: what is heard, and what the automatic may do about it."""
        try:
            self.music.tick()
        except (ValueError,KeyError,AttributeError,tk.TclError):
            self.music.auto.mode="Off"                    # whatever happens there, the lights stay with the people
        try:
            self.r.after(100,self.music_tick)
        except tk.TclError:
            pass
    def autosave_tick(self):
        try:
            self.keep_session_during_show()
        except (OSError,AttributeError):
            pass
        try:
            now=time.monotonic()
            memory_watch.tick(self,now)
            interval,retain=self.autosave_seconds.get(),self.autosave_versions.get()
            if not (interval==0 or 15<=interval<=3600) or not 1<=retain<=20:
                self.recovery_status.configure(text="Use 0 or 15–3600 seconds and 1–20 retained versions.")
            elif self.autosave_project is None and not self.armed and self.transition is None:
                # An unsaved show (for example an RDM import) is kept in the session file, so quitting
                # or reinstalling no longer loses it (found on the Mac Mini rig).
                if not self.session_due:
                    self.session_due=now+30
                if now>=self.session_due:
                    self.session_due=now+30
                    self.save_unsaved_session()
            if self.autosave_project and interval and not self.bench_connected and not self.armed and self.transition is None:
                if not self.autosave_due:
                    self.autosave_due=now+interval
                if now>=self.autosave_due:
                    self.autosave_due=now+interval
                    count=save_snapshot(self.autosave_project,self.write_project,retain)
                    self.recovery_status.configure(text=f"Recovery folder checked at {time.strftime('%H:%M:%S')} · {count} versions")
        except (ValueError,OSError,MemoryError,tk.TclError) as exc:
            self.recovery_status.configure(text=f"Autosave skipped: {exc or type(exc).__name__}")
        finally:
            self.r.after(1000,self.autosave_tick)

    def restore_project(self,path,*,recovery,confirm=True):
        import show_project
        with show_project.one_reading():
            return self._restore_project(path,recovery=recovery,confirm=confirm)
    def _restore_project(self,path,*,recovery,confirm=True):
        if self.physical_session_active():
            return
        empty=not self.patch.fixtures and not getattr(self,"cues",None)
        if path and (not confirm or empty or messagebox.askyesno("Open show", "Replace the current preview? Unsaved changes will be lost.", parent=self.r)):
            if self.physical_session_active():
                return
            try:
                (patch,cues,positions,dims,mounts,calibrations,optics,palettes,timeline,cue_names,routes,views,
                 screen_image,targets,layers)=load_show(path,include_stage=True,include_programming=True,
                                                        include_cue_names=True,include_integration_routes=True,
                                                        include_stage_views=True,include_screen_image=True,
                                                        include_stage_targets=True,include_stage_layers=True)
                from show_project import load_effect_layers, load_cue_extras
                effect_layers=load_effect_layers(path)
                cue_effects,cue_timing=load_cue_extras(path,cues)
                from show_project import load_timeline_settings
                timeline_settings=load_timeline_settings(path)
                import studio_layout
                studio_data=studio_layout.load(path,dims,patch.fixtures)
                import pixel_looks
                looks=pixel_looks.load(path,patch.fixtures,cues)
                import music_deck
                from group_paths import all_groups
                music=music_deck.load(path,cues,set(all_groups(patch.fixtures.values())))
                from show_project import load_front
                front=load_front(path)
                pixel_looks.stop(self)
                self.videos_checked=None                    # the pixel map looks again which videos are missing here
                self.positions,self.stage_dims,self.mounts,self.stage_calibrations=positions,dims,mounts,calibrations
                self.stage_optics=optics
                self.room_front=front
                self.stage_views=views
                self.stage_screen_image=screen_image
                self.stage_targets=targets
                self.stage_layers=layers
                self.studio_layout=studio_data
                self.pixel_looks=looks
                self.music.use(music)
                if getattr(self,"stage_studio",None) is not None:
                    self.stage_studio.close()              # its photos and zones belong to the show before
                self.stage_hidden_groups=set()
                self.inspected_fixture=None
                self.palettes=palettes
                self.history=ProgrammerHistory()
                self.stage_page.set(1)
                self.fit_stage()
                self.drag_fixture=None
                self.stage_hits.clear()
                self.transition=None
                self.hold_started=None
                self.timeline_stop()
                self.cue_stack=timeline
                self.timeline_refresh()
                was_simulation_only=self.patch.simulation_only
                self.patch,self.cues=patch,cues
                self.effects.load(effect_layers)
                self.cue_effects,self.cue_timing=cue_effects,cue_timing
                self.timeline_loop,self.timeline_snap=timeline_settings["loop"],timeline_settings["snap"]
                self.stack_positions,self.fired_by={},None
                self.effects.reserve(max((item["id"] for layers in cue_effects.values() for item in layers),default=0))
                self.cue_baseline={n:dict(v) for n,v in patch.levels.items()}
                self.manual_overrides={}
                self.pending_effects=self.follow_at=None
                self.adopt_quick_effect()
                if was_simulation_only or patch.simulation_only:
                    self.auto_mode.set("Manual")
                    self.pattern.set("Static")
                    self.energy.set(0)
                self.cue_names=cue_names
                self.integration_routes=routes
                self.clear_integration_events()
                self.active_cue=None
                self.faders.clear()
                self.flashes.clear()
                self.group_masters.clear()
                self.sync_faders()
                self.group_selection=None
                self.programmer_selected.set(False)
                self.page=0
                self.target.set("All")
                self.refresh_groups()
                self.refresh_table()
                from service_template import load_from_show
                self.service_template=load_from_show(path)
                self.show_name.set(Path(path).stem[:30])
                self.show_status.configure(text=path+" | Preview blackout enabled")
                self.autosave_project=None if recovery or Path(path).parent.name.endswith(".recovery") else Path(path)
                if self.autosave_project is not None:
                    self.retire_unsaved_session("replaced")
                self.autosave_due=0
                self.mark_saved()
                if recovery:
                    self.recovery_status.configure(text="Recovered preview. Save as a new show to resume autosave.")
                return True
            except Exception as exc: messagebox.showerror("Open show",str(exc))
    def go(self,i):
        try: bank=self.bank.get()
        except tk.TclError: return
        self.go_cue((bank,i))
    # Cue stacks: "timeline" (the Timeline sequence) and one per bank. Each keeps its own position
    # (stack_positions), so GO on one stack never moves another; the last cue fired sets the look.
    def resolved_stack(self,stack=None):
        stack=getattr(self,"playback_stack",0) if stack is None else stack
        if stack==0 and self.cue_stack:
            return "timeline"                 # the default GO follows the Timeline when it has cues
        if stack=="timeline" and not self.cue_stack:
            return 0
        return stack
    def stack_of(self,key):
        return key[0]
    def cue_order(self,stack=None):
        """Cues of a stack in playback order (the Timeline sequence, one bank, or every cue)."""
        stack=self.resolved_stack(stack)
        if stack=="timeline":
            return [(b,s) for b,s,_ in self.cue_stack]
        return sorted(key for key in self.cues if not stack or key[0]==stack)
    def cue_stacks(self):
        """{bank: cue count} — each bank of cues is a cue stack in Show Control."""
        counts={}
        for bank,_slot in self.cues:
            counts[bank]=counts.get(bank,0)+1
        return dict(sorted(counts.items()))
    def update_cue(self,key):
        """Re-record a stored cue from the current look, effects and all (keeps its timing)."""
        if key not in self.cues or not self.command_allowed("record"):
            return False
        before=self.programmer_state()
        self._record_cue(*key)
        self.history.record(before,self.programmer_state())
        return True
    def delete_cue(self,key):
        """Delete a stored cue everywhere (executor, effects, timing, name, Timeline) — undoable."""
        if key not in self.cues:
            return False
        def change():
            self.cues.pop(key,None)
            for store in (self.cue_effects,self.cue_timing,self.cue_names,self.faders):
                store.pop(key,None)
            self.pixel_looks["cues"].pop(f"{key[0]}:{key[1]}",None)
            self.patch.dynamic_cues.pop(key,None)
            self.cue_stack=[entry for entry in self.cue_stack if entry[:2]!=key]
            if self.active_cue==key:
                self.active_cue=None
            self.refresh_executor_labels()
            if hasattr(self,"timeline_refresh"):
                self.timeline_refresh()
            return True
        return bool(self.edit_show(change))
    def set_cue_timing(self,key,**timing):
        import cue_playback
        if key not in self.cues:
            raise KeyError(key)
        merged={**{"fade_in":None,"fade_out":None,"delay":0.0,"follow":None},**self.cue_timing.get(key,{}),**timing}
        checked=cue_playback.validate_timing(merged)
        before=self.programmer_state()
        self.cue_timing[key]=checked
        self.history.record(before,self.programmer_state())
        return checked
    def stack_position(self,stack):
        stack=self.resolved_stack(stack)
        if stack==0:
            return self.active_cue
        return self.stack_positions.get(stack)
    def next_cue_key(self,stack=None):
        stack=self.resolved_stack(stack)
        if stack=="timeline":
            index=self.timeline_status()["index"]
            return self.cue_order(stack)[index] if index<len(self.cue_stack) else None
        keys=self.cue_order(stack)
        if not keys:
            return None
        position=self.stack_position(stack)
        index=keys.index(position)+1 if position in keys else 0
        return keys[index%len(keys)]
    def go_next_cue(self,stack=None):
        stack=self.resolved_stack(stack)
        if stack=="timeline":
            self.timeline_go()
            return
        key=self.next_cue_key(stack)
        if key is not None:
            self.go_cue(key,stack=stack or None)
    def go_previous_cue(self,stack=None):
        stack=self.resolved_stack(stack)
        if stack=="timeline":
            index=self.timeline_status()["index"]
            if index>=2:
                self.timeline_jump(index-2)
            return
        keys=self.cue_order(stack)
        position=self.stack_position(stack)
        if position in keys and keys.index(position)>0:
            self.go_cue(keys[keys.index(position)-1],stack=stack or None)
    def stop_playback(self):
        if self.command_allowed("play"):
            self.by_hand("STOP was pressed")
            self.timeline_stop()
            self.dynamic_playback=None
            self.transition=self.hold_started=None
            self.pending_effects=self.follow_at=None
            import pixel_looks
            pixel_looks.stop(self)
            self.flashes.clear()
            self.pattern.set("Static")
            # Stop: running effects fade out (levels stay as they are, like the cue fade).
            for layer in self.effects.layers:
                if layer.state!="stopped":
                    self.effects.stop(layer.id)
    def cue_advance_paused(self):
        """GO is paused while an output fault is unresolved (Figma flow 09): re-arm clears it."""
        return bool(getattr(self,"installation_fault",None))
    def acknowledge_output_fault(self):
        """Operator confirms the stage state; output stays disarmed and blacked out."""
        if not getattr(self,"installation_fault",None):
            return False
        if not messagebox.askyesno("Acknowledge output fault",
                "Confirm the crew has checked the actual stage state. Output stays disarmed and in "
                "blackout; cues will run in the preview until output is re-armed.",parent=self.r):
            return False
        self.set_black(True)
        self.installation_fault=None
        return True
    def outside_signal(self,source,trigger,values=()):
        """Every MIDI and OSC signal: first the ones linked on the Automation page, then the control mappings."""
        released=source=="MIDI" and trigger.startswith("cc:") and values and not values[0]
        if not released and self.music.signal(source,trigger):
            return True
        return self.control_profiles.dispatch(source,trigger,values)
    def by_hand(self,what):
        """Somebody, or a running show, changed the lights: the automatic of music_deck steps back."""
        deck=getattr(self,"music",None)
        if deck is not None:
            deck.touched(what)
    def go_cue(self,key,stack=None,scheduled=False,fade=None,names=None,limits=None):
        """Recall a cue: the one playback path for Show Control, the Live decks, the Timeline,
        follow and remote GO. ``stack`` is the stack that fired it (default: the cue's bank).
        ``scheduled`` marks a cue the running show fires by itself (follow, Timeline, timecode): an
        operator with permission started that playback, so a lock or an idle timeout never stops it.
        ``names``: only these lights (the automatic never touches a protected group); None: all.
        ``limits``: {light: (lowest, highest brightness)} for a scene the automatic takes (scene_part.limited)."""
        if self.cue_advance_paused() or not (scheduled or self.command_allowed("play",notify=False)):
            return
        target=self.cues.get(key)
        if target is None: return
        import cue_playback
        try:
            fade_in,fade_out,delay,_follow=cue_playback.timing_for(self,key)
        except (tk.TclError,ValueError): return
        if fade is not None:                          # the automatic brings its own time (music_deck)
            fade_in,fade_out,delay=fade,fade,0
        self.by_hand("the running show changed the scene" if scheduled else "GO was pressed")
        self.hold_started=None
        self.follow_at=None
        start=time.monotonic()+delay
        if limits:
            import scene_part
            target=scene_part.limited(target,limits,names)
        if names is not None:
            import scene_part
            target=scene_part.only(self,target,names)
        baseline={n:dict(v) for n,v in target.items()}
        target=cue_playback.keep_overrides(self,target)      # hand edits stay until Release
        self.dynamic_playback=None
        if self.patch.simulation_only and key in self.patch.dynamic_cues:
            self.dynamic_playback=(self.patch,key,time.monotonic()+max(fade_in,fade_out))
            if self.patch.dynamic_cues[key]["kind"]=="curve":
                self.pattern.set("Static")
        self.active_cue=key
        self.cues_started+=1
        self.fired_by=stack if stack is not None else self.stack_of(key)
        if self.fired_by!="timeline":
            self.stack_positions[self.fired_by]=key
        self.cue_baseline=baseline
        self.refresh_executor_labels()
        self.transition=(start,fade_in,fade_out,{n:dict(v) for n,v in self.patch.levels.items()},target)
        self.part_transition,self.part_baseline=False,None
        self.pending_effects=(start,key,fade_in,fade_out) if key in self.cue_effects and names is None else None
        if names is None:
            import pixel_looks
            pixel_looks.cue_started(self,key,fade_in,start)     # as the colours of the cue itself
        else:
            scene_part.effects(self,key,names,fade_in,fade_out)
            self.part_baseline=(key,cue_playback.recorded_effects(self))
        self.advance_transition()
    def hold_cue(self):
        self.timeline_hold()
        import pixel_looks
        if (self.transition is None and getattr(self,"dynamic_playback",None) is None
                and self.pending_effects is None and self.follow_at is None and not pixel_looks.fading(self)):
            return
        now=time.monotonic()
        if self.hold_started is None:
            self.hold_started=now
        else:
            offset=now-self.hold_started
            if self.transition is not None:
                start,*transition=self.transition
                self.transition=(start+offset,*transition)
            pixel_looks.held(self,offset)
            if self.pending_effects is not None:
                start,*rest=self.pending_effects
                self.pending_effects=(start+offset,*rest)
            if self.follow_at is not None:
                self.follow_at=(self.follow_at[0]+offset,self.follow_at[1])
            if getattr(self,"dynamic_playback",None) is not None:
                patch,key,start=self.dynamic_playback
                self.dynamic_playback=(patch,key,start+offset)
            self.hold_started=None
    def advance_dynamic(self):
        state=getattr(self,"dynamic_playback",None)
        if state is None or self.transition is not None or self.hold_started is not None:
            return
        patch,key,start=state
        config=patch.dynamic_cues.get(key)
        if (patch is not self.patch or config is None or not patch.simulation_only or self.armed or self.bench_connected):
            self.dynamic_playback=None
            return
        if patch.blackout:
            return
        from dynamic_cues import render_dynamic
        render_dynamic(patch,config,max(0,time.monotonic()-start),self.energy.get(),self.movement_limits)
    def advance_transition(self):
        if self.hold_started is not None: return
        now=time.monotonic()
        pending=self.pending_effects
        if pending is not None and now>=pending[0]:
            import cue_playback
            self.pending_effects=None
            cue_playback.recall_effects(self,pending[1],pending[2],pending[3])
        if (self.follow_at is not None and now>=self.follow_at[0] and self.transition is None
                and self.active_cue==self.follow_at[1]):
            self.follow_at=None
            # Follow: the next cue of the same stack fires by itself; the last cue of a stack
            # does not run into another stack (or loop) on its own.
            bank,slot=self.active_cue
            later=sorted(key for key in self.cues if key[0]==bank and key[1]>slot)
            if later:
                self.go_cue(later[0],stack=bank,scheduled=True)
            return
        if self.transition is None: return
        start,fade_in,fade_out,initial,target=self.transition
        elapsed=now-start
        if elapsed<0:
            return                                            # cue delay: the old look holds
        import gc
        cleaning=gc.isenabled()
        gc.disable()                                          # as in quick_output._tick: thousands of short-lived tables
        try:
            apply_attributes(self.patch,crossfade(initial,target,elapsed,fade_in,fade_out))
        finally:
            if cleaning: gc.enable()
        if elapsed>=max(fade_in,fade_out):
            self.transition=None
            if self.part_transition:                          # only the automatic's own lights: the scene on stage keeps its times
                self.part_transition=False
                self.refresh_table()
                return
            import cue_playback
            follow=cue_playback.timing_for(self,self.active_cue)[3] if self.active_cue in self.cues else None
            if follow is not None and getattr(self,"fired_by",None)!="timeline":   # the Timeline times its own
                self.follow_at=(now+follow,self.active_cue)
            self.refresh_table()
    def release_overrides(self):
        """Release: hand-edited attributes and effect edits fade back to the active cue."""
        import cue_playback
        if not self.command_allowed("play"):
            return 0
        key=self.active_cue
        held=cue_playback.overrides(self)
        effects=cue_playback.effects_overridden(self)
        if self.cue_baseline is None:
            self.manual_overrides={}                 # nothing recalled yet: values simply stay
            return 0
        if not held and not effects:
            return 0
        fade_in,fade_out,_delay,_follow=cue_playback.timing_for(self,key) if key in self.cues else (
            self.fade_seconds.get(),self.fade_out_seconds.get(),0,None)
        before=self.programmer_state()
        current={n:dict(v) for n,v in self.patch.levels.items()}
        target=cue_playback.settled_levels(self)      # a fade still running finishes with it
        for name,keys in held.items():
            for attribute in keys:
                if attribute in self.cue_baseline.get(name,{}):
                    target[name][attribute]=self.cue_baseline[name][attribute]
        self.manual_overrides={}
        self.transition=(time.monotonic(),fade_in,fade_out,current,target)
        self.part_transition=False
        if effects:
            cue_playback.release_effects(self,key,fade_in,fade_out)
        self.history.record(before,self.programmer_state())
        return sum(len(keys) for keys in held.values())+(1 if effects else 0)
    def configure_stage(self):
        from tkinter import simpledialog
        raw=simpledialog.askstring("Stage dimensions","Width, depth, height in metres",initialvalue=",".join(map(str,self.stage_dims)),parent=self.r)
        if raw is None:return
        try:
            dims=dimensions(*raw.split(","))
            if any(m[0]>dims[2] for m in self.mounts.values()):raise ValueError("Existing mounting height exceeds stage height")
            self.stage_dims=dims
        except (ValueError,TypeError) as exc:messagebox.showerror("Stage",str(exc))
    def configure_mount(self,event):
        from tkinter import simpledialog
        self.pick_fixture(event)
        name=self.drag_fixture
        self.drag_fixture=None
        if not name:return
        raw=simpledialog.askstring("Fixture mounting","Height (m), yaw (degrees), type: Floor/Ceiling/Truss/Wall",initialvalue=",".join(map(str,self.mounts.get(name,(0,0,"Floor")))),parent=self.r)
        if raw is None:return
        try:self.mounts[name]=mounting(*raw.split(","),self.stage_dims[2])
        except (ValueError,TypeError) as exc:messagebox.showerror("Mounting",str(exc))
    def large_stage(self,canvas=None):
        """The picture of a large rig on this canvas, when that is what it shows now; else None."""
        canvas=self.stage if canvas is None else canvas
        found=self.large_stages.get(canvas)
        return found if found is not None and self.stage_geometry_key==("large",str(canvas)) else None
    def start_stage_box(self,event):
        """Ctrl-drag (or Command-drag on a Mac) over the stage selects every light in the box."""
        self.drag_fixture=self.stage_orbit_start=None
        self.stage_box_start=event.x,event.y
        return "break"
    def drag_stage_box(self,event):
        if self.stage_box_start is not None:
            self.stage.delete("preview-box")
            self.stage.create_rectangle(*self.stage_box_start,event.x,event.y,outline="#55ebf0",dash=(4,3),tags="preview-box")
        return "break"
    def end_stage_box(self,event):
        start,self.stage_box_start=self.stage_box_start,None
        self.stage.delete("preview-box")
        if start is None: return "break"
        if abs(event.x-start[0])<4 and abs(event.y-start[1])<4:
            return "break"
        large=self.large_stage()
        if large is not None:
            names=large.inside(*start,event.x,event.y)
        else:
            (left,right),(top,bottom)=sorted((start[0],event.x)),sorted((start[1],event.y))
            names=[hit[0] for hit in self.stage_hits if hit and left<=hit[1]<=right and top<=hit[2]<=bottom]
        if names: self.set_selection(names)
        return "break"
    def pick_fixture(self,event):
        self.drag_fixture=None
        large=self.large_stage()
        if large is not None:
            self.drag_fixture=large.pick(event.x,event.y)
            return
        if self.stage_hits:
            name,x,y=min(self.stage_hits,key=lambda p:(p[1]-event.x)**2+(p[2]-event.y)**2)
            if (x-event.x)**2+(y-event.y)**2<=144:self.drag_fixture=name
    def stage_fixture_menu(self,event):
        self.pick_fixture(event)
        name,self.drag_fixture=self.drag_fixture,None
        if name is None:
            return
        menu=self.fixture_menu
        menu.delete(0,'end')
        menu.add_command(label="Calibrate preview movement",command=lambda:self.configure_calibration(name))
        menu.add_command(label="Edit preview optical mapping",command=lambda:self.configure_optics(name))
        try:
            menu.tk_popup(event.x_root,event.y_root)
        finally:
            menu.grab_release()
    def configure_calibration(self,name):
        from tkinter import simpledialog
        current=self.stage_calibrations.get(name,DEFAULT_CALIBRATION)
        raw=simpledialog.askstring("Preview movement calibration", "Pan start, pan end, tilt start, tilt end (degrees)",
                                   initialvalue=",".join(map(str,current)),parent=self.r)
        if raw is not None:
            try:
                self.stage_calibrations[name]=calibration(*raw.split(','))
            except (ValueError,TypeError) as exc:
                messagebox.showerror("Preview movement calibration",str(exc),parent=self.r)
    def configure_optics(self,name):
        from tkinter import simpledialog
        raw=simpledialog.askstring("Preview optical mapping",
                                   'Enter JSON ranges from the fixture manual. Example: {"Shutter": [[0, 7, "closed"]]}',
                                   initialvalue=json.dumps(self.stage_optics.get(name,{})),parent=self.r)
        if raw is not None:
            try:
                self.stage_optics[name]=optical_profile(json.loads(raw),self.patch.fixtures[name].channels)
            except (ValueError,TypeError) as exc:
                messagebox.showerror("Preview optical mapping",str(exc),parent=self.r)
    def install_stage_toolbar(self,toolbar,camera_bar):
        """Figma Visualizer controls: Perspective / Top / Front, Grid, Fit stage and a zoom bar."""
        views=(("3D","Perspective"),("Top","Top"),("Front","Front"))
        buttons={}
        for value,label in views:
            buttons[value]=ttk.Button(toolbar,text=label,style="Compact.TButton",width=0,
                                      command=lambda v=value:self.stage_view.set(v))
            buttons[value].pack(side="left",padx=(0,6))
        fit=ttk.Button(toolbar,text="Fit stage",style="Compact.TButton",width=0,command=self.fit_stage)
        fit.pack(side="right")
        grid=ttk.Button(toolbar,text="Grid",style="Compact.TButton",width=0,
                        command=lambda:self.stage_grid.set(not self.stage_grid.get()))
        grid.pack(side="right",padx=(0,6))
        zoom_out=ttk.Button(camera_bar,text="−",width=3,style="Compact.TButton",command=lambda:self.zoom_stage(1/1.25))
        zoom_out.pack(side="left")
        self.stage_zoom_label=ttk.Label(camera_bar,text="100%",width=6,anchor="center",style="Accent.TLabel")
        self.stage_zoom_label.pack(side="left",padx=2)
        zoom_in=ttk.Button(camera_bar,text="+",width=3,style="Compact.TButton",command=lambda:self.zoom_stage(1.25))
        zoom_in.pack(side="left")
        # Figma 88:1186: the Visualizer's stage design (plan, stage size, placement, targets)
        design=ttk.Button(toolbar,text="Stage design…",style="Compact.TButton",width=0,
                          command=lambda:self.select_workspace("Stage Design","Visualizer"))
        design.pack(side="right")
        room=ttk.Button(toolbar,text="3D room",style="Compact.TButton",width=0,command=self.open_room)
        room.pack(side="right",padx=(0,6))
        self.stage_words=ttk.Label(camera_bar,style="Accent.TLabel")     # what the picture of a large rig shows (Visualizer only)
        caption=ttk.Label(camera_bar,style="Muted.TLabel")
        caption.pack(side="left",padx=8)
        # The Visualizer page (Figma 86:2165) puts these in one row: visualizer_panels.arrange_toolbar
        self.stage_toolbar_parts={"toolbar":toolbar,"grid":grid,"fit":fit,"zoom_out":zoom_out,
                                  "zoom_in":zoom_in,"zoom_label":self.stage_zoom_label,"design":design,"room":room}
        # a narrow stage pane (Programmer at 1366 px) keeps every control with shorter captions
        fluid_text.short_texts(toolbar,{fit:"Fit",design:"Design…"},{buttons["3D"]:"3D"},{room:"Room"})
        captions={"3D":"Perspective camera · drag to orbit · Shift-drag to pan · scroll to zoom",
                  "Top":"Top plan · drag fixtures to position · Shift-drag to pan",
                  "Front":"Front elevation · height from fixture mounting"}
        # A narrow stage pane (Programmer at 1536 px) gets the short caption instead of a clipped one.
        brief={"3D":"Drag to orbit · scroll to zoom","Top":"Drag fixtures to position","Front":"Front elevation"}
        def fit_caption(*_):
            view=self.stage_view.get()
            try:
                others=sum(w.winfo_reqwidth()+8 for w in camera_bar.pack_slaves() if w is not caption)
                room=camera_bar.winfo_width()-others-16
            except tk.TclError:
                return
            large=bool(self.stage_words.winfo_manager())
            caption.configure(text="Drag to orbit · Shift-drag to pan · Ctrl-drag selects a box" if large and view=="3D" else captions.get(view,""))
            if camera_bar.winfo_width()>1 and caption.winfo_reqwidth()>room:
                caption.configure(text=brief.get(view,""))
                if caption.winfo_reqwidth()>room:
                    caption.configure(text="")
        camera_bar.bind("<Configure>",fit_caption,add="+")
        self.stage_words.bind("<Configure>",fit_caption,add="+")
        self.fit_stage_caption=fit_caption
        def refresh(*_):
            view=self.stage_view.get()
            for value,button in buttons.items():
                button.configure(style="Active.Compact.TButton" if value==view else "Compact.TButton")
            grid.configure(style="Active.Compact.TButton" if self.stage_grid.get() else "Compact.TButton")
            fit_caption()
        self.stage_view.trace_add("write",refresh)
        self.stage_grid.trace_add("write",refresh)
        refresh()
    def open_room(self):
        from room3d import open_room
        return open_room(self)
    def update_zoom_label(self):
        label=getattr(self,"stage_zoom_label",None)
        if label is not None:
            label.configure(text=f"{round(self.stage_zoom*100)}%")
    def press_stage(self,event):
        self.pick_fixture(event)
        if self.drag_fixture is not None:
            self.inspected_fixture=self.drag_fixture
        self.stage_orbit_start=None
        if self.drag_fixture is None and self.stage_view.get()=="3D":
            self.stage_orbit_start=(event.x,event.y,self.stage_orbit)
    def release_stage(self,_event=None):
        self.drag_fixture=None
        self.stage_orbit_start=None
    def wheel_stage(self,event):
        up=getattr(event,"num",None)==4 or getattr(event,"delta",0)>0
        self.zoom_stage(1.1 if up else 1/1.1)
    def move_fixture(self,event):
        if self.stage_orbit_start is not None and self.stage_view.get()=="3D":
            x,y,(yaw,pitch)=self.stage_orbit_start
            self.stage_orbit=stage3d.clamp_orbit(yaw+(event.x-x)*.4,pitch+(event.y-y)*.3)
            return
        if self.drag_fixture and self.stage_view.get()=='Top':
            w,h=max(100,self.stage.winfo_width()),max(100,self.stage.winfo_height())
            width,depth,_=self.stage_dims
            left,top,scale=viewport(self.stage_dims,'Top',w,h,self.stage_zoom,self.stage_offset)
            x,y=(event.x-left)/(width*scale),(event.y-top)/(depth*scale)
            if self.stage_snap.get():
                x,y=round(x*8)/8,round(y*8)/8
            self.positions[self.drag_fixture]=(max(0,min(1,x)),max(0,min(1,y)))
    def zoom_stage(self,factor):
        self.stage_zoom=max(.5,min(4,self.stage_zoom*factor))
        self.update_zoom_label()
    def fit_stage(self):
        self.stage_zoom=1.0
        self.stage_offset=(0,0)
        self.stage_pan_start=None
        self.stage_orbit=stage3d.DEFAULT_ORBIT
        self.stage_orbit_start=None
        self.update_zoom_label()
    def start_stage_pan(self,event):
        self.drag_fixture=None
        self.stage_pan_start=event.x,event.y
    def pan_stage(self,event):
        if self.stage_pan_start is not None:
            old_x,old_y=self.stage_pan_start
            x,y=self.stage_offset
            self.stage_offset=x+event.x-old_x,y+event.y-old_y
            self.stage_pan_start=event.x,event.y
    def preview_tick(self):
        started=time.perf_counter()
        self.process_preview_commands()
        dashboard=getattr(self,"reference_dashboard",None)
        dashboard_visible=dashboard is not None and dashboard.winfo_ismapped()
        # winfo_viewable checks every ancestor. A canvas on a hidden notebook page can still
        # report winfo_ismapped, which sent every frame to the hidden Dashboard preview and
        # left the Visualizer blank until the operator switched tabs. The Live deck's preview and
        # the Dashboard's draw when shown; otherwise the Visualizer's stage.
        target = next((canvas for canvas in (getattr(self, "deck_stage", None), getattr(self, "programming_stage", None), getattr(self, "dashboard_stage", None))
                       if canvas is not None and canvas.winfo_viewable()), self.stage)
        window_shown = self.window_shown()
        visible=window_shown and not dashboard_visible and target.winfo_viewable()
        cap=self.preview_fps_cap()
        drew=False
        large=self.large_stage(target)
        wait=large.wait_for_values() if large is not None and visible and started>=self.next_stage_frame else 0
        if wait:                                 # DMX first: the picture is drawn just after the next values, not before
            self.r.after(wait,self.preview_tick)
            return
        if visible and started>=self.next_stage_frame:
            drew=bool(self.render_stage(target))
            if drew:
                self.stage_frames.append(started)
                self.stage_idle_frames=0
            else:
                self.stage_idle_frames+=1
            self.next_stage_frame=started+1/cap-.002
            large=self.large_stage(target)
            if large is not None and drew:
                self.next_stage_frame=max(self.next_stage_frame,time.perf_counter()+large.pause())
        if started>=self.next_readout:
            if not dashboard_visible and self.attribute_panel.winfo_ismapped():
                self.refresh_programmer_widgets()
            if not dashboard_visible and self.output_monitor.winfo_ismapped():
                self.output_monitor.refresh()
            self.next_readout=started+.25
        engine_busy=bool(self.transition or getattr(self,"dynamic_playback",None))
        period=self.preview_period(visible,dashboard_visible,engine_busy,cap)
        now=time.perf_counter()
        delay=max(1,round(period-1000*(now-started)))
        if visible and self.stage_idle_frames<3 and self.next_stage_frame>now:
            # The next picture is due between two ticks: come back then, not a whole tick later. That cost a large rig every second picture.
            delay=min(delay,max(1,math.ceil(1000*(self.next_stage_frame-now))))
        self.r.after(delay,self.preview_tick)
    ADAPTIVE_FPS=15
    IDLE_CHECK_MS=200
    def preview_fps_cap(self):
        """Frame cap: a fixed rate from Settings, or 15 for Adaptive (the default)."""
        try:
            return max(1,min(60,int(self.stage_fps.get())))
        except (ValueError,tk.TclError):
            return self.ADAPTIVE_FPS
    def window_shown(self):
        try:
            return self.r.state()!="iconic" and self.r.winfo_viewable()
        except tk.TclError:
            return False
    def preview_period(self,visible,dashboard_visible,engine_busy,cap):
        """Milliseconds until the next tick.

        The tick also advances fades and timeline cues, which reach real output, so the
        engine keeps its cadence (40 ms during fades, 100 ms otherwise) whatever is drawn.
        Drawing is what adapts: full rate while the picture changes, a slow check when it
        is still, and nothing while the window is minimised or the stage is hidden.
        """
        engine=40 if engine_busy else 100
        if dashboard_visible:
            return 33
        if not visible:
            return engine
        if self.stage_fps.get()!="Adaptive":
            return min(engine,1000/cap)
        if self.stage_idle_frames>=3:
            return min(engine*2 if not engine_busy else engine,self.IDLE_CHECK_MS)
        return min(engine,1000/cap)
    def process_preview_commands(self):
        self.advance_timeline()
        self.advance_transition()
        self.advance_dynamic()
        for action,args in self.commands.drain():
            if self.outside_first(action,args):
                continue
            if action=="slide":
                self.music.told(args["song"],args["part"])
                continue
            if action=="part":
                # Another program says which part of the service begins. It touches no light: the rules of the automatic decide, and with it off nothing happens.
                self.music.part(args["number"])
                self.commands.log("Output",action,"Told to the order of service")
                continue
            self.run_command(action,args)
    def outside_first(self,action,args):
        """An event of ATEM, WING or Pulse Studio (/pulse/<source>/...) starts no cue by a link from an old show: the page that showed such links is gone
        since 5 December 2026, so nobody could see or delete one. The same address works with "Learn", where every link stands in a list."""
        if action!="vendor":
            return False
        self.commands.log("Output",action,"Not used. Link this address with Learn")
        return True
    def run_command(self,action,args,at_console=False):
        """The one way in for commands. While real output is on, another program may black out; more only after a person allowed it for this session
        (sync_desk). ``at_console``: a linked key, pressed by the person who sits here. True when it was done."""
        from integration_core import PLAYING
        if action=="part":                            # touches no light: the rules of the automatic decide
            self.music.part(args["number"])
            return True
        if getattr(self,"installation_active",False):
            if action=="blackout":
                self.set_black(True)
                return True
            if action not in PLAYING or not (at_console or self.sync_desk.outside_live):
                self.commands.log("Output",action,"Blocked: Output is on")
                self.sync_desk.blocked+=1
                return False
        if self.bench_connected or self.armed:
            self.commands.log("Output",action,"Blocked by physical-output interlock")
            return False
        if action!="blackout" and not self.command_allowed("play",notify=False):
            self.commands.log("Output",action,"Blocked by local operator policy")
            return False
        self.commands.log("Output",action,"Done, Output is on" if getattr(self,"installation_active",False) else "Dispatched to preview engine")
        if action=='blackout': self.set_black(True)
        elif action=='transport': self.sync_desk.transport(args['name'])
        elif action=='look': self.sync_desk.look(args['name'])
        elif action=='master': self.master.set(args['value'])
        elif action=='tempo': self.sync.osc(args['value'])
        elif action=='bank': self.bank.set(args['value'])
        elif action=='fader':
            self.faders[args['bank'],args['slot']]=args['value']
            try: current=self.bank.get()
            except tk.TclError: return True
            if current==args['bank']:
                self.live_vars[args['slot']].set(args['value'])
        elif action=='stack':
            self.timeline_play()
        elif action=='group' and args['name'] in self.groups.cget("values"):
            self.fixture_pool.group(args['name'])
        elif action=='palette' and args['category'] in ("Color","Position"):
            values=self.palettes.get(args['category'],{}).get(args['name'])
            if values is not None:
                before=self.programmer_state()
                import cue_playback
                cue_playback.edit_begins(self)
                apply_attributes(self.patch,values,self.programmer_targets())
                cue_playback.hold_in_fade(self,self.programmer_targets(),{key for row in values.values() for key in row})
                self.history.record(before,self.programmer_state())
                self.refresh_table()
        elif action=='effect' and args['name'] in MOVEMENT_PATTERNS:
            self.pattern.set(args['name'])
        elif action=='automation' and args['name'] in ("Manual","Auto","Hybrid"):
            self.auto_mode.set(args['name'])
        elif action=='cue': self.bank.set(args['bank']); self.go(args['slot'])
        elif action=='group_master' and args['name'] in self.groups.cget("values"):
            self.group_masters[args['name']]=args['value']
        elif action=='effect_depth':
            self.effect_depth.set(round(args['value']*127/100))
        elif action=='attribute' and args['attribute'] in self.patch.levels.get(args['fixture'],{}):
            import cue_playback
            cue_playback.edit_begins(self)
            self.patch.set_level([args['fixture']],args['attribute'],args['value'])
            cue_playback.hold_in_fade(self,[args['fixture']],[args['attribute']])
            self.refresh_table()
        elif action=='intensity' and args['fixture'] in self.patch.fixtures:
            import cue_playback
            cue_playback.edit_begins(self)
            self.patch.set_level([args['fixture']],"Dimmer",args['value'])
            cue_playback.hold_in_fade(self,[args['fixture']],["Dimmer"])
            self.refresh_table()
        return True
    def sync_tick(self):
        """20 times a second: what other programs are told, and MIDI ports that come and go."""
        try:
            self.sync_desk.tick()
        except (ValueError,KeyError,AttributeError,TypeError,OSError,RuntimeError,tk.TclError) as exc:
            self.commands.log("Output","signals",f"Not sent: {type(exc).__name__}")
        try:
            self.r.after(50,self.sync_tick)
        except tk.TclError:
            pass
    def clear_integration_events(self):
        list(self.commands.drain(limit=256))
    def external_preview_active(self):
        return (self.osc_input.socket is not None or self.preview_remote.server is not None
                or self.midi_input.port is not None)
    def arm(self):
        if getattr(self,"installation_active",False) or getattr(self,"commissioning_active",False):
            return
        if self.bench_connected or self.external_preview_active():
            messagebox.showerror("Output","Stop the USB bench and external preview integrations before arming.",parent=self.r)
            return
        self.clear_integration_events()
        super().arm()
    def map_integration(self,source,event,bank,slot):
        key,target=validate_route(source,event,bank,slot)
        if target not in self.cues:
            raise ValueError("Store the target executor cue first")
        if key not in self.integration_routes and len(self.integration_routes)>=1024:
            raise ValueError("Integration mapping limit reached")
        self.integration_routes[key]=target
    def render_stage(self, canvas=None):
        c = self.stage if canvas is None else canvas
        if c is not getattr(self, "last_stage_canvas", None):
            self.stage_geometry_key = self.stage_render_key = None
            self.last_stage_canvas = c
        w=max(100,c.winfo_width()); h=max(100,c.winfo_height())
        dashboard = c is getattr(self, "dashboard_stage", None)
        override = self.stage_canvas_override.get(c)
        grid=self.stage_grid.get()
        if override is not None and override[0]=="Plot":         # the flat map of the Nocturne pages
            return self.stage_plots[c].draw(w,h)
        if override is not None:
            view,camera,hidden,room,beams=override
        elif dashboard:
            view,camera,hidden,room,beams="3D",(stage3d.DEFAULT_ORBIT,1.0,(0,0)),frozenset(),True,True
        else:
            view=self.stage_view.get()
            camera=(self.stage_orbit,self.stage_zoom,self.stage_offset)
            hidden=frozenset(self.stage_hidden_groups)
            room,beams=self.stage_show_room.get(),self.stage_show_beams.get()
        gpu=self.gpu_renderer() if view=="3D" else None
        count=len(self.patch.fixtures)
        if view=="3D" and large_stage.wanted(self,count):
            if gpu is not None and gpu.software: gpu=None      # drawn by the processor it would hold up the DMX output: the plain picture
            large=self.large_stages.get(c)
            if large is None:
                large=self.large_stages[c]=large_stage.LargeStage(self)
            drew=large.draw(c,gpu,w,h,camera,room,beams,hidden)
            monitor=f"{count} fixtures | {len(large.universes)} universes"
            if self.monitor.cget("text")!=monitor:
                self.monitor.configure(text=monitor)
            return drew
        try: page=max(0,self.stage_page.get()-1)
        except tk.TclError: page=0
        total, fixtures=self.patch.search(page=page,size=64)
        if hidden:
            fixtures=[f for f in fixtures if f.group not in hidden]
        from stage_renderer import physical_stage_values
        physical = physical_stage_values(self, fixtures)
        pattern=self.pattern.get() if physical is None else "Static"
        master=self.master.get()
        strobe=self.animate_strobe.get()
        look=None if self.director_override.get() or self.auto_mode.get()=="Manual" else self.director_look
        mixed=mix_levels(self.patch,self.cues,self.faders,self.flashes,self.group_masters,master,fixtures=fixtures)
        universes=len({fixture.universe for fixture in self.patch.fixtures.values()})
        animated=not self.patch.blackout and (strobe or (physical is None and (
            pattern!="Static" or self.preview_effect_name or self.effects.animating
            or getattr(self,"pixel_layer",None) is not None or
            any(self.patch.levels[f.name].get("GoboRotation") for f in fixtures))))
        key=None
        if not animated:
            fixture_key=tuple((f.name,f.group,tuple(self.patch.levels[f.name].items()),mixed[f.name],
                               self.positions.get(f.name),self.mounts.get(f.name),
                               self.stage_calibrations.get(f.name),self.stage_optics.get(f.name),
                               master_of(self.group_masters,f.group)) for f in fixtures)
            key=(w,h,view,gpu is not None,self.stage_screen_image,grid,self.stage_dims,camera,hidden,room,beams,self.inspected_fixture,total,universes,
                 self.patch.blackout,master,look,self.director.mode,self.director_group.get(),fixture_key,physical)
            if key==self.stage_render_key and not (gpu is not None and self.gpu_needs_settle(c)):
                return
        self.stage_render_key=key
        placements=tuple((f.name,f.group,self.positions.get(f.name),self.mounts.get(f.name))
                         for f in fixtures)
        geometry=(w,h,view,gpu is not None,grid,self.stage_dims,camera,room,placements)
        if geometry!=self.stage_geometry_key:
            if view=="3D":
                self.rebuild_stage_3d(w,h,grid,placements,c,camera,room,gpu=gpu is not None)
            else:
                self.rebuild_stage_geometry(w,h,view,grid,placements,c,camera,room)
            self.stage_geometry_key=geometry
            self.beam_pools.pop(c,None)
        elif view!="3D":
            c.delete("preview-beam")
        pool=None
        scene=([],[],[],[]) if gpu is not None else None
        if view=="3D" and gpu is None:
            pool=self.beam_pools.get(c)
            if pool is None:
                pool=self.beam_pools[c]=stage3d.BeamPool(c)
            pool.begin()
        elapsed=time.monotonic()-self.effect_start
        from lighting_state import resolve_app
        # The same resolved state Installation Output encodes; armed views decode the sent frames.
        resolved=resolve_app(self,mixed,elapsed,names=[f.name for f in fixtures]) if physical is None else {}
        motion=None
        for i,f in enumerate(fixtures):
            yaw=self.mounts.get(f.name,(0,0,"Floor"))[1]
            _,x,y=self.stage_hits[i]
            if physical is None:
                values,level,_=resolved[f.name]
                if look is not None and self.director_group.get() in ("All preview groups",f.group):
                    scale=master*master_of(self.group_masters,f.group)/10000
                    values,level=preview_overlay(values,level,look,self.director.mode,scale=scale)
                    if self.patch.blackout:
                        level=0
            else:
                values=physical.get(f.name, {})
                level=0 if self.patch.blackout else values.get("Dimmer", 0)
            optics=self.stage_optics.get(f.name)
            limits=self.stage_calibrations.get(f.name,DEFAULT_CALIBRATION)
            state=beam_state(values,level,motion[i] if motion else None,
                             view=view,yaw=yaw,limits=limits,optics=optics)
            if scene is not None:
                self.collect_gpu_fixture(scene,f,i,values,motion[i] if motion else None,yaw,limits,state,
                                         elapsed,strobe,beams)
            elif not beams:
                pass
            elif view=="3D":
                self.draw_beam_3d(c,f,i,values,motion[i] if motion else None,yaw,limits,state,elapsed,strobe,pool)
            else:
                draw_effects(c,x,y,min(w,h)*camera[1],state,values,elapsed,strobe,optics=optics)
            marker,color,lit=self.stage_markers[f.name]
            if scene is None:
                # The lens shows the light it gives (its group's colour when the fixture has no colour of its own).
                rgb=tuple(state[4])
                lens=("#263648" if not level else color if not any(rgb) else beam_color(rgb,max(.45,state[3])))
                if lens!=lit:
                    c.itemconfigure(marker,fill=lens)
                    self.stage_markers[f.name]=(marker,color,lens)
        if pool is not None:
            pool.end()
        if scene is not None:
            self.present_gpu(c,gpu,w,h,camera,room,scene)
        c.delete("preview-selection")
        if c is self.stage and self.inspected_fixture:
            hit=next((hit for hit in self.stage_hits if hit and hit[0]==self.inspected_fixture),None)
            if hit:
                _,x,y=hit
                c.create_oval(x-12,y-12,x+12,y+12,outline="#55ebf0",width=2,tags="preview-selection")
        c.tag_raise("preview-marker")
        monitor=f"{total} fixtures | {universes} universes"
        if self.monitor.cget("text")!=monitor:
            self.monitor.configure(text=monitor)
        return True

    def rebuild_stage_geometry(self,w,h,view,grid,placements,c,camera=None,room=True):
        c.delete("preview-beam","preview-layout","preview-marker","preview-gpu")
        width,depth,height=self.stage_dims
        vertical=depth if view=="Top" else height
        zoom,offset=(camera[1],camera[2]) if camera else (self.stage_zoom,self.stage_offset)
        x0,y0,scale=viewport(self.stage_dims,view,w,h,zoom,offset)
        x1,y1=x0+width*scale,y0+vertical*scale
        layout="preview-layout"
        c.create_rectangle(x0,y0,x1,y1,outline="#405369",tags=layout)
        if grid:
            for i in range(1,8):
                x,y=x0+i*width*scale/8,y0+i*vertical*scale/8
                c.create_line(x,y0,x,y1,fill="#263648",tags=layout)
                c.create_line(x0,y,x1,y,fill="#263648",tags=layout)
        compact=w<320
        if view=="Top" and room:
            c.create_rectangle(x0+(x1-x0)*.19,y0+(y1-y0)*.26,x1-(x1-x0)*.19,y1-(y1-y0)*.26,
                               fill="#243244",outline="",tags=layout)
            if not compact:
                c.create_text((x0+x1)/2,(y0+y1)/2,text="PERFORMANCE AREA",fill="#8ba5bc",
                              font=("Segoe UI",8,"bold"),tags=layout)
        if w>=320*self.design.scale:
            c.create_text(w/2,20,text=f"{view.upper()} / {width:g} × {vertical:g} m",
                          fill="#a9bed5",tags=layout)
        self.stage_hits=[]
        self.stage_markers={}
        labels,pending=[],[]
        rows=max(1,(len(placements)+7)//8)
        colors=GROUP_COLORS
        for index,(name,group,position,mount) in enumerate(placements):
            px,py=position or ((index%8+.5)/8,.12+.76*(index//8)/max(1,rows-1))
            elevation=mount[0] if mount else 0
            x=x0+px*width*scale
            y=y0+(py*depth if view=="Top" else height-elevation)*scale
            color=colors[sum(group.encode())%len(colors)]
            r=2.5 if compact else 7
            marker=c.create_oval(x-r,y-r,x+r,y+r,fill="#263648",outline=color,tags="preview-marker")
            labels.append((x-r,y-r,x+r,y+r))
            if not compact:
                pending.append((x+9,y,stage3d.short_label(name)))
            self.stage_hits.append((name,x,y))
            self.stage_markers[name]=(marker,color,None)
        for x,y,text in pending:            # labels last, clear of every marker and of each other
            stage3d.place_label(c,labels,x,y,text)

    def rebuild_stage_3d(self,w,h,grid,placements,c,camera,room=True,gpu=False):
        """Perspective scene: room, back screen, floor grid, fixtures at mounting height.

        With ``gpu`` the room, rig and beams come from the GPU image underneath; only
        clickable outline markers, labels and the title are drawn here.
        """
        orbit,zoom,offset=camera
        c.delete("preview-beam","preview-layout","preview-marker","preview-gpu")
        vector_room=room and not gpu
        cam=stage3d.Camera(self.stage_dims,w,h,orbit,zoom,offset)
        self.stage_camera=cam
        W,D,H=self.stage_dims
        layout="preview-layout"
        def poly(corners,**style):
            points=stage3d.flat_polygon(cam,corners)
            if points:
                c.create_polygon(*points,tags=layout,**style)
        def line(a,b,**style):
            pa,pb=cam.project(a),cam.project(b)
            if pa and pb:
                c.create_line(pa[0],pa[1],pb[0],pb[1],tags=layout,**style)
        if gpu:
            image=self.gpu_images.get(c)
            if image is None:
                image=self.gpu_images[c]=(tk.PhotoImage(master=c),tk.PhotoImage(master=c))
            c.create_image(0,0,anchor="nw",image=image[0],tags="preview-gpu")
        if vector_room and cam.eye[1]<D:
            poly([(0,D,0),(W,D,0),(W,D,H),(0,D,H)],fill="#0b1622",outline="#22344a")
            poly([(W*.32,D,H*.34),(W*.68,D,H*.34),(W*.68,D,H*.82),(W*.32,D,H*.82)],
                 fill="#12304f",outline="#3d6796")
        for x in (0,W) if vector_room else ():
            line((x,0,0),(x,D,0),fill="#22344a")
            line((x,D,0),(x,D,H),fill="#22344a")
            line((x,D,H),(x,D*.55,H),fill="#1a2838",dash=(3,4))
        if cam.eye[2]>0 and not gpu:
            poly([(0,0,-.35),(W,0,-.35),(W,0,0),(0,0,0)],fill="#1d2d3f",outline="#405369")
            poly([(0,0,0),(W,0,0),(W,D,0),(0,D,0)],fill="#13202e",outline="#4d647b")
            if room:
                poly([(W*.19,D*.26,0),(W*.81,D*.26,0),(W*.81,D*.74,0),(W*.19,D*.74,0)],
                     fill="#1b2a3b",outline="#2c4058")
            if grid:
                for i in range(1,8):
                    line((W*i/8,0,0),(W*i/8,D,0),fill="#1d2d3f")
                    line((0,D*i/8,0),(W,D*i/8,0),fill="#1d2d3f")
        compact=w<320
        if w>=320*self.design.scale:          # large text in a small pane: the size would lie over the lights
            c.create_text(w-10,8,anchor="ne",text=f"{W:g} × {D:g} × {H:g} m",fill="#8ba5bc",
                          font=("Segoe UI",8),tags=layout)
        self.stage_hits=[None]*len(placements)
        self.stage_world=[None]*len(placements)
        self.stage_markers={}
        rows=max(1,(len(placements)+7)//8)
        projected=[]
        if not compact and vector_room:
            spots=[(*(position or ((i%8+.5)/8,.12+.76*(i//8)/max(1,rows-1))),mount)
                   for i,(_n,_g,position,mount) in enumerate(placements)]
            for start,end in stage_glyphs.trusses(spots,self.stage_dims):
                top,bottom,web=stage_glyphs.lattice(start,end)
                points=[cam.project(point) for point in web]
                if all(points):
                    c.create_line(*[v for point in points for v in point[:2]],fill="#3c5166",tags=layout)
                for a,b in (top,bottom):
                    line(a,b,fill="#6b839b",width=2)
        for index,(name,group,position,mount) in enumerate(placements):
            px,py=position or ((index%8+.5)/8,.12+.76*(index//8)/max(1,rows-1))
            elevation=mount[0] if mount else 0
            self.stage_world[index]=(px,py,elevation)
            point=cam.project(stage3d.world_point(px,py,elevation,self.stage_dims))
            projected.append((point[2] if point else -1,index,name,group,point))
        labels,pending=[],[]
        for depth,index,name,group,point in sorted(projected,reverse=True):
            color=GROUP_COLORS[sum(group.encode())%len(GROUP_COLORS)]
            if point is None:
                marker=c.create_oval(-20,-20,-10,-10,tags="preview-marker")
                self.stage_hits[index]=(name,-10000,-10000)
                self.stage_markers[name]=(marker,color,None)
                continue
            x,y,_=point
            px,py,elevation=self.stage_world[index]
            if elevation>.05 and not gpu:
                line(stage3d.world_point(px,py,elevation,self.stage_dims),
                     stage3d.world_point(px,py,0,self.stage_dims),fill="#22344a",dash=(2,3))
            radius=2 if compact else max(4.5,min(12,cam.scale_at(depth)*.15))
            if not compact and not gpu:
                stage_glyphs.moving_head(c,x,y,radius,hanging=stage_glyphs.hangs(placements[index][3],H),
                                         body="#5b7188",tags="preview-marker")
            marker=c.create_oval(x-radius,y-radius,x+radius,y+radius,fill="" if gpu else "#263648",
                                 outline=color,width=1 if compact else 1.5,tags="preview-marker")
            labels.append((x-radius,y-radius,x+radius,y+radius))
            if not compact:
                pending.append((x+radius*1.6+3,y+(radius if stage_glyphs.hangs(placements[index][3],H) else 0),stage3d.short_label(name)))
            self.stage_hits[index]=(name,x,y)
            self.stage_markers[name]=(marker,color,None)
        for x,y,text in pending:            # labels last, clear of every marker and of each other
            stage3d.place_label(c,labels,x,y,text)

    def gpu_renderer(self):
        """The GPU renderer to use, or None for the vector renderer.

        Auto uses the GPU only on real graphics hardware: software OpenGL (virtual
        machines, remote desktops) would cost more CPU than the vector view.
        """
        mode=self.stage_renderer.get()
        if mode=="Vector":
            return None
        if mode=="Auto" and not gpu_stage.probe_ready():
            return None  # keep the vector view until the background check finishes
        gpu=gpu_stage.shared(require_hardware=mode=="Auto")
        if gpu is None or (mode=="Auto" and gpu.software):
            return None
        return gpu
    def gpu_status(self):
        mode=self.stage_renderer.get()
        if mode=="Vector":
            return "Vector renderer: outlines only, lowest CPU."
        if mode=="Auto":
            if not gpu_stage.probe_ready():             # it may take seconds: never in the window's own thread, which feeds the output
                gpu_stage.probe_async()
                return CHECKING_CARD
            facts=gpu_stage.probe()
            if "error" in facts:
                return f"Vector renderer: OpenGL unavailable ({facts['error']})."
            if facts.get("software"):
                return (f"Vector renderer: only software OpenGL found ({facts['renderer']}). "
                        "Choose GPU to force real 3D (uses more CPU).")
            if self.live_output.running and not gpu_stage.opened():      # opening the card holds everything up for 30 ms: not for a line of text
                return f"Real 3D on {facts['renderer']}."
        gpu=gpu_stage.shared(require_hardware=mode=="Auto")
        if gpu is None:
            return f"Vector renderer: {gpu_stage.failure()}."
        return f"Real 3D on {gpu.renderer}."
    def open_graphics(self):
        """Just before output starts: open the graphics card now, if it will be used, so that this does not happen between two frames.
        Output started within a second of opening the program waits for the check of the card, at most 1.5 s; nothing is sent yet.
        A computer that needs longer opens the card at the first 3D picture."""
        mode=self.stage_renderer.get()
        if mode=="GPU" or mode=="Auto" and gpu_stage.wait_for_probe(1.5):
            gpu_stage.shared(require_hardware=mode=="Auto")
    def gpu_needs_settle(self,c):
        """After motion stops, draw one full-resolution frame over the half-resolution ones."""
        frame=self.gpu_frames.get(c)
        return bool(frame and frame[1] and time.monotonic()-frame[0]>.15)
    def collect_gpu_fixture(self,scene,fixture,index,values,motion,yaw,limits,state,elapsed,strobe,beams_on):
        from stage_renderer import trace_stage
        rig,lights,beams,heads=scene
        fx,fy,elevation=self.stage_world[index]
        W,D,_=self.stage_dims
        origin=(fx*W,fy*D,elevation)
        rig.append(origin)
        heading,pitch=aim_angles(values,motion,yaw,limits)
        pitch=stage3d.aim_without_tilt("Tilt" in fixture.channels,pitch)
        direction=(math.sin(heading)*math.cos(pitch),math.cos(heading)*math.cos(pitch),math.sin(pitch))
        _,_,width,brightness,rgb,softness=state
        rate=min(2,max(0,values.get("Strobe",0))/255*2)
        lit=brightness>0 and any(rgb) and not (rate and strobe and (elapsed*rate)%1>=.5)
        heads.append((origin,direction,tuple(c*brightness for c in rgb) if lit else (0.02,0.02,0.025)))
        if not lit:
            return
        *_,travel=trace_stage(fx,fy,elevation,heading,pitch,self.stage_dims)
        if travel<=.05:
            return
        radius=.05+travel*width*.6
        spread=math.atan(radius/travel)
        color=tuple(c*brightness for c in rgb)
        lights.append((origin,direction,color,math.cos(spread*(1.15+softness*.4)),math.cos(spread*.55)))
        if beams_on:
            beams.append((origin,direction,travel,radius,tuple(c*.9 for c in color)))
    def sync_screen_image(self,gpu):
        """Upload the show's LED screen artwork once; missing or unreadable files show the default."""
        path=self.stage_screen_image
        if gpu.screen_source==path:
            return
        data=None
        if path:
            try:
                from PIL import Image
                with Image.open(path,formats=("PNG","JPEG")) as photo:
                    if max(photo.size)>8192:
                        raise ValueError("image too large")
                    photo=photo.convert("RGB")
                    photo.thumbnail((1280,720))
                    data=(photo.tobytes(),photo.size)
            except Exception:
                data=None
        gpu.set_screen_image(data[0] if data else None,data[1] if data else None,path)
    def present_gpu(self,c,gpu,w,h,camera,room,scene):
        """Render the GPU frame for this canvas: half size while moving, full size when still."""
        rig,lights,beams,heads=scene
        now=time.monotonic()
        last=self.gpu_frames.get(c)
        moving=last is not None and now-last[0]<.3 and not self.gpu_needs_settle(c)
        scale=2 if moving and w>=320 else 1
        orbit,zoom,offset=camera
        self.sync_screen_image(gpu)
        cam=stage3d.Camera(self.stage_dims,w//scale,h//scale,orbit,zoom,(offset[0]/scale,offset[1]/scale))
        try:
            frame=gpu.render(cam,w//scale,h//scale,self.stage_dims,rig,lights,beams,heads,room=room)
        except Exception as exc:
            gpu_stage.disable(f"GPU rendering failed: {exc}")
            self.stage_geometry_key=self.stage_render_key=None
            return
        display,small=self.gpu_images[c]
        if scale==1:
            display.configure(data=frame)
        else:
            small.configure(data=frame)
            display.tk.call(display,"copy",small,"-zoom",scale,scale)
        self.gpu_frames[c]=(now,scale>1)
    def draw_beam_3d(self,c,fixture,index,values,motion,yaw,limits,state,elapsed,strobe,pool=None):
        """Trace the beam from the fixture to the first surface it meets and draw it in perspective."""
        from stage_renderer import trace_stage
        cam=getattr(self,"stage_camera",None)
        _,_,width,brightness,rgb,softness=state
        if cam is None or brightness<=0 or not any(rgb):
            return
        rate=min(2,max(0,values.get("Strobe",0))/255*2)
        if rate and strobe and (elapsed*rate)%1>=.5:
            return
        heading,pitch=aim_angles(values,motion,yaw,limits)
        pitch=stage3d.aim_without_tilt("Tilt" in fixture.channels,pitch)
        fx,fy,elevation=self.stage_world[index]
        ex,ey,ez,floor,travel=trace_stage(fx,fy,elevation,heading,pitch,self.stage_dims)
        start=cam.project(stage3d.world_point(fx,fy,elevation,self.stage_dims))
        end=cam.project(stage3d.world_point(ex,ey,ez,self.stage_dims))
        if start is None or end is None or travel<=.05:
            return
        rgb=tuple(rgb)
        radius_m=.05+travel*width*.6
        if floor:
            W,D,_=self.stage_dims
            spot=[cam.project((ex*W+dx,ey*D+dy,0)) for dx,dy in
                  ((-radius_m,0),(radius_m,0),(0,-radius_m),(0,radius_m))]
            if all(spot):
                xs=[point[0] for point in spot]; ys=[point[1] for point in spot]
                box=(min(xs),min(ys),max(xs),max(ys))
                if pool is not None:
                    pool.oval((index,"pool"),box,beam_color(rgb,brightness*.8))
                else:
                    c.create_oval(*box,fill=beam_color(rgb,brightness*.8),outline="",tags="preview-beam")
        dx,dy=end[0]-start[0],end[1]-start[1]
        length=math.hypot(dx,dy) or 1
        nx,ny=-dy/length,dx/length
        radius=cam.scale_at(end[2])*radius_m
        # Tk has no alpha. Stipple gives see-through beams where Tk supports it (not macOS);
        # elsewhere the dim outer layers keep the stage readable.
        lens=max(1.0,min(5.0,cam.scale_at(start[2])*.07))
        core=tuple(channel+(1-channel)*.35 for channel in rgb)
        for layer,(spread,gain,stipple) in enumerate(((1+softness*.5,.34,"gray25"),(.62,.62,"gray50"),(.24,1.0,""))):
            r=radius*spread; r0=lens*spread
            points=(start[0]+nx*r0,start[1]+ny*r0,end[0]+nx*r,end[1]+ny*r,end[0]-nx*r,end[1]-ny*r,start[0]-nx*r0,start[1]-ny*r0)
            fill=beam_color(core if layer==2 else rgb,brightness*gain)
            if pool is not None:
                pool.polygon((index,layer),points,fill,stipple if BEAM_STIPPLE else "")
            else:
                c.create_polygon(*points,fill=fill,outline="",tags="preview-beam",
                                 stipple=stipple if BEAM_STIPPLE else "")


CHECKING_CARD="Checking the graphics card…"
GROUP_COLORS=("#5de1cb","#ab8afa","#e9ba73","#76a9fa")
BEAM_STIPPLE=__import__("sys").platform!="darwin"



if __name__=="__main__":
    import sys
    if sys.argv[1:]==["--version"]:
        import json as _json
        from build_info import build_info
        print(_json.dumps(build_info()))
        raise SystemExit(0)
    if sys.argv[1:]==["--studio-check"]:
        import studio_worker
        raise SystemExit(studio_worker.self_check())
    if len(sys.argv)==3 and sys.argv[1]=="--studio-worker":
        import studio_worker                            # Stage Studio pictures and recognition, in a process of their own
        raise SystemExit(studio_worker.main(sys.argv[2]))
    if len(sys.argv)==3 and sys.argv[1]=="--video-worker":
        import pixel_video                              # a video for the pixel map is read in a process of its own
        raise SystemExit(pixel_video.main(sys.argv[2]))
    if len(sys.argv)==3 and sys.argv[1]=="--gpu-probe":
        gpu_stage.run_probe(sys.argv[2])
        raise SystemExit(0)
    from window_layout import enable_windows_dpi

    enable_windows_dpi()
    from macos_startup import skip_reopen_question
    skip_reopen_question()          # after a crash, macOS must not hold the console back with a question
    root=tk.Tk()
    app=EnterpriseConsole(root)
    if len(sys.argv)==3 and sys.argv[1]=="--measure-interface":
        # Acceptance on the real installed application (Windows, macOS, Linux): time text-size and
        # theme changes on five pages and write them as JSON. Simulated output only; the operator's
        # settings are restored afterwards.
        import json as _json, platform as _platform
        from interface_measure import measure_interface
        _result=measure_interface(app,root)
        _result["platform"]={"system":_platform.platform(),"python":_platform.python_version(),
                             "frozen":bool(getattr(sys,"frozen",False)),"tk":root.tk.call("info","patchlevel"),
                             "windowing":root.tk.call("tk","windowingsystem")}
        Path(sys.argv[2]).write_text(_json.dumps(_result,indent=2))
        print(_json.dumps(_result))
        app.quit()
        raise SystemExit(0)
    _preferences=app.operator_preferences
    # The shell records a mode as soon as it is built, so "first start" is read from the saved file.
    _saved=load_preferences()
    if sys.argv[1:]==["--smoke-test"] or ("workspace_mode" not in _saved
                                           and _saved.get("start_mode","Last used")=="Last used"):
        app.select_workspace("Fixtures", "Fixtures")   # first start: patch fixtures; later starts reopen the last mode
    if sys.argv[1:]==["--smoke-test"]:
        import faulthandler as _faulthandler, os as _os, time as _time
        _started=_time.monotonic()
        _tracing=bool(_os.environ.get("PULSE_INSTALLED_CAPTURE_DIR"))
        def smoke_trace(stage):
            # Installed-app CI diagnostics: elapsed time per self-test stage.
            if _tracing:
                print(f"[smoke {_time.monotonic()-_started:6.1f}s] {stage}",flush=True)
        if _tracing and sys.stderr is not None:
            # A stalled self-test prints every thread's stack and exits instead of hanging silently.
            _faulthandler.dump_traceback_later(60,exit=True,file=sys.stderr)
        smoke_trace("window created")
        failures=[]
        root.report_callback_exception=lambda _,error,trace:failures.append(error)
        root.update_idletasks()
        tabs = next(widget for widget in root.winfo_children() if isinstance(widget, ttk.Notebook))
        if app.physical_session_active() or not app.patch.blackout:
            app.quit()
            raise RuntimeError("Console did not start disarmed and blacked out")
        if tabs.tab(tabs.select(), "text") != "Fixtures":
            app.quit()
            raise RuntimeError("Console did not open the enterprise Fixtures workspace")
        for frame in root.winfo_children():
            for widget in frame.winfo_children():
                if isinstance(widget, ttk.Menubutton) and widget.winfo_ismapped() and widget.cget("text") == "Legacy":
                    app.quit()
                    raise RuntimeError("Legacy selector is visible on startup")
        # The redesigned workstation is this application: the three Figma shells and their pages.
        for attribute in ("performance_deck", "guided_setup", "integration_center", "select_mode"):
            if not hasattr(app, attribute):
                app.quit()
                raise RuntimeError(f"Redesigned interface missing: {attribute}")
        for mode, page in (("Live", "Performance Deck"), ("Setup", "Guided Setup"), ("Program", None)):
            app.select_mode(mode)
            root.update_idletasks()
            if app.current_mode() != mode or (page and tabs.tab(tabs.select(), "text") != page):
                app.quit()
                raise RuntimeError(f"{mode} mode did not open its workspace")
        app.select_workspace("Fixtures", "Fixtures")
        from build_info import build_info
        _build=build_info()
        print(f"Pulse Lighting Pro built from {_build.get('revision')} ({_build.get('source')})",flush=True)
        if getattr(sys, "frozen", False) and _build.get("source") != "packaged":
            app.quit()
            raise RuntimeError("build_info.json (source revision) is missing from the package")
        import font_assets
        if getattr(sys, "frozen", False) and font_assets.register_fonts() != len(font_assets.FILES):
            app.quit()
            raise RuntimeError("A bundled font (Inter or IBM Plex) did not register")
        if getattr(sys,"frozen",False):
            import serial
            from websockets.asyncio.server import serve
            if sys.platform in ("win32","linux"):
                from importlib.util import find_spec
                import mido.backends.rtmidi
                # A headless runner may have the module but no running host audio server.
                if find_spec("sounddevice") is None:
                    raise RuntimeError("Packaged preview is missing the sounddevice module")
            if sys.platform=="win32":
                import sounddevice
                import pyaudiowpatch
                from PIL import Image, ImageTk
                smoke_image=ImageTk.PhotoImage(Image.new("RGB",(2,2)),master=root)
                if smoke_image.width()!=2:
                    raise RuntimeError("Packaged Pillow/Tk renderer failed")
        from os import environ
        capture_dir = environ.get("PULSE_INSTALLED_CAPTURE_DIR")
        smoke_trace("workspace checks done")
        if capture_dir:
            # Installed-app evidence: the real USB discovery path runs inside the package.
            import json as _json
            from usb_dmx import describe_port, is_candidate, list_serial_ports
            ports = list_serial_ports()
            report = {"serial_ports": len(ports), "platform": sys.platform,
                      "dmx_candidates": [{"port": d.port, "title": d.title, "auto_probe": d.auto_probe}
                                         for d in map(describe_port, ports) if is_candidate(d)]}
            Path(capture_dir).mkdir(parents=True, exist_ok=True)
            (Path(capture_dir) / "hardware-discovery.json").write_text(_json.dumps(report, indent=2))
            smoke_trace(f"USB discovery: {report['serial_ports']} serial ports")
        if sys.platform == "darwin" and capture_dir:
            import subprocess
            destination = Path(capture_dir)
            root.geometry("1536x1024+0+0")
            for caption, label in (("Fixtures", "Fixtures"), ("Network Center", "Hardware")):
                app.select_workspace(caption, label)
                for _ in range(40):
                    root.update()
                    root.after(50)
                x, y = root.winfo_rootx(), root.winfo_rooty()
                w, h = root.winfo_width(), root.winfo_height()
                try:
                    subprocess.run(["screencapture", "-x", f"-R{x},{y},{w},{h}", str(destination / f"{label}.png")],
                                   check=False, timeout=20)
                except subprocess.TimeoutExpired:
                    smoke_trace(f"screen capture of {label} timed out (screen recording permission?)")
                smoke_trace(f"captured {label}")
        if sys.platform == "win32":
            if capture_dir:
                from PIL import ImageGrab
                destination = Path(capture_dir)
                destination.mkdir(parents=True, exist_ok=True)
                root.geometry("1536x1024+0+0")
                workspaces = (
                    ("Fixtures", "Fixtures"), ("Live", "Live Console"),
                    ("Programmer", "Enterprise programmer"), ("Patch", "Patch Manager"),
                    ("Scenes", "Scenes and Cues"), ("Effects", "Effects Engine"),
                    ("Timeline", "Timeline"), ("Show Control", "Show Control"),
                    ("Visualizer", "Enterprise programmer"),
                    ("Shows", "Show Manager"), ("Settings", "Settings"),
                    ("Hardware", "Network Center"),
                )
                for label, caption in workspaces:
                    app.select_workspace(caption, label)
                    root.update()
                    if label == "Hardware":
                        # Let the first automatic discovery pass finish before the capture.
                        for _ in range(40):
                            root.update()
                            root.after(50)
                    ImageGrab.grab(window=root.winfo_id()).save(destination / f"{label}.png")
                app.open_dashboard()
                root.update()
                ImageGrab.grab(window=root.winfo_id()).save(destination / "Dashboard.png")
        root.after(350,root.quit)
        root.mainloop()
        app.quit()
        # The watchdog stays armed through interpreter shutdown, so a hang there is reported too.
        smoke_trace("self-test finished; exiting")
        if failures:
            raise RuntimeError("Console raised a callback error") from failures[0]
    else:
        root.mainloop()
