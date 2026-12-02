; Bo cai Day phao QGIS - chi bien dich sau khi build_payload.py da tao installer\build\payload.
; Can quyen quan tri de cai thu vien Python vao QGIS trong Program Files.
#define AppName "Dây phao QGIS"
#define AppVersion "1.0.2"
#define PayloadDir "build\payload"

[Setup]
AppId={{4B1B0C2E-7F2A-4E7E-9D4C-2A6F5B1D8E31}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=Nhóm nghiên cứu vùng bờ
DefaultDirName={localappdata}\Programs\DayPhaoQGIS
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=no
RestartApplications=no
OutputDir=build\installer
OutputBaseFilename=DayPhao_QGIS_Setup_v{#AppVersion}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
UninstallDisplayName={#AppName} {#AppVersion}
UninstallDisplayIcon={app}\installer\preflight.ps1
VersionInfoVersion={#AppVersion}.0
VersionInfoProductVersion={#AppVersion}
VersionInfoCompany=Nhóm nghiên cứu vùng bờ
VersionInfoDescription=Dây phao QGIS - nhận diện điểm và dây phao

[Languages]
Name: "vi"; MessagesFile: "compiler:Default.isl"

; Giao dien cai dat tieng Viet: Inno 6 khong kem san Vietnamese.isl nen ghi de
; truc tiep cac chuoi nguoi dung nhin thay.
[Messages]
SetupAppTitle=Cài đặt
SetupWindowTitle=Cài đặt - %1
WelcomeLabel1=Cài đặt [name]
WelcomeLabel2=Chương trình sẽ cài [name/ver] vào máy của bạn.%n%nThuật toán được thêm vào Processing Toolbox của mọi profile QGIS đang có. Hãy đóng QGIS trước khi tiếp tục.
ClickNext=Bấm Tiếp tục để đi tiếp, hoặc Hủy để thoát.
WizardSelectDir=Chọn thư mục cài đặt
SelectDirDesc=Cài [name] vào thư mục nào?
SelectDirLabel3=Chương trình sẽ cài [name] vào thư mục sau.
SelectDirBrowseLabel=Bấm Tiếp tục để dùng thư mục này, hoặc Duyệt để chọn thư mục khác.
DiskSpaceGBLabel=Cần ít nhất [gb] GB dung lượng trống.
DiskSpaceMBLabel=Cần ít nhất [mb] MB dung lượng trống.
WizardReady=Sẵn sàng cài đặt
ReadyLabel1=Chương trình đã sẵn sàng cài [name] vào máy của bạn.
ReadyLabel2a=Bấm Cài đặt để bắt đầu, hoặc Quay lại để xem và sửa các lựa chọn.
ReadyLabel2b=Bấm Cài đặt để bắt đầu.
WizardPreparing=Đang chuẩn bị cài đặt
PreparingDesc=Đang chuẩn bị cài [name] vào máy của bạn.
WizardInstalling=Đang cài đặt
InstallingLabel=Đang cài [name], xin đợi một lát.
FinishedHeadingLabel=Hoàn tất cài đặt [name]
FinishedLabel=Đã cài [name] vào máy. Mở QGIS, vào Processing Toolbox và tìm thuật toán "Nhận diện điểm và dây phao".
ExitSetupTitle=Thoát cài đặt
ExitSetupMessage=Cài đặt chưa xong. Thoát bây giờ thì chương trình sẽ không được cài. Thoát?
ConfirmUninstall=Bạn có chắc muốn gỡ %1 khỏi máy?
UninstallStatusLabel=Đang gỡ %1, xin đợi một lát.
UninstalledAll=Đã gỡ %1 khỏi máy.
UninstalledMost=Đã gỡ %1. Một số tệp không xóa được, bạn có thể xóa thủ công.
ButtonNext=&Tiếp tục >
ButtonBack=< &Quay lại
ButtonCancel=Hủy
ButtonInstall=&Cài đặt
ButtonFinish=&Hoàn tất
ButtonBrowse=&Duyệt...
ButtonYes=&Có
ButtonNo=&Không

[Files]
Source: "{#PayloadDir}\*"; DestDir: "{app}\payload"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "install_profiles.ps1"; DestDir: "{app}\installer"; Flags: ignoreversion
Source: "uninstall_profiles.ps1"; DestDir: "{app}\installer"; Flags: ignoreversion
Source: "preflight.ps1"; DestDir: "{app}\installer"; Flags: ignoreversion
Source: "wheelhouse\opencv_python_headless-5.0.0.93-cp37-abi3-win_amd64.whl"; DestDir: "{app}\installer\wheelhouse"; Flags: ignoreversion
; dontcopy: ban sao nay chi de PrepareToInstall trich ra som, truoc buoc cai tep.
Source: "preflight.ps1"; Flags: dontcopy
Source: "wheelhouse\opencv_python_headless-5.0.0.93-cp37-abi3-win_amd64.whl"; Flags: dontcopy
Source: "install_profiles.ps1"; Flags: dontcopy
Source: "{#PayloadDir}\buoy_line_detector_v11.py"; Flags: dontcopy
Source: "{#PayloadDir}\dayphao-v11-install-manifest.json"; Flags: dontcopy
Source: "{#PayloadDir}\_private\buoy_line_detector_v8.py.txt"; DestName: "buoy_line_detector_v8.py.txt"; Flags: dontcopy
Source: "{#PayloadDir}\_private\buoy_line_detector_algorithm_ver3.py.txt"; DestName: "buoy_line_detector_algorithm_ver3.py.txt"; Flags: dontcopy
Source: "HUONG_DAN_SU_DUNG.md"; DestDir: "{app}"; Flags: ignoreversion isreadme

; qgis_root.txt do buoc sau cai dat tao ra nen Inno khong tu xoa duoc.
[UninstallDelete]
Type: files; Name: "{app}\installer\qgis_root.txt"
; Ban ghi cua chinh cac script sinh ra luc cai/go, nen Inno khong biet chung.
; Khong xoa thi thu muc go xong van con tep, va {app} khong bao gio rong.
Type: filesandordirs; Name: "{app}\installer\logs"
Type: dirifempty; Name: "{app}\installer"
Type: dirifempty; Name: "{app}"

[Registry]
Root: HKCU; Subkey: "Software\DayPhaoQGIS"; Flags: uninsdeletekey

[Code]
#include "qgis_guard.issinc"

const
  QgisRootRegKey = 'Software\DayPhaoQGIS';

var
  CheckedOutput: String;
  LastProfileLogPath: String;

function TrimTrailingSeparators(const Value: String): String;
begin
  Result := Trim(Value);
  while (Length(Result) > 3) and
    ((Result[Length(Result)] = '\') or (Result[Length(Result)] = '/')) do
    Delete(Result, Length(Result), 1);
end;

function GetQgisRoot: String;
begin
  Result := ExpandConstant('{param:QGISROOT|}');
  if Result = '' then
    Result := ExpandConstant('{userappdata}\QGIS');
  Result := TrimTrailingSeparators(Result);
end;

// Trinh go cai dat KHONG nhan lai tham so dong lenh cua luc cai, nen goc QGIS
// da dung phai duoc ghi lai vao {app} thi luc go moi don dung cho.
function GetInstalledQgisRoot: String;
var
  Stored: AnsiString;   // LoadStringFromFile chi nhan AnsiString
  RegistryValue: String;
begin
  Result := '';
  if RegQueryStringValue(HKCU, QgisRootRegKey, 'QgisRoot', RegistryValue) then
    Result := TrimTrailingSeparators(RegistryValue);
  if LoadStringFromFile(ExpandConstant('{app}\installer\qgis_root.txt'), Stored) then
    if Result = '' then
      Result := TrimTrailingSeparators(String(Stored));
  if Result = '' then
    Result := TrimTrailingSeparators(ExpandConstant('{userappdata}\QGIS'));
end;

function SkipPreflight: Boolean;
begin
  Result := ExpandConstant('{param:NOPREFLIGHT|0}') <> '0';
end;

procedure CaptureCheckedOutput(const S: String; const Error, FirstLine: Boolean);
begin
  CheckedOutput := CheckedOutput + S + #13#10;
end;

function RunChecked(const Filename, Parameters, LabelText: String): Integer;
var
  ResultCode: Integer;
begin
  CheckedOutput := '';
  ResultCode := -1;
  try
    if not ExecAndLogOutput(
      Filename, Parameters, '', SW_HIDE, ewWaitUntilTerminated, ResultCode,
      @CaptureCheckedOutput
    ) then
      ResultCode := -1;
  except
    CheckedOutput := CheckedOutput + GetExceptionMessage + #13#10;
    ResultCode := -1;
  end;
  Log(LabelText + ' tra ve ' + IntToStr(ResultCode) + #13#10 + CheckedOutput);
  Result := ResultCode;
end;

function PrepareDayPhaoPayload: String;
begin
  Result := ExpandConstant('{tmp}\DayPhaoPayload');
  ForceDirectories(Result + '\_private');
  ExtractTemporaryFile('install_profiles.ps1');
  ExtractTemporaryFile('buoy_line_detector_v11.py');
  ExtractTemporaryFile('dayphao-v11-install-manifest.json');
  ExtractTemporaryFile('buoy_line_detector_v8.py.txt');
  ExtractTemporaryFile('buoy_line_detector_algorithm_ver3.py.txt');
  FileCopy(
    ExpandConstant('{tmp}\install_profiles.ps1'),
    Result + '\install_profiles.ps1',
    False
  );
  FileCopy(
    ExpandConstant('{tmp}\buoy_line_detector_v11.py'),
    Result + '\buoy_line_detector_v11.py',
    False
  );
  FileCopy(
    ExpandConstant('{tmp}\dayphao-v11-install-manifest.json'),
    Result + '\dayphao-v11-install-manifest.json',
    False
  );
  FileCopy(
    ExpandConstant('{tmp}\buoy_line_detector_v8.py.txt'),
    Result + '\_private\buoy_line_detector_v8.py.txt',
    False
  );
  FileCopy(
    ExpandConstant('{tmp}\buoy_line_detector_algorithm_ver3.py.txt'),
    Result + '\_private\buoy_line_detector_algorithm_ver3.py.txt',
    False
  );
end;

function RunProfileInstall(const PayloadRoot, QgisRoot: String): Integer;
begin
  LastProfileLogPath := ExpandConstant('{app}\installer\logs\install_profiles.log');
  Result := RunChecked(
    ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'),
    '-NoProfile -ExecutionPolicy Bypass -File "' + PayloadRoot + '\install_profiles.ps1"' +
    ' -PayloadRoot "' + PayloadRoot + '" -QgisRoot "' + QgisRoot + '"' +
    ' -LogPath "' + LastProfileLogPath + '"',
    'Install algorithm into QGIS profile'
  );
end;

function ExtractTaggedValue(const Text, Tag: String): String;
var
  P, LineEnd: Integer;
  Rest: String;
begin
  Result := '';
  P := Pos(Tag + ': ', Text);
  if P = 0 then Exit;
  Rest := Copy(Text, P + Length(Tag) + 2, MaxInt);
  LineEnd := Pos(#13, Rest);
  if LineEnd = 0 then LineEnd := Pos(#10, Rest);
  if LineEnd = 0 then Result := Trim(Rest)
  else Result := Trim(Copy(Rest, 1, LineEnd - 1));
end;

function ProfileInstallErrorMessage(const ProfileCode: Integer): String;
var
  ErrorType, ErrorDetail, ErrorLog: String;
begin
  ErrorType := ExtractTaggedValue(CheckedOutput, 'ERROR TYPE');
  ErrorDetail := ExtractTaggedValue(CheckedOutput, 'ERROR');
  ErrorLog := ExtractTaggedValue(CheckedOutput, 'LOG FILE');
  if ErrorLog = '' then ErrorLog := LastProfileLogPath;
  if ErrorType = '' then begin
    if ProfileCode = -1 then ErrorType := 'Could not start the profile installer'
    else ErrorType := 'Unexpected error (exit code ' + IntToStr(ProfileCode) + ')';
  end;
  Result := 'Installation error: ' + ErrorType + #13#13 +
    'Details: ' + ErrorDetail + #13#13 +
    'Detailed error log: ' + ErrorLog + #13#13 +
    InstallerLogsHint;
end;


function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  PreflightCode: Integer;
  ProfileCode: Integer;
  PayloadRoot: String;
begin
  Result := '';
  ForceDirectories(ExpandConstant('{app}\installer\logs'));
  if IsQgisRunning then begin
    Result := QgisRunningMessage;
    Exit;
  end;

  if SkipPreflight then begin
    Log('Bo qua preflight theo tham so /NOPREFLIGHT.');
  end else begin
    PreflightCode := RunPreflight;
    Log('Preflight tra ve ' + IntToStr(PreflightCode) + #13#10 + PreflightOutput);
    if PreflightCode = 2 then
      Result :=
        'No QGIS installation found.' + #13#13 +
        'Install QGIS (version 3.x or 4.x), then run the Buoy Line installer again.' + #13#13 +
        InstallerLogsHint
    else if PreflightCode = 3 then
      Result :=
        'QGIS Python is missing required libraries (numpy or cv2), or the download ' +
        'from the Internet failed.' + #13#13 +
        'Check the Internet connection and administrator permissions, then run the installer again.' + #13#13 +
        'Details:' + #13 + PreflightOutput + #13#13 +
        'Preflight log: ' + PreflightLogPath + #13 +
        InstallerLogsHint
    else if PreflightCode <> 0 then
      Result :=
        'Could not validate the QGIS environment (exit code ' + IntToStr(PreflightCode) + ').' + #13#13 +
        'See the preflight log for details.' + #13#13 +
        'Preflight log: ' + PreflightLogPath + #13 +
        InstallerLogsHint;
    if Result <> '' then
      Exit;
  end;

  if not DirExists(GetQgisRoot) then begin
    Result := 'QGIS directory not found: ' + GetQgisRoot + '.' + #13#13 +
      'Set /QGISROOT to an existing QGIS directory, then run the installer again.' + #13#13 +
      InstallerLogsHint;
    Exit;
  end;

  ForceDirectories(ExpandConstant('{app}\installer\logs'));
  PayloadRoot := PrepareDayPhaoPayload;
  ProfileCode := RunProfileInstall(PayloadRoot, GetQgisRoot);
  if ProfileCode <> 0 then
    Result := ProfileInstallErrorMessage(ProfileCode);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then begin
    RegWriteStringValue(HKCU, QgisRootRegKey, 'QgisRoot', GetQgisRoot);
    SaveStringToFile(ExpandConstant('{app}\installer\qgis_root.txt'), GetQgisRoot, False);
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  ResultCode: Integer;
begin
  if CurUninstallStep = usUninstall then begin
    ResultCode := RunChecked(
      ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'),
      '-NoProfile -ExecutionPolicy Bypass -File "' + ExpandConstant('{app}\installer\uninstall_profiles.ps1') +
      '" -PayloadRoot "' + ExpandConstant('{app}\payload') +
      '" -QgisRoot "' + GetInstalledQgisRoot + '"',
      'Uninstall algorithm from QGIS profiles'
    );
    if ResultCode = -1 then
      RaiseException('Could not start QGIS profile uninstaller.');
    if ResultCode <> 0 then
      RaiseException('QGIS profile uninstall failed (exit code ' + IntToStr(ResultCode) + ').');
  end;
end;
