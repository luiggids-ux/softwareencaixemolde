; Instalador do Programa de encaixe (Inno Setup 6). O GitHub gera o Setup.exe sozinho.
#ifndef Versao
  #define Versao "1.0.0"
#endif

[Setup]
AppId={{7E3B2C61-4F1A-4C55-9C2B-3A8E1D0F5B21}
AppName=Programa de encaixe
AppVersion={#Versao}
AppPublisher=Luiggi
DefaultDirName={localappdata}\Programs\Programa de encaixe
DefaultGroupName=Programa de encaixe
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=Programa-de-encaixe-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayName=Programa de encaixe

[Languages]
Name: "ptbr"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "atalho"; Description: "Criar atalho na Area de Trabalho"; GroupDescription: "Atalhos:"

[Files]
Source: "..\dist\Programa de encaixe\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Programa de encaixe"; Filename: "{app}\Programa de encaixe.exe"
Name: "{userdesktop}\Programa de encaixe"; Filename: "{app}\Programa de encaixe.exe"; Tasks: atalho

[Run]
Filename: "{app}\Programa de encaixe.exe"; Description: "Abrir o Programa de encaixe"; Flags: nowait postinstall skipifsilent runasoriginaluser
