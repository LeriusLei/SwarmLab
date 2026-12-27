from .offline import isolate

isolate()
import runpy
import sys

sys.argv = ["phoenix", "serve"]
runpy.run_module("phoenix.server.main", run_name="__main__")
