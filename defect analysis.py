import os
import cv2
import math
import numpy as np
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from PIL import Image, ImageTk, ImageDraw, ImageFont

class ToolTip:
    def __init__(self, widget, text):
        self.widget = widget
        self.text = text
        self.tip_window = None

    def show_tip(self):
        if self.tip_window or not self.text: return
        try:
            x = self.widget.winfo_rootx() + 25
            y = self.widget.winfo_rooty() + 25
            self.tip_window = tw = tk.Toplevel(self.widget)
            tw.wm_overrideredirect(True)
            tw.wm_geometry(f"+{int(x)}+{int(y)}")
            tk.Label(tw, text=self.text, justify='left', background="#333333", foreground="#FFFFFF",
                     relief='flat', borderwidth=1, font=("Segoe UI", 9), padx=5, pady=3).pack()
        except: pass

    def hide_tip(self):
        tw = self.tip_window
        self.tip_window = None
        if tw: tw.destroy()

class ModernParticleMeasurer:
    def __init__(self, root):
        self.root = root
        self.root.title("Particle AI Analyzer Pro")
        self.root.geometry("1600x950")
        self.root.configure(bg="#F8F9FA")

        self.font_main, self.font_bold = ("Segoe UI", 10), ("Segoe UI", 11, "bold")
        self.color_ref, self.color_meas = "#FFFF00", "#FF3B30"
        self.image_folder, self.sort_mode, self.view_type = "", "TIME", "LIST"
        self.cv_img, self.cv_img_res = None, None 
        self.current_img_path = ""
        self.points, self.measurements = [], []
        self.temp_line, self.reference_line_data = None, None
        self.scale_pixel = 1.0
        self.mode = "MEASURE"
        self._resize_timer = None
        self.thumbs_orig, self.thumbs_saved = [], []

        self.setup_ui()
        self.root.bind_all("<MouseWheel>", self._on_mousewheel)
        self.root.bind("<Control-z>", self.undo_last_measurement)

    def setup_ui(self):
        nav = tk.Frame(self.root, bg="#FFFFFF", height=60, highlightbackground="#EEEEEE", highlightthickness=1)
        nav.pack(side="top", fill="x")
        tk.Label(nav, text="PARTICLE ANALYZER PRO", bg="#FFFFFF", fg="#1A1A1A", font=("Segoe UI", 15, "bold")).pack(side="left", padx=30)

        self.paned_window = tk.PanedWindow(self.root, orient=tk.HORIZONTAL, bg="#DEE2E6", sashwidth=4, sashrelief=tk.FLAT, opaque=True)
        self.paned_window.pack(fill="both", expand=True, padx=10, pady=10)

        self.viewer_card = tk.Frame(self.paned_window, bg="#FFFFFF")
        self.paned_window.add(self.viewer_card, width=1050, minsize=400)
        
        path_f = tk.Frame(self.viewer_card, bg="#FFFFFF")
        path_f.pack(fill="x", padx=20, pady=15)
        self.path_entry = tk.Entry(path_f, font=self.font_main, bg="#F1F3F5", relief="flat")
        self.path_entry.pack(side="left", padx=(0, 10), ipady=7, fill="x", expand=True)
        tk.Button(path_f, text="OPEN FOLDER", font=self.font_bold, bg="#343A40", fg="white", relief="flat", padx=15, command=self.load_folder).pack(side="right")

        self.canvas_container = tk.Frame(self.viewer_card, bg="#E9ECEF")
        self.canvas_container.pack(fill="both", expand=True, padx=20, pady=(0, 20))
        
        self.canvas = tk.Canvas(self.canvas_container, bg="#E9ECEF", bd=0, highlightthickness=0, cursor="cross")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.canvas_res = tk.Canvas(self.canvas_container, bg="#E9ECEF", bd=0, highlightthickness=0)
        
        self.canvas.bind("<Configure>", self._on_canvas_resize)
        self.canvas.bind("<Button-1>", self.on_click)
        self.canvas.bind("<Motion>", self.on_mouse_move)

        self.sidebar = tk.Frame(self.paned_window, bg="#F8F9FA")
        self.paned_window.add(self.sidebar, width=500, minsize=350)

        c_bar = tk.Frame(self.sidebar, bg="#F8F9FA")
        c_bar.pack(fill="x", pady=(0, 5))
        tk.Button(c_bar, text=" ▦ ", font=self.font_bold, relief="flat", bg="#FFFFFF", command=lambda: self.change_view("GRID")).pack(side="right", padx=2)
        tk.Button(c_bar, text=" ☰ ", font=self.font_bold, relief="flat", bg="#E9ECEF", command=lambda: self.change_view("LIST")).pack(side="right", padx=2)
        tk.Button(c_bar, text="Name", font=self.font_main, relief="flat", bg="#FFFFFF", command=lambda: self.change_sort("NAME")).pack(side="right", padx=5)
        tk.Button(c_bar, text="Newest", font=self.font_main, relief="flat", bg="#E9ECEF", command=lambda: self.change_sort("TIME")).pack(side="right", padx=2)

        self.tabControl = ttk.Notebook(self.sidebar)
        self.tab1 = ttk.Frame(self.tabControl); self.tabControl.add(self.tab1, text='  Original  ')
        self.explorer_orig, self.canvas_orig = self.create_explorer_widget(self.tab1)
        self.tab2 = ttk.Frame(self.tabControl); self.tabControl.add(self.tab2, text='  Saved Results  ')
        self.explorer_saved, self.canvas_saved = self.create_explorer_widget(self.tab2)
        self.tab3 = ttk.Frame(self.tabControl); self.tabControl.add(self.tab3, text='  Analysis Data  ')
        self.setup_data_table(self.tab3)
        self.tabControl.pack(expand=1, fill="both", pady=(0, 10))

        ctrl_card = tk.Frame(self.sidebar, bg="#FFFFFF", highlightbackground="#EEEEEE", highlightthickness=1)
        ctrl_card.pack(fill="x", pady=(0, 10))
        tk.Button(ctrl_card, text="SET REFERENCE LINE", font=self.font_main, bg="#E7F5FF", fg="#007AFF", relief="flat", command=self.set_scale_mode).pack(fill="x", padx=20, pady=10)
        
        in_c = tk.Frame(ctrl_card, bg="#FFFFFF")
        in_c.pack(fill="x", padx=20, pady=5)
        self.scale_entry = tk.Entry(in_c, font=self.font_main, bg="#F1F3F5", relief="flat", width=10)
        self.scale_entry.insert(0, "1.0"); self.scale_entry.pack(side="left", expand=True, fill="x", padx=(0, 5), ipady=5)
        self.unit_combo = ttk.Combobox(in_c, values=["cm", "mm", "㎛", "nm", "Å"], width=5)
        self.unit_combo.set("mm"); self.unit_combo.pack(side="right")

        tk.Button(self.sidebar, text="SAVE & EXPORT", font=self.font_bold, bg="#212529", fg="white", relief="flat", height=2, command=self.save_image).pack(side="bottom", fill="x")

    def setup_data_table(self, parent):
        f = tk.Frame(parent, bg="#FFFFFF")
        f.pack(fill="both", expand=True)
        cols = ("file_name", "result_name", "measured_values", "unit")
        self.tree = ttk.Treeview(f, columns=cols, show="headings", selectmode="extended")
        for c in cols: self.tree.heading(c, text=c.replace("_", " ").title()); self.tree.column(c, width=100)
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<Control-c>", self.copy_selected_rows)
        sb = ttk.Scrollbar(f, orient="vertical", command=self.tree.yview); self.tree.configure(yscrollcommand=sb.set); sb.pack(side="right", fill="y")

    def copy_selected_rows(self, event=None):
            selection = self.tree.selection()
            if not selection: return
            
            # 엑셀 붙여넣기 최적화: 컬럼 간은 탭(\t), 행 간은 줄바꿈(\n)으로 연결
            rows = []
            for item_id in selection:
                item_data = self.tree.item(item_id)["values"]
                rows.append("\t".join([str(x) for x in item_data]))
            
            clipboard_text = "\n".join(rows)
            
            # 클립보드 저장
            self.root.clipboard_clear()
            self.root.clipboard_append(clipboard_text)
            
            # 사용자 알림 (선택 사항: 너무 잦으면 삭제 가능)
            # messagebox.showinfo("Clipboard", f"{len(selection)} rows copied to clipboard.")

    def redraw_canvas(self):
        if self.cv_img is None: return
        self.canvas.delete("all"); self.canvas_res.delete("all")
        cw, ch = self.canvas.winfo_width(), self.canvas.winfo_height()
        if cw < 10 or ch < 10: return

        def _draw_single(cv_data, target_canvas):
            h, w, _ = cv_data.shape
            ratio = min(cw/w, ch/h)
            nw, nh = int(w*ratio), int(h*ratio)
            res = cv2.resize(cv_data, (nw, nh), interpolation=cv2.INTER_AREA)
            tk_img = ImageTk.PhotoImage(Image.fromarray(res))
            target_canvas.create_image(cw//2, ch//2, anchor="center", image=tk_img)
            return tk_img, ratio, (cw-nw)//2, (ch-nh)//2

        is_dual = self.cv_img_res is not None
        self._tk_img, self.img_ratio, self.offset_x, self.offset_y = _draw_single(self.cv_img, self.canvas)
        
        if is_dual:
            self._tk_img_res, _, _, _ = _draw_single(self.cv_img_res, self.canvas_res)
        else:
            if self.reference_line_data:
                p1, p2 = self.reference_line_data
                self.canvas.create_line(p1[0]*self.img_ratio+self.offset_x, p1[1]*self.img_ratio+self.offset_y, 
                                        p2[0]*self.img_ratio+self.offset_x, p2[1]*self.img_ratio+self.offset_y, fill=self.color_ref, width=3)
            for p1x, p1y, p2x, p2y, text in self.measurements:
                p1f, p2f = (p1x*self.img_ratio+self.offset_x, p1y*self.img_ratio+self.offset_y), (p2x*self.img_ratio+self.offset_x, p2y*self.img_ratio+self.offset_y)
                self.canvas.create_line(p1f[0], p1f[1], p2f[0], p2f[1], fill=self.color_meas, width=2)
                # 메인 UI에서도 가독성있게 그림자 효과
                self.canvas.create_text((p1f[0]+p2f[0])/2+1, (p1f[1]+p2f[1])/2-19, text=text, fill="black", font=("Segoe UI", 12, "bold"))
                self.canvas.create_text((p1f[0]+p2f[0])/2, (p1f[1]+p2f[1])/2-20, text=text, fill=self.color_ref, font=("Segoe UI", 12, "bold"))

    def load_view(self, p, mode):
        img = cv2.imread(p)
        if img is None: return
        rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        if mode == "ORIG":
            self.cv_img = rgb; self.cv_img_res = None
            self.canvas_res.pack_forget(); self.current_img_path = p
            self.measurements, self.points = [], []
        else:
            self.cv_img_res = rgb; self.canvas_res.pack(side="left", fill="both", expand=True) 
            filename = os.path.basename(p); parts = filename.split("-")
            if parts:
                orig_name_base = parts[0]; exts = ('.png', '.jpg', '.jpeg', '.tif', '.bmp')
                found = False
                for ext in exts:
                    test_p = os.path.join(self.image_folder, orig_name_base + ext)
                    if os.path.exists(test_p):
                        self.cv_img = cv2.cvtColor(cv2.imread(test_p), cv2.COLOR_BGR2RGB)
                        found = True; break
                if not found: self.cv_img = rgb
        self.redraw_canvas()

    def save_image(self):
        if self.cv_img is None or not self.measurements: return
        sp = os.path.join(self.image_folder, "Measure"); os.makedirs(sp, exist_ok=True)
        
        # PIL 변환
        pil_img = Image.fromarray(self.cv_img)
        draw = ImageDraw.Draw(pil_img)
        img_w, img_h = pil_img.size
        target_text_w = img_w / 3  # 글자 너비 목표: 이미지 가로의 1/3
        
        # 선 먼저 그리기 (레이어 최하단)
        l_thick = max(3, int(math.sqrt(img_w**2 + img_h**2) / 500))
        for p1x, p1y, p2x, p2y, _ in self.measurements:
            draw.line([(int(p1x), int(p1y)), (int(p2x), int(p2y))], fill=(255, 0, 0), width=l_thick)

        # 텍스트 그리기 (레이어 최상단 - 맨 앞으로 가져오기)
        nums = []
        for p1x, p1y, p2x, p2y, t in self.measurements:
            # 동적 폰트 크기 계산: 텍스트 가로 길이가 이미지의 1/3이 되도록 조정
            try:
                test_font = ImageFont.truetype("malgun.ttf", 100)
                # 구버전 Pillow 호환성 유지용 텍스트 너비 측정
                if hasattr(draw, 'textlength'):
                    curr_w = draw.textlength(t, font=test_font)
                else:
                    curr_w = test_font.getsize(t)[0]
                
                # 가로 1/3 비율에 맞춘 최종 폰트 사이즈 계산
                final_font_size = int(100 * (target_text_w / curr_w))
                font = ImageFont.truetype("malgun.ttf", final_font_size)
            except:
                font = ImageFont.load_default()

            # 텍스트 박스 높이 측정 (위치 오프셋용)
            if hasattr(draw, 'textbbox'):
                bbox = draw.textbbox((0, 0), t, font=font)
                th = bbox[3] - bbox[1]
            else:
                th = font.getsize(t)[1]

            # 위치 결정: 선 중앙 지점에서 글자 높이만큼 위로 (선과 겹침 방지)
            t_pos = (int((p1x + p2x) / 2 - target_text_w / 2), int((p1y + p2y) / 2 - th - l_thick - 5))
            
            # 외곽선 그리기 (뭉개짐 방지)
            off = max(2, int(img_w / 1000))
            for dx, dy in [(-off,-off), (off,-off), (-off,off), (off,off), (0, off), (0, -off), (off, 0), (-off, 0)]:
                draw.text((t_pos[0]+dx, t_pos[1]+dy), t, font=font, fill=(0, 0, 0))
            
            # 본문 텍스트 (노란색)
            draw.text(t_pos, t, font=font, fill=(255, 255, 0))
            nums.append("".join(c for c in t if (c.isdigit() or c == '.')))

        unit_safe = self.unit_combo.get().replace("㎛", "um").replace("Å", "A")
        ob = os.path.splitext(os.path.basename(self.current_img_path))[0]
        sn = f"{ob}-{unit_safe}-{'-'.join(nums)}.png"
        
        final_cv = cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)
        cv2.imwrite(os.path.join(sp, sn), final_cv)
        self.refresh_explorers()
        messagebox.showinfo("Success", f"Saved: {sn}")

    def refresh_explorers(self):
        if not self.image_folder: return
        exts = ('.png', '.jpg', '.jpeg', '.tif', '.bmp')
        orig = [f for f in os.listdir(self.image_folder) if f.lower().endswith(exts)]
        sp = os.path.join(self.image_folder, "Measure")
        saves = [f for f in os.listdir(sp) if f.lower().endswith(exts)] if os.path.exists(sp) else []
        if self.sort_mode == "NAME": orig.sort(); saves.sort()
        else:
            orig.sort(key=lambda x: os.path.getmtime(os.path.join(self.image_folder, x)), reverse=True)
            if saves: saves.sort(key=lambda x: os.path.getmtime(os.path.join(sp, x)), reverse=True)
        self._fill_explorer(self.explorer_orig, orig, self.image_folder, self.thumbs_orig, "ORIG", False)
        self._fill_explorer(self.explorer_saved, saves, sp, self.thumbs_saved, "SAVE", True)
        for i in self.tree.get_children(): self.tree.delete(i)
        for f in saves:
            parts = f.replace(".png", "").split("-")
            if len(parts) >= 3: self.tree.insert("", "end", values=(parts[0], f, ", ".join(parts[2:]), parts[1]))

    def _fill_explorer(self, frame, file_list, base_path, thumb_store, mode, show_delete):
        for w in frame.winfo_children(): w.destroy()
        thumb_store.clear()
        if self.view_type == "LIST":
            for f in file_list:
                full_p = os.path.join(base_path, f)
                try:
                    img = Image.open(full_p); img.thumbnail((55, 55)); ph = ImageTk.PhotoImage(img); thumb_store.append(ph)
                    it = tk.Frame(frame, bg="#FFFFFF", cursor="hand2"); it.pack(fill="x", pady=2, padx=5)
                    tk.Label(it, image=ph, bg="#FFFFFF").pack(side="left", padx=5, pady=5)
                    lbl = tk.Label(it, text=f, bg="#FFFFFF", font=self.font_main, anchor="w", wraplength=400); lbl.pack(side="left", fill="x", expand=True)
                    if show_delete:
                        db = tk.Label(it, text="✕", bg="#FFFFFF", fg="#ADB5BD", font=("Segoe UI", 11), width=3)
                        db.pack(side="right", padx=10); db.bind("<Button-1>", lambda e, p=full_p, n=f: self.trigger_delete(p, n))
                    for w in [it, lbl]: w.bind("<Button-1>", lambda e, p=full_p, m=mode: self.load_view(p, m))
                except: continue
        else:
            g_c = tk.Frame(frame, bg="#FFFFFF"); g_c.pack(fill="both", expand=True, padx=5, pady=5)
            for i, f in enumerate(file_list):
                full_p = os.path.join(base_path, f)
                try:
                    img = Image.open(full_p); img.thumbnail((110, 110)); ph = ImageTk.PhotoImage(img); thumb_store.append(ph)
                    item = tk.Frame(g_c, bg="#FFFFFF", cursor="hand2", width=120, height=120); item.grid(row=i//3, column=i%3, padx=8, pady=8); item.pack_propagate(False)
                    img_l = tk.Label(item, image=ph, bg="#FFFFFF"); img_l.pack(expand=True); tp = ToolTip(img_l, f)
                    img_l.bind("<Enter>", lambda e, t=tp, it=item: [t.show_tip(), it.configure(bg="#F8F9FA")])
                    img_l.bind("<Leave>", lambda e, t=tp, it=item: [t.hide_tip(), it.configure(bg="#FFFFFF")])
                    img_l.bind("<Button-1>", lambda e, p=full_p, m=mode: self.load_view(p, m))
                    if show_delete:
                        db = tk.Label(item, text="✕", bg="#FFFFFF", fg="#ADB5BD", font=("Segoe UI", 10))
                        db.place(relx=1.0, x=-2, y=2, anchor="ne"); db.bind("<Button-1>", lambda e, p=full_p, n=f: self.trigger_delete(p, n))
                except: continue

    def _on_canvas_resize(self, event):
        if self._resize_timer: self.root.after_cancel(self._resize_timer)
        self._resize_timer = self.root.after(15, self.redraw_canvas)

    def load_folder(self):
        p = filedialog.askdirectory()
        if p: self.image_folder = p; self.path_entry.delete(0, tk.END); self.path_entry.insert(0, p); self.refresh_explorers()
    def change_view(self, t): self.view_type = t; self.refresh_explorers()
    def change_sort(self, m): self.sort_mode = m; self.refresh_explorers()
    def trigger_delete(self, p, n):
        if messagebox.askyesno("Delete", f"Delete '{n}'?"):
            try: os.remove(p); self.refresh_explorers()
            except: pass
    def on_click(self, event):
        if self.cv_img is None or self.cv_img_res is not None: return 
        if not self.points: self.points.append((event.x, event.y))
        else:
            p1 = self.points[0]; nx, ny = (self.get_straight_coords(p1, event.x, event.y) if self.mode == "SCALE" else (event.x, event.y))
            dist = math.sqrt((nx-p1[0])**2 + (ny-p1[1])**2) / self.img_ratio
            if self.mode == "SCALE":
                self.scale_pixel = dist; self.reference_line_data = (((p1[0]-self.offset_x)/self.img_ratio, (p1[1]-self.offset_y)/self.img_ratio), ((nx-self.offset_x)/self.img_ratio, (ny-self.offset_y)/self.img_ratio)); self.mode = "MEASURE"
            else:
                try: val = float(self.scale_entry.get())
                except: val = 1.0
                rl = (dist / self.scale_pixel) * val
                self.measurements.append(((p1[0]-self.offset_x)/self.img_ratio, (p1[1]-self.offset_y)/self.img_ratio, (nx-self.offset_x)/self.img_ratio, (ny-self.offset_y)/self.img_ratio, f"{rl:.2f}{self.unit_combo.get()}"))
            self.points = []; self.redraw_canvas()
    def on_mouse_move(self, event):
        if len(self.points) == 1:
            if self.temp_line: self.canvas.delete(self.temp_line)
            p1 = self.points[0]; nx, ny = (self.get_straight_coords(p1, event.x, event.y) if self.mode == "SCALE" else (event.x, event.y))
            self.temp_line = self.canvas.create_line(p1[0], p1[1], nx, ny, fill=self.color_ref if self.mode=="SCALE" else self.color_meas, width=2, dash=(6,4))
    def _on_mousewheel(self, event):
        try:
            tab = self.tabControl.index(self.tabControl.select())
            target = self.canvas_orig if tab == 0 else (self.canvas_saved if tab == 1 else None)
            if target: target.yview_scroll(int(-1*(event.delta/120)), "units")
        except: pass
    def create_explorer_widget(self, parent):
        c = tk.Canvas(parent, bg="#FFFFFF", highlightthickness=0); s = tk.Scrollbar(parent, orient="vertical", command=c.yview); f = tk.Frame(c, bg="#FFFFFF")
        c.create_window((0,0), window=f, anchor="nw", tags="inner_frame"); c.configure(yscrollcommand=s.set); s.pack(side="right", fill="y"); c.pack(side="left", fill="both", expand=True)
        f.bind("<Configure>", lambda e: c.configure(scrollregion=c.bbox("all"))); c.bind("<Configure>", lambda e: c.itemconfig("inner_frame", width=e.width))
        return f, c
    def get_straight_coords(self, p1, x2, y2): return (x2, p1[1]) if abs(x2-p1[0]) > abs(y2-p1[1]) else (p1[0], y2)
    def set_scale_mode(self): self.mode = "SCALE"
    def undo_last_measurement(self, e=None):
        if not self.points and self.measurements: self.measurements.pop(); self.redraw_canvas()

if __name__ == "__main__":
    root = tk.Tk(); app = ModernParticleMeasurer(root); root.mainloop()