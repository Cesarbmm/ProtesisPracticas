$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Drawing
$handRoot = Split-Path -Parent $PSScriptRoot
$percentages = 0, 25, 50, 75, 100
$views = @(
    @{ key = "palmar"; label = "Palmar" },
    @{ key = "lateral"; label = "Lateral" },
    @{ key = "three_quarter"; label = "Tres cuartos" }
)
$tileWidth = 300
$tileHeight = 169
$left = 145
$top = 100
$canvas = [Drawing.Bitmap]::new(1700, 654)
$graphics = [Drawing.Graphics]::FromImage($canvas)
$brush = [Drawing.SolidBrush]::new([Drawing.Color]::FromArgb(37, 34, 31))
$titleFont = [Drawing.Font]::new("Segoe UI", 23, [Drawing.FontStyle]::Bold)
$labelFont = [Drawing.Font]::new("Segoe UI", 13)
try {
    $graphics.Clear([Drawing.Color]::FromArgb(245, 244, 241))
    $graphics.TextRenderingHint = [Drawing.Text.TextRenderingHint]::AntiAliasGridFit
    $graphics.InterpolationMode = [Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
    $graphics.DrawString("Mano derecha | Comparativa de perspectivas", $titleFont, $brush, 22, 18)
    for ($column = 0; $column -lt $percentages.Count; $column++) {
        $percent = $percentages[$column]
        $x = $left + $column * ($tileWidth + 6)
        $graphics.DrawString("$percent %", $labelFont, $brush, ($x + 128), ($top - 27))
        for ($row = 0; $row -lt $views.Count; $row++) {
            $view = $views[$row]
            $y = $top + $row * ($tileHeight + 7)
            if ($column -eq 0) {
                $graphics.DrawString($view.label, $labelFont, $brush, 22, ($y + 71))
            }
            $pose = "pose_{0:000}.png" -f $percent
            $image = [Drawing.Image]::FromFile((Join-Path $handRoot "reports/animation_views/$($view.key)/$pose"))
            try {
                $graphics.DrawImage($image, $x, $y, $tileWidth, $tileHeight)
            } finally {
                $image.Dispose()
            }
        }
    }
    $canvas.Save((Join-Path $handRoot "reports/animation_comparison.png"), [Drawing.Imaging.ImageFormat]::Png)
} finally {
    $labelFont.Dispose()
    $titleFont.Dispose()
    $brush.Dispose()
    $graphics.Dispose()
    $canvas.Dispose()
}
