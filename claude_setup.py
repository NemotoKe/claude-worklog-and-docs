#!/usr/bin/env python3
"""Claude Code 用の文書執筆・作業記録・現在地マップ。Python 3.9+、macOS / WSL / Linux。
python3 claude_setup.py install      既存設定を退避し、個人用の設定に追加
python3 claude_setup.py check        ファイルと登録状況を点検
python3 claude_setup.py html         現在地のHTMLを生成して開く
python3 claude_setup.py map          作業ディレクトリから現在地の図を出力
python3 claude_setup.py status       現在地を表示
python3 claude_setup.py history      最新セッションの作業履歴を表示
python3 claude_setup.py uninstall    追加分を解除。変更済みファイルとログは保持

参考（文章は本ツール用に新規作成）
https://developers.freee.co.jp/entry/freee-qa-advent-calendar2026-day9
https://github.com/ayghri/i-have-adhd/blob/main/skills/i-have-adhd/SKILL.md
https://code.claude.com/docs/en/hooks
https://code.claude.com/docs/en/skills
https://code.claude.com/docs/en/memory
"""
import argparse
import datetime
import fcntl
import json
import os
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT=Path(os.environ.get("CLAUDE_CONFIG_DIR") or str(Path.home()/".claude")).expanduser().resolve()
SETTINGS=ROOT/"settings.json"
RUNTIME=ROOT/"hooks"/"claude_work.py"
# Only these hooks are added. A failure never grants tool permissions.
EVENTS=("SessionStart","UserPromptExpansion","PostToolUse","PostToolUseFailure","Stop","StopFailure","Interrupt","SessionEnd")
MATCHERS={"UserPromptExpansion": "^where$"}

SOURCE = Path(__file__).resolve().parent
FILE_PATHS = (
    "skills/write-docs/SKILL.md",
    "skills/write-docs/references/design.md",
    "skills/write-docs/references/diagrams.md",
    "skills/write-docs/references/handoff.md",
    "skills/write-docs/references/howto.md",
    "skills/write-docs/references/pr.md",
    "skills/write-docs/references/report.md",
    "skills/write-docs/references/requirements.md",
    "skills/write-docs/references/rewrite.md",
    "skills/where/SKILL.md",
    "skills/where/page.html",
    "rules/claude-work-replies.md",
    "hooks/claude_work.py",
)
FILES = {name: (SOURCE / name).read_text(encoding="utf-8") for name in FILE_PATHS}


def fail(message):
    raise RuntimeError(message)
def parse_pairs(pairs):
    obj={}
    for k,v in pairs:
        if k in obj:
            fail("設定内のキーが重複しています。既存の設定は変更していません。")
        obj[k]=v
    return obj
def atomic(p,content):
    p.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd,t=tempfile.mkstemp(dir=str(p.parent))
    try:
        with os.fdopen(fd,"wb") as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        os.replace(t,p)
    finally:
        if os.path.exists(t):
            os.unlink(t)
def get_settings():
    if SETTINGS.is_symlink():
        fail("settings.json がシンボリックリンクのため更新を見送りました。")
    raw=SETTINGS.read_bytes() if SETTINGS.exists() else None
    try:
        obj=json.loads(raw.decode("utf-8-sig"),object_pairs_hook=parse_pairs) if raw is not None else {}
    except (UnicodeError,ValueError):
        fail("settings.json が標準のJSONではありません。コメント、末尾カンマ、文字コードを確認してください。")
    if not isinstance(obj,dict) or not isinstance(obj.get("hooks",{}),dict):
        fail("settings.json の形式を確認してください。")
    return raw,obj
def command():
    return shlex.join([sys.executable,"-I",str(RUNTIME),"hook"])
def mine(handler):
    if not isinstance(handler,dict) or handler.get("type")!="command":
        return False
    try:
        tokens=shlex.split(handler.get("command") or "")
    except (ValueError,TypeError):
        return False
    return len(tokens)==4 and tokens[1:]==["-I",str(RUNTIME),"hook"]
def adjust(obj,mode):
    root=obj.get("hooks",{})
    errors=[]
    for name in EVENTS:
        groups=root.get(name,[])
        if not isinstance(groups,list):
            fail("フック設定の配列を確認してください。 "+name)
        keep=[]
        found=[]
        for group in groups:
            if not isinstance(group,dict) or not isinstance(group.get("hooks",[]),list):
                fail("フックの形式を確認してください。 "+name)
            handlers=group.get("hooks",[])
            owned=[h for h in handlers if mine(h)]
            if not owned:
                keep.append(group)
                continue
            if mode=="check" and name in MATCHERS and group.get("matcher")!=MATCHERS[name]:
                errors.append(name)
            found+=owned
            rest=[h for h in handlers if not mine(h)]
            if rest:
                keep.append(dict(group,hooks=rest))
        if mode=="check":
            if len(found)!=1 or not os.access(shlex.split(found[0]["command"])[0],os.X_OK):
                errors.append(name)
            continue
        if mode=="install":
            entry={"hooks":[{"type":"command","command":command(),"timeout":10}]}
            if name in MATCHERS:
                entry["matcher"]=MATCHERS[name]
            keep.append(entry)
        if keep:
            root[name]=keep
        elif found:
            root.pop(name,None)
    if root:
        obj["hooks"]=root
    elif "hooks" in obj and mode=="uninstall":
        del obj["hooks"]
    return errors
def inspect_files(mode):
    changes={}
    for rel,body in FILES.items():
        file=ROOT/rel
        q=file
        while q!=ROOT:
            if q.is_symlink():
                fail("リンク先は自動変更しません。 "+str(q))
            q=q.parent
        have=file.read_bytes() if file.is_file() else None
        want=body.encode("utf-8")
        if mode=="check":
            if have!=want:
                print("ファイルが未導入または変更済み",file)
                changes[file]=None
        elif mode=="install":
            if have is not None and have!=want or (file.exists() and not file.is_file()):
                fail("同名ファイルがあるため上書きせずに中止しました。 "+str(file))
            if have is None:
                changes[file]=want
        elif have==want:
            changes[file]=None
        elif have is not None:
            print("編集済みのため残します。",file)
    return changes
def configure(mode):
    raw,obj=get_settings()
    before=json.dumps(obj,sort_keys=True)
    issues=adjust(obj,mode)
    changes=inspect_files(mode)
    if mode=="check":
        if issues:
            print("フックの登録またはPythonの場所を確認してください。",", ".join(issues))
        if obj.get("disableAllHooks") or obj.get("allowManagedHooksOnly"):
            fail("個人用フックが無効です。")
        if changes or issues:
            fail("設定に差があります。")
        print("設定を確認しました。2スキル、返信ルール、作業記録フック。Claude Code 内の有効状態は /hooks で確認できます。")
        return
    if mode=="install" and (obj.get("disableAllHooks") or obj.get("allowManagedHooksOnly")):
        fail("フックの利用が制限されています。設定を変更しませんでした。")
    different=before!=json.dumps(obj,sort_keys=True)
    if not changes and not different:
        print("すでに設定済みです。" if mode=="install" else "追加分はありません。")
        return
    backup=None
    if different and raw is not None:
        destination=ROOT/"worklog-backups"
        if destination.is_symlink():
            fail("バックアップ先にリンクは使えません。")
        backup=destination/("settings-"+datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")+".json")
        atomic(backup,raw)
    old={}
    try:
        for path,b in changes.items():
            old[path]=path.read_bytes() if path.exists() else None
            if b is None:
                path.unlink()
            else:
                atomic(path,b)
        if different:
            if (SETTINGS.read_bytes() if SETTINGS.exists() else None)!=raw:
                fail("設定が更新されたため中止しました。もう一度実行してください。")
            atomic(SETTINGS,(json.dumps(obj,ensure_ascii=False,indent=2)+"\n").encode("utf-8"))
    except BaseException:
        for path,b in reversed(list(old.items())):
            if b is not None:
                atomic(path,b)
            elif path.is_file():
                path.unlink()
        raise
    if backup:
        print("元の設定の控え",backup)
    if mode=="install":
        print("導入しました。Claude Code の新しい会話で /write-docs と /where を使えます。")
        print("個人用の作業記録",ROOT/"worklog")
    else:
        for d in ("skills/write-docs/references","skills/write-docs","skills/where"):
            try:
                (ROOT/d).rmdir()
            except OSError:
                pass
        print("追加した設定を解除しました。記録とバックアップは残しています。")
def main():
    os.umask(0o077)
    parser=argparse.ArgumentParser(description="Claude Code用の文書執筆と作業記録。指定しない場合は何も変更しません。")
    parser.add_argument("mode",choices=("install","uninstall","check","status","history","map","html"),nargs="?")
    args=parser.parse_args()
    if not args.mode:
        parser.print_help()
        return
    if sys.version_info<(3,9):
        fail("Python 3.9 以上が必要です。")
    if args.mode in ("map","status","history","html"):
        if not RUNTIME.is_file() or RUNTIME.read_bytes()!=FILES["hooks/claude_work.py"].encode():
            fail("作業記録用ファイルが未導入または変更済みです。")
        raise SystemExit(subprocess.call([sys.executable,"-I",str(RUNTIME),args.mode]))
    if args.mode=="install":
        ROOT.mkdir(parents=True,mode=0o700,exist_ok=True)
    if not ROOT.is_dir():
        if args.mode=="uninstall":
            print("追加分はありません。")
            return
        fail("未導入です。")
    lock=os.open(ROOT,os.O_RDONLY)
    try:
        fcntl.flock(lock,fcntl.LOCK_EX)
        configure(args.mode)
    finally:
        os.close(lock)
if __name__=="__main__":
    try:
        main()
    except (OSError,RuntimeError) as error:
        sys.exit(str(error))
