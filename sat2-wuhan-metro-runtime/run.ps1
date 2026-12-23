$root = 'C:\Users\201107296\Desktop\New folder'
'root=' + $root
function Load($p) { $x = New-Object xml; $x.XmlResolver = $null; $x.Load($p); $x }
$m = Load ($root + '\trajectory_generation_results\XML_Data\movementElements.whl1.xml')
$a = Load ($root + '\stoppingAreas.xml')
$g = Load ($root + '\WHL1GZ_Line.xml')
$nm = @{}
foreach ($n in $a.GetElementsByTagName('stoppingArea')) { $nm[$n.GetAttribute('id')] = $n.GetAttribute('name') }
$lines = @()
foreach ($mv in $m.GetElementsByTagName('predefinedTrainMovement')) {
    $s = ''
    $t = ''
    foreach ($c in $mv.ChildNodes) {
        if ($c.LocalName -eq 'predefinedStartArea') { $s = $c.GetAttribute('ref') }
        if ($c.LocalName -eq 'predefinedStopArea') { $t = $c.GetAttribute('ref') }
    }
    foreach ($rt in $mv.GetElementsByTagName('runningTime')) {
        $lines += ('{0},{1},{2},{3},{4},{5}' -f $mv.GetAttribute('id'), $rt.GetAttribute('time'), $s, $nm[$s], $t, $nm[$t])
    }
}
$st = @()
foreach ($n in $g.GetElementsByTagName('station')) {
    $st += ('{0},{1},{2}' -f $n.GetAttribute('id'), $n.GetAttribute('shortName'), $n.GetAttribute('name'))
}
$lines | Set-Content ($root + '\running_times.csv') -Encoding UTF8
$st | Set-Content ($root + '\stations.csv') -Encoding UTF8
'rows=' + $lines.Count
'stations=' + $st.Count
