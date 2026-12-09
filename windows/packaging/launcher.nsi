Unicode true
Name "MindCut Studio"
OutFile "${OUTPUT}"
Icon "${ICON}"
RequestExecutionLevel user
SilentInstall silent
AutoCloseWindow true
ShowInstDetails nevershow
SetCompressor /SOLID lzma

!include "version.nsh"
VIProductVersion "${PRODUCT_VERSION}.0"
VIAddVersionKey "ProductName" "MindCut Studio"
VIAddVersionKey "FileDescription" "MindCut Studio desktop launcher"
VIAddVersionKey "FileVersion" "${PRODUCT_VERSION}"
VIAddVersionKey "ProductVersion" "${PRODUCT_VERSION}"

Section
  System::Call 'shell32::SetCurrentProcessExplicitAppUserModelID(w "MindCut.Studio.Desktop") i.r0'
  IfFileExists "$EXEDIR\runtime\pythonw.exe" 0 missing
  IfFileExists "$EXEDIR\app\desktop.py" 0 missing
  SetOutPath "$EXEDIR\app"
  ClearErrors
  Exec '"$EXEDIR\runtime\pythonw.exe" -B "$EXEDIR\app\desktop.py"'
  IfErrors launch_error
  Quit
missing:
  MessageBox MB_OK|MB_ICONSTOP "MindCut Studio's bundled runtime or application is missing. Run MindCut-Studio-Setup.exe again to repair the installation. Your projects are stored separately and will be kept."
  SetErrorLevel 1
  Quit
launch_error:
  MessageBox MB_OK|MB_ICONSTOP "Windows could not start MindCut Studio. Run MindCut-Studio-Setup.exe again, or inspect the desktop log in your local MindCut Studio data folder."
  SetErrorLevel 1
SectionEnd
