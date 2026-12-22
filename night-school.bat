@echo off
rem Night school: Cygwah studies by himself, then shuts down (bridge\nightschool.py).
rem   night-school.bat [hours] [subjects]     e.g.  night-school.bat 3 web
rem                                                 night-school.bat 2 godot
rem subjects: web, godot, everything, or javascript,typescript,html,css,tailwind,gdscript
rem Uses the coding model. Leaves alone anything that was already running.
rem Report: notebook\reports\   Log: logs\night-school.log
cd /d "%~dp0"
set "HOURS=%~1"
if "%HOURS%"=="" set "HOURS=3"
set "SUBJECTS=%~2"
if "%SUBJECTS%"=="" set "SUBJECTS=web"
"C:\cybta\voice-tools\.venv\Scripts\python.exe" "%~dp0bridge\nightschool.py" %HOURS% %SUBJECTS%
