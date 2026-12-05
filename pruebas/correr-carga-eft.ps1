# Prueba de carga de la EFT (Anexo E): Locust 3 minutos contra la URL PUBLICA (API Gateway), no contra el origen.
# Desde la raiz del repositorio, en PowerShell:
#
#   pip install locust==2.47.0
#   $env:API_KEY = "<la clave de la API>"
#   .\pruebas\correr-carga-eft.ps1 -Nombre eft-antes -Usuarios 40          # 1) sin la optimizacion (en la EC2: CB_FALLAS=0 en el .env)
#   .\pruebas\correr-carga-eft.ps1 -Nombre eft-despues -Usuarios 40        # 2) con el cortacircuito (CB_FALLAS=5, el valor por defecto)
#
# Antes de cada corrida, en la EC2: LIMITE_POR_MINUTO=100000 en el .env y `docker compose up -d gateway dominio` (si no, el rate limiting
# responde 429 y se mide el limite del gateway). Al terminar, devolver LIMITE_POR_MINUTO a su valor. Para comparar bien, usa los mismos
# usuarios en las dos corridas y calienta el endpoint antes (una peticion con clave y esperar a que responda por "modelo").
param(
    [Parameter(Mandatory = $true)][string]$Nombre,
    [int]$Usuarios = 40,
    [int]$Subida = 5,
    [string]$Url = "https://9awyywwqng.execute-api.us-east-1.amazonaws.com",
    [string]$Duracion = "3m"
)
if (-not $env:API_KEY) { throw "Falta la clave: `$env:API_KEY = '<la clave de la API>'" }
New-Item -ItemType Directory -Force pruebas/resultados | Out-Null
locust -f pruebas/locustfile.py --host $Url --headless -u $Usuarios -r $Subida -t $Duracion `
    --csv "pruebas/resultados/$Nombre" --html "pruebas/resultados/$Nombre.html"
python pruebas/resumir_carga.py "pruebas/resultados/$Nombre" $Nombre --url $Url
