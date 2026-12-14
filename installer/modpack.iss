; Szablon instalatora. Types/Components/Files/ModDescription generuje build.py do generated.iss.
#include "generated.iss"
#define AppId "CurdebronWoTModpack"

[Setup]
AppId={#AppId}
AppName={#PackName}
AppVersion={#GameVerBuild}-v{#PackVer}
AppPublisher=Curdebron
DefaultDirName=C:\Games\World_of_Tanks_EU
AppendDefaultDirName=no
DirExistsWarning=no
DisableDirPage=no
DisableProgramGroupPage=yes
UsePreviousAppDir=yes
UsePreviousSetupType=yes
UsePreviousComponents=yes
UsePreviousTasks=no
UninstallFilesDir={app}\{#PackName}
UninstallDisplayName={#PackName} (WoT)
PrivilegesRequired=admin
OutputDir=..\dist
OutputBaseFilename={#PackName}_{#GameVerBuild}_v{#PackVer}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "pl"; MessagesFile: "compiler:Languages\Polish.isl"

[Messages]
pl.SelectDirLabel3=Wskaż główny folder World of Tanks (ten z plikiem WorldOfTanks.exe).

[Tasks]
Name: "cleanall"; Description: "Wyczyść WSZYSTKIE mody (także spoza tej paczki) z mods\<wersja> i res_mods\<wersja>"; Flags: unchecked

[Code]
var
  GameVersion: String;
  DescLabel: TNewStaticText;

function ReadUntil(const S: String; Start: Integer): String;
var I: Integer;
begin
  I := Start;
  while (I <= Length(S)) and (S[I] <> '<') and (S[I] <> '/') and (S[I] <> ' ') and (S[I] <> '#') do
    I := I + 1;
  Result := Trim(Copy(S, Start, I - Start));
end;

{ 1) paths.xml: dokładnie folder res_mods/<wersja>, z którego gra ładuje mody; 2) version.xml jako zapas }
function DetectGameVersion(const Dir: String): String;
var Raw: AnsiString; S: String; P: Integer;
begin
  Result := '';
  if LoadStringFromFile(AddBackslash(Dir) + 'paths.xml', Raw) then
  begin
    S := String(Raw);
    P := Pos('res_mods/', S);
    if P > 0 then Result := ReadUntil(S, P + Length('res_mods/'));
  end;
  if (Result = '') and LoadStringFromFile(AddBackslash(Dir) + 'version.xml', Raw) then
  begin
    S := String(Raw);
    P := Pos('<version>', S);
    if P > 0 then
    begin
      P := P + Length('<version>');
      while (P <= Length(S)) and ((S[P] = ' ') or (S[P] = 'v') or (S[P] = '.')) do P := P + 1;
      Result := ReadUntil(S, P);
    end;
  end;
end;

function GameVer(Param: String): String;
begin
  if GameVersion = '' then GameVersion := DetectGameVersion(ExpandConstant('{app}'));
  Result := GameVersion;
end;

procedure ComponentsClickCheck(Sender: TObject);
var I: Integer;
begin
  I := WizardForm.ComponentsList.ItemIndex;
  if I >= 0 then DescLabel.Caption := ModDescription(WizardForm.ComponentsList.ItemCaption[I]);
end;

procedure InitializeWizard;
var L: TNewCheckListBox;
begin
  L := WizardForm.ComponentsList;
  L.Height := L.Height - ScaleY(48);
  DescLabel := TNewStaticText.Create(WizardForm);
  DescLabel.Parent := WizardForm.SelectComponentsPage;
  DescLabel.AutoSize := False;
  DescLabel.WordWrap := True;
  DescLabel.Left := L.Left;
  DescLabel.Top := L.Top + L.Height + ScaleY(4);
  DescLabel.Width := L.Width;
  DescLabel.Height := ScaleY(42);
  DescLabel.Anchors := [akLeft, akRight, akBottom];
  DescLabel.Caption := 'Kliknij mod, aby zobaczyć jego opis.';
  L.OnClickCheck := @ComponentsClickCheck;
end;

function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
  if CurPageID = wpSelectDir then
  begin
    if not FileExists(AddBackslash(WizardDirValue) + 'WorldOfTanks.exe') then
    begin
      MsgBox('W tym folderze nie ma WorldOfTanks.exe. Wskaż główny folder gry.', mbError, MB_OK);
      Result := False;
      Exit;
    end;
    GameVersion := DetectGameVersion(WizardDirValue);
    if GameVersion = '' then
    begin
      MsgBox('Nie udało się wykryć wersji gry (paths.xml / version.xml).', mbError, MB_OK);
      Result := False;
      Exit;
    end;
    if GameVersion <> '{#GameVerBuild}' then
      MsgBox('Wykryta wersja gry: ' + GameVersion + #13#10 + 'Paczka była przygotowana dla: {#GameVerBuild}.' + #13#10 +
        'Mody mogą nie działać po patchu.', mbInformation, MB_OK);
  end;
end;

{ Usuwa pliki wgrane wcześniej przez TEN modpack (jego własnym deinstalatorem). }
function PrepareToInstall(var NeedsRestart: Boolean): String;
var Key, Uninst: String; Code: Integer;
begin
  Result := '';
  Key := 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{#AppId}_is1';
  if not RegQueryStringValue(HKLM, Key, 'UninstallString', Uninst) then
    RegQueryStringValue(HKCU, Key, 'UninstallString', Uninst);
  Uninst := RemoveQuotes(Uninst);
  if (Uninst <> '') and FileExists(Uninst) then
    Exec(Uninst, '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART', '', SW_HIDE, ewWaitUntilTerminated, Code);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if (CurStep = ssInstall) and WizardIsTaskSelected('cleanall') then
  begin
    DelTree(ExpandConstant('{app}\mods\') + GameVer(''), True, True, True);
    DelTree(ExpandConstant('{app}\res_mods\') + GameVer(''), True, True, True);
  end;
end;
