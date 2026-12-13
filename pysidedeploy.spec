[app]
title = Betting System v.1.0.3
project_dir = .
input_file = run.py
exec_directory = .
project_file = 
icon = resources/icons/icon.ico

[python]
python_path = F:\Projects\betsys-interface\.venv\Scripts\python.exe
packages = Nuitka==2.7.11

[qt]
modules = Core,Gui,Widgets
plugins = accessiblebridge,generic,iconengines,imageformats,platforminputcontexts,platforms,platformthemes,styles
qml_files = 

[nuitka]
mode = standalone
extra_args = --show-progress --windows-console-mode=disable --include-module=asyncpg.pgproto.pgproto --include-module=qasync --include-module=aiosqlite --include-module=unicodedata --output-filename=BetSys.exe

