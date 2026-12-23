<#
    Add the two real pivot tables to tracker/sla_tracker.xlsx and recalculate
    every formula with Excel itself.

    openpyxl cannot author a pivot table, so the workbook is built by
    scripts/build_tracker.py and finished here in Excel. The result is a
    genuine PivotTable, not a summary written by hand.

    powershell -ExecutionPolicy Bypass -File scripts/add_pivot.ps1
#>
param(
    [string]$Workbook = ""
)

$ErrorActionPreference = "Stop"

if (-not $Workbook) {
    $Workbook = Join-Path $PSScriptRoot "..\tracker\sla_tracker.xlsx"
}

if (-not (Test-Path $Workbook)) {
    throw "Workbook not found: $Workbook. Run scripts/build_tracker.py first."
}

$xlDatabase = 1
$xlRowField = 1
$xlColumnField = 2
$xlDataField = 4

$excel = New-Object -ComObject Excel.Application
$excel.Visible = $false
$excel.DisplayAlerts = $false

try {
    $book = $excel.Workbooks.Open($Workbook)
    $excel.CalculateFullRebuild()

    while ($book.PivotTables().Count -gt 0) {
        $book.PivotTables(1).TableRange2.Delete()
    }

    $register = $book.Worksheets.Item("Ticket Register")
    $analysis = $book.Worksheets.Item("Pivot Analysis")
    $source = $register.Range("A2:M23")

    $cache = $book.PivotCaches().Create($xlDatabase, $source)

    $byPriority = $cache.CreatePivotTable($analysis.Range("A4"), "SlaByPriority")
    $byPriority.PivotFields("Priority").Orientation = $xlRowField
    $byPriority.PivotFields("Ticket status").Orientation = $xlColumnField
    # Setting the orientation to a data field adds it with Count, which is the
    # only function Excel offers for a text field.
    $byPriority.PivotFields("Ticket ID").Orientation = $xlDataField

    $byCategory = $cache.CreatePivotTable($analysis.Range("A21"), "SlaByCategory")
    $byCategory.PivotFields("Category").Orientation = $xlRowField
    $byCategory.PivotFields("Response SLA status").Orientation = $xlColumnField
    $byCategory.PivotFields("Ticket ID").Orientation = $xlDataField

    $excel.CalculateFullRebuild()
    $book.Save()
    $names = @()
    foreach ($sheet in $book.Worksheets) {
        foreach ($pivot in $sheet.PivotTables()) {
            $names += $pivot.Name
        }
    }
    Write-Output ("Pivot tables: " + $names.Count + " (" + ($names -join ", ") + ")")
    Write-Output "Workbook saved with recalculated formulas"
    $book.Close($false)
}
finally {
    $excel.Quit()
    [System.Runtime.InteropServices.Marshal]::ReleaseComObject($excel) | Out-Null
}
