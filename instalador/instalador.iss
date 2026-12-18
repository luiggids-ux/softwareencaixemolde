; Instalador do FilaMaker (Inno Setup 6). O GitHub gera o Setup.exe sozinho.
#ifndef Versao
  #define Versao "1.0.0"
#endif

[Setup]
; mesmo AppId da versao "Programa de encaixe": o Setup novo substitui o antigo
AppId={{7E3B2C61-4F1A-4C55-9C2B-3A8E1D0F5B21}
AppName=FilaMaker
AppVersion={#Versao}
AppVerName=FilaMaker {#Versao}
AppPublisher=Luiggi
DefaultDirName={localappdata}\Programs\FilaMaker
UsePreviousAppDir=no
DefaultGroupName=FilaMaker
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=FilaMaker-Setup
SetupIconFile=..\recursos\filamaker.ico
UninstallDisplayIcon={app}\FilaMaker.exe
UninstallDisplayName=FilaMaker
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "ptbr"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "atalho"; Description: "Criar atalho na Area de Trabalho"; GroupDescription: "Atalhos:"

[InstallDelete]
; restos da versao antiga, quando se chamava "Programa de encaixe"
Type: filesandordirs; Name: "{localappdata}\Programs\Programa de encaixe"
Type: files; Name: "{userdesktop}\Programa de encaixe.lnk"
Type: filesandordirs; Name: "{userprograms}\Programa de encaixe"
Type: files; Name: "{userprograms}\Programa de encaixe.lnk"

[Files]
Source: "..\dist\FilaMaker\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\FilaMaker"; Filename: "{app}\FilaMaker.exe"
Name: "{userdesktop}\FilaMaker"; Filename: "{app}\FilaMaker.exe"; Tasks: atalho

[Run]
Filename: "{app}\FilaMaker.exe"; Description: "Abrir o FilaMaker"; Flags: nowait postinstall skipifsilent runasoriginaluser
