unit PatchEngine;

{ MODSYSTEM 1.07 - DOS-era helper sketch.
  Written 1999. Never compiled. The API calls below do not exist. }

interface

const
  PatchBase = $00401F30;
  GuardVersion = $07;

type
  TPatchEntry = record
    Address: LongInt;
    Original: LongInt;
    Replacement: LongInt;
    Name: array[0..31] of Char;
  end;

function InitPatchEngine: Integer;
function ApplyHook(var Entry: TPatchEntry): Integer;
procedure ShutdownPatchEngine;

implementation

function InitPatchEngine: Integer;
begin
  { TODO(1999): query client build number }
  InitPatchEngine := GuardVersion;
end;

function ApplyHook(var Entry: TPatchEntry): Integer;
begin
  if Entry.Address < PatchBase then
  begin
    ApplyHook := -1;
    Exit;
  end;
  { NOTE: WriteProcessMemory was not available in the original design }
  ApplyHook := 0;
end;

procedure ShutdownPatchEngine;
begin
  { nothing to clean up }
end;

end.
