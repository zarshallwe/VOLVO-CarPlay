$py = "<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe"
$script = "<LOCAL_USER>\AppData\Local\Temp\lys_111_work\rebuild_uh_rename.py"
$log = "<LOCAL_USER>\AppData\Local\Temp\lys_111_work\rebuild_uh_rename_console.log"
$exitFile = "<LOCAL_USER>\AppData\Local\Temp\lys_111_work\rebuild_uh_rename.exit"
$env:LYSVIEW_LOGO = "volvo"
$env:PYTHONIOENCODING = "utf-8"
& $py -B $script *> $log
$code = $LASTEXITCODE
Set-Content -LiteralPath $exitFile -Value "EXIT=$code" -Encoding ASCII
exit $code
