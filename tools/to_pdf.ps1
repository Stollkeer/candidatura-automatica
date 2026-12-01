# Exports a .docx to PDF with Microsoft Word itself, so the PDF matches the .docx exactly. Prints the page count.
param(
    [Parameter(Mandatory = $true)][string]$Docx,
    [Parameter(Mandatory = $true)][string]$Pdf
)
$word = New-Object -ComObject Word.Application
$word.Visible = $false
try {
    $doc = $word.Documents.Open($Docx, $false, $true)   # ConfirmConversions=false, ReadOnly=true
    $doc.ExportAsFixedFormat($Pdf, 17)                   # 17 = wdExportFormatPDF
    "pages: " + $doc.ComputeStatistics(2)                # 2 = wdStatisticPages
    $doc.Close($false)
} finally {
    $word.Quit()
    [void][Runtime.InteropServices.Marshal]::ReleaseComObject($word)
}
