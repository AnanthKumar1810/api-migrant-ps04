param([Parameter(Mandatory=$true)][string]$CasesFile)
$ErrorActionPreference = 'Stop'
if ($PSVersionTable.PSVersion -lt [version]'7.4') { throw 'PowerShell 7.4 or newer is required for these schema checks.' }
$cases = Get-Content -LiteralPath $CasesFile -Raw | ConvertFrom-Json -Depth 100
$results = @()
foreach ($case in $cases) {
  $instance = $case.instance | ConvertTo-Json -Depth 100 -Compress
  $schema = Get-Content -LiteralPath $case.schema -Raw
  $validationErrors = @()
  $valid = Test-Json -Json $instance -Schema $schema -ErrorAction SilentlyContinue -ErrorVariable validationErrors
  $results += [pscustomobject]@{ name=$case.name; valid=[bool]$valid; expected=[bool]$case.expected }
}
ConvertTo-Json -InputObject @($results) -Depth 5 -Compress
