"""Cuepad desktop interface."""

from pathlib import Path
from queue import Empty, Queue
from threading import Thread
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from audio import DEFAULT, Playback, outputs
from hotkeys import Hotkeys, KEYS
from library import CATEGORIES, Library, ROOT
from widgets import (Action, Card, DARK, FONT, INK, LATIN, LIME, LINE, MONO, MUTED,
                     PALETTE, PANEL, PAPER, ellipsis, face, icon, label, rounded)


ALL, STARRED = "เสียงทั้งหมด", "รายการโปรด"
ORDERS = ("ลำดับในคลัง", "ชื่อเสียง", "เสียงสั้นก่อน")


class Board:
    def __init__(self, root, folder=None):
        self.root, self.lib = root, Library(folder)
        root.title("Cuepad  •  ซาวด์บอร์ด")
        root.configure(bg=PAPER)
        root.iconbitmap(str(ROOT / "cuepad.ico"))
        root.geometry(f"{min(1170,root.winfo_screenwidth()-40)}x{min(730,root.winfo_screenheight()-90)}")
        root.minsize(760, 500)
        root.option_add("*Font", face(14))
        self.events = Queue()
        self.keys = Hotkeys(self.events)
        self.selected = self.lib.sounds[0]["id"] if self.lib.sounds else ""
        self.playback = None
        self.cards, self.navs = [], {}
        self.busy_keys = []
        self.view, self.cols = ALL, 0
        self.query, self.order = tk.StringVar(), tk.StringVar(value=ORDERS[0])
        self.volume = tk.IntVar(value=self.lib.settings["volume"])
        self.save_timer = self.render_timer = self.notice_timer = None
        self.importing = False
        self.dialog = None
        self.context_menu = tk.Menu(root,tearoff=0,font=face(15))
        self._sidebar()
        self._main()
        self.query.trace_add("write", self._query_changed)
        self.keys.update(self.lib.sounds, self.lib.settings["hotkeys"])
        root.bind("<Control-f>", self.focus_search)
        root.bind("<Control-o>", lambda e: self.pick_files())
        root.bind("<Escape>", self.escape)
        root.bind_all("<MouseWheel>", self.wheel, add="+")
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.render()
        self.tick()

    def _sidebar(self):
        side = tk.Frame(self.root, bg=DARK, width=203)
        side.pack(side="left",fill="y")
        side.pack_propagate(False)
        brand = tk.Canvas(side,height=92,bg=DARK,highlightthickness=0)
        brand.pack(fill="x")
        rounded(brand,20,26,58,64,10,LIME)
        icon(brand,"wave",39,45,DARK,23)
        brand.create_text(68,43,anchor="w",text="Cuepad",font=face(30,True,LATIN),fill="#f2f4e9")
        tk.Frame(side,bg="#41463d",height=1).pack(fill="x",padx=18)
        label(side,"คลังเสียง",13,"#aeb5a7",DARK,True).pack(anchor="w",padx=22,pady=(26,7))
        for title,glyph in [(ALL,"grid"),(STARRED,"star")]:
            self.navs[title] = Action(side, lambda name=title: self.navigate(name), title,glyph,
                                      DARK,"#e9ecdf",DARK,DARK,height=40,anchor="w")
            self.navs[title].pack(fill="x",padx=10,pady=1)
        label(side,"หมวดหมู่",13,"#aeb5a7",DARK,True).pack(anchor="w",padx=22,pady=(24,7))
        for i,title in enumerate(CATEGORIES):
            row = tk.Canvas(side,height=35,bg=DARK,highlightthickness=0,bd=0,takefocus=1,cursor="hand2")
            row.pack(fill="x",padx=10,pady=1)
            self.navs[title] = row
            for seq in ("<Button-1>","<space>","<Return>"):
                row.bind(seq,lambda e,name=title: self.navigate(name))
            for seq in ("<Configure>","<FocusIn>","<FocusOut>"):
                row.bind(seq,lambda e, name=title, idx=i: self.draw_category(name,idx))
        foot = tk.Frame(side,bg=DARK)
        foot.pack(side="bottom",fill="x",padx=10,pady=16)
        tk.Frame(foot,bg="#41463d",height=1).pack(fill="x",padx=8,pady=(0,9))
        Action(foot,self.settings,"ตั้งค่าเสียง","settings",DARK,"#e9ecdf",DARK,DARK,
               anchor="w",height=38).pack(fill="x")

    def draw_category(self, name, index):
        row = self.navs[name]
        row.delete("all")
        chosen = self.view == name
        w = row.winfo_width()
        rounded(row,1,1,w-1,34,7,"#3b4235" if chosen else DARK,
                "#859574" if row.focus_get()==row else "")
        color = [PALETTE[i][0] for i in (0,1,2,4)][index]
        row.create_oval(16,14,24,22,fill=color,outline="")
        row.create_text(39,18,anchor="w",text=name,fill="#e2e6d9",font=face(15))
        count = sum(s["category"]==name for s in self.lib.sounds)
        row.create_text(w-15,18,anchor="e",text=str(count),fill="#acb3a5",font=face(13,False,MONO))

    def _main(self):
        main = tk.Frame(self.root,bg=PAPER)
        main.pack(side="left",fill="both",expand=True)
        self._transport(main)
        head = tk.Frame(main,bg=PAPER)
        head.pack(fill="x",padx=28,pady=(24,0))
        Action(head,self.pick_files,"เพิ่มเสียง","plus",PAPER,PANEL,INK,INK,width=117,height=42,
               bold=True).pack(side="right",anchor="center")
        self.heading = label(head,"ซาวด์บอร์ด",37,bold=True)
        self.heading.pack(side="left")
        tools = tk.Frame(main,bg=PAPER)
        tools.pack(fill="x",padx=28,pady=(15,18))
        search = tk.Frame(tools,bg=PANEL,highlightbackground=LINE,highlightcolor="#929e70",highlightthickness=1)
        search.pack(side="left",fill="x",expand=True,ipady=3)
        lens = tk.Canvas(search,width=36,height=28,bg=PANEL,highlightthickness=0)
        lens.pack(side="left",pady=1)
        icon(lens,"search",19,15,MUTED,17)
        self.search = tk.Entry(search,textvariable=self.query,font=face(15),bd=0,highlightthickness=0,
                               insertbackground=INK,bg=PANEL,fg=INK)
        self.search.pack(fill="both",expand=True,side="left")
        self.hint = label(self.search,"ค้นหาชื่อเสียง...",15,"#74796e",PANEL)
        self.hint.place(x=0,rely=.5,anchor="w")
        self.hint.bind("<Button-1>",self.focus_search)
        lens.bind("<Button-1>",self.focus_search)
        self.search.bind("<FocusIn>",lambda e:self.hint.place_forget())
        self.search.bind("<FocusOut>",lambda e:self._hint())
        self.search.bind("<Return>",self.play_first)
        self.sort = Action(tools,self.sort_menu,self.order.get(),"down",width=125,height=38)
        self.sort.pack(side="right",padx=(12,0))
        section = tk.Frame(main,bg=PAPER)
        section.pack(fill="x",padx=29,pady=(0,6))
        self.section_name = label(section,ALL,17,bold=True)
        self.section_name.pack(side="left")
        self.count = label(section,"",13,MUTED)
        self.count.pack(side="left",padx=9)
        self.notice = label(section,"",13,"#536728")
        self.notice.pack(side="right")
        scrollarea = tk.Frame(main,bg=PAPER)
        scrollarea.pack(fill="both",expand=True,padx=(21,11),pady=(0,14))
        self.scroller = tk.Canvas(scrollarea,bg=PAPER,highlightthickness=0,bd=0)
        self.scroller.pack(side="left",fill="both",expand=True)
        gutter = tk.Frame(scrollarea,bg=PAPER,width=14)
        gutter.pack(side="right",fill="y")
        gutter.pack_propagate(False)
        self.bar = ttk.Scrollbar(gutter,command=self.scroller.yview)
        self.scroller.configure(yscrollcommand=self._scroll_state)
        self.grid = tk.Frame(self.scroller,bg=PAPER)
        self.window = self.scroller.create_window(0,0,window=self.grid,anchor="nw")
        self.scroller.bind("<Configure>",self.resize)
        self.grid.bind("<Configure>",lambda e:self.scroller.configure(scrollregion=self.scroller.bbox("all")))

    def _scroll_state(self, first, last):
        self.bar.set(first,last)
        # Reserve a fixed scrollbar gutter so filtering never changes the column count.
        if float(first) == 0 and float(last) == 1:
            self.bar.pack_forget()
        elif not self.bar.winfo_manager():
            self.bar.pack(fill="both",expand=True)

    def _transport(self, main):
        dock = tk.Frame(main,bg=PANEL)
        dock.pack(side="bottom",fill="x")
        tk.Frame(dock,height=1,bg=LINE).pack(fill="x")
        line = tk.Frame(dock,bg=PANEL)
        line.pack(fill="x",padx=25,pady=(14,7))
        self.art = tk.Canvas(line,width=43,height=43,bg=PANEL,highlightthickness=0)
        self.art.pack(side="left")
        names = tk.Frame(line,bg=PANEL,width=171,height=46)
        names.pack(side="left",padx=(10,4))
        names.pack_propagate(False)
        self.state_label = label(names,"พร้อมเล่น",12,MUTED,PANEL)
        self.state_label.pack(anchor="w")
        self.track_label = label(names,"",16,INK,PANEL,True)
        self.track_label.pack(anchor="w")
        self.toggle = Action(line,self.toggle_play,glyph="play",bg=PANEL,fill=LIME,edge=LIME,width=40,height=39)
        self.toggle.pack(side="left")
        Action(line,self.stop,glyph="stop",bg=PANEL,width=38,height=39).pack(side="left",padx=(5,0))
        self.vol_label = label(line,"",12,MUTED,PANEL)
        self.vol_label.pack(side="right")
        self.vol = ttk.Scale(line,from_=0,to=100,orient="horizontal",length=87,command=self.set_volume)
        self.vol.set(self.volume.get())
        self.vol.pack(side="right",padx=(0,5))
        volume_icon = tk.Canvas(line,height=25,width=24,bg=PANEL,highlightthickness=0)
        volume_icon.pack(side="right")
        icon(volume_icon,"volume",11,13,MUTED,16)
        self.time_label = label(line,"",12,MUTED,PANEL)
        self.time_label.pack(side="left",padx=12)
        self.progress = tk.Canvas(dock,height=3,highlightthickness=0,bg=LINE)
        self.progress.pack(fill="x",padx=27,pady=(0,13))

    def _hint(self):
        if not self.query.get() and self.root.focus_get()!=self.search:
            self.hint.place(x=0,rely=.5,anchor="w")
        else:
            self.hint.place_forget()

    def focus_search(self,event=None):
        if self.dialog:
            return
        self.search.focus_set()
        self.search.selection_range(0,"end")
        return "break"

    def play_first(self,event=None):
        items = self.filtered()
        if items:
            self.play(items[0], restart=True)
        return "break"

    def _query_changed(self,*args):
        self._hint()
        self.scroller.yview_moveto(0)
        self.schedule_render()

    def navigate(self,view):
        self.view = view
        self.query.set("")
        self.scroller.yview_moveto(0)
        self.render()
        return "break"

    def sort_menu(self):
        m = self.context_menu
        m.delete(0,"end")
        for order in ORDERS:
            m.add_radiobutton(label=order,variable=self.order,value=order,command=self.render)
        try:
            m.tk_popup(self.sort.winfo_rootx(),self.sort.winfo_rooty()+self.sort.winfo_height())
        finally:
            m.grab_release()

    def filtered(self):
        query = self.query.get().strip().casefold()
        sounds = [s for s in self.lib.sounds if query in s["title"].casefold()
                  and (self.view==ALL or self.view==s["category"] or (self.view==STARRED and s["favorite"]))]
        if self.order.get()==ORDERS[1]:
            sounds.sort(key=lambda s:s["title"].casefold())
        elif self.order.get()==ORDERS[2]:
            sounds.sort(key=lambda s:s["duration"])
        return sounds

    def resize(self,event):
        self.scroller.itemconfigure(self.window,width=event.width)
        cols = 4 if event.width>=1060 else 3 if event.width>=686 else 2 if event.width>=416 else 1
        if cols!=self.cols:
            self.cols = cols
            self.schedule_render()

    def wheel(self,event):
        if self.dialog:
            return
        target = self.root.winfo_containing(event.x_root,event.y_root)
        if target and str(target).startswith(str(self.scroller)):
            self.scroller.yview_scroll(-int(event.delta/120)*2,"units")

    def schedule_render(self):
        if self.render_timer:
            self.root.after_cancel(self.render_timer)
        self.render_timer = self.root.after_idle(self.render)

    def render(self):
        if self.render_timer:
            self.root.after_cancel(self.render_timer)
        self.render_timer = None
        focused = self.root.focus_get()
        focused_id = focused.sound["id"] if isinstance(focused,Card) else None
        for child in self.grid.winfo_children():
            child.destroy()
        self.cards = []
        sounds = self.filtered()
        cols = max(1,self.cols)
        for j in range(5):
            self.grid.columnconfigure(j,weight=int(j<cols),uniform="card" if j<cols else "")
        for i,sound in enumerate(sounds):
            card = Card(self.grid,sound,self)
            card.grid(row=i//cols,column=i%cols,sticky="ew",padx=6,pady=6)
            self.cards.append(card)
            if sound["id"] == focused_id:
                card.focus_set()
        if not sounds:
            prompt = "ไม่พบเสียงที่ค้นหา" if self.query.get() else ("กดรูปดาวบนเสียงที่ชอบเพื่อเก็บไว้ที่นี่" if self.view==STARRED else "ยังไม่มีเสียงในหมวดนี้")
            label(self.grid,prompt,17,MUTED).grid(row=0,column=0,columnspan=cols,pady=48)
        self.section_name.configure(text=self.view)
        self.count.configure(text=f"{len(sounds)} เสียง")
        self.sort.title = self.order.get()
        self.sort.draw()
        for title in (ALL,STARRED):
            row = self.navs[title]
            row.fill = "#3b4235" if self.view==title else DARK
            row.edge = row.fill
            row.color = LIME if self.view==title else "#e2e6d9"
            row.draw()
        for i,title in enumerate(CATEGORIES):
            self.draw_category(title,i)
        self.redraw_transport()

    def selected_sound(self):
        return next((s for s in self.lib.sounds if s["id"]==self.selected),None)

    def redraw_transport(self):
        sound = self.selected_sound()
        self.state_label.configure(text=("พักเสียง" if self.playback.paused else "กำลังเล่น") if self.playback else "พร้อมเล่น")
        self.track_label.configure(text=ellipsis(sound["title"],160,face(16,True)) if sound else "เลือกเสียงจากคลัง")
        self.art.delete("all")
        tint,tone = PALETTE[sound["color"]%6] if sound else (LINE,MUTED)
        rounded(self.art,1,1,42,42,10,tint)
        icon(self.art,"wave",22,22,tone,21)
        self.toggle.glyph = "pause" if self.playback and not self.playback.paused else "play"
        self.toggle.draw()
        self.vol_label.configure(text=f"{self.volume.get()}%")
        self.draw_position()

    def draw_position(self):
        sound = self.selected_sound()
        duration = sound["duration"] if sound else 0
        pos = min(duration,self.playback.position) if self.playback else 0
        def clock(n):
            return f"{int(n)//60}:{int(n)%60:02}"
        self.time_label.configure(text=f"{clock(pos)} / {clock(duration)}")
        self.progress.delete("all")
        if duration and pos:
            self.progress.create_rectangle(0,0,self.progress.winfo_width()*pos/duration,4,fill="#73894a",outline="")

    def play(self,sound,restart=False):
        if self.playback and self.selected==sound["id"] and not restart:
            self.playback.paused = not self.playback.paused
        else:
            self.stop(redraw=False)
            self.selected = sound["id"]
            config = self.lib.settings
            routes = [config["output"]] + ([config["monitor"]] if config["monitor"] else [])
            self.playback = Playback(self.lib.path(sound),routes,self.volume.get(),self.events)
        self.refresh_player()

    def refresh_player(self):
        self.redraw_transport()
        for card in self.cards:
            card.draw()

    def toggle_play(self):
        sound = self.selected_sound()
        if sound:
            self.play(sound)

    def stop(self,redraw=True):
        if self.playback:
            self.playback.stop()
            self.playback = None
        if redraw:
            self.refresh_player()

    def escape(self,event=None):
        if self.dialog:
            self.dismiss()
        elif self.root.focus_get()==self.search and self.query.get():
            self.query.set("")
        else:
            self.stop()
        return "break"

    def set_volume(self,value):
        self.volume.set(round(float(value)))
        if self.playback:
            self.playback.volume = self.volume.get()
        self.vol_label.configure(text=f"{self.volume.get()}%")
        if self.save_timer:
            self.root.after_cancel(self.save_timer)
        self.save_timer = self.root.after(350,self.save_volume)

    def save_volume(self):
        self.save_timer = None
        if self.volume.get()!=self.lib.settings["volume"]:
            self.commit(settings=self.lib.settings | {"volume":self.volume.get()})

    def commit(self,sounds=None,settings=None):
        try:
            self.lib.save(self.lib.sounds if sounds is None else sounds,
                          self.lib.settings if settings is None else settings)
            return True
        except OSError as exc:
            messagebox.showerror("บันทึกคลังเสียงไม่ได้",str(exc),parent=self.dialog or self.root)
            return False

    def notify(self,text):
        self.notice.configure(text=text)
        if self.notice_timer:
            self.root.after_cancel(self.notice_timer)
        self.notice_timer = self.root.after(5000,lambda:self.notice.configure(text=""))

    def favorite(self,sound):
        changed = sound | {"favorite":not sound["favorite"]}
        if self.replace_sound(changed):
            self.notify("เก็บในรายการโปรดแล้ว" if changed["favorite"] else "นำออกจากรายการโปรดแล้ว")

    def replace_sound(self,changed):
        items = [changed if s["id"]==changed["id"] else s for s in self.lib.sounds]
        if self.commit(sounds=items):
            self.render()
            return True
        return False

    def menu(self,sound,x,y):
        m = self.context_menu
        m.delete(0,"end")
        m.add_command(label="แก้ไขชื่อ หมวดหมู่ และปุ่มลัด",command=lambda:self.edit(sound))
        m.add_command(label="นำออกจากรายการโปรด" if sound["favorite"] else "เพิ่มในรายการโปรด",
                      command=lambda:self.favorite(sound))
        m.add_separator()
        m.add_command(label="ลบออกจากคลัง",command=lambda:self.remove(sound))
        try:
            m.tk_popup(x,y)
        finally:
            m.grab_release()
        return "break"

    def remove(self,sound):
        if not messagebox.askyesno("ลบออกจากคลัง",f'ลบ “{sound["title"]}” ออกจากคลัง Cuepad หรือไม่?',parent=self.root):
            return
        if self.selected==sound["id"]:
            self.stop()
        items = [s for s in self.lib.sounds if s["id"]!=sound["id"]]
        if self.commit(sounds=items):
            if self.selected==sound["id"]:
                self.selected = items[0]["id"] if items else ""
            if sound["source"]=="import":
                try:
                    self.lib.path(sound).unlink(missing_ok=True)
                except OSError:
                    self.notify("ลบรายการแล้ว แต่ลบสำเนาไฟล์เสียงไม่ได้")
            self.keys.update(items,self.lib.settings["hotkeys"])
            self.render()

    def pick_files(self):
        if self.importing:
            self.notify("กำลังนำเข้าเสียง")
            return
        if self.dialog:
            return
        files = filedialog.askopenfilenames(parent=self.root,title="เลือกเสียงที่จะเพิ่ม",
                    filetypes=[("ไฟล์เสียง","*.wav *.mp3 *.m4a *.aac *.flac *.wma"),("ทุกไฟล์","*.*")])
        if files:
            self.import_files(files)

    def import_files(self,files):
        self.importing = True
        self.notice.configure(text=f"กำลังนำเข้า {len(files)} ไฟล์…")
        start = len(self.lib.sounds)
        def worker():
            items,errors = [],[]
            for i,source in enumerate(files):
                try:
                    items.append(self.lib.import_file(source,start+i))
                except Exception as exc:
                    errors.append(f"{Path(source).name} — {exc}")
            self.events.put(("import",items,errors))
        Thread(target=worker,name="cue-import",daemon=True).start()

    def finish_import(self,items,errors):
        self.importing = False
        if items:
            if self.commit(sounds=self.lib.sounds+items):
                if not self.selected:
                    self.selected = items[0]["id"]
                self.navigate(CATEGORIES[-1])
                self.notify(f"เพิ่มแล้ว {len(items)} เสียง")
            else:
                for item in items:
                    self.lib.path(item).unlink(missing_ok=True)
        else:
            self.notify("นำเข้าไม่สำเร็จ")
        if errors:
            messagebox.showwarning("ไฟล์ที่นำเข้าไม่ได้","\n".join(errors[:8]),parent=self.root)

    def popup(self,title):
        if self.dialog:
            self.dialog.lift()
            return None
        win = tk.Toplevel(self.root,bg=PAPER)
        self.dialog = win
        win.withdraw()
        win.title(title)
        win.transient(self.root)
        win.resizable(False,False)
        win.protocol("WM_DELETE_WINDOW",self.dismiss)
        win.bind("<Escape>",lambda e:self.dismiss())
        box = tk.Frame(win,bg=PAPER)
        box.pack(fill="both",expand=True,padx=24,pady=20)
        label(box,title,24,bold=True).pack(anchor="w",pady=(0,8))
        return box

    def show_dialog(self):
        win = self.dialog
        win.update_idletasks()
        x = self.root.winfo_rootx()+(self.root.winfo_width()-win.winfo_reqwidth())//2
        y = self.root.winfo_rooty()+(self.root.winfo_height()-win.winfo_reqheight())//2
        win.geometry(f"+{max(0,x)}+{max(0,y)}")
        win.deiconify()
        win.grab_set()
        win.focus_set()

    def dismiss(self):
        if self.dialog:
            self.dialog.grab_release()
            self.dialog.destroy()
            self.dialog = None
        return "break"

    def combo(self,box,title,values,current):
        label(box,title,14,bold=True).pack(anchor="w",pady=(10,3))
        var = tk.StringVar(value=current)
        combo = ttk.Combobox(box,textvariable=var,values=values,state="readonly",width=40,font=face(15))
        combo.pack(fill="x",ipady=3)
        return var

    def dialog_actions(self,box,apply):
        row = tk.Frame(box,bg=PAPER)
        row.pack(fill="x",pady=(19,0))
        Action(row,apply,"บันทึก",fill=INK,color=PANEL,edge=INK,width=89,bold=True).pack(side="right")
        Action(row,self.dismiss,"ยกเลิก",width=84).pack(side="right",padx=7)

    def edit(self,sound):
        box = self.popup("แก้ไขเสียง")
        if box is None:
            return
        label(box,"ชื่อเสียง",14,bold=True).pack(anchor="w",pady=(6,4))
        title = tk.StringVar(value=sound["title"])
        entry = ttk.Entry(box,textvariable=title,font=face(16))
        entry.pack(fill="x",ipady=4)
        category = self.combo(box,"หมวดหมู่",CATEGORIES,sound["category"])
        none = "ไม่กำหนด"
        keys = [none]+["Ctrl+Alt+"+k for k in KEYS]
        hotkey = self.combo(box,"ปุ่มลัด",keys,"Ctrl+Alt+"+sound["key"] if sound["key"] else none)
        def apply():
            name = title.get().strip()
            key = "" if hotkey.get()==none else hotkey.get()[-1]
            if not name:
                entry.focus_set()
                return
            if key and any(s["key"]==key and s["id"]!=sound["id"] for s in self.lib.sounds):
                messagebox.showwarning("ปุ่มลัดซ้ำ","มีเสียงอื่นใช้ปุ่มลัดนี้แล้ว",parent=self.dialog)
                return
            if self.replace_sound(sound | {"title":name,"category":category.get(),"key":key}):
                self.keys.update(self.lib.sounds,self.lib.settings["hotkeys"])
                self.dismiss()
        self.dialog_actions(box,apply)
        self.show_dialog()
        entry.focus_set()
        entry.selection_range(0,"end")

    def settings(self):
        box = self.popup("ตั้งค่าเสียง")
        if box is None:
            return
        config = self.lib.settings
        devices = list(outputs())
        primary = self.combo(box,"เล่นเสียงไปที่",devices,config["output"])
        off = "ปิด"
        monitor = self.combo(box,"ฟังพร้อมกันอีกอุปกรณ์",[off]+devices[1:],config["monitor"] or off)
        label(box,"ส่งเข้าแชตเสียง",15,bold=True).pack(anchor="w",pady=(16,3))
        label(box,"ถ้ามี VB-CABLE ให้เลือก CABLE Input ในช่องแรก แล้วเลือก CABLE Output เป็นไมโครโฟนในแอปแชต",
              14,MUTED,wraplength=350,justify="left").pack(anchor="w")
        enabled = tk.BooleanVar(value=config["hotkeys"])
        tk.Checkbutton(box,text="เปิดปุ่มลัดขณะใช้แอปอื่น",variable=enabled,bg=PAPER,fg=INK,
                       activebackground=PAPER,font=face(15),anchor="w").pack(anchor="w",pady=(13,0))
        def apply():
            route = primary.get()
            extra = "" if monitor.get()==off else monitor.get()
            if route not in devices or (extra and extra not in devices):
                messagebox.showwarning("ไม่พบอุปกรณ์","กรุณาเลือกอุปกรณ์ที่เชื่อมต่ออยู่",parent=self.dialog)
                return
            if self.commit(settings=self.lib.settings | {"output":route,"monitor":extra if extra!=route else "",
                                                         "hotkeys":enabled.get()}):
                self.stop()
                self.keys.update(self.lib.sounds,enabled.get())
                self.dismiss()
                self.render()
        self.dialog_actions(box,apply)
        self.show_dialog()

    def tick(self):
        try:
            while True:
                event,*args = self.events.get_nowait()
                if event=="finished" and args[0] is self.playback:
                    self.playback = None
                    self.refresh_player()
                    if args[1]:
                        messagebox.showerror("เล่นเสียงไม่ได้",args[1],parent=self.root)
                elif event=="keys":
                    self.busy_keys = args[0]
                    if self.busy_keys:
                        self.notify("ปุ่มลัดถูกใช้งาน  "+", ".join(self.busy_keys))
                    for card in self.cards:
                        card.draw()
                elif event=="trigger" and not self.dialog and self.lib.settings["hotkeys"]:
                    sound = next((s for s in self.lib.sounds if s["id"]==args[0]),None)
                    if sound:
                        self.play(sound,restart=True)
                elif event=="import":
                    self.finish_import(*args)
        except Empty:
            pass
        if self.playback:
            self.draw_position()
        self.root.after(36,self.tick)

    def close(self):
        if self.importing:
            self.notify("กำลังนำเข้าเสียง กรุณารอจนเสร็จก่อนปิด")
            return
        self.stop(redraw=False)
        if self.save_timer:
            self.root.after_cancel(self.save_timer)
            self.save_volume()
        self.keys.close()
        self.root.destroy()
