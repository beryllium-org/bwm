print("[3/4] Loading jz")
from sys import path

path.insert(1, "submodules/jz")
del path
from jz import compress

print("[4/4] Staging demo apps and building package")
from os import listdir, chdir
from os.path import isfile
from shutil import copyfile

for app in sorted(listdir("apps")):
    if app.endswith(".py") and isfile("apps/" + app):
        copyfile("apps/" + app, "files/" + app)

# jz flattens paths in the archive, so the library ships as flat
# files/bwm_<name>.py; package_files.txt maps them to /bin/bwm/bwm/<name>.
for mod in sorted(listdir("bwm")):
    if mod.endswith(".py") and isfile("bwm/" + mod):
        copyfile("bwm/" + mod, "files/bwm_" + mod)

# Sounds stage flat too; package_files.txt maps them to /usr/share/sounds.
for snd in sorted(listdir("sounds")):
    if snd.endswith(".wav") and isfile("sounds/" + snd):
        copyfile("sounds/" + snd, "files/" + snd)

# Desktop entries stage flat with a bwm_ prefix; package_files.txt maps
# them into /etc/share/applications/ where the launcher scans for them.
for desk in sorted(listdir("apps")):
    if desk.endswith(".desktop") and isfile("apps/" + desk):
        copyfile("apps/" + desk, "files/bwm_" + desk)

chdir("files")
# pack files only: a stray __pycache__ or directory would break the archive
compress(*[f for f in sorted(listdir()) if isfile(f)], "../bwm.jpk")
print("Done.")
