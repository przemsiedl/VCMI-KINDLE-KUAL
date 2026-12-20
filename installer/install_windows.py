#!/usr/bin/env python3
"""Windows installer for a locally supplied copy of Heroes III."""
import argparse
import datetime
import json
from pathlib import Path
import queue
import runpy
import shutil
import sys
import tempfile
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import uuid
import xml.etree.ElementTree as ET
import zipfile

FROZEN=getattr(sys,"frozen",False)
HOME=Path(sys.executable).resolve().parent if FROZEN else Path(__file__).resolve().parents[1]
TOOLS=(Path(sys._MEIPASS) if FROZEN else HOME)/"tools"
VERSION="1.0.2"
APP_ID="vcmi-kindle"
REQUIRED=("config.xml","menu.json","bin/launch-vcmi.sh","engine/vcmiclient",
          "profile/data/vcmi/Data/H3bitmap.lod","profile/data/vcmi/Data/H3sprite.lod",
          "setup/eink/eink-Content.zip","setup/eink/eink-Slow.zip",
          "engine/Mods/eink-white-cursors/mod.json","engine/Mods/eink-map-flags/Content.zip")


def is_link(path):
    return path.is_symlink() or getattr(path,"is_junction",lambda:False)()


def identify(path):
    if is_link(path) or not path.is_dir():
        return None
    config=path/"config.xml"
    try:
        if config.is_symlink() or config.stat().st_size>64000:
            return None
        return ET.parse(config).findtext("information/id")
    except (OSError,ET.ParseError):
        return None


def source_payload():
    base = Path(sys._MEIPASS) if FROZEN else HOME
    for path in (base / ("vcmi-kindle" if FROZEN else "extension"),):
        if identify(path)==APP_ID and (path/"bin/launch-vcmi.sh").is_file():
            return path
    raise ValueError("Installer files are missing or damaged. Get a fresh copy of the installer.")


def game_data(game):
    probe=runpy.run_path(str(TOOLS/"prepare-game-data.py"))
    folder=probe["case_path"](game,"Data")
    for name in probe["REQUIRED"]:
        p=probe["case_path"](folder,name)
        if not p.is_file() or p.is_symlink():
            raise ValueError(f"Missing original game file: {name}")
        with p.open("rb") as f:
            if f.read(4)!=b"LOD\0":
                raise ValueError(f"{name} is not a Heroes III data archive.")
    return probe


def plan(game,extensions):
    if not game.is_dir():
        raise ValueError("Choose the folder that contains the game's Data and Maps folders.")
    if not extensions.is_dir() or extensions.name.casefold()!="extensions":
        raise ValueError("Choose the existing 'extensions' folder on the Kindle.")
    if is_link(extensions):
        raise ValueError("Choose the actual extensions directory, not a link.")
    game=game.resolve()
    extensions=extensions.resolve()
    payload=source_payload().resolve()
    if any(v==extensions or v in extensions.parents or extensions in v.parents for v in (payload,game)):
        raise ValueError("Use separate folders for the ZIP, source game and Kindle extensions.")
    probe=game_data(game)
    matches=[p for p in extensions.iterdir() if identify(p)==APP_ID]
    if len(matches)>1:
        raise ValueError("More than one VCMI for Kindle installation was found. Keep just one before updating.")
    dest=matches[0] if matches else extensions/APP_ID
    if (dest.exists() or is_link(dest)) and not matches:
        raise ValueError("A different extension already uses the folder vcmi-kindle; nothing was overwritten.")
    stage_parent=extensions.parent
    if stage_parent==extensions:
        raise ValueError("No writable parent beside extensions.")
    return game,extensions,payload,dest,bool(matches),probe


def verified_copy(source,destination):
    if not source.exists():
        return
    if is_link(source) or not source.is_dir():
        raise ValueError(f"Cannot safely copy directory: {source.name}")
    for child in source.rglob("*"):
        if is_link(child):
            raise ValueError(f"Cannot safely copy links in {source.name}")
    shutil.copytree(source,destination,dirs_exist_ok=True)


def install(game,extensions,allow_update=False,progress=lambda _:None):
    game,extensions,payload,dest,updating,probe=plan(game,extensions)
    if updating and not allow_update:
        raise FileExistsError("An existing installation needs update confirmation.")
    progress("Copying the extension to a temporary folder…")
    pending=None
    with tempfile.TemporaryDirectory(prefix=".vcmi-kindle-install-",dir=extensions.parent) as tmp:
        stage=Path(tmp).resolve()
        if stage.parent!=extensions.parent:
            raise OSError("Temporary directory is outside the Kindle volume.")
        fresh=stage/"vcmi-kindle"
        def exclude(dirname,names):
            here=Path(dirname)
            if here==payload:
                return {"profile","vcmi.log","vcmi-smoke.log","vcmi-startup.log","input-trace.jsonl"} & set(names)
            return ()
        shutil.copytree(payload,fresh,ignore=exclude)
        progress("Importing Heroes III data and generating the E Ink assets…")
        scratch=stage/"assets"
        scratch.mkdir()
        probe["archives"](game,fresh,scratch,False)
        if updating:
            progress("Preserving saves and settings…")
            profile=dest/"profile"
            if is_link(profile):
                raise ValueError("Existing profile is a link; refusing to overwrite the installation.")
            for name in ("config","config-static","config-slow"):
                verified_copy(profile/name,fresh/"profile"/name)
            verified_copy(profile/"data/vcmi/Saves",fresh/"profile/data/vcmi/Saves")
        progress("Verifying the installation…")
        for name in REQUIRED:
            p=fresh/name
            if not p.is_file() or p.stat().st_size==0:
                raise ValueError(f"Installation is missing {name}")
        for name in ("eink-Content.zip","eink-Slow.zip"):
            with zipfile.ZipFile(fresh/"setup/eink"/name) as z:
                if z.testzip():
                    raise ValueError(f"Installation archive could not be verified: {name}")
        if identify(fresh)!=APP_ID or dest.parent!=extensions:
            raise OSError("Installation path did not pass validation.")
        progress("Adding VCMI for Kindle to KUAL…")
        if updating:
            if identify(dest)!=APP_ID:
                raise OSError("Existing installation changed during setup; retry.")
            backups=extensions.parent/"vcmi-kindle-backups"
            backups.mkdir(exist_ok=True)
            if is_link(backups) or backups.resolve().parent!=extensions.parent:
                raise OSError("Unsafe backup directory.")
            stamp=datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
            pending=backups/(dest.name+"-"+stamp+"-"+uuid.uuid4().hex[:6])
            dest.rename(pending)
        try:
            if dest.exists():
                raise FileExistsError("The destination appeared during installation; nothing was overwritten.")
            fresh.rename(dest)
        except Exception:
            if pending is not None and not dest.exists():
                pending.rename(dest)
            raise
    return {"extension":str(dest),"backup":str(pending) if pending else None,
            "version":VERSION}


def window():
    ui=tk.Tk()
    ui.title("Install VCMI for Kindle")
    ui.geometry("660x320")
    ui.minsize(580,310)
    panel=ttk.Frame(ui,padding=22)
    panel.pack(fill="both",expand=True)
    panel.columnconfigure(0,weight=1)
    ttk.Label(panel,text="Install VCMI for Kindle",font=("Segoe UI",18,"bold")).grid(row=0,column=0,columnspan=2,sticky="w")
    ttk.Label(panel,text="Connect your Kindle by USB and choose both folders.",wraplength=560).grid(row=1,column=0,columnspan=2,sticky="w",pady=(4,14))
    game=tk.StringVar()
    ext=tk.StringVar()
    status=tk.StringVar(value="Ready")
    controls=[]
    for row,title,var in ((2,"Heroes III installation (contains Data and Maps)",game),
                          (4,"Kindle extensions folder",ext)):
        ttk.Label(panel,text=title).grid(row=row,column=0,columnspan=2,sticky="w")
        entry=ttk.Entry(panel,textvariable=var)
        entry.grid(row=row+1,column=0,sticky="ew",pady=(3,10))
        def pick(v=var):
            pick_path=filedialog.askdirectory(parent=ui,mustexist=True)
            if pick_path:
                v.set(pick_path)
        browse=ttk.Button(panel,text="Browse…",command=pick)
        browse.grid(row=row+1,column=1,padx=(8,0),pady=(3,10))
        controls.extend((entry,browse))
    bar=ttk.Progressbar(panel,mode="indeterminate")
    bar.grid(row=6,column=0,columnspan=2,sticky="ew",pady=(6,8))
    ttk.Label(panel,textvariable=status,wraplength=550).grid(row=7,column=0,sticky="w")
    messages=queue.SimpleQueue()
    working=False
    def busy(value):
        nonlocal working
        working=value
        for ctl in controls:
            ctl.configure(state="disabled" if value else "normal")
        if value:
            bar.start(16)
        else:
            bar.stop()
    def finish_check():
        try:
            while True:
                kind,payload=messages.get_nowait()
                if kind=="progress":
                    status.set(payload)
                elif kind=="error":
                    busy(False)
                    status.set("Installation did not complete.")
                    messagebox.showerror("Could not install",payload,parent=ui)
                else:
                    busy(False)
                    status.set("Installed. Eject your Kindle and open KUAL.")
                    extra="\n\nPrevious version backed up at:\n"+payload["backup"] if payload["backup"] else ""
                    messagebox.showinfo("Installation complete","Safely eject your Kindle. Open KUAL → VCMI for Kindle."+extra,parent=ui)
        except queue.Empty:
            pass
        ui.after(100,finish_check)
    def start():
        if not game.get().strip() or not ext.get().strip():
            messagebox.showerror("Choose both folders","Select the Heroes III installation and Kindle extensions folders.",parent=ui)
            return
        src,dst=Path(game.get().strip()),Path(ext.get().strip())
        try:
            updating=plan(src,dst)[4]
        except (ValueError,OSError) as exc:
            messagebox.showerror("Check the selected folders",str(exc),parent=ui)
            return
        if updating and not messagebox.askyesno("Update existing installation?",
            "The previous version will be backed up. Saves and settings will be copied into the update.",parent=ui):
            return
        busy(True)
        def work():
            try:
                result=install(src,dst,updating,lambda m:messages.put(("progress",m)))
                messages.put(("done",result))
            except Exception as exc:
                messages.put(("error",str(exc)))
        threading.Thread(target=work,daemon=False).start()
    button=ttk.Button(panel,text="Install",command=start)
    controls.append(button)
    button.grid(row=7,column=1,sticky="e",padx=(8,0))
    ui.protocol("WM_DELETE_WINDOW",lambda: messagebox.showinfo("Installation running","Wait for installation to finish before unplugging the Kindle.",parent=ui) if working else ui.destroy())
    ui.after(100,finish_check)
    ui.mainloop()


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--game",type=Path)
    ap.add_argument("--extensions",type=Path)
    ap.add_argument("--replace",action="store_true")
    ap.add_argument("--report",type=Path)
    opt=ap.parse_args()
    if opt.game is None and opt.extensions is None:
        window()
    elif opt.game is not None and opt.extensions is not None:
        try:
            result=install(opt.game,opt.extensions,opt.replace)
            body={"ok":True,**result}
            status=0
        except Exception as exc:
            body={"ok":False,"error":str(exc)}
            status=1
        if opt.report:
            opt.report.write_text(json.dumps(body,indent=2)+"\n",encoding="utf-8")
        elif sys.stdout:
            print(json.dumps(body))
        raise SystemExit(status)
    else:
        ap.error("Both --game and --extensions are required.")
