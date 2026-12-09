Unicode true
!include "MUI2.nsh"
!include "LogicLib.nsh"
!include "x64.nsh"
!include "WinVer.nsh"
!include "FileFunc.nsh"

Name "MindCut Studio"
OutFile "${OUTPUT}"
InstallDir "$LOCALAPPDATA\Programs\MindCut Studio"
RequestExecutionLevel user
SetCompressor zlib
ShowInstDetails show
ShowUninstDetails show
BrandingText "MindCut Studio"

!include "version.nsh"
VIProductVersion "${PRODUCT_VERSION}.0"
VIAddVersionKey "ProductName" "MindCut Studio"
VIAddVersionKey "FileDescription" "MindCut Studio desktop setup"
VIAddVersionKey "FileVersion" "${PRODUCT_VERSION}"
VIAddVersionKey "ProductVersion" "${PRODUCT_VERSION}"

!define MUI_ICON "${ICON}"
!define MUI_UNICON "${ICON}"
!define MUI_ABORTWARNING
!define MUI_WELCOMEPAGE_TITLE "Install MindCut Studio"
!define MUI_WELCOMEPAGE_TEXT "MindCut Studio opens in its own desktop window and manages its processing engine automatically.$\r$\n$\r$\nSetup includes Python, speech-recognition dependencies, video tools and the app. Your existing FreeLLMAPI router stays separate.$\r$\n$\r$\nMicrosoft WebView2 is required. If it is missing, Setup will ask before downloading it from Microsoft. Speech model weights download on first transcription.$\r$\n$\r$\nClose MindCut Studio before continuing."
!define MUI_FINISHPAGE_RUN "$INSTDIR\MindCut-Studio.exe"
!define MUI_FINISHPAGE_RUN_TEXT "Open MindCut Studio"
!define MUI_FINISHPAGE_TEXT "MindCut Studio is installed.$\r$\n$\r$\nOpen Settings to connect your existing FreeLLMAPI router. Your API key and chosen model are configured inside the app.$\r$\n$\r$\nYour projects are stored separately from the application and are kept when you uninstall or update it."

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_INSTFILES
!define MUI_PAGE_CUSTOMFUNCTION_PRE ReleaseInstallMutex
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

Var WebViewVersion
Var InstallMutex
Var Isolated
Var Transaction
Var Incoming
Var Previous
Var RestoreFailed

!macro ManagedPaths action
  !insertmacro ${action} "app"
  !insertmacro ${action} "runtime"
  !insertmacro ${action} "licenses"
  !insertmacro ${action} "MindCut-Studio.exe"
  !insertmacro ${action} "dependency-origins.json"
  !insertmacro ${action} "installed-files.json"
  !insertmacro ${action} "THIRD_PARTY_NOTICES.txt"
  !insertmacro ${action} "mindcut-install.marker"
!macroend

!macro StashManaged name
  ${If} ${FileExists} "$INSTDIR\${name}"
    ClearErrors
    Rename "$INSTDIR\${name}" "$Previous\${name}"
    IfErrors activation_failed
  ${EndIf}
!macroend

!macro ActivateManaged name
  ClearErrors
  Rename "$Incoming\${name}" "$INSTDIR\${name}"
  IfErrors activation_failed
!macroend

!macro RestoreManaged name
  # Every incoming item exists before activation. A missing incoming item has
  # already been activated and is moved aside before restoring its predecessor.
  ${IfNot} ${FileExists} "$Incoming\${name}"
    ${If} ${FileExists} "$INSTDIR\${name}"
      ClearErrors
      Rename "$INSTDIR\${name}" "$Incoming\${name}"
      ${If} ${Errors}
        StrCpy $RestoreFailed 1
      ${EndIf}
    ${EndIf}
  ${EndIf}
  ${If} ${FileExists} "$Previous\${name}"
    ClearErrors
    Rename "$Previous\${name}" "$INSTDIR\${name}"
    ${If} ${Errors}
      StrCpy $RestoreFailed 1
    ${EndIf}
  ${EndIf}
!macroend

Function AcquireInstallMutex
  System::Call 'kernel32::CreateMutexW(p 0, i 0, w "Local\MindCutStudio") p.r0 ?e'
  Pop $1
  ${If} $0 == 0
    MessageBox MB_OK|MB_ICONSTOP "Windows could not reserve the MindCut installation. Close the application and any other Setup window, then try again."
    Abort
  ${EndIf}
  ${If} $1 == 183
    System::Call 'kernel32::CloseHandle(p r0)'
    MessageBox MB_OK|MB_ICONEXCLAMATION "Close MindCut Studio and any other Setup window before installing or updating it, then run Setup again."
    Abort
  ${EndIf}
  StrCpy $InstallMutex $0
FunctionEnd

Function ReleaseInstallMutex
  ${If} $InstallMutex != ""
  ${AndIf} $InstallMutex != 0
    System::Call 'kernel32::CloseHandle(p $InstallMutex)'
    StrCpy $InstallMutex ""
  ${EndIf}
FunctionEnd

Function .onGUIEnd
  Call ReleaseInstallMutex
FunctionEnd

Function .onInit
  ${IfNot} ${RunningX64}
    MessageBox MB_OK|MB_ICONSTOP "This installer requires 64-bit Windows 10 or Windows 11."
    Abort
  ${EndIf}
  ${IfNot} ${AtLeastWin10}
    MessageBox MB_OK|MB_ICONSTOP "This installer requires Windows 10 or Windows 11."
    Abort
  ${EndIf}
  SetShellVarContext current
  StrCpy $Isolated 0
  ${GetParameters} $0
  ${GetOptions} $0 "/ISOLATED" $1
  ${IfNot} ${Errors}
    ${If} $INSTDIR == "$LOCALAPPDATA\Programs\MindCut Studio"
      SetErrorLevel 2
      Abort
    ${EndIf}
    StrCpy $Isolated 1
  ${EndIf}
  ${If} $Isolated == 0
  ${AndIf} $INSTDIR != "$LOCALAPPDATA\Programs\MindCut Studio"
    SetErrorLevel 2
    Abort "Choose the standard per-user installation folder."
  ${EndIf}
  Call AcquireInstallMutex
FunctionEnd

Function ReadWebViewVersion
  StrCpy $WebViewVersion ""
  SetRegView 32
  ReadRegStr $WebViewVersion HKLM "Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}" "pv"
  ${If} $WebViewVersion == ""
  ${OrIf} $WebViewVersion == "0.0.0.0"
    ReadRegStr $WebViewVersion HKCU "Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}" "pv"
  ${EndIf}
  ${If} $WebViewVersion == ""
  ${OrIf} $WebViewVersion == "0.0.0.0"
    SetRegView 64
    ReadRegStr $WebViewVersion HKLM "Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}" "pv"
    ${If} $WebViewVersion == ""
    ${OrIf} $WebViewVersion == "0.0.0.0"
      ReadRegStr $WebViewVersion HKCU "Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}" "pv"
    ${EndIf}
  ${EndIf}
  SetRegView 64
FunctionEnd

Function EnsureWebView
  Call ReadWebViewVersion
  ${If} $WebViewVersion != ""
  ${AndIf} $WebViewVersion != "0.0.0.0"
    DetailPrint "Microsoft WebView2 is installed: $WebViewVersion"
    Return
  ${EndIf}
  MessageBox MB_OKCANCEL|MB_ICONINFORMATION "MindCut Studio needs Microsoft WebView2 for its desktop window. Setup will now use Microsoft's installer to download and install this runtime for your account. An internet connection is required.$\r$\n$\r$\nChoose OK to install WebView2, or Cancel to stop Setup." IDOK install_webview
  Abort "WebView2 is required. Setup was cancelled without installing the application."
install_webview:
  InitPluginsDir
  SetOutPath "$PLUGINSDIR"
  File /oname=MicrosoftEdgeWebview2Setup.exe "${BOOTSTRAPPER}"
  DetailPrint "Open Microsoft's WebView2 installation window. Complete it to continue."
  ClearErrors
  ExecWait '"$PLUGINSDIR\MicrosoftEdgeWebview2Setup.exe"' $0
  ${If} ${Errors}
    MessageBox MB_OK|MB_ICONSTOP "Windows could not start Microsoft's WebView2 installer. Please install Microsoft WebView2 from Microsoft's official website, then run MindCut Setup again."
    Abort
  ${EndIf}
  Call ReadWebViewVersion
  ${If} $WebViewVersion == ""
  ${OrIf} $WebViewVersion == "0.0.0.0"
    MessageBox MB_OK|MB_ICONSTOP "Microsoft WebView2 is not ready. Its installer returned code $0. Check your internet connection or install WebView2 from Microsoft's official website, then run MindCut Setup again."
    Abort
  ${EndIf}
  DetailPrint "Microsoft WebView2 is ready: $WebViewVersion"
FunctionEnd

Section "MindCut Studio" SEC_MAIN
  Call EnsureWebView
  CreateDirectory "$INSTDIR"
  ClearErrors
  GetTempFileName $Transaction "$INSTDIR"
  IfErrors staging_failed
  Delete "$Transaction"
  StrCpy $Incoming "$Transaction\Incoming"
  StrCpy $Previous "$Transaction\Previous"
  SetOutPath "$Incoming"
  DetailPrint "Staging MindCut Studio before changing the current installation."
  ClearErrors
  File /r "${STAGE}\*"
  IfErrors staging_failed
  IfFileExists "$Incoming\runtime\python.exe" 0 staging_failed
  IfFileExists "$Incoming\runtime\pythonw.exe" 0 staging_failed
  IfFileExists "$Incoming\app\desktop.py" 0 staging_failed
  IfFileExists "$Incoming\MindCut-Studio.exe" 0 staging_failed
  DetailPrint "Checking the actual Windows runtime and video tools."
  nsExec::ExecToLog '"$Incoming\runtime\python.exe" -B "$Incoming\runtime\validate_install.py"'
  Pop $0
  ${If} $0 == 10
    MessageBox MB_OKCANCEL|MB_ICONINFORMATION "MindCut could not load a required Microsoft Visual C++ component.$\r$\n$\r$\nChoose OK to download the x64 runtime directly from Microsoft and open its installer. You will review Microsoft's license in that installer, and Windows may ask for administrator permission. Choose Cancel to stop Setup." IDOK install_vc
    Goto staging_failed
install_vc:
    DetailPrint "Downloading Microsoft's signed C++ runtime. Complete its installation window."
    !include "${VC_COMMAND}"
    Pop $0
    ${If} $0 != 0
      MessageBox MB_OK|MB_ICONSTOP "The Microsoft Visual C++ runtime was not installed. Setup has stopped. Review the message in the Details list, then run Setup again."
      Goto staging_failed
    ${EndIf}
    nsExec::ExecToLog '"$Incoming\runtime\python.exe" -B "$Incoming\runtime\validate_install.py"'
    Pop $0
  ${EndIf}
  ${If} $0 != 0
    MessageBox MB_OK|MB_ICONSTOP "MindCut's Windows installation check failed with code $0. Setup has not completed.$\r$\n$\r$\nDetails are saved in:$\r$\n$LOCALAPPDATA\MindCut Studio\logs\install-check.log$\r$\n$\r$\nThe log identifies any missing runtime or settings-storage problem. Complete any indicated repair or pending restart, then run Setup again."
    Goto staging_failed
  ${EndIf}
  ${If} $Isolated == 0
    ClearErrors
    WriteUninstaller "$Incoming\Uninstall.exe"
    IfErrors staging_failed
  ${EndIf}
  SetOutPath "$INSTDIR"
  ClearErrors
  CreateDirectory "$Previous"
  IfErrors staging_failed
  DetailPrint "Activating the checked application."
  !insertmacro ManagedPaths StashManaged
  ${If} $Isolated == 0
    !insertmacro StashManaged "Uninstall.exe"
  ${EndIf}
  !insertmacro ManagedPaths ActivateManaged
  ${If} $Isolated == 1
    Goto install_done
  ${EndIf}
  !insertmacro ActivateManaged "Uninstall.exe"
  ClearErrors
  CreateShortCut "$DESKTOP\MindCut Studio.lnk" "$INSTDIR\MindCut-Studio.exe" "" "$INSTDIR\MindCut-Studio.exe" 0
  CreateShortCut "$SMPROGRAMS\MindCut Studio.lnk" "$INSTDIR\MindCut-Studio.exe" "" "$INSTDIR\MindCut-Studio.exe" 0
  IfErrors activation_failed
  DetailPrint "Applying MindCut's Windows shortcut identity."
  nsExec::ExecToLog '"$INSTDIR\runtime\python.exe" -B "$INSTDIR\app\windows_identity.py" "$DESKTOP\MindCut Studio.lnk" "$SMPROGRAMS\MindCut Studio.lnk"'
  Pop $0
  ${If} $0 != 0
    Goto activation_failed
  ${EndIf}
  SetRegView 64
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\MindCutStudio" "DisplayName" "MindCut Studio"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\MindCutStudio" "DisplayVersion" "${PRODUCT_VERSION}"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\MindCutStudio" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\MindCutStudio" "DisplayIcon" "$INSTDIR\MindCut-Studio.exe"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\MindCutStudio" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegDWORD HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\MindCutStudio" "NoModify" 1
  WriteRegDWORD HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\MindCutStudio" "NoRepair" 1
  IfErrors activation_failed
  Goto install_done

activation_failed:
  StrCpy $RestoreFailed 0
  !insertmacro ManagedPaths RestoreManaged
  ${If} $Isolated == 0
    !insertmacro RestoreManaged "Uninstall.exe"
  ${EndIf}
  ${If} $RestoreFailed == 1
    MessageBox MB_OK|MB_ICONSTOP "Setup could not restore some application files. The previous files are kept in:$\r$\n$Previous" /SD IDOK
    SetErrorLevel 1
    Abort
  ${EndIf}
  DetailPrint "Restored the previous application after activation failed."
  Goto staging_failed

staging_failed:
  SetOutPath "$INSTDIR"
  ${If} $Incoming != ""
    RMDir /r "$Incoming"
    RMDir "$Previous"
    RMDir "$Transaction"
  ${EndIf}
  MessageBox MB_OK|MB_ICONSTOP "Setup stopped before completing the update. Close MindCut and any tools using its files, check free space, then try again. Your projects and settings are stored separately." /SD IDOK
  SetErrorLevel 1
  Abort
install_done:
  RMDir "$Incoming"
  ${If} ${FileExists} "$Previous\mindcut-install.marker"
    DetailPrint "Previous build retained in $Previous"
  ${EndIf}
  RMDir "$Previous"
  RMDir "$Transaction"
SectionEnd

Function un.onInit
  SetShellVarContext current
  StrCmp $INSTDIR "$LOCALAPPDATA\Programs\MindCut Studio" valid_path invalid_path
invalid_path:
  MessageBox MB_OK|MB_ICONSTOP "The installation folder does not match MindCut Studio's expected location. Uninstall has stopped to protect unrelated files."
  Abort
valid_path:
  IfFileExists "$INSTDIR\mindcut-install.marker" marker_ok
  MessageBox MB_OK|MB_ICONSTOP "The MindCut installation marker is missing. Uninstall has stopped to protect unrelated files."
  Abort
marker_ok:
  System::Call 'kernel32::CreateMutexW(p 0, i 0, w "Local\MindCutStudio") p.r0 ?e'
  Pop $1
  ${If} $0 == 0
    MessageBox MB_OK|MB_ICONSTOP "Windows could not reserve the uninstall operation. Close MindCut Studio and other Setup windows, then try again."
    Abort
  ${EndIf}
  ${If} $1 == 183
    System::Call 'kernel32::CloseHandle(p r0)'
    MessageBox MB_OK|MB_ICONEXCLAMATION "Close MindCut Studio and other Setup windows before uninstalling it. Your projects and models will be kept."
    Abort
  ${EndIf}
  StrCpy $InstallMutex $0
FunctionEnd

Function un.onGUIEnd
  ${If} $InstallMutex != ""
  ${AndIf} $InstallMutex != 0
    System::Call 'kernel32::CloseHandle(p $InstallMutex)'
  ${EndIf}
FunctionEnd

Section "Uninstall"
  # Generated from the exact staged payload; never recursively deletes user folders.
  !include "${UNINSTALL_FILES}"
  Delete "$INSTDIR\Uninstall.exe"
  Delete "$DESKTOP\MindCut Studio.lnk"
  Delete "$SMPROGRAMS\MindCut Studio.lnk"
  SetRegView 64
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\MindCutStudio"
  RMDir "$INSTDIR"
  DetailPrint "Application removed. Your separate MindCut Studio projects, settings, and models have been kept."
SectionEnd
