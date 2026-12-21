@echo off
rem Construction de l'exécutable puis de l'installeur (aussi utilisé par GitHub Actions).
rem PY et ISCC peuvent être fournis par l'environnement ; sinon : venv local et Inno Setup par utilisateur.
rem Les modules Qt inutilisés sont exclus (exe plus léger), les polices du dossier fonts sont embarquées.
cd /d %~dp0
if not defined PY set PY=.venv\Scripts\python
if not defined ISCC set ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe
"%PY%" -m PyInstaller --noconfirm --clean --windowed --name "DSP4x4 Studio" --icon icon.ico ^
 --collect-submodules sounddevice --add-data "fonts;fonts" ^
  --exclude-module PySide6.QtWebEngineCore --exclude-module PySide6.QtWebEngineWidgets --exclude-module PySide6.QtWebEngineQuick --exclude-module PySide6.QtWebChannel --exclude-module PySide6.QtQml --exclude-module PySide6.QtQuick --exclude-module PySide6.QtQuickWidgets --exclude-module PySide6.QtQuick3D --exclude-module PySide6.Qt3DCore --exclude-module PySide6.Qt3DRender --exclude-module PySide6.QtMultimedia --exclude-module PySide6.QtMultimediaWidgets --exclude-module PySide6.QtCharts --exclude-module PySide6.QtDataVisualization --exclude-module PySide6.QtGraphs --exclude-module PySide6.QtNetwork --exclude-module PySide6.QtNetworkAuth --exclude-module PySide6.QtSql --exclude-module PySide6.QtTest --exclude-module PySide6.QtPdf --exclude-module PySide6.QtPdfWidgets --exclude-module PySide6.QtSvg --exclude-module PySide6.QtSvgWidgets --exclude-module PySide6.QtBluetooth --exclude-module PySide6.QtNfc --exclude-module PySide6.QtPositioning --exclude-module PySide6.QtLocation --exclude-module PySide6.QtSensors --exclude-module PySide6.QtSerialPort --exclude-module PySide6.QtSpatialAudio --exclude-module PySide6.QtTextToSpeech --exclude-module PySide6.QtRemoteObjects --exclude-module PySide6.QtScxml --exclude-module PySide6.QtStateMachine --exclude-module PySide6.QtHelp --exclude-module PySide6.QtDesigner --exclude-module PySide6.QtUiTools --exclude-module PySide6.QtOpenGL --exclude-module PySide6.QtOpenGLWidgets --exclude-module PySide6.QtConcurrent --exclude-module PySide6.QtDBus --exclude-module PySide6.QtHttpServer --exclude-module PySide6.QtWebSockets --exclude-module tkinter --exclude-module unittest --exclude-module pydoc_data ^
 main.py > build.log 2>&1
if errorlevel 1 exit /b 1
"%PY%" prune_qt.py >> build.log 2>&1
"%ISCC%" installer.iss >> build.log 2>&1
if errorlevel 1 exit /b 1
echo FIN >> build.log
