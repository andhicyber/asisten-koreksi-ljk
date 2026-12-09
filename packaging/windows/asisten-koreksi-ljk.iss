; Installer Windows untuk Asisten Koreksi LJK (Inno Setup 6).
; Dibuat otomatis oleh GitHub Actions; bisa juga: iscc packaging\windows\asisten-koreksi-ljk.iss

#define NamaApp "Asisten Koreksi LJK"
#ifndef Versi
  #define Versi "1.0.5"
#endif
#define Pembuat "Andhi, Nurul, Fitri"
#define ExeApp "AsistenKoreksiLJK.exe"

[Setup]
AppId={{E646EF25-5A0C-4632-937E-CB5ADBD617F6}
AppName={#NamaApp}
AppVersion={#Versi}
AppVerName={#NamaApp} {#Versi}
AppPublisher={#Pembuat}
AppPublisherURL=https://github.com/andhicyber/asisten-koreksi-ljk
AppSupportURL=https://github.com/andhicyber/asisten-koreksi-ljk/issues
AppUpdatesURL=https://github.com/andhicyber/asisten-koreksi-ljk/releases
AppCopyright=Hak cipta (C) 2026 {#Pembuat}
DefaultDirName={autopf}\{#NamaApp}
DefaultGroupName={#NamaApp}
DisableProgramGroupPage=yes
LicenseFile=..\..\LICENSE
OutputDir=..\..\dist
OutputBaseFilename=AsistenKoreksiLJK-{#Versi}-Windows-Setup
SetupIconFile=ikon.ico
UninstallDisplayIcon={app}\{#ExeApp}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
WizardImageFile=wizard.bmp,wizard2x.bmp
WizardSmallImageFile=kecil.bmp,kecil2x.bmp
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequiredOverridesAllowed=dialog
MinVersion=10.0

[Languages]
Name: "indonesian"; MessagesFile: "Indonesian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
indonesian.Dibuat=Dibuat oleh Andhi, Nurul, dan Fitri. Gratis untuk semua guru dan sekolah.
english.Dibuat=Made by Andhi, Nurul, and Fitri. Free for all teachers and schools.

[Messages]
indonesian.SetupWindowTitle=Pemasangan %1
indonesian.WelcomeLabel1=Selamat datang
indonesian.WelcomeLabel2=Program ini akan memasang [name/ver] di komputer Anda.%n%nDibuat oleh Andhi, Nurul, dan Fitri. Gratis untuk semua guru dan sekolah.%n%nTutup aplikasi lain sebelum melanjutkan. Klik Berikutnya untuk lanjut.

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\..\dist\AsistenKoreksiLJK\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#NamaApp}"; Filename: "{app}\{#ExeApp}"
Name: "{group}\Lisensi (LICENSE)"; Filename: "{app}\_internal\LICENSE"
Name: "{group}\{cm:UninstallProgram,{#NamaApp}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#NamaApp}"; Filename: "{app}\{#ExeApp}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#ExeApp}"; Description: "{cm:LaunchProgram,{#NamaApp}}"; Flags: nowait postinstall skipifsilent
