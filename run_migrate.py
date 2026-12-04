import os
import runpy
import sys

os.chdir(os.path.dirname(os.path.abspath(__file__)))
sys.argv = ["manage.py", "migrate"]
runpy.run_path("manage.py", run_name="__main__")