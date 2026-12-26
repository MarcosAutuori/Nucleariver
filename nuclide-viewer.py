#!/usr/bin/python3
"""Visualizador Linux de imagens grandes: arrasto esquerdo = pan,
arrasto central horizontal = zoom. Clique simples não altera a imagem."""
import argparse
import hashlib
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from threading import Thread, Event
from queue import Queue, Empty
from functools import lru_cache
from xml.etree import ElementTree as ET

from PIL import Image, ImageTk

TILE = 512

def prepare(source, cancel=None):
    source = source.resolve(strict=True)
    stat = source.stat()
    identity = f"{source}|{stat.st_size}|{stat.st_mtime_ns}|v1"
    key = hashlib.sha256(identity.encode()).hexdigest()[:24]
    cache = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
    cache = cache / "nuclide-viewer"
    cache.mkdir(parents=True, exist_ok=True)
    folder = cache / key
    dzi = folder / "image.dzi"
    if not (dzi.is_file() and (folder / "image_files").is_dir()):
        if not shutil.which("vips"):
            raise RuntimeError("Instale libvips-tools (sudo apt install libvips-tools).")
        print("Preparando a pirâmide de imagem (somente no primeiro uso)...", flush=True)
        temporary = Path(tempfile.mkdtemp(prefix="tiles-", dir=cache))
        try:
            command = ["vips", "dzsave", str(source), str(temporary/"image"),
                       "--layout", "dz", "--tile-size", str(TILE),
                       "--overlap", "0", "--depth", "onepixel",
                       "--suffix", ".png"]
            with subprocess.Popen(command, stderr=subprocess.PIPE) as process:
                # Read diagnostics continuously in a helper thread to avoid pipe deadlock.
                errors = []
                reader = Thread(target=lambda: errors.append(process.stderr.read()), daemon=True)
                reader.start()
                while process.poll() is None:
                    if cancel is not None:
                        if cancel.wait(0.1):
                            process.terminate()
                            try:
                                process.wait(timeout=3)
                            except subprocess.TimeoutExpired:
                                process.kill()
                                process.wait()
                            reader.join()
                            raise InterruptedError("Preparação cancelada.")
                    else:
                        try:
                            process.wait(timeout=0.1)
                        except subprocess.TimeoutExpired:
                            pass
                reader.join()
                if process.returncode:
                    detail = errors[0].decode(errors="replace").strip() if errors else ""
                    raise RuntimeError("Não foi possível preparar a imagem. " + detail)
            if cancel is not None and cancel.is_set():
                raise InterruptedError("Preparação cancelada.")
            if folder.exists():
                if not (dzi.is_file() and (folder/"image_files").is_dir()):
                    raise RuntimeError(f"Cache incompleto em {folder}. Remova-o e tente novamente.")
            else:
                temporary.rename(folder)
        finally:
            if temporary.exists():
                shutil.rmtree(temporary)
    return dzi

class Pyramid:
    def __init__(self, dzi):
        meta=ET.parse(dzi).getroot()
        size=next(e for e in meta if e.tag.split("}")[-1]=="Size")
        self.width, self.height=int(size.attrib["Width"]), int(size.attrib["Height"])
        self.tile_size=int(meta.attrib["TileSize"])
        self.format=meta.attrib["Format"]
        self.max_level=math.ceil(math.log2(max(self.width, self.height)))
        self.dir=dzi.parent/(dzi.stem+"_files")

    @lru_cache(maxsize=64)
    def tile(self, level, x, y):
        with Image.open(self.dir/str(level)/f"{x}_{y}.{self.format}") as im:
            return im.convert("RGB")

    def render(self, width, height, x, y, zoom):
        frame=Image.new("RGB", (width, height), "#101010")
        level=max(0,min(self.max_level, self.max_level+math.ceil(math.log2(zoom))))
        factor=2**(self.max_level-level)
        display_scale=zoom*factor
        tw=math.ceil(self.width/factor)
        th=math.ceil(self.height/factor)
        ts=self.tile_size
        step=display_scale*ts
        first_x=max(0,math.floor(-x/step))
        last_x=min(math.ceil(tw/ts),math.ceil((width-x)/step))
        first_y=max(0,math.floor(-y/step))
        last_y=min(math.ceil(th/ts),math.ceil((height-y)/step))
        for j in range(first_y,last_y):
            for i in range(first_x,last_x):
                tile=self.tile(level,i,j)
                left=round(x+i*step)
                top=round(y+j*step)
                right=round(x+(i*ts+tile.width)*display_scale)
                bottom=round(y+(j*ts+tile.height)*display_scale)
                # Resize only the visible portion, even at extreme zoom.
                l,t,r,b=max(0,left),max(0,top),min(width,right),min(height,bottom)
                if r<=l or b<=t or right<=left or bottom<=top:
                    continue
                box=((l-left)*tile.width/(right-left),
                     (t-top)*tile.height/(bottom-top),
                     (r-left)*tile.width/(right-left),
                     (b-top)*tile.height/(bottom-top))
                part=tile.resize((r-l,b-t),getattr(Image,"Resampling",Image).BILINEAR,box)
                frame.paste(part,(l,t))
        return frame

class Viewer:
    def __init__(self,root,pyramid):
        self.root=root
        self.pyramid=pyramid
        self.canvas=tk.Canvas(root,borderwidth=0,highlightthickness=0,bg="#101010")
        self.canvas.pack(fill="both",expand=True)
        self.canvas.focus_set()
        self.image=self.canvas.create_image(0,0,anchor="nw")
        self.photo=None
        self.zoom=None
        self.x=self.y=0.0
        self.gesture=None
        self.pending=None
        self.canvas.bind("<Configure>",self.configure)
        for button in (1,2):
            self.canvas.bind(f"<ButtonPress-{button}>",lambda e,b=button:self.start(e,b))
            self.canvas.bind(f"<B{button}-Motion>",lambda e,b=button:self.move(e,b))
            self.canvas.bind(f"<ButtonRelease-{button}>",lambda e,b=button:self.end(e,b))
        for event in ("<Button-3>","<Button-4>","<Button-5>","<MouseWheel>"):
            self.canvas.bind(event,lambda e:"break")
        root.bind("<Escape>",lambda e:root.destroy())
        root.protocol("WM_DELETE_WINDOW",root.destroy)

    def configure(self,event):
        if event.width<=1 or event.height<=1:
            return
        if self.zoom is None:
            if self.pending is not None:
                self.root.after_cancel(self.pending)
            self.pending=self.root.after(150,self.draw)
        else:
            self.schedule()

    def start(self,e,button):
        if self.gesture is None and self.zoom is not None:
            self.gesture=(button,e.x,e.y,self.x,self.y,self.zoom)
        return "break"

    def move(self,e,button):
        if not self.gesture or self.gesture[0]!=button:
            return "break"
        _,px,py,x,y,z=self.gesture
        if button==1:
            self.x=x+e.x-px
            self.y=y+e.y-py
        else:
            exponent=max(-20,min(20,(e.x-px)/180))
            new_z=max(self.min_zoom,min(self.max_zoom,z*2**exponent))
            self.x=px+(x-px)*new_z/z
            self.y=py+(y-py)*new_z/z
            self.zoom=new_z
        self.schedule()
        return "break"

    def end(self,e,button):
        if self.gesture and self.gesture[0]==button:
            self.gesture=None
        # No zoom reset, navigation, recenter, or action on click.
        return "break"

    def schedule(self):
        if self.pending is None:
            self.pending=self.root.after(16,self.draw)

    def draw(self):
        self.pending=None
        w,h=self.canvas.winfo_width(),self.canvas.winfo_height()
        if w<=1 or h<=1:
            return
        if self.zoom is None:
            self.zoom=min(w/self.pyramid.width,h/self.pyramid.height)
            self.min_zoom=min(self.zoom/16,0.001)
            self.max_zoom=max(self.zoom,16.0)
            self.x=(w-self.pyramid.width*self.zoom)/2
            self.y=(h-self.pyramid.height*self.zoom)/2
        frame=self.pyramid.render(w,h,self.x,self.y,self.zoom)
        self.photo=ImageTk.PhotoImage(frame,master=self.root)
        self.canvas.itemconfigure(self.image,image=self.photo)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("imagem",type=Path,nargs="?",help="Arquivo de imagem (opcional)")
    args=parser.parse_args()

    try:
        root=tk.Tk(className="NuclideViewer")
    except tk.TclError as error:
        print(f"Erro: {error}",file=sys.stderr)
        return 1
    root.withdraw()
    root.title("Nuclide Viewer")
    try:
        icons = [tk.PhotoImage(file=f"/usr/share/icons/hicolor/{size}x{size}/apps/nuclide-viewer.png")
                 for size in (32, 48, 64, 128, 256)]
        root.iconphoto(True, *icons)
        root._nuclide_icons = icons
    except tk.TclError:
        pass
    source=args.imagem
    if source is None:
        name=filedialog.askopenfilename(
            parent=root,title="Abrir imagem — Nuclide Viewer",
            initialdir=str(Path.home()),
            filetypes=[("Imagens","*.png *.jpg *.jpeg *.tif *.tiff *.webp *.bmp *.gif"),
                       ("Todos os arquivos","*")])
        if not name:
            root.destroy()
            return 0
        source=Path(name)

    cancel=Event()
    results=Queue()
    status={"code":0}
    root.geometry("440x140")
    root.resizable(False,False)
    root.deiconify()
    body=ttk.Frame(root,padding=20)
    body.pack(expand=True,fill="both")
    label=ttk.Label(body,text="Preparando a imagem…",font=("TkDefaultFont",12,"bold"))
    label.pack(anchor="w")
    detail=ttk.Label(body,text="A primeira abertura pode demorar.")
    detail.pack(anchor="w",pady=(6,10))
    bar=ttk.Progressbar(body,mode="indeterminate")
    bar.pack(fill="x")
    bar.start(12)

    def stop():
        cancel.set()
        label.configure(text="Cancelando…")
        detail.configure(text="Aguarde a interrupção da preparação.")
    root.protocol("WM_DELETE_WINDOW",stop)
    root.bind("<Escape>",lambda e:stop())

    def worker():
        try:
            result=Pyramid(prepare(source,cancel))
            results.put(("ok",result))
        except Exception as error:
            results.put(("error",error))
    Thread(target=worker,daemon=True).start()

    def poll():
        try:
            kind,value=results.get_nowait()
        except Empty:
            root.after(50,poll)
            return
        bar.stop()
        if cancel.is_set():
            root.destroy()
            return
        if kind=="error":
            status["code"]=1
            print(f"Erro: {value}",file=sys.stderr)
            messagebox.showerror("Nuclide Viewer",str(value),parent=root)
            root.destroy()
            return
        body.destroy()
        root.resizable(True,True)
        root.unbind("<Escape>")
        root.attributes("-fullscreen",True)
        root.update_idletasks()
        Viewer(root,value)
    root.after(50,poll)
    root.mainloop()
    return status["code"]

if __name__=="__main__":
    raise SystemExit(main())
