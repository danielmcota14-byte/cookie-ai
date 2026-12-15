; instalador_windows.nsi
; Gera o CookieScriptSetup.exe: instala o projeto, associa a extensão .cookiescript
; ao ícone de cookie mordido dos dois lados e deixa o comando `cookie` disponível no cmd.
;
; Compilar: de DENTRO da pasta do projeto (onde está este arquivo), rode
;     makensis instalador_windows.nsi
; O instalador .exe sai um nível acima (..\CookieScriptSetup.exe), fora da pasta do projeto.

!include "MUI2.nsh"
!include "StrFunc.nsh"
${Using:StrFunc} StrStr
${Using:StrFunc} StrRep
${Using:StrFunc} UnStrRep

Name "CookieScript"
OutFile "..\CookieScriptSetup.exe"
InstallDir "$LOCALAPPDATA\CookieScript"
InstallDirRegKey HKCU "Software\CookieScript" "InstallDir"
RequestExecutionLevel user           ; instala só pro usuário atual, sem precisar de admin/UAC
SetCompressor /SOLID lzma

!define MUI_ICON   "assets\cookie.ico"
!define MUI_UNICON "assets\cookie.ico"
!define MUI_ABORTWARNING
!define MUI_WELCOMEPAGE_TITLE "Instalar o CookieScript"
!define MUI_WELCOMEPAGE_TEXT "Isso instala a linguagem CookieScript, associa arquivos .cookiescript ao ícone do cookie mordido e deixa o comando 'cookie' disponível no cmd.$\r$\n$\r$\nAs dependências externas (Node.js, g++/gcc, Go, rustc) ficam pra próxima tela, opcional."

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES

!define MUI_FINISHPAGE_RUN "$INSTDIR\instalar.bat"
!define MUI_FINISHPAGE_RUN_TEXT "Instalar dependências agora (Node.js / g++ / gcc / Go / rustc / libs Python)"
!define MUI_FINISHPAGE_RUN_NOTCHECKED
!define MUI_FINISHPAGE_LINK "Abrir a pasta instalada"
!define MUI_FINISHPAGE_LINK_LOCATION "$INSTDIR"
!insertmacro MUI_PAGE_FINISH

!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES

!insertmacro MUI_LANGUAGE "PortugueseBR"

; Mesma constante usada pelo Windows pra avisar o Explorer que uma associação de arquivo mudou
!define SHCNE_ASSOCCHANGED 0x08000000
!define SHCNF_IDLIST 0

Section "CookieScript (núcleo)" SecNucleo
  SectionIn RO
  SetOutPath "$INSTDIR"

  ; Núcleo da linguagem, IDE, módulos, exemplos, assets - tudo que o projeto usa em runtime.
  ; (exclui o próprio instalador/script de build e lixo de cache, que não servem pro usuário final)
  File /r /x "instalador_windows.nsi" /x "CookieScriptSetup.exe" /x "desinstalar.exe" /x ".git" /x "__pycache__" /x ".pytest_cache" /x ".cookie_hybrid" /x "*.pyc" "*.*"

  WriteRegStr HKCU "Software\CookieScript" "InstallDir" "$INSTDIR"

  ; --- Associação do arquivo .cookiescript -------------------------------------------------
  WriteRegStr HKCU "Software\Classes\.cookiescript" "" "CookieScript.File"
  WriteRegStr HKCU "Software\Classes\.cookiescript" "Content Type" "text/plain"
  WriteRegStr HKCU "Software\Classes\.cookie" "" "CookieScript.File"
  WriteRegStr HKCU "Software\Classes\.cookie" "Content Type" "text/plain"
  WriteRegStr HKCU "Software\Classes\CookieScript.File" "" "Codigo CookieScript"
  WriteRegStr HKCU "Software\Classes\CookieScript.File\DefaultIcon" "" "$INSTDIR\assets\cookie.ico"
  WriteRegStr HKCU "Software\Classes\CookieScript.File\shell\open" "" "Executar com CookieScript"
  WriteRegStr HKCU "Software\Classes\CookieScript.File\shell\open\command" "" 'cmd.exe /c ""$INSTDIR\cookie.bat" run "%1" & pause"'
  WriteRegStr HKCU "Software\Classes\CookieScript.File\shell\editar" "" "Editar"
  WriteRegStr HKCU "Software\Classes\CookieScript.File\shell\editar\command" "" 'notepad.exe "%1"'

  ; --- PATH: deixa "cookie" chamável de qualquer pasta no cmd ------------------------------
  ReadRegStr $0 HKCU "Environment" "Path"
  ${StrStr} $1 "$0" "$INSTDIR"
  StrCmp $1 "" 0 PathJaTem
    StrCmp $0 "" 0 +3
      StrCpy $0 "$INSTDIR"
      Goto PathPronto
    StrCpy $0 "$0;$INSTDIR"
  PathPronto:
    WriteRegExpandStr HKCU "Environment" "Path" "$0"
  PathJaTem:

  ; --- Desinstalador + entrada no "Adicionar ou remover programas" ------------------------
  WriteUninstaller "$INSTDIR\desinstalar.exe"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\CookieScript" "DisplayName" "CookieScript"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\CookieScript" "UninstallString" '"$INSTDIR\desinstalar.exe"'
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\CookieScript" "DisplayIcon" "$INSTDIR\assets\cookie.ico"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\CookieScript" "InstallLocation" "$INSTDIR"

  ; Avisa o Explorer que o ícone da extensão mudou (senão só aparece depois de reiniciar o Explorer)
  System::Call 'shell32.dll::SHChangeNotify(i, i, i, i) v (${SHCNE_ASSOCCHANGED}, ${SHCNF_IDLIST}, 0, 0)'
SectionEnd

Section "Uninstall"
  DeleteRegKey HKCU "Software\Classes\.cookiescript"
  DeleteRegKey HKCU "Software\Classes\.cookie"
  DeleteRegKey HKCU "Software\Classes\CookieScript.File"
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\CookieScript"
  DeleteRegKey HKCU "Software\CookieScript"

  ReadRegStr $0 HKCU "Environment" "Path"
  ${UnStrRep} $1 "$0" ";$INSTDIR" ""
  ${UnStrRep} $2 "$1" "$INSTDIR;" ""
  ${UnStrRep} $3 "$2" "$INSTDIR" ""
  WriteRegExpandStr HKCU "Environment" "Path" "$3"

  RMDir /r "$INSTDIR"
  System::Call 'shell32.dll::SHChangeNotify(i, i, i, i) v (${SHCNE_ASSOCCHANGED}, ${SHCNF_IDLIST}, 0, 0)'
SectionEnd
