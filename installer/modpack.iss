; Szablon instalatora. Types/Components/Files/ModDescription generuje build.py do generated.iss.
#include "generated.iss"
#define AppId "CurdebronWoTModpack"
#define DisplayName "WoT modpack by Curdebron"

[Setup]
AppId={#AppId}
AppName={#DisplayName}
AppVersion={#GameVerBuild}-v{#PackVer}
AppPublisher=Curdebron
DefaultDirName=C:\Games\World_of_Tanks_EU
AppendDefaultDirName=no
DirExistsWarning=no
DisableDirPage=no
DisableProgramGroupPage=yes
UsePreviousAppDir=yes
UsePreviousSetupType=yes
UsePreviousTasks=no
UninstallFilesDir={commonpf}\{#PackName}
UninstallDisplayName={#DisplayName}
UninstallDisplayIcon={commonpf}\{#PackName}\Zmien_mody.exe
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
Name: "clearcache"; Description: "Wyczyść cache gry (reset po zmianie modów, ustawienia gry zostają)"; Flags: unchecked
Name: "cleanall"; Description: "Wyczyść WSZYSTKIE mody z mods\<wersja> i res_mods\<wersja> (UWAGA: usuwa też mody Aslaina)"; Flags: unchecked

[Files]
; kopia instalatora = „Zmień mody” z Menu Start (nie kopiujemy, gdy uruchomiono właśnie tę kopię)
Source: "{srcexe}"; DestDir: "{commonpf}\{#PackName}"; DestName: "Zmien_mody.exe"; Flags: external ignoreversion uninsneveruninstall; Check: NotRunningCopy

[Icons]
Name: "{autoprograms}\{#DisplayName}"; Filename: "{commonpf}\{#PackName}\Zmien_mody.exe"; Comment: "Zmień mody lub zaktualizuj paczkę"
Name: "{autoprograms}\Odinstaluj {#DisplayName}"; Filename: "{uninstallexe}"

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

function CmdParamPresent(const Name: String): Boolean;
var I: Integer;
begin
  Result := False;
  for I := 1 to ParamCount do
    if CompareText(ParamStr(I), Name) = 0 then
    begin
      Result := True;
      Exit;
    end;
end;

{ Tylko cyfry i kropki, np. 2.4.2.1 (bez .., ukośników itp.), inaczej wersja odrzucona. }
function IsSafeVer(const V: String): Boolean;
var I: Integer;
begin
  Result := (Length(V) > 0) and (Length(V) <= 20) and (V[1] <> '.') and (V[Length(V)] <> '.') and (Pos('..', V) = 0);
  if Result then
    for I := 1 to Length(V) do
      if not (((V[I] >= '0') and (V[I] <= '9')) or (V[I] = '.')) then
      begin
        Result := False;
        Exit;
      end;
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
  if not IsSafeVer(Result) then Result := '';
end;

function GameVer(Param: String): String;
begin
  if GameVersion = '' then GameVersion := DetectGameVersion(ExpandConstant('{app}'));
  Result := GameVersion;
end;

function TryDir(D: String; var R: String): Boolean;
begin
  D := Trim(RemoveQuotes(Trim(D)));
  Result := (D <> '') and FileExists(AddBackslash(D) + 'WorldOfTanks.exe');
  if Result then R := RemoveBackslashUnlessRoot(D);
end;

{ Wpisy deinstalacji WoT (Game Center / Steam): klucze zaczynające się od WOT. }
function ScanUninstall(Root: Integer; var R: String): Boolean;
var Keys: TArrayOfString; I: Integer; V, U: String;
begin
  Result := False;
  U := 'Software\Microsoft\Windows\CurrentVersion\Uninstall';
  if RegGetSubkeyNames(Root, U, Keys) then
    for I := 0 to GetArrayLength(Keys) - 1 do
      if Pos('WOT.', Uppercase(Keys[I])) = 1 then
        if RegQueryStringValue(Root, U + '\' + Keys[I], 'InstallLocation', V) and TryDir(V, R) then
        begin
          Result := True;
          Exit;
        end;
end;

{ Ścieżka gry: rejestr -> pliki Wargaming Game Center -> typowe foldery na dyskach C–H. }
function FindGameDir: String;
var F: TFindRec; Dir: String; Raw: AnsiString; I: Integer; D: String;
begin
  Result := '';
  if ScanUninstall(HKCU, Result) or ScanUninstall(HKLM, Result) then Exit;
  if IsWin64 and ScanUninstall(HKLM64, Result) then Exit;
  Dir := ExpandConstant('{commonappdata}\Wargaming.net\GameCenter\apps\wot\');
  if FindFirst(Dir + '*', F) then
  try
    repeat
      if (F.Attributes and FILE_ATTRIBUTE_DIRECTORY = 0) and LoadStringFromFile(Dir + F.Name, Raw) then
        if TryDir(String(Raw), Result) then Exit;
    until not FindNext(F);
  finally
    FindClose(F);
  end;
  for I := Ord('C') to Ord('H') do
  begin
    D := Chr(I) + ':\';
    if TryDir(D + 'World_of_Tanks_EU', Result) or TryDir(D + 'Games\World_of_Tanks_EU', Result) or
       TryDir(D + 'World_of_Tanks', Result) or TryDir(D + 'Games\World_of_Tanks', Result) then Exit;
  end;
end;

procedure ComponentsClickCheck(Sender: TObject);
var I: Integer;
begin
  I := WizardForm.ComponentsList.ItemIndex;
  if I >= 0 then DescLabel.Caption := ModDescription(WizardForm.ComponentsList.ItemCaption[I]);
end;

procedure InitializeWizard;
var L: TNewCheckListBox; D: String;
begin
  if not FileExists(AddBackslash(WizardForm.DirEdit.Text) + 'WorldOfTanks.exe') then
  begin
    D := FindGameDir;
    if D <> '' then WizardForm.DirEdit.Text := D;
  end;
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
    { porównujemy tylko X.Y.Z: mikropatche zmieniają ostatni numer folderu/kompilacji }
    if Pos('{#GameVerBuild}', GameVersion) <> 1 then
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
  { tylko HKLM (zapis wymaga admina); wpisu z HKCU może podmienić każdy program bez uprawnień }
  if not RegQueryStringValue(HKLM, Key, 'UninstallString', Uninst) then
    if IsWin64 then RegQueryStringValue(HKLM64, Key, 'UninstallString', Uninst);
  Uninst := RemoveQuotes(Uninst);
  if (Uninst <> '') and FileExists(Uninst) then
    Exec(Uninst, '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART', '', SW_HIDE, ewWaitUntilTerminated, Code);
end;

function HasPrefixFile(const Dir, Prefix: String; Depth: Integer): Boolean;
var F: TFindRec;
begin
  Result := False;
  if FindFirst(Dir + '*', F) then
  try
    repeat
      if F.Attributes and FILE_ATTRIBUTE_DIRECTORY <> 0 then
      begin
        if (Depth > 0) and (F.Name <> '.') and (F.Name <> '..') and
           HasPrefixFile(Dir + F.Name + '\', Prefix, Depth - 1) then
        begin
          Result := True;
          Exit;
        end;
      end
      else if Pos(Lowercase(Prefix), Lowercase(F.Name)) = 1 then
      begin
        Result := True;
        Exit;
      end;
    until not FindNext(F);
  finally
    FindClose(F);
  end;
end;

{ True = w grze nie ma jeszcze moda o tym prefiksie (np. z Aslaina), więc instalujemy nasz. }
function NotPresent(Target, Prefix: String): Boolean;
begin
  Result := not HasPrefixFile(ExpandConstant('{app}\') + Target + '\' + GameVer('') + '\', Prefix, 2);
end;

function NotRunningCopy: Boolean;
begin
  Result := CompareText(ExpandConstant('{srcexe}'), ExpandConstant('{commonpf}\{#PackName}\Zmien_mody.exe')) <> 0;
end;

{ Usuwa podfoldery cache z %APPDATA%\Wargaming.net\WorldOfTanks, zostawia pliki (np. preferences.xml). }
procedure ClearGameCache;
var Dir: String; F: TFindRec;
begin
  Dir := ExpandConstant('{userappdata}\Wargaming.net\WorldOfTanks\');
  if FindFirst(Dir + '*', F) then
  try
    repeat
      if (F.Attributes and FILE_ATTRIBUTE_DIRECTORY <> 0) and (F.Name <> '.') and (F.Name <> '..') then
        DelTree(Dir + F.Name, True, True, True);
    until not FindNext(F);
  finally
    FindClose(F);
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  { pełne odinstalowanie przez użytkownika usuwa też kopię instalatora; ciche (przy aktualizacji) – nie }
  if (CurUninstallStep = usPostUninstall) and not UninstallSilent then
  begin
    DeleteModExtras(GameVer(''));
    { font Flash z moda Curdebron (tylko gdy plik jest nasz: znacznik .curdebron) }
    if FileExists(ExpandConstant('{app}\res_mods\') + GameVer('') + '\gui\flash\fontconfig.xml.curdebron') then
    begin
      DeleteFile(ExpandConstant('{app}\res_mods\') + GameVer('') + '\gui\flash\fontconfig.xml');
      DeleteFile(ExpandConstant('{app}\res_mods\') + GameVer('') + '\gui\flash\fontconfig.xml.curdebron');
    end;
    DeleteFile(ExpandConstant('{commonpf}\{#PackName}\Zmien_mody.exe'));
    RemoveDir(ExpandConstant('{app}\{#PackName}'));
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    WriteModFeatures;
    { do 1.0.2 deinstalator i Zmien_mody.exe leżały w folderze gry (zapisywalnym bez admina) }
    DeleteFile(ExpandConstant('{app}\{#PackName}\Zmien_mody.exe'));
    RemoveDir(ExpandConstant('{app}\{#PackName}'));
  end;
  { Carousel Refined usunięty z paczki: sprzątnij jego wygenerowany plik, jeśli samego moda już nie ma }
  if (CurStep = ssInstall) and not NotPresent('mods', 'davidex.carousel_bundles') and NotPresent('mods', 'davidex.carousel_refined_') then
    DeleteFile(ExpandConstant('{app}\mods\') + GameVer('') + '\davidex.carousel_bundles.wotmod');
  if (CurStep = ssInstall) and WizardIsTaskSelected('cleanall') and not WizardSilent then
    if MsgBox('Usunąć WSZYSTKIE mody z folderów mods i res_mods, także te z Aslaina?', mbConfirmation, MB_YESNO) = IDNO then
      WizardSelectTasks('!cleanall');
  if (CurStep = ssInstall) and WizardIsTaskSelected('cleanall') and WizardSilent and not CmdParamPresent('/CLEANALL') then
    WizardSelectTasks('!cleanall');
  if (CurStep = ssInstall) and WizardIsTaskSelected('clearcache') then ClearGameCache;
  if (CurStep = ssInstall) and WizardIsTaskSelected('cleanall') then
  begin
    if not IsSafeVer(GameVer('')) then Exit;
    DelTree(ExpandConstant('{app}\mods\') + GameVer(''), True, True, True);
    DelTree(ExpandConstant('{app}\res_mods\') + GameVer(''), True, True, True);
  end;
end;
