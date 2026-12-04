param(
    [string]$Results = "$PSScriptRoot/results.csv",
    [string]$FigureDirectory = "$PSScriptRoot/figures",
    [ValidateRange(1000, 100000)]
    [int]$BootstrapSamples = 5000
)

$ErrorActionPreference = 'Stop'
$efforts = 'off', 'low', 'medium', 'high', 'max'
$languages = [ordered]@{ eng = 'English'; spa = 'Spanish'; amh = 'Amharic'; yor = 'Yoruba'; zul = 'Zulu' }
$colors = @{ eng = '#172945'; spa = '#65758B'; amh = '#895622'; yor = '#006A78'; zul = '#813DB3' }
$rows = @(Import-Csv -LiteralPath $Results | Where-Object stop_reason -ne 'error')
$problems = @($rows.problem_id | Sort-Object -Unique)
$cells = @{}
$gold = @{}

foreach ($row in $rows) {
    if (!$languages.Contains($row.lang) -or $row.effort -notin $efforts -or $row.correct -notin '0', '1') {
        throw "Unexpected scored row for problem $($row.problem_id)."
    }
    $key = "$($row.lang)/$($row.effort)/$($row.problem_id)"
    if ($cells.ContainsKey($key)) { throw "Duplicate scored row for $key." }
    if ($gold.ContainsKey($row.problem_id) -and $gold[$row.problem_id] -ne $row.gold) {
        throw "Gold answers disagree for problem $($row.problem_id)."
    }
    $cells[$key] = [int]$row.correct
    $gold[$row.problem_id] = $row.gold
}

$expectedRows = $problems.Count * $languages.Count * $efforts.Count
if (!$problems.Count -or $cells.Count -ne $expectedRows) {
    throw "Expected a complete paired sweep. Found $($cells.Count) of $expectedRows scored rows."
}

$accuracy = @{}
$transitions = @{}
$gapChanges = @{}
foreach ($lang in $languages.Keys) {
    $accuracy[$lang] = @(
        foreach ($effort in $efforts) {
            $sum = 0
            foreach ($problem in $problems) { $sum += $cells["$lang/$effort/$problem"] }
            100.0 * $sum / $problems.Count
        }
    )
    $fixed = 0
    $lost = 0
    $differences = @(
        foreach ($problem in $problems) {
            $change = $cells["$lang/max/$problem"] - $cells["$lang/off/$problem"]
            if ($change -eq 1) { $fixed++ }
            if ($change -eq -1) { $lost++ }
            $change - ($cells["eng/max/$problem"] - $cells["eng/off/$problem"])
        }
    )
    $transitions[$lang] = [pscustomobject]@{ Fixed = $fixed; Lost = $lost }
    if ($lang -ne 'eng') { $gapChanges[$lang] = [int[]]$differences }
}

# Resample problem IDs jointly across all languages. Positive values mean the English gap narrowed.
$comparisonLanguages = @($languages.Keys | Where-Object { $_ -ne 'eng' })
$random = [System.Random]::new(4824)
$intervals = @{}
foreach ($lang in $comparisonLanguages) { $intervals[$lang] = [double[]]::new($BootstrapSamples) }
for ($draw = 0; $draw -lt $BootstrapSamples; $draw++) {
    $indices = [int[]]::new($problems.Count)
    for ($i = 0; $i -lt $indices.Length; $i++) { $indices[$i] = $random.Next($problems.Count) }
    foreach ($lang in $comparisonLanguages) {
        $sum = 0
        $differences = $gapChanges[$lang]
        foreach ($index in $indices) { $sum += $differences[$index] }
        $intervals[$lang][$draw] = 100.0 * $sum / $problems.Count
    }
}

$summary = foreach ($lang in $languages.Keys) {
    $scores = $accuracy[$lang]
    $change = $scores[4] - $scores[0]
    $gapChange = $null
    $low = $null
    $high = $null
    if ($lang -ne 'eng') {
        $gapChange = $change - ($accuracy['eng'][4] - $accuracy['eng'][0])
        $samples = $intervals[$lang]
        [array]::Sort($samples)
        $low = $samples[[int][math]::Floor(0.025 * ($samples.Length - 1))]
        $high = $samples[[int][math]::Ceiling(0.975 * ($samples.Length - 1))]
    }
    [pscustomobject]@{
        Code = $lang
        Language = $languages[$lang]
        Off = $scores[0]
        Max = $scores[4]
        WrongToRight = $transitions[$lang].Fixed
        RightToWrong = $transitions[$lang].Lost
        GapNarrowing = $gapChange
        Lower95 = $low
        Upper95 = $high
    }
}

$summary | Format-Table -Property Language, Off, Max, WrongToRight, RightToWrong, GapNarrowing, Lower95, Upper95

$null = New-Item -Path $FigureDirectory -ItemType Directory -Force
$invariant = [System.Globalization.CultureInfo]::InvariantCulture
foreach ($figure in 'accuracy-by-effort', 'gap-change') {
    $svg = [System.Collections.Generic.List[string]]::new()
    $svg.Add('<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="675" viewBox="0 0 1200 675" role="img" aria-labelledby="title description">')
    $svg.Add('<rect width="1200" height="675" fill="#FCFBF8"/>')
    $svg.Add('<g font-family="Segoe UI, Arial, sans-serif" fill="#172945">')
    if ($figure -eq 'accuracy-by-effort') {
        $svg.Add('<title id="title">Math accuracy across five Claude effort settings</title><desc id="description">Lines show percentage correct in English, Spanish, Amharic, Yoruba, and Zulu.</desc>')
        $svg.Add('<text x="76" y="82" font-size="43" font-weight="700">Math accuracy across reasoning settings</text>')
        $svg.Add('<text x="78" y="126" font-size="22" fill="#52647A">Percent correct on the same math problems in five languages</text>')
        $yMin = [math]::Floor((($accuracy.Values | ForEach-Object { $_ } | Measure-Object -Minimum).Minimum) / 5) * 5
        foreach ($tick in 0..100 | Where-Object { $_ -ge $yMin -and $_ % 5 -eq 0 }) {
            $y = 520 - (520 - 176) * ($tick - $yMin) / (100 - $yMin)
            $svg.Add([string]::Format($invariant, '<path d="M120 {0:F1} H930" stroke="#DBE1E9"/><text x="106" y="{1:F1}" text-anchor="end" font-size="20">{2}%</text>', $y, ($y + 7), $tick))
        }
        for ($i = 0; $i -lt $efforts.Count; $i++) {
            $x = 130 + 195 * $i
            $svg.Add("<text x=`"$x`" y=`"565`" text-anchor=`"middle`" font-size=`"22`">$($efforts[$i])</text>")
        }
        $labelY = 150
        foreach ($lang in $languages.Keys | Sort-Object { -$accuracy[$_][4] }) {
            $points = for ($i = 0; $i -lt $efforts.Count; $i++) {
                $x = 130 + 195 * $i
                $y = 520 - (520 - 176) * ($accuracy[$lang][$i] - $yMin) / (100 - $yMin)
                [string]::Format($invariant, '{0},{1:F1}', $x, $y)
            }
            $color = $colors[$lang]
            $dash = if ($lang -eq 'spa') { ' stroke-dasharray="8 6"' } else { '' }
            $svg.Add("<polyline points=`"$($points -join ' ')`" fill=`"none`" stroke=`"$color`" stroke-width=`"3.5`"$dash/>")
            foreach ($point in $points) {
                $px, $py = $point -split ','
                $svg.Add("<circle cx=`"$px`" cy=`"$py`" r=`"4.5`" fill=`"$color`"/>")
            }
            $labelY = [math]::Max($labelY + 26, [double]::Parse($py, $invariant))
            $label = [string]::Format($invariant, '{0} {1:F1}%', $languages[$lang], $accuracy[$lang][4])
            $svg.Add([string]::Format($invariant, '<path d="M919 {0} L948 {1:F1}" fill="none" stroke="{2}"/><text x="958" y="{3:F1}" fill="{2}" font-size="22" font-weight="600">{4}</text>', $py, $labelY, $color, ($labelY + 7), $label))
        }
        $svg.Add("<text x=`"78`" y=`"628`" font-size=`"19`" fill=`"#52647A`">$($problems.Count) problems per language and setting. Effort levels are categorical.</text>")
    } else {
        $svg.Add('<title id="title">Change in the accuracy gap with English</title><desc id="description">Points show how the accuracy gaps with English change by language. Bars show 95 percent paired bootstrap intervals.</desc>')
        $svg.Add('<text x="76" y="82" font-size="43" font-weight="700">Which languages closed the gap?</text>')
        $svg.Add('<text x="78" y="126" font-size="22" fill="#52647A">Change in the accuracy gap with English from off to max</text>')
        $tickMin = [math]::Min(-5, 5 * [math]::Floor((($summary | Where-Object Code -ne 'eng' | Measure-Object Lower95 -Minimum).Minimum) / 5))
        $tickMax = [math]::Max(5, 5 * [math]::Ceiling((($summary | Where-Object Code -ne 'eng' | Measure-Object Upper95 -Maximum).Maximum) / 5))
        $xScale = 700 / ($tickMax - $tickMin)
        for ($tick = $tickMin; $tick -le $tickMax; $tick += 5) {
            $x = 275 + ($tick - $tickMin) * $xScale
            $gridColor = if ($tick -eq 0) { '#64748B' } else { '#DBE1E9' }
            $svg.Add([string]::Format($invariant, '<path d="M{0:F1} 171 V486" stroke="{1}"/><text x="{0:F1}" y="524" text-anchor="middle" font-size="20">{2}</text>', $x, $gridColor, $tick))
        }
        $y = 211
        foreach ($item in $summary | Where-Object Code -ne 'eng') {
            $left = 275 + ($item.Lower95 - $tickMin) * $xScale
            $right = 275 + ($item.Upper95 - $tickMin) * $xScale
            $center = 275 + ($item.GapNarrowing - $tickMin) * $xScale
            $color = $colors[$item.Code]
            $svg.Add([string]::Format($invariant, '<text x="78" y="{0}" font-size="24">{1}</text><path d="M{2:F1} {3} H{4:F1}" stroke="{5}" stroke-width="4" stroke-linecap="round"/><circle cx="{6:F1}" cy="{3}" r="8" fill="{5}"/><text x="1005" y="{0}" font-size="24" fill="{5}">{7:F1} pp</text>', ($y + 8), $item.Language, $left, $y, $right, $color, $center, $item.GapNarrowing))
            $y += 77
        }
        $svg.Add('<text x="625" y="567" text-anchor="middle" font-size="22">Gap narrowing (percentage points)</text>')
        $svg.Add("<text x=`"78`" y=`"628`" font-size=`"19`" fill=`"#52647A`">Bars show 95% paired bootstrap intervals over $($problems.Count) problems.</text>")
    }
    $svg.Add('</g></svg>')
    Set-Content -LiteralPath (Join-Path $FigureDirectory "$figure.svg") -Value $svg -Encoding utf8
}
