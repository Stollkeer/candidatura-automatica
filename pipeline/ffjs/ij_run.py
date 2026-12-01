"""python ffjs/ij_run.py '<json args>'  -> runs ij_set.js in Firefox tab 2 (InfoJobs CV editor)."""
import json, os, subprocess, sys
D = os.path.dirname(os.path.abspath(__file__))
js = open(os.path.join(D, "ij_set.js"), encoding="utf-8").read().replace("__ARGS__", sys.argv[1])
r = subprocess.run([sys.executable, os.path.join(D, "..", "ff.py"), "js", js, "--tab", sys.argv[2] if len(sys.argv) > 2 else "2"],
                   capture_output=True, text=True, encoding="utf-8")
print((r.stdout or r.stderr).strip()[-1500:])
