param(
    [ValidateSet("palmar", "lateral", "three_quarter", "all")]
    [string] $View = "three_quarter",
    [string] $OutputPath
)

$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Drawing
$handRoot = Split-Path -Parent $PSScriptRoot
$percentages = 0, 25, 50, 75, 100
$views = @(if ($View -eq "all") { "palmar", "lateral", "three_quarter" } else { $View })
$tile = 360
$margin = 24
$titleHeight = 66
$labelHeight = 44
$gap = 6
$width = 2 * $margin + 5 * $tile + 4 * $gap
$height = $margin + $titleHeight + $labelHeight + $views.Count * ($tile + $gap) + $margin
if (-not $OutputPath) { $OutputPath = Join-Path $handRoot "renders/comparison.png" }

$paper = [Drawing.Color]::FromArgb(242, 240, 237)
$ink = [Drawing.Color]::FromArgb(38, 34, 30)
$canvas = [Drawing.Bitmap]::new($width, $height)
$graphics = [Drawing.Graphics]::FromImage($canvas)
$brush = [Drawing.SolidBrush]::new($ink)
$titleFont = [Drawing.Font]::new("Segoe UI", 24, [Drawing.FontStyle]::Bold)
$labelFont = [Drawing.Font]::new("Segoe UI", 15)
$align = [Drawing.StringFormat]::new()
$align.Alignment = [Drawing.StringAlignment]::Center
try {
    $graphics.Clear($paper)
    $graphics.TextRenderingHint = [Drawing.Text.TextRenderingHint]::AntiAliasGridFit
    $graphics.InterpolationMode = [Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
    $title = "Mano derecha | Recorrido de apertura"
    $graphics.DrawString($title, $titleFont, $brush, $margin, $margin)
    for ($column = 0; $column -lt $percentages.Count; $column++) {
        $percent = $percentages[$column]
        $x = $margin + $column * ($tile + $gap)
        $labelArea = [Drawing.RectangleF]::new($x, $margin + $titleHeight, $tile, $labelHeight)
        $graphics.DrawString("$percent %", $labelFont, $brush, $labelArea, $align)
        for ($row = 0; $row -lt $views.Count; $row++) {
            $poseDir = "pose_{0:000}" -f $percent
            $imagePath = Join-Path $handRoot "renders/$poseDir/$($views[$row]).png"
            $frame = [Drawing.Image]::FromFile($imagePath)
            try {
                $y = $margin + $titleHeight + $labelHeight + $row * ($tile + $gap)
                $graphics.DrawImage($frame, $x, $y, $tile, $tile)
            } finally {
                $frame.Dispose()
            }
        }
    }
    $canvas.Save($OutputPath, [Drawing.Imaging.ImageFormat]::Png)
} finally {
    $align.Dispose()
    $labelFont.Dispose()
    $titleFont.Dispose()
    $brush.Dispose()
    $graphics.Dispose()
    $canvas.Dispose()
}
