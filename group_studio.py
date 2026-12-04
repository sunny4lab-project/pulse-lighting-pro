import tkinter as tk
from tkinter import ttk, messagebox
from studio import Studio
from patch_engine import Fixture
from enterprise_pool import EnterprisePatch

class GroupStudio(Studio):
    def __init__(self, root):
        super().__init__(root)
        self.patch=EnterprisePatch()
        self.page=0
        self.page_size=64
        self.group_selection=None
        tabs=next(w for w in root.winfo_children() if isinstance(w,ttk.Notebook))
        panel=ttk.Frame(tabs,padding=12)
        tabs.add(panel,text="Individual / Groups")
        ttk.Label(panel,text="Independent fixture simulation",font=("Arial",20,"bold")).pack(anchor="w")
        ttk.Label(panel,text="Simulation only: this workspace does not send physical DMX.").pack(anchor="w")
        self.fields={}
        for name,default in [("Name","Head 1"),("Group","Front"),("Universe","1"),("Address","1"),("Footprint","16"),("Offsets","Dimmer:1,Pan:2,Tilt:3")]:
            row=ttk.Frame(panel); row.pack(fill="x")
            ttk.Label(row,text=name,width=15).pack(side="left")
            v=tk.StringVar(value=default); self.fields[name]=v
            ttk.Entry(row,textvariable=v,width=50).pack(side="left")
        actions=ttk.Frame(panel); actions.pack(fill="x")
        ttk.Button(actions,text="Add fixture",command=self.add_fixture).pack(side="left")
        self.bulk_count=tk.StringVar(value="64")
        ttk.Entry(actions,textvariable=self.bulk_count,width=7).pack(side="left")
        ttk.Button(actions,text="Bulk add",command=self.bulk_add).pack(side="left")
        ttk.Button(actions,text="Remove selected",command=self.remove_selected).pack(side="left")
        self.query=tk.StringVar()
        ttk.Entry(actions,textvariable=self.query,width=18).pack(side="left")
        ttk.Button(actions,text="Search",command=lambda:self.change_page(0,True)).pack(side="left")
        pager=ttk.Frame(panel); pager.pack(fill="x")
        ttk.Button(pager,text="Previous",command=lambda:self.change_page(-1)).pack(side="left")
        ttk.Button(pager,text="Next",command=lambda:self.change_page(1)).pack(side="left")
        self.page_label=ttk.Label(pager,text="0 fixtures"); self.page_label.pack(side="left")
        self.table=ttk.Treeview(panel,columns=("group","universe","address","dimmer","pan","tilt"),show="tree headings",selectmode="extended",height=8)
        self.table.heading("#0",text="Fixture")
        for k in ("group","universe","address","dimmer","pan","tilt"):
            self.table.heading(k,text=k.title()); self.table.column(k,width=90)
        self.table.pack(fill="both",expand=True)
        self.table.bind("<Button-1>",lambda event:setattr(self,"group_selection",None))
        self.group_name=tk.StringVar(value="All")
        row=ttk.Frame(panel); row.pack(fill="x")
        ttk.Entry(row,textvariable=self.group_name).pack(side="left")
        ttk.Button(row,text="Select group",command=self.select_group).pack(side="left")
        self.channel=tk.StringVar(value="Dimmer")
        ttk.Combobox(row,textvariable=self.channel,values=["Dimmer","Pan","Tilt","Red","Green","Blue","White","ColorWheel","GoboRotation"],state="readonly",width=12).pack(side="left")
        self.level=tk.IntVar(value=0)
        tk.Scale(row,from_=0,to=255,orient="horizontal",variable=self.level).pack(side="left")
        ttk.Button(row,text="Apply to selection",command=self.apply_level).pack(side="left")
        ttk.Button(row,text="Blackout",command=lambda:self.set_black(True)).pack(side="left")
        ttk.Button(row,text="Restore preview",command=lambda:self.set_black(False)).pack(side="left")
    def add_fixture(self):
        if hasattr(self,"command_allowed") and not self.command_allowed("patch"):
            return
        try:
            d={k:v.get() for k,v in self.fields.items()}
            channels={k.strip():int(v) for k,v in (s.split(":") for s in d["Offsets"].split(","))}
            self.patch.add(Fixture(d["Name"],int(d["Universe"]),int(d["Address"]),int(d["Footprint"]),channels,d["Group"]))
            self.refresh_table()
        except Exception as e: messagebox.showerror("Patch",str(e))
    def bulk_add(self):
        if hasattr(self,"command_allowed") and not self.command_allowed("patch"):
            return
        try:
            d={k:v.get() for k,v in self.fields.items()}
            channels={k.strip():int(v) for k,v in (s.split(":") for s in d["Offsets"].split(","))}
            self.patch.bulk_add(d["Name"],int(self.bulk_count.get()),int(d["Footprint"]),channels,d["Group"],int(d["Universe"]))
            self.refresh_table()
        except Exception as e: messagebox.showerror("Bulk patch",str(e))
    def remove_selected(self):
        if hasattr(self,"command_allowed") and not self.command_allowed("patch"):
            return
        names=self.table.selection()
        if names and messagebox.askyesno("Remove fixtures",f"Remove {len(names)} selected fixtures?"):
            if hasattr(self,"command_allowed") and not self.command_allowed("patch"):
                return
            self.patch.remove(names)
            self.group_selection=None
            self.refresh_table()
    def change_page(self,delta,reset=False):
        self.page=0 if reset else max(0,self.page+delta)
        self.refresh_table()
    def select_group(self):
        names=set(self.patch.group(self.group_name.get()))
        self.group_selection=names
        self.table.selection_set([n for n in self.table.get_children() if n in names])
    def apply_level(self):
        if hasattr(self,"command_allowed") and not self.command_allowed("play"):
            return
        try:
            self.patch.set_level(self.group_selection if self.group_selection is not None else self.table.selection(),self.channel.get(),self.level.get())
            self.refresh_table()
        except Exception as e: messagebox.showerror("Control",str(e))
    def set_black(self,value):
        self.patch.blackout=value
        self.refresh_table()
    def refresh_table(self):
        selected=self.table.selection()
        self.table.delete(*self.table.get_children())
        total, fixtures=self.patch.search(self.query.get(),page=self.page,size=self.page_size)
        if self.page and not fixtures:
            self.page=max(0,(total-1)//self.page_size)
            total, fixtures=self.patch.search(self.query.get(),page=self.page,size=self.page_size)
        self.page_label.configure(text=f"{total} fixtures | Page {self.page+1} / {max(1,(total+63)//64)}")
        for f in fixtures:
            n=f.name
            values=[(0 if self.patch.blackout and k=="Dimmer" else self.patch.levels[n][k]) if k in f.channels else "-" for k in ("Dimmer","Pan","Tilt")]
            self.table.insert("","end",iid=n,text=n,values=(f.group,f.universe,f.address,*values))
        self.table.selection_set([n for n in (self.group_selection if self.group_selection is not None else selected) if self.table.exists(n)])

if __name__=="__main__":
    root=tk.Tk()
    GroupStudio(root)
    root.mainloop()
