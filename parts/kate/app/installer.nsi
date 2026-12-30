; Kate: the installer. Without the rights of an administrator: everything is
; in %LOCALAPPDATA%\Kate - program\ (this) and data\ (the queue, the settings,
; the songs) - and the uninstaller takes all of it away at once.
;
; build.js runs it: makensis -DVERSION=.. -DFROM=.. -DTO=.. -DICON=..

Unicode true
!include "MUI2.nsh"
!include "FileFunc.nsh"
!include "LogicLib.nsh"

Name "Kate"
OutFile "${TO}"
RequestExecutionLevel user
InstallDir "$LOCALAPPDATA\Kate\program"
SetCompressor /SOLID lzma
BrandingText "Kate ${VERSION}"
VIProductVersion "${VERSION}.0"
VIAddVersionKey "ProductName" "Kate"
VIAddVersionKey "FileDescription" "Kate Setup"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "ProductVersion" "${VERSION}"
VIAddVersionKey "LegalCopyright" "Copyright (c) 2026 KaraokeTool"

!define UNINST "Software\Microsoft\Windows\CurrentVersion\Uninstall\Kate"
!define MUI_ICON "${ICON}"
!define MUI_UNICON "${ICON}"
!define MUI_FINISHPAGE_RUN "$INSTDIR\Kate.exe"

!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "Dutch"
!insertmacro MUI_LANGUAGE "English"

LangString BUSY ${LANG_DUTCH} "Kate is nog open. Sluit Kate en probeer het opnieuw."
LangString BUSY ${LANG_ENGLISH} "Kate is still open. Close Kate and try again."
LangString STOCK ${LANG_DUTCH} "Kate bewaarde ook liedjes in:$\r$\n$1$\r$\n$\r$\nDie map ook weghalen? De video's ernaast blijven staan."
LangString STOCK ${LANG_ENGLISH} "Kate kept songs here too:$\r$\n$1$\r$\n$\r$\nRemove that folder as well? The videos beside it stay."

; Always there: what is in that folder is thrown away with a new version, so
; it is never one somebody gave on the command line (/D=).
Function .onInit
    StrCpy $INSTDIR "$LOCALAPPDATA\Kate\program"
FunctionEnd

; What was there is put aside: that works only when nothing of it is in use
; any more - Kate herself, and the parts of her that take a moment longer to
; end (on a busy computer some files stayed behind). A minute for that.
!macro ASIDE un
Function ${un}Aside
    again:
    StrCpy $0 0
    ${DoWhile} $0 < 120
        RMDir /r "$LOCALAPPDATA\Kate\program.old"
        ${IfNot} ${FileExists} "$LOCALAPPDATA\Kate\program\*.*"
            Return
        ${EndIf}
        ClearErrors
        Rename "$LOCALAPPDATA\Kate\program" "$LOCALAPPDATA\Kate\program.old"
        ${IfNot} ${Errors}
            RMDir /r "$LOCALAPPDATA\Kate\program.old"
            Return
        ${EndIf}
        Sleep 500
        IntOp $0 $0 + 1
    ${Loop}
    ${IfNot} ${Silent}
        MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "$(BUSY)" IDRETRY again
    ${EndIf}
    Abort
FunctionEnd
!macroend
!insertmacro ASIDE ""
!insertmacro ASIDE "un."

Section "Kate"
    Call Aside
    SetOutPath "$INSTDIR"
    File /r "${FROM}/*"
    WriteUninstaller "$INSTDIR\Uninstall Kate.exe"
    CreateShortcut "$SMPROGRAMS\Kate.lnk" "$INSTDIR\Kate.exe"
    ${GetParameters} $R0
    ClearErrors
    ${GetOptions} $R0 "/again" $R1
    ${If} ${Errors}
        CreateShortcut "$DESKTOP\Kate.lnk" "$INSTDIR\Kate.exe"
    ${EndIf}
    WriteRegStr HKCU "${UNINST}" "DisplayName" "Kate"
    WriteRegStr HKCU "${UNINST}" "DisplayVersion" "${VERSION}"
    WriteRegStr HKCU "${UNINST}" "Publisher" "KaraokeTool"
    WriteRegStr HKCU "${UNINST}" "DisplayIcon" "$INSTDIR\Kate.exe"
    WriteRegStr HKCU "${UNINST}" "InstallLocation" "$INSTDIR"
    WriteRegStr HKCU "${UNINST}" "UninstallString" '"$INSTDIR\Uninstall Kate.exe"'
    WriteRegStr HKCU "${UNINST}" "QuietUninstallString" '"$INSTDIR\Uninstall Kate.exe" /S'
    WriteRegDWORD HKCU "${UNINST}" "NoModify" 1
    WriteRegDWORD HKCU "${UNINST}" "NoRepair" 1
    ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
    WriteRegDWORD HKCU "${UNINST}" "EstimatedSize" $0
    ; put in by Kate herself: on again
    ${GetOptions} $R0 "/again" $R1
    ${IfNot} ${Errors}
        Exec '"$INSTDIR\Kate.exe"'
    ${EndIf}
SectionEnd

Section "Uninstall"
    ; only what this installer made: never another folder it was put in
    ${If} "$INSTDIR" != "$LOCALAPPDATA\Kate\program"
        Abort
    ${EndIf}
    SetOutPath "$TEMP"
    ; the site hears that this player is gone
    ExecWait '"$INSTDIR\Kate.exe" --leave'
    ; the stock on a disk somebody chose: only the folder Kate made there,
    ; and only after a yes
    ClearErrors
    FileOpen $0 "$LOCALAPPDATA\Kate\data\stock.txt" r
    ${IfNot} ${Errors}
        FileReadUTF16LE $0 $1
        FileClose $0
        StrCpy $2 $1 "" -14
        ${If} $2 == "\Kate-voorraad"
        ${AndIf} ${FileExists} "$1\*.*"
        ${AndIfNot} ${Silent}
            MessageBox MB_YESNO|MB_ICONQUESTION|MB_DEFBUTTON2 "$(STOCK)" IDNO keep
            RMDir /r "$1"
            keep:
        ${EndIf}
    ${EndIf}
    Delete "$SMPROGRAMS\Kate.lnk"
    Delete "$DESKTOP\Kate.lnk"
    Call un.Aside
    RMDir /r "$LOCALAPPDATA\Kate\data"
    RMDir "$LOCALAPPDATA\Kate"
    DeleteRegKey HKCU "${UNINST}"
SectionEnd
