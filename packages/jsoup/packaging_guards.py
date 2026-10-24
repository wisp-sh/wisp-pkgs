"""Permit archive creation and version metadata while rejecting native compilation."""
from pathlib import Path
import os, sys

def install(out: Path, env: dict):
    # Use npm shipped beside the pinned Node, independent of the host layout.
    npm = (Path(env['WISP_NODE']).resolve().parent / 'npm').resolve(strict=True)
    tools={'cargo':Path.home()/'.cargo/bin/cargo','rustc':Path.home()/'.cargo/bin/rustc','npm':npm}
    guard=out/'native-guards';attempts=guard/'attempts.log';archive_log=out/'native-packaging.log'
    for name,path in tools.items():
        prefix=f'#!{sys.executable}\nfrom pathlib import Path\nimport os,sys\na=sys.argv[1:]\n'
        allowed=("a == ['package','--offline','--no-verify','--allow-dirty','--target-dir','target']" if name=='cargo' else "a in [['-vV'], ['--version'], ['-V']]" if name=='rustc' else "a == ['pack','--json','--ignore-scripts']")
        prefix+=f'if not ({allowed}):\n    with Path({str(attempts)!r}).open("a") as f:f.write({name!r}+" "+repr(a)+"\\n")\n    raise SystemExit(97)\n'
        prefix+=f'with Path({str(archive_log)!r}).open("a") as f:f.write({name!r}+" "+repr(a)+"\\n")\n'
        if name=='npm':prefix+=f'os.execv({env["WISP_NODE"]!r},[{env["WISP_NODE"]!r},{str(path)!r},*a])\n'
        else:prefix+=f'os.execv({str(path)!r},[{str(path)!r},*a])\n'
        (guard/name).write_text(prefix);(guard/name).chmod(0o755)

    for name in ['java','javac','kotlin','kotlinc','grain','grainc','ocaml','ocamlc']:
        text=f'#!{sys.executable}\nfrom pathlib import Path\nimport sys\nwith Path({str(attempts)!r}).open("a") as f:f.write({name!r}+" "+repr(sys.argv[1:])+"\\n")\nraise SystemExit(97)\n'
        (guard/name).write_text(text);(guard/name).chmod(0o755)
